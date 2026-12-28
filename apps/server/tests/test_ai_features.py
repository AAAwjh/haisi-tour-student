"""任务四回归：AI 欢迎、SSE 开流前校验、流式回答落库、限流与管理端日志。"""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from app.ai import gateway
from app.api import ai as ai_api
from app.db import fetch_one, fetch_value
from app.repositories import chat_logs
from app.utils import mask_device_id

pytestmark = pytest.mark.usefixtures("require_db")


def _configure_ai(monkeypatch, *, configured: bool = True, stream=None) -> None:
    if configured:
        settings = SimpleNamespace(
            ai_api_url="https://example.test/v1/chat/completions",
            ai_api_key="unit-test-key",
            ai_model="mock-model",
        )
    else:
        settings = SimpleNamespace(ai_api_url="", ai_api_key="", ai_model="")
    monkeypatch.setattr(gateway, "settings", settings)
    if stream is not None:
        def adapted_stream(messages, tools=None):
            for piece in stream(messages):
                yield {"type": "delta", "content": piece}

        monkeypatch.setattr(gateway, "stream_upstream_turn", adapted_stream)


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


def test_ai_welcome_defaults_spot_and_device_auth(
    client, device_headers_factory, spots_factory, admin_headers
):
    assert client.get("/api/ai/welcome").status_code == 400
    assert (
        client.get(
            "/api/ai/welcome", headers={"X-Device-Id": "not-a-uuid"}
        ).status_code
        == 400
    )

    headers = device_headers_factory()
    general = client.get("/api/ai/welcome", headers=headers)
    assert general.status_code == 200
    general_data = general.get_json()["data"]
    assert general_data["site_name"] == "智游中国"
    assert general_data["welcome_text"]
    assert general_data["spot_id"] is None
    assert general_data["spot_name"] == ""
    assert len(general_data["suggested_questions"]) >= 3

    spot_id, payload = spots_factory()
    with_spot = client.get(
        "/api/ai/welcome", headers=headers, query_string={"spot_id": spot_id}
    )
    assert with_spot.status_code == 200
    data = with_spot.get_json()["data"]
    assert data["spot_id"] == spot_id
    assert data["spot_name"] == payload["name"]
    assert any(payload["name"] in question for question in data["suggested_questions"])

    assert (
        client.get(
            "/api/ai/welcome", headers=headers, query_string={"spot_id": "abc"}
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/ai/welcome", headers=headers, query_string={"spot_id": 999_999_999}
        ).status_code
        == 404
    )

    off = client.patch(
        f"/api/admin/spots/{spot_id}/status",
        json={"status": 0},
        headers=admin_headers,
    )
    assert off.status_code == 200
    assert (
        client.get(
            "/api/ai/welcome", headers=headers, query_string={"spot_id": spot_id}
        ).status_code
        == 404
    )


def test_ai_chat_prestream_validation_order(
    client, monkeypatch, device_headers_factory
):
    _configure_ai(monkeypatch, configured=False)
    assert client.post("/api/ai/chat", json={"question": "你好"}).status_code == 400
    assert (
        client.post(
            "/api/ai/chat",
            json={"question": "你好"},
            headers={"X-Device-Id": "not-a-uuid"},
        ).status_code
        == 400
    )

    headers = device_headers_factory()
    cases = [
        ({"question": "   "}, 400),
        ({"question": "x" * 501}, 400),
        ({"question": "你好", "conversation_id": "x" * 37}, 400),
        ({"question": "你好", "spot_id": "abc"}, 400),
        ({"question": "你好", "spot_id": 999_999_999}, 404),
    ]
    for body, status_code in cases:
        response = client.post("/api/ai/chat", json=body, headers=headers)
        assert response.status_code == status_code, body
        assert response.is_json

    # 所有客户端校验通过后，未配置三键在开流前返回普通 JSON 503。
    missing_keys = client.post(
        "/api/ai/chat", json={"question": "你好"}, headers=headers
    )
    assert missing_keys.status_code == 503
    assert missing_keys.is_json
    assert "尚未配置" in missing_keys.get_json()["message"]


def test_ai_chat_streams_persists_and_uses_history(
    client, app, monkeypatch, device_headers_factory, spots_factory
):
    outputs = [["洛阳桥", "的回答"], ["第二段回答"]]
    captured: list[list[dict]] = []
    call_index = {"value": 0}

    def fake_stream(messages):
        captured.append(messages)
        pieces = outputs[min(call_index["value"], len(outputs) - 1)]
        call_index["value"] += 1
        yield from pieces

    _configure_ai(monkeypatch, stream=fake_stream)
    spot_id, payload = spots_factory()
    headers = device_headers_factory()

    first = client.post(
        "/api/ai/chat",
        json={"question": "请介绍一下", "spot_id": spot_id},
        headers=headers,
    )
    assert first.status_code == 200
    content_type = first.headers["Content-Type"].lower()
    assert "text/event-stream" in content_type and "charset=utf-8" in content_type
    frames = _parse_sse(first.get_data(as_text=True))
    assert frames[0][0] == "meta"
    assert frames[-1][0] == "done"
    assert all(event == "delta" for event, _ in frames[1:-1])
    meta = frames[0][1]
    conversation_id = meta["conversation_id"]
    assert meta["provider"] == "mock-model"
    assert meta["model"] == "mock-model"
    assert meta["spot_id"] == spot_id
    assert "".join(data["content"] for event, data in frames if event == "delta") == (
        "洛阳桥的回答"
    )
    done = frames[-1][1]
    assert done["conversation_id"] == conversation_id
    assert done["provider"] == "mock-model" and done["model"] == "mock-model"
    first_log_id = int(done["log_id"])

    first_messages = captured[0]
    assert first_messages[-1] == {"role": "user", "content": "请介绍一下"}
    assert first_messages[0]["role"] == "system"
    assert payload["name"] in first_messages[0]["content"]
    assert "【参考资料】" in first_messages[0]["content"]

    with app.app_context():
        log = fetch_one("SELECT * FROM chat_log WHERE id=%s", [first_log_id])
    assert log is not None
    assert log["question"] == "请介绍一下"
    assert log["answer"] == "洛阳桥的回答"
    assert log["spot_id"] == spot_id
    assert log["conversation_id"] == conversation_id
    assert log["provider"] == "mock-model" and log["model"] == "mock-model"
    assert log["error_msg"] == ""
    assert not log["is_bad"]

    second = client.post(
        "/api/ai/chat",
        json={"question": "还有呢？", "conversation_id": conversation_id},
        headers=headers,
    )
    assert second.status_code == 200
    second_frames = _parse_sse(second.get_data(as_text=True))
    assert second_frames[-1][0] == "done"
    second_messages = captured[1]
    # system + 上一轮 user/assistant 历史 + 当前 user。
    assert len(second_messages) == 4
    assert second_messages[-1] == {"role": "user", "content": "还有呢？"}
    assert second_messages[1] == {"role": "user", "content": "请介绍一下"}
    assert second_messages[2] == {"role": "assistant", "content": "洛阳桥的回答"}

    with app.app_context():
        count = fetch_value(
            "SELECT COUNT(*) FROM chat_log WHERE conversation_id=%s",
            [conversation_id],
        )
    assert int(count) == 2


def test_ai_chat_upstream_error_returns_error_frame_and_log(
    client, app, monkeypatch, device_headers_factory
):
    def failing_stream(messages):
        yield "部分回答"
        raise gateway.UpstreamError("upstream HTTP 500")

    _configure_ai(monkeypatch, stream=failing_stream)
    headers = device_headers_factory()
    me = client.get("/api/me", headers=headers).get_json()["data"]

    response = client.post(
        "/api/ai/chat", json={"question": "触发上游失败"}, headers=headers
    )
    assert response.status_code == 200
    frames = _parse_sse(response.get_data(as_text=True))
    assert [event for event, _ in frames] == ["meta", "delta", "error"]
    assert frames[-1][1]["code"] == 503
    assert frames[-1][1]["message"] == "大模型服务暂时不可用，请稍后重试"
    assert "unit-test-key" not in response.get_data(as_text=True)

    with app.app_context():
        log = fetch_one(
            "SELECT * FROM chat_log WHERE user_id=%s ORDER BY id DESC LIMIT 1",
            [me["id"]],
        )
    assert log is not None
    assert log["answer"] == "部分回答"
    assert log["error_msg"] == "upstream HTTP 500"
    assert not log["is_bad"]


def test_ai_chat_rate_limit_is_per_device_and_pre_stream(
    client, monkeypatch, device_headers_factory
):
    calls = []

    def fake_stream(messages):
        calls.append(messages)
        yield "好"

    _configure_ai(monkeypatch, stream=fake_stream)
    monkeypatch.setattr(ai_api, "RATE_LIMIT", 2)
    headers = device_headers_factory()

    for _ in range(2):
        response = client.post(
            "/api/ai/chat", json={"question": "限流测试"}, headers=headers
        )
        assert response.status_code == 200
        response.get_data(as_text=True)
    limited = client.post(
        "/api/ai/chat", json={"question": "限流测试"}, headers=headers
    )
    assert limited.status_code == 429
    assert limited.is_json
    assert len(calls) == 2


def test_ai_disabled_user_can_read_welcome_but_cannot_chat(
    client, app, monkeypatch, admin_headers, device_headers_factory
):
    calls = []

    def fake_stream(messages):
        calls.append(messages)
        yield "不会调用"

    _configure_ai(monkeypatch, stream=fake_stream)
    headers = device_headers_factory()
    me = client.get("/api/me", headers=headers).get_json()["data"]
    off = client.patch(
        f"/api/admin/users/{me['id']}/status",
        json={"status": 0},
        headers=admin_headers,
    )
    assert off.status_code == 200

    assert client.get("/api/ai/welcome", headers=headers).status_code == 200
    chat = client.post(
        "/api/ai/chat", json={"question": "停用后能问吗？"}, headers=headers
    )
    assert chat.status_code == 403
    assert chat.get_json()["message"] == "账号已被停用"
    assert calls == []
    with app.app_context():
        count = fetch_value(
            "SELECT COUNT(*) FROM chat_log WHERE user_id=%s", [me["id"]]
        )
    assert int(count) == 0


def test_admin_ai_logs_filters_detail_mask_bad_and_auth(
    client, app, admin_headers, device_headers_factory, spots_factory
):
    headers = device_headers_factory()
    marker = f"t4-{uuid.uuid4().hex[:10]}"
    me = client.get("/api/me", headers=headers).get_json()["data"]
    spot_id, _ = spots_factory()
    with app.app_context():
        normal_id = chat_logs.create_log(
            user_id=me["id"],
            spot_id=spot_id,
            conversation_id=f"conv-normal-{marker[:25]}",
            question=f"正常问题-{marker}",
            answer=f"正常回答-{marker}",
            provider="mock-model",
            model="mock-model",
        )
        failed_id = chat_logs.create_log(
            user_id=me["id"],
            spot_id=None,
            conversation_id=f"conv-failed-{marker[:25]}",
            question=f"失败问题-{marker}",
            answer="部分回答",
            provider="mock-model",
            model="mock-model",
            error_msg="upstream HTTP 500",
        )
        assert normal_id != failed_id

    assert client.get("/api/admin/ai-logs").status_code == 401
    assert client.get(f"/api/admin/ai-logs/{normal_id}").status_code == 401
    assert (
        client.patch(
            f"/api/admin/ai-logs/{normal_id}/bad", json={"is_bad": True}
        ).status_code
        == 401
    )

    listed = client.get(
        "/api/admin/ai-logs",
        headers=admin_headers,
        query_string={"keyword": marker, "page": 1, "page_size": 10},
    )
    assert listed.status_code == 200
    data = listed.get_json()["data"]
    assert data["total"] == 2
    assert headers["X-Device-Id"] not in listed.get_data(as_text=True)
    rows_by_id = {row["id"]: row for row in data["list"]}
    normal = rows_by_id[normal_id]
    failed = rows_by_id[failed_id]
    assert normal["question"] == f"正常问题-{marker}"
    assert normal["device_id"] == mask_device_id(headers["X-Device-Id"])
    assert normal["spot_name"]
    assert normal["is_bad"] is False
    assert failed["spot_id"] is None
    assert failed["spot_name"] is None
    assert failed["error_msg"] == "upstream HTTP 500"

    by_spot = client.get(
        "/api/admin/ai-logs",
        headers=admin_headers,
        query_string={"keyword": marker, "spot_id": spot_id},
    )
    assert by_spot.status_code == 200
    assert by_spot.get_json()["data"]["total"] == 1
    assert by_spot.get_json()["data"]["list"][0]["id"] == normal_id

    detail = client.get(f"/api/admin/ai-logs/{failed_id}", headers=admin_headers)
    assert detail.status_code == 200
    detail_data = detail.get_json()["data"]
    assert detail_data["provider"] == "mock-model"
    assert detail_data["model"] == "mock-model"
    assert detail_data["error_msg"] == "upstream HTTP 500"
    assert headers["X-Device-Id"] not in detail.get_data(as_text=True)

    marked = client.patch(
        f"/api/admin/ai-logs/{normal_id}/bad",
        json={"is_bad": True},
        headers=admin_headers,
    )
    assert marked.status_code == 200
    assert marked.get_json()["data"] == {"id": normal_id, "is_bad": True}
    with app.app_context():
        is_bad = fetch_value("SELECT is_bad FROM chat_log WHERE id=%s", [normal_id])
    assert int(is_bad) == 1

    bad_only = client.get(
        "/api/admin/ai-logs",
        headers=admin_headers,
        query_string={"keyword": marker, "is_bad": "true"},
    )
    assert bad_only.status_code == 200
    assert bad_only.get_json()["data"]["total"] == 1
    assert bad_only.get_json()["data"]["list"][0]["id"] == normal_id

    unmarked = client.patch(
        f"/api/admin/ai-logs/{normal_id}/bad",
        json={"is_bad": False},
        headers=admin_headers,
    )
    assert unmarked.status_code == 200
    assert unmarked.get_json()["data"] == {"id": normal_id, "is_bad": False}

    assert (
        client.get(
            "/api/admin/ai-logs",
            headers=admin_headers,
            query_string={"is_bad": "yes"},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/admin/ai-logs",
            headers=admin_headers,
            query_string={"spot_id": "abc"},
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/admin/ai-logs/{normal_id}/bad",
            json={"is_bad": "yes"},
            headers=admin_headers,
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/admin/ai-logs/{normal_id}/bad",
            json={},
            headers=admin_headers,
        ).status_code
        == 400
    )
    assert (
        client.patch(
            "/api/admin/ai-logs/999999999/bad",
            json={"is_bad": True},
            headers=admin_headers,
        ).status_code
        == 404
    )
    assert client.get(
        "/api/admin/ai-logs/999999999", headers=admin_headers
    ).status_code == 404
