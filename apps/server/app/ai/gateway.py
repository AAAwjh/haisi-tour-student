"""OpenAI 兼容上游的流式调用：文本增量与工具调用增量。

分层位置：AI 基础设施层；不接触 Flask 请求，也不直接写日志。
依赖方向：api → ai.gateway → config。
关键约束：
- 使用 incremental UTF-8 decoder + read1，避免中文被切块或攒满缓冲区才吐出；
- 同时聚合流式返回的 tool_calls（id/name/arguments 可能分散在多个 chunk）；
- Spark-X2.6 请求使用 max_completion_tokens 并关闭 thinking；
- 上游错误只保存脱敏后的状态/异常类型，不把响应体或密钥写进日志；
- 支持 OpenCode Go 的 x-opencode-session 头（该网关缺少会 400）。
"""

from __future__ import annotations

import codecs
import json
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator

from ..config import settings

MAX_COMPLETION_TOKENS = 1600


class UpstreamError(RuntimeError):
    """上游不可用的脱敏摘要；message 可直接安全写入 chat_log.error_msg。"""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def is_configured() -> bool:
    """AI 三键是否齐全；缺任一键时在开流前返回 503。"""
    return all(
        str(value or "").strip()
        for value in (settings.ai_api_url, settings.ai_api_key, settings.ai_model)
    )


def model_metadata() -> tuple[str, str]:
    """返回 (provider, model)；provider 受 chat_log.provider 列长度限制。"""
    model = str(settings.ai_model or "").strip()
    return model[:32], model


def _is_spark() -> bool:
    url = str(getattr(settings, "ai_api_url", "") or "")
    model = str(getattr(settings, "ai_model", "") or "").lower()
    return "xf-yun.com" in url or model.startswith("spark")


def _request_headers() -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.ai_api_key}",
        "Accept": "text/event-stream",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ZhiguoTour/1.0",
    }
    if "opencode.ai" in str(getattr(settings, "ai_api_url", "")):
        headers["x-opencode-session"] = "zhiguo-tour-" + uuid.uuid4().hex[:12]
    return headers


def _build_payload(
    messages: list[dict],
    tools: list[dict] | None = None,
) -> dict:
    payload: dict = {
        "model": settings.ai_model,
        "messages": messages,
        "stream": True,
        "max_completion_tokens": MAX_COMPLETION_TOKENS,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if _is_spark():
        # Spark-X2.6 默认先输出 reasoning_content；课堂场景下显式关闭思考。
        payload["thinking"] = {"type": "disabled"}
    return payload


def _collect_tool_call(
    tool_calls: dict[int, dict],
    raw_call: dict,
    fallback_index: int,
) -> None:
    index = raw_call.get("index")
    if not isinstance(index, int):
        index = fallback_index
    entry = tool_calls.setdefault(
        index,
        {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
    )
    if raw_call.get("id"):
        entry["id"] = str(raw_call["id"])
    if raw_call.get("type"):
        entry["type"] = str(raw_call["type"])
    function = raw_call.get("function") or {}
    if isinstance(function.get("name"), str):
        entry["function"]["name"] += function["name"]
    if isinstance(function.get("arguments"), str):
        entry["function"]["arguments"] += function["arguments"]


def _parse_complete_lines(
    text: str,
    tool_calls: dict[int, dict],
) -> tuple[list[dict], bool]:
    """从完整行里解析事件；返回 (事件列表, 是否遇到 [DONE])。"""
    events: list[dict] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if not data_str:
            continue
        if data_str == "[DONE]":
            return events, True
        try:
            obj = json.loads(data_str)
        except ValueError:
            continue
        choices = obj.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        piece = delta.get("content")
        if isinstance(piece, str) and piece:
            events.append({"type": "delta", "content": piece})
        raw_calls = delta.get("tool_calls") or []
        if isinstance(raw_calls, list):
            for position, raw_call in enumerate(raw_calls):
                if isinstance(raw_call, dict):
                    _collect_tool_call(tool_calls, raw_call, position)
    return events, False


def _final_tool_calls(tool_calls: dict[int, dict]) -> list[dict]:
    result: list[dict] = []
    for index in sorted(tool_calls):
        entry = tool_calls[index]
        name = str(entry.get("function", {}).get("name") or "").strip()
        if not name:
            continue
        result.append(
            {
                "id": entry.get("id") or f"call_{index}",
                "type": entry.get("type") or "function",
                "function": {
                    "name": name,
                    "arguments": str(
                        entry.get("function", {}).get("arguments") or "{}"
                    ),
                },
            }
        )
    return result


def stream_upstream_turn(
    messages: list[dict],
    tools: list[dict] | None = None,
    timeout: int = 90,
) -> Iterator[dict]:
    """调用兼容接口，产出 {"type":"delta","content":...} 与 tool_calls 事件。

    调用方收集 delta 并展示，收到 tool_calls 后执行工具、追加 tool 消息再调用本函数。
    """
    payload = json.dumps(
        _build_payload(messages, tools),
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        settings.ai_api_url,
        data=payload,
        headers=_request_headers(),
        method="POST",
    )
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        try:
            exc.close()
        except Exception:  # noqa: BLE001 - 关闭错误响应失败不改变主错误
            pass
        raise UpstreamError(f"upstream HTTP {exc.code}", status=exc.code) from exc
    except Exception as exc:
        raise UpstreamError(f"upstream {type(exc).__name__}") from exc

    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    tool_calls: dict[int, dict] = {}
    try:
        while True:
            try:
                raw = response.read1(512)
            except Exception as exc:
                raise UpstreamError(f"upstream {type(exc).__name__}") from exc
            if not raw:
                buffer += decoder.decode(b"", final=True)
                if buffer:
                    events, _ = _parse_complete_lines(buffer, tool_calls)
                    yield from events
                break
            buffer += decoder.decode(raw, final=False)
            if "\n" not in buffer:
                continue
            head, buffer = buffer.rsplit("\n", 1)
            events, done = _parse_complete_lines(head, tool_calls)
            yield from events
            if done:
                break
    finally:
        response.close()

    final_calls = _final_tool_calls(tool_calls)
    if final_calls:
        yield {"type": "tool_calls", "tool_calls": final_calls}


def stream_upstream_llm(messages: list[dict], timeout: int = 60) -> Iterator[str]:
    """兼容旧调用方：只产出文本增量，不处理工具调用。"""
    for event in stream_upstream_turn(messages, timeout=timeout):
        if event.get("type") == "delta":
            yield str(event.get("content") or "")
