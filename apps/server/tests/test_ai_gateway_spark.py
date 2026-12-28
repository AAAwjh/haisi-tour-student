"""Spark-X2.6 请求口径与流式 tool_calls 聚合测试。"""

from __future__ import annotations

import json
from types import SimpleNamespace

from app import config
from app.ai import gateway, tools


def test_spark_password_switches_endpoint_and_model(monkeypatch):
    monkeypatch.setenv("SPARK_API_PASSWORD", "spark-key")
    monkeypatch.delenv("SPARK_MODEL", raising=False)
    monkeypatch.delenv("SPARK_ENDPOINT", raising=False)
    values = config._ai_settings()
    assert values["ai_api_key"] == "spark-key"
    assert values["ai_model"] == "spark-x2.6-4b"
    assert values["ai_api_url"] == (
        "https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions"
    )


def test_spark_payload_disables_thinking_and_uses_max_completion_tokens(monkeypatch):
    monkeypatch.setattr(
        gateway,
        "settings",
        SimpleNamespace(
            ai_api_url="https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions",
            ai_api_key="unit-test-key",
            ai_model="spark-x2.6-4b",
        ),
    )
    payload = gateway._build_payload(
        [{"role": "user", "content": "你好"}],
        tools=tools.TOOL_DEFINITIONS,
    )
    assert payload["model"] == "spark-x2.6-4b"
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["max_completion_tokens"] == gateway.MAX_COMPLETION_TOKENS
    assert payload["tool_choice"] == "auto"
    assert payload["tools"] == tools.TOOL_DEFINITIONS


def test_gateway_aggregates_streamed_tool_call_fragments():
    tool_calls: dict[int, dict] = {}
    first_chunk = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "search_", "arguments": '{"prov'},
                        }
                    ]
                }
            }
        ]
    }
    second_chunk = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "function": {"name": "spots", "arguments": 'ince":"浙江省"}'},
                        }
                    ]
                }
            }
        ]
    }
    first = "data: " + json.dumps(first_chunk, ensure_ascii=False)
    second = "data: " + json.dumps(second_chunk, ensure_ascii=False)
    events, done = gateway._parse_complete_lines(first, tool_calls)
    assert events == [] and done is False
    events, done = gateway._parse_complete_lines(second, tool_calls)
    assert events == [] and done is False
    calls = gateway._final_tool_calls(tool_calls)
    assert len(calls) == 1
    assert calls[0]["id"] == "call_1"
    assert calls[0]["function"]["name"] == "search_spots"
    assert calls[0]["function"]["arguments"] == '{"province":"浙江省"}'
