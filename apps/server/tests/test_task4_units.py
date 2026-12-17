"""任务四纯函数单测：提示词裁剪顺序、景点上下文、欢迎语与上游 SSE 解码。"""

from __future__ import annotations

from types import SimpleNamespace

from app.ai import gateway, prompts


def test_prompt_budget_drops_old_history_before_context_tail():
    context = "资料" * 100
    history = [
        {"role": "user", "content": "旧问题"},
        {"role": "assistant", "content": "旧回答"},
        {"role": "user", "content": "新问题"},
        {"role": "assistant", "content": "新回答"},
    ]
    question = "本轮提问必须保留"
    full_system = f"{prompts.SYSTEM_INSTRUCTIONS}\n\n{prompts.CONTEXT_TITLE}\n{context}"
    newest_pair = history[2:]
    budget = (
        len(full_system)
        + len(question)
        + sum(len(message["content"]) for message in newest_pair)
        + 1
    )

    messages = prompts.build_messages(question, context, history, budget=budget)
    # 只丢最早的一对历史；资料仍然完整，本轮提问在最后且原文保留。
    assert messages[1:-1] == newest_pair
    assert context in messages[0]["content"]
    assert messages[-1] == {"role": "user", "content": question}

    tight_budget = (
        len(prompts.SYSTEM_INSTRUCTIONS)
        + len(prompts.CONTEXT_TITLE)
        + 3
        + 30
        + len(question)
    )
    tight = prompts.build_messages(question, context, history, budget=tight_budget)
    # 收紧预算：历史先全部丢完，再截资料尾部；system 规则和提问不被截。
    assert len(tight) == 2
    assert tight[-1] == {"role": "user", "content": question}
    assert prompts.SYSTEM_INSTRUCTIONS in tight[0]["content"]
    assert context not in tight[0]["content"]
    assert tight[0]["content"].endswith("...")
    assert len(tight[0]["content"]) + len(question) <= tight_budget


def test_spot_context_contains_summary_and_first_three_guides():
    spot = {
        "name": "洛阳桥",
        "district": "洛江区",
        "category": "桥梁",
        "address": "洛阳江入海口",
        "open_time": "全天",
        "ticket": "免费",
        "summary": "现存最早跨海梁式石桥",
        "description": "由蔡襄主持修建。",
    }
    guides = [
        {"title": "筏形基础", "content": "内容一"},
        {"title": "种蛎固基", "content": "内容二"},
        {"title": "浮运架梁", "content": "内容三"},
        {"title": "第四段讲解", "content": "不应注入"},
    ]
    context = prompts.build_spot_context(spot, guides)
    assert "洛阳桥" in context
    assert "现存最早跨海梁式石桥" in context
    assert "由蔡襄主持修建" in context
    assert "内容一" in context and "内容二" in context and "内容三" in context
    assert "不应注入" not in context

    general = prompts.welcome_payload()
    assert general["site_name"] == "海丝智游·泉州"
    assert general["spot_id"] is None
    assert general["suggested_questions"]

    with_spot = prompts.welcome_payload({"id": 1, "name": "洛阳桥"})
    assert with_spot["spot_id"] == 1
    assert with_spot["spot_name"] == "洛阳桥"
    assert any("洛阳桥" in question for question in with_spot["suggested_questions"])


def test_gateway_stream_decodes_split_utf8_and_stops_at_done(monkeypatch):
    body = (
        'data: {"choices":[{"delta":{"content":"洛阳桥，"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"一条"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"海丝"}}]}\n\n'
        "data: [DONE]\n\n"
    ).encode()
    chunks = [body[index : index + 5] for index in range(0, len(body), 5)]

    class FakeResponse:
        def __init__(self, values):
            self.values = list(values)
            self.closed = False

        def read1(self, _size):
            return self.values.pop(0) if self.values else b""

        def close(self):
            self.closed = True

    fake = FakeResponse(chunks)
    monkeypatch.setattr(
        gateway, "settings", SimpleNamespace(
            ai_api_url="https://example.test/v1/chat/completions",
            ai_api_key="unit-test-key",
            ai_model="mock-model",
        )
    )
    monkeypatch.setattr(
        gateway.urllib.request, "urlopen", lambda request, timeout: fake
    )

    pieces = list(gateway.stream_upstream_llm([{"role": "user", "content": "你好"}]))
    assert pieces == ["洛阳桥，", "一条", "海丝"]
    assert fake.closed is True
