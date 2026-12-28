"""AI 导游接口：welcome 与带工具调用的 SSE 流式问答。

协议（每帧 = event + data + 空行）：
  meta  {"conversation_id","provider","model","spot_id"}
  tool  {"name","label","status":"call|done|error|fallback","round","fallback"}
  delta {"content"}
  done  {"log_id","conversation_id","provider","model","tools","fallback"}
  error {"code","message"}（开流后的上游错误；开流前错误走普通 JSON）

关键约束：
- 模型三键只在服务端读取；缺失时开流前 503，缺设备/空问题/下架/限流分别 400/400/404/429；
- 模型返回 tool_calls 后由后端执行白名单工具、回传 tool 消息再生成，最多 4 轮工具调用；
- 若上游不支持 tools（HTTP 400/422），自动改用服务端关键词检索兜底并明确标注 fallback；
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
from ..ai import tools as ai_tools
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
MAX_TOOL_ROUNDS = 4
MAX_TOOL_CALLS = 10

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


def _normalize_calls(raw_calls: list) -> list[dict]:
    """把网关聚合的工具调用整理成发给上游的 assistant tool_calls 结构。"""
    normalized: list[dict] = []
    for index, raw in enumerate(raw_calls or []):
        if not isinstance(raw, dict):
            continue
        function = raw.get("function") if isinstance(raw.get("function"), dict) else {}
        name = str(function.get("name") or "").strip()
        if not name:
            continue
        arguments = function.get("arguments")
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments or {}, ensure_ascii=False)
        normalized.append(
            {
                "id": str(raw.get("id") or f"call_{index}"),
                "type": str(raw.get("type") or "function"),
                "function": {"name": name, "arguments": arguments},
            }
        )
    return normalized


def _combine_context(first: str, second: str) -> str:
    return "\n\n".join(part for part in (first, second) if part)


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
        # 全国景点不再一次性塞进 system，由工具按需检索。
        context = ""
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
        used_fallback = False
        tools_enabled = True
        tool_rounds_used = 0
        tool_call_count = 0
        used_tool_names: list[str] = []
        final_text_seen = False
        current_messages = list(messages)
        try:
            while True:
                allow_tools = tools_enabled and tool_rounds_used < MAX_TOOL_ROUNDS
                round_text: list[str] = []
                round_tool_calls: list[dict] = []
                try:
                    for event in gateway.stream_upstream_turn(
                        current_messages,
                        tools=ai_tools.TOOL_DEFINITIONS if allow_tools else None,
                    ):
                        event_type = event.get("type")
                        if event_type == "delta":
                            content = str(event.get("content") or "")
                            if content:
                                parts.append(content)
                                round_text.append(content)
                                yield sse_frame("delta", {"content": content})
                        elif event_type == "tool_calls":
                            round_tool_calls = _normalize_calls(
                                event.get("tool_calls") or []
                            )
                except gateway.UpstreamError as exc:
                    # 仅在第一轮、尚无输出且明确是“请求字段/工具不支持”错误时兜底。
                    if (
                        allow_tools
                        and not parts
                        and getattr(exc, "status", None) in (400, 422)
                    ):
                        current_app.logger.info(
                            "AI upstream rejected tools (%s); using retrieval fallback",
                            getattr(exc, "status", "unknown"),
                        )
                        used_fallback = True
                        tools_enabled = False
                        retrieved = ai_tools.retrieval_context(question)
                        current_messages = prompts.build_messages(
                            question,
                            _combine_context(context, retrieved),
                            history,
                        )
                        yield sse_frame(
                            "tool",
                            {
                                "name": "server_retrieval",
                                "label": "关键词检索兜底",
                                "status": "fallback",
                                "round": 0,
                                "fallback": True,
                            },
                        )
                        continue
                    raise

                if round_tool_calls and allow_tools:
                    current_messages.append(
                        {
                            "role": "assistant",
                            "content": "".join(round_text),
                            "tool_calls": round_tool_calls,
                        }
                    )
                    for call in round_tool_calls:
                        name = call["function"]["name"]
                        arguments = call["function"]["arguments"]
                        used_tool_names.append(name)
                        tool_call_count += 1
                        label = ai_tools.TOOL_LABELS.get(name, "查询景点资料")
                        yield sse_frame(
                            "tool",
                            {
                                "name": name,
                                "label": label,
                                "status": "call",
                                "round": tool_rounds_used + 1,
                                "fallback": False,
                            },
                        )
                        if tool_call_count > MAX_TOOL_CALLS:
                            result = {"ok": False, "error": "工具调用次数已达上限"}
                        else:
                            try:
                                result = ai_tools.run_tool(name, arguments)
                            except Exception:
                                current_app.logger.exception("AI tool failed: %s", name)
                                result = {"ok": False, "error": "工具执行失败，请稍后重试"}
                        yield sse_frame(
                            "tool",
                            {
                                "name": name,
                                "label": label,
                                "status": "done" if result.get("ok") else "error",
                                "round": tool_rounds_used + 1,
                                "fallback": False,
                            },
                        )
                        current_messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call["id"],
                                "name": name,
                                "content": ai_tools.tool_result_text(result),
                            }
                        )
                    tool_rounds_used += 1
                    continue

                # 没有工具调用（或工具轮次已用完）表示本轮流式输出就是最终回答。
                if round_tool_calls and not allow_tools:
                    # 工具预算用完后不再执行工具，丢弃这一轮的工具请求并补一句说明。
                    current_app.logger.warning("AI asked for tools after budget exhausted")
                else:
                    final_text_seen = bool(round_text)
                break

            if not final_text_seen:
                fallback_text = "抱歉，这次没有查到可用的景点资料，请换个关键词或稍后再试。"
                parts.append(fallback_text)
                yield sse_frame("delta", {"content": fallback_text})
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
            current_app.logger.warning("AI upstream failed: %s", type(exc).__name__)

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
                    "tools": sorted(set(used_tool_names)),
                    "fallback": used_fallback,
                },
            )

    return Response(
        stream_with_context(generate()),
        content_type="text/event-stream; charset=utf-8",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
