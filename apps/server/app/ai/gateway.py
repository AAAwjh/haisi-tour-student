"""OpenAI 兼容上游的流式调用：只用标准库，逐段产出文本。

分层位置：AI 基础设施层；不接触 Flask 请求，也不直接写日志。
依赖方向：api → ai.gateway → config。
关键约束：
- 使用 incremental UTF-8 decoder + read1，避免中文被切块或攒满缓冲区才吐出；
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


class UpstreamError(RuntimeError):
    """上游不可用的脱敏摘要；message 可直接安全写入 chat_log.error_msg。"""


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


def _parse_complete_lines(text: str) -> tuple[list[str], bool]:
    """从已经完整的行里取 choices[0].delta.content；返回 (文本片段, 是否见 [DONE])。"""
    pieces: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith("data:"):
            continue
        data_str = line[5:].strip()
        if not data_str:
            continue
        if data_str == "[DONE]":
            return pieces, True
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
            pieces.append(piece)
    return pieces, False


def _request_headers() -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.ai_api_key}",
        "Accept": "text/event-stream",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HaisiTour/1.0",
    }
    if "opencode.ai" in str(settings.ai_api_url):
        headers["x-opencode-session"] = "haisi-tour-" + uuid.uuid4().hex[:12]
    return headers


def stream_upstream_llm(messages: list[dict], timeout: int = 60) -> Iterator[str]:
    """向 OpenAI 兼容服务发流式请求，按到达顺序 yield 每段增量文本。"""
    payload = json.dumps(
        {"model": settings.ai_model, "messages": messages, "stream": True},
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
        raise UpstreamError(f"upstream HTTP {exc.code}") from exc
    except Exception as exc:
        raise UpstreamError(f"upstream {type(exc).__name__}") from exc

    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    try:
        while True:
            try:
                raw = response.read1(512)
            except Exception as exc:
                raise UpstreamError(f"upstream {type(exc).__name__}") from exc
            if not raw:
                buffer += decoder.decode(b"", final=True)
                if buffer:
                    pieces, _ = _parse_complete_lines(buffer)
                    for piece in pieces:
                        yield piece
                break
            buffer += decoder.decode(raw, final=False)
            if "\n" not in buffer:
                continue
            head, buffer = buffer.rsplit("\n", 1)
            pieces, done = _parse_complete_lines(head)
            for piece in pieces:
                yield piece
            if done:
                return
    finally:
        response.close()
