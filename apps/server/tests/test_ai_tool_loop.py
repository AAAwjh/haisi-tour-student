"""AI SSE 工具调用循环、工具事件与不支持 tools 时的检索兜底。"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from app.ai import gateway
from app.ai import tools as ai_tools
from app.db import fetch_one

pytestmark = pytest.mark.usefixtures("require_db")


def _configure(monkeypatch):
    monkeypatch.setattr(
        gateway,
        "settings",
        SimpleNamespace(
            ai_api_url="https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions",
            ai_api_key="unit-test-key",
            ai_model="spark-x2.6-4b",
        ),
    )


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    frames: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        event = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        frames.append((event, json.loads("\n".join(data_lines))))
    return frames


def test_ai_chat_executes_tool_then_streams_final_answer(
    client, app, monkeypatch, device_headers_factory
):
    _configure(monkeypatch)
    captured: list[tuple[list[dict], list | None]] = []

    def fake_stream(messages, tools=None):
        captured.append((list(messages), tools))
        if len(captured) == 1:
            yield {
                "type": "tool_calls",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "search_spots",
                            "arguments": '{"province":"浙江省","limit":1}',
                        },
                    }
                ],
            }
            return
        assert messages[-1]["role"] == "tool"
        assert messages[-1]["tool_call_id"] == "call_1"
        yield {"type": "delta", "content": "推荐杭州西湖。"}

    executed: list[tuple[str, str]] = []

    def fake_run_tool(name, arguments):
        executed.append((name, arguments))
        return {
            "ok": True,
            "data": {
                "total": 1,
                "items": [{"id": 7, "name": "杭州西湖", "province": "浙江省", "city": "杭州市"}],
            },
        }

    monkeypatch.setattr(gateway, "stream_upstream_turn", fake_stream)
    monkeypatch.setattr(ai_tools, "run_tool", fake_run_tool)
    headers = device_headers_factory()
    response = client.post(
        "/api/ai/chat",
        json={"question": "推荐浙江的景点"},
        headers=headers,
    )
    assert response.status_code == 200
    frames = _parse_sse(response.get_data(as_text=True))
    events = [event for event, _ in frames]
    assert events[0] == "meta"
    assert events[-1] == "done"
    tool_frames = [data for event, data in frames if event == "tool"]
    assert [item["status"] for item in tool_frames] == ["call", "done"]
    assert tool_frames[0]["name"] == "search_spots"
    assert executed == [
        ("search_spots", '{"province":"浙江省","limit":1}'),
    ]
    assert captured[0][1] == ai_tools.TOOL_DEFINITIONS
    assert captured[1][0][-1]["role"] == "tool"
    assert "杭州西湖" in captured[1][0][-1]["content"]
    assert "".join(
        data["content"] for event, data in frames if event == "delta"
    ) == "推荐杭州西湖。"
    done = frames[-1][1]
    assert done["tools"] == ["search_spots"]
    assert done["fallback"] is False
    with app.app_context():
        log = fetch_one("SELECT * FROM chat_log WHERE id=%s", [done["log_id"]])
    assert log is not None
    assert log["answer"] == "推荐杭州西湖。"
    assert log["error_msg"] == ""


def test_ai_chat_tools_rejected_falls_back_to_server_retrieval(
    client, app, monkeypatch, device_headers_factory
):
    _configure(monkeypatch)
    captured: list[tuple[list[dict], list | None]] = []

    def fake_stream(messages, tools=None):
        captured.append((list(messages), tools))
        if tools:
            raise gateway.UpstreamError("upstream HTTP 400", status=400)
        yield {"type": "delta", "content": "根据检索资料推荐杭州西湖。"}

    monkeypatch.setattr(gateway, "stream_upstream_turn", fake_stream)
    monkeypatch.setattr(
        ai_tools,
        "retrieval_context",
        lambda question: "检索：杭州西湖开放时间以景区公告为准",
    )
    headers = device_headers_factory()
    response = client.post(
        "/api/ai/chat",
        json={"question": "杭州西湖怎么样"},
        headers=headers,
    )
    assert response.status_code == 200
    frames = _parse_sse(response.get_data(as_text=True))
    events = [event for event, _ in frames]
    assert events == ["meta", "tool", "delta", "done"]
    assert frames[1][1]["name"] == "server_retrieval"
    assert frames[1][1]["status"] == "fallback"
    assert frames[1][1]["fallback"] is True
    assert captured[0][1] is not None
    assert captured[1][1] is None
    assert "检索：杭州西湖" in captured[1][0][0]["content"]
    done = frames[-1][1]
    assert done["fallback"] is True
    assert done["tools"] == []
    with app.app_context():
        log = fetch_one("SELECT * FROM chat_log WHERE id=%s", [done["log_id"]])
    assert log is not None
    assert log["error_msg"] == ""
    assert log["answer"] == "根据检索资料推荐杭州西湖。"
