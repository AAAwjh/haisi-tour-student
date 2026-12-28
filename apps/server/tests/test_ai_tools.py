"""AI 工具注册、参数校验与关键词检索兜底的纯函数测试。"""

from __future__ import annotations

import json

from app.ai import tools


def test_tool_definitions_are_whitelisted_and_read_only():
    names = {
        item["function"]["name"]
        for item in tools.TOOL_DEFINITIONS
    }
    assert names == {
        "search_spots",
        "recommend_spots",
        "get_spot_detail",
        "get_spot_guides",
        "nearby_spots",
    }
    assert set(tools.TOOL_LABELS) == names
    for item in tools.TOOL_DEFINITIONS:
        assert item["type"] == "function"
        assert item["function"]["parameters"]["type"] == "object"


def test_tool_rejects_unknown_name_bad_json_and_bad_limits():
    assert tools.run_tool("drop_table", {})["ok"] is False
    assert tools.run_tool("search_spots", "{not-json")["ok"] is False
    bad_limit = tools.run_tool("search_spots", {"limit": 999})
    assert bad_limit["ok"] is False
    assert "limit" in bad_limit["error"]


def test_search_tool_uses_repository_filters(monkeypatch):
    captured = {}

    def fake_list_spots(**kwargs):
        captured.update(kwargs)
        return (
            [
                {
                    "id": 7,
                    "name": "杭州西湖",
                    "province": "浙江省",
                    "city": "杭州市",
                    "district": "西湖区",
                    "category": "湖泊",
                    "summary": "湖山与人文交融的文化景观",
                    "open_time": "以景区公告为准",
                    "ticket": "以景区公告为准",
                    "is_recommend": True,
                    "description": "很长的描述不应返回",
                    "image": "/static/covers/xihu.svg",
                }
            ],
            1,
        )

    monkeypatch.setattr(tools.spots, "list_spots", fake_list_spots)
    result = tools.run_tool(
        "search_spots",
        json.dumps({"province": "浙江省", "city": "杭州市", "recommend_only": True}),
    )
    assert result["ok"] is True
    assert result["data"]["total"] == 1
    assert result["data"]["items"][0]["name"] == "杭州西湖"
    assert "description" not in result["data"]["items"][0]
    assert captured["province"] == "浙江省"
    assert captured["city"] == "杭州市"
    assert captured["recommend"] == 1
    assert captured["published_only"] is True
    assert captured["page_size"] == tools.SEARCH_LIMIT_DEFAULT


def test_retrieval_context_matches_spot_name_and_falls_back_to_recommended(monkeypatch):
    rows = [
        {
            "name": "杭州西湖", "province": "浙江省", "city": "杭州市",
            "category": "湖泊", "tags": "世界文化遗产,湖泊,骑行",
            "summary": "西湖摘要", "open_time": "全天", "ticket": "免费",
            "is_recommend": True,
        },
        {
            "name": "故宫博物院", "province": "北京市", "city": "北京市",
            "category": "博物馆", "tags": "世界文化遗产,皇家宫殿",
            "summary": "故宫摘要", "open_time": "以景区公告为准",
            "ticket": "以景区公告为准", "is_recommend": True,
        },
    ]
    monkeypatch.setattr(
        tools.spots,
        "list_spots",
        lambda **kwargs: (rows, len(rows)),
    )
    context = tools.retrieval_context("杭州西湖有什么看点？")
    assert "杭州西湖" in context
    assert "故宫博物院" not in context
    fallback = tools.retrieval_context("推荐几个周末去处")
    assert "杭州西湖" in fallback and "故宫博物院" in fallback


def test_tool_result_text_keeps_chinese_unescaped():
    text = tools.tool_result_text({"ok": True, "data": {"name": "故宫"}})
    assert "故宫" in text
    assert "\\u" not in text
