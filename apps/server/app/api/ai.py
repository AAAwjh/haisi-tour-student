"""AI 导游接口：welcome 默认值与 SSE 流式问答。

分层位置：api 层，负责设备/参数校验、限流、提示词组装、SSE 打包与日志落库。
依赖方向：api.ai → auth / ai.gateway / ai.prompts / repositories / config。
协议（每帧 = event + data + 空行）：
  meta  {"conversation_id","provider","model","spot_id"}
  delta {"content"}
  done  {"log_id","conversation_id","provider","model"}
  error {"code","message"}（开流后的上游错误；开流前错误走普通 JSON）
关键约束：
- 三键只在服务端读取；缺失时开流前 503，缺设备/空问题/下架/限流分别 400/400/404/429；
- 先落 chat_log 再发 done；客户端主动断开捕获 GeneratorExit 也写日志；
- 上游异常不透传堆栈或密钥，只写脱敏 error_msg 并发通用 error 帧。
"""

from __future__ import annotations

import json
import time
import uuid
from collections import defaultdict, deque
from threading import Lock

from flask import Blueprint, Response, current_app, g, request, stream_with_context

from ..ai import gateway, prompts
from ..auth import device_required
from ..errors import BizError
from ..repositories import chat_logs, guides, spots
from ..response import ok
from ..utils import json_body, parse_int, require_fields

ai_bp = Blueprint("ai", __name__)

ID_MAX = 9_223_372_036_854_775_807
QUESTION_MAX_CHARS = 500
CONVERSATION_ID_MAX_CHARS = 36
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60

_RATE_LOCK = Lock()
_RATE_BUCKETS: dict[int, deque[float]] = defaultdict(deque)


def sse_frame(event: str, payload: dict) -> str:
    """按 SSE 格式打包一帧，结尾两个换行缺一不可。"""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _check_rate_limit(user_id: int) -> None:
    """滑动窗口限流（当前进程内、按游客）：10 次/分钟，超限抛 429。"""
    now = time.monotonic()
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[user_id]
        while bucket and now - bucket[0] >= RATE_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT:
            raise BizError(429, "提问太频繁了，请稍后再试")
        bucket.append(now)


def _safe_upstream_error(exc: Exception) -> str:
    """把上游异常变成脱敏短文案，绝不写密钥、URL 或响应体。"""
    if isinstance(exc, gateway.UpstreamError):
        return str(exc)[:200] or "upstream error"
    return f"upstream {type(exc).__name__}"


@ai_bp.get("/ai/welcome")
@device_required()
def ai_welcome():
    """GET /api/ai/welcome?spot_id=：读默认欢迎话术与快捷问题，不调用大模型。"""
    spot_id = parse_int(
        request.args.get("spot_id"), "spot_id", None, min_val=1, max_val=ID_MAX
    )
    spot = None
    if spot_id is not None:
        spot = spots.get_spot(spot_id, published_only=True)
        if not spot:
            raise BizError(404, "景点不存在或已下架")
    return ok(prompts.welcome_payload(spot))


@ai_bp.post("/ai/chat")
@device_required(write=True)
def ai_chat():
    """POST /api/ai/chat：校验后返回 text/event-stream；请求体 {question, spot_id?, conversation_id?, stream?}。"""
    user = g.user
    data = json_body()
    require_fields(data, ["question"])
    question = str(data["question"]).strip()
    if len(question) > QUESTION_MAX_CHARS:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "question", "message": f"最多 {QUESTION_MAX_CHARS} 字"}],
        )

    spot_id = parse_int(
        data.get("spot_id"), "spot_id", None, min_val=1, max_val=ID_MAX
    )
    spot = None
    if spot_id is not None:
        spot = spots.get_spot(spot_id, published_only=True)
        if not spot:
            raise BizError(404, "景点不存在或已下架")

    raw_conversation = data.get("conversation_id")
    conversation_id = (
        str(raw_conversation).strip() if raw_conversation is not None else ""
    )
    if len(conversation_id) > CONVERSATION_ID_MAX_CHARS:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "conversation_id", "message": "最多 36 个字符"}],
        )
    conversation_id = conversation_id or str(uuid.uuid4())

    # 开流前完成全部校验；这里的顺序与 docs/01 约定一致
    _check_rate_limit(user["id"])
    if not gateway.is_configured():
        raise BizError(503, "AI 导览尚未配置，请联系管理员")

    provider, model = gateway.model_metadata()
    history = chat_logs.recent_pairs(user["id"], conversation_id)
    if spot is not None:
        context = prompts.build_spot_context(
            spot, guides.list_guides_for_spot(spot_id)[:3]
        )
    else:
        site_spots, _ = spots.list_spots(page=1, page_size=100, published_only=True)
        context = prompts.build_site_context(site_spots)
    messages = prompts.build_messages(question, context, history)

    def generate():
        yield sse_frame(
            "meta",
            {
                "conversation_id": conversation_id,
                "provider": provider,
                "model": model,
                "spot_id": spot_id,
            },
        )
        parts: list[str] = []
        error_message = ""
        try:
            for piece in gateway.stream_upstream_llm(messages):
                if not piece:
                    continue
                parts.append(piece)
                yield sse_frame("delta", {"content": piece})
        except GeneratorExit:
            try:
                chat_logs.create_log(
                    user_id=user["id"],
                    spot_id=spot_id,
                    conversation_id=conversation_id,
                    question=question,
                    answer="".join(parts).strip(),
                    provider=provider,
                    model=model,
                    error_msg="client disconnected",
                )
            except Exception:
                current_app.logger.exception("AI 客户端断开后写日志失败")
            raise
        except Exception as exc:  # noqa: BLE001 - 上游任何异常都转成 error 帧
            error_message = _safe_upstream_error(exc)
            current_app.logger.warning(
                "AI upstream failed: %s", type(exc).__name__
            )

        answer = "".join(parts).strip()
        log_id = chat_logs.create_log(
            user_id=user["id"],
            spot_id=spot_id,
            conversation_id=conversation_id,
            question=question,
            answer=answer,
            provider=provider,
            model=model,
            error_msg=error_message,
        )
        if error_message:
            yield sse_frame(
                "error",
                {"code": 503, "message": "大模型服务暂时不可用，请稍后重试"},
            )
        else:
            yield sse_frame(
                "done",
                {
                    "log_id": log_id,
                    "conversation_id": conversation_id,
                    "provider": provider,
                    "model": model,
                },
            )

    return Response(
        stream_with_context(generate()),
        content_type="text/event-stream; charset=utf-8",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
