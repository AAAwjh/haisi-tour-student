"""AI 导游可调用的只读工具：按省市、关键词、类别检索景点与讲解词。

安全边界：
- 工具名必须在白名单内，参数逐项校验并限制长度与条数；
- 只调用 repositories 的参数化查询，不接收 SQL、URL 或任意函数；
- 返回值是 JSON 字符串，可直接作为 OpenAI tool 消息回传给模型。
"""

from __future__ import annotations

import json
from typing import Any

from ..repositories import guides, spots
from ..utils_geo import haversine_m

MAX_SPOT_ID = 9_223_372_036_854_775_807
SEARCH_LIMIT_DEFAULT = 8
SEARCH_LIMIT_MAX = 20
GUIDE_LIMIT_DEFAULT = 3
GUIDE_LIMIT_MAX = 5

TOOL_LABELS = {
    "search_spots": "查询景点资料",
    "get_spot_detail": "读取景点详情",
    "get_spot_guides": "读取景点讲解词",
    "recommend_spots": "筛选推荐景点",
    "nearby_spots": "查询附近景点",
}


TOOL_DEFINITIONS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_spots",
            "description": (
                "按关键词、省份、城市、景点类别、是否推荐查询已上架的景点。"
                "问题涉及具体目的地、景点介绍或一般筛选时优先调用。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "可选的搜索词，可匹配景点名、摘要、地址、省份或城市。",
                    },
                    "province": {
                        "type": "string",
                        "description": "省级行政区全称，例如 北京市、浙江省、新疆维吾尔自治区。",
                    },
                    "city": {
                        "type": "string",
                        "description": "城市全称，例如 杭州市、阿坝藏族羌族自治州。",
                    },
                    "category": {
                        "type": "string",
                        "description": "景点类别，例如 山岳、湖泊、古城、博物馆、城市地标。",
                    },
                    "recommend_only": {
                        "type": "boolean",
                        "description": "是否只返回系统标记为推荐的景点。",
                    },
                    "limit": {
                        "type": "integer",
                        "description": f"返回数量，默认 {SEARCH_LIMIT_DEFAULT}，最多 {SEARCH_LIMIT_MAX}。",
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_spots",
            "description": "按省份、城市或类别返回系统推荐的景点，适合“推荐几个景点”类问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "province": {"type": "string", "description": "可选的省级行政区全称。"},
                    "city": {"type": "string", "description": "可选的城市全称。"},
                    "category": {"type": "string", "description": "可选的景点类别。"},
                    "limit": {
                        "type": "integer",
                        "description": "返回数量，默认 6，最多 12。",
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_spot_detail",
            "description": "按景点编号读取景点完整资料和部分讲解词，回答具体景点问题前使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "spot_id": {"type": "integer", "description": "景点编号。"},
                    "guide_limit": {
                        "type": "integer",
                        "description": "附带讲解词数量，默认 2，最多 5。",
                    },
                },
                "required": ["spot_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_spot_guides",
            "description": "读取指定景点的讲解词，用于回答历史、文化和建筑细节问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "spot_id": {"type": "integer", "description": "景点编号。"},
                    "limit": {
                        "type": "integer",
                        "description": "返回数量，默认 3，最多 5。",
                    },
                },
                "required": ["spot_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "nearby_spots",
            "description": "查询某个景点附近的已上架景点，按直线距离由近到远排序。",
            "parameters": {
                "type": "object",
                "properties": {
                    "spot_id": {"type": "integer", "description": "作为起点的景点编号。"},
                    "limit": {
                        "type": "integer",
                        "description": "返回数量，默认 5，最多 10。",
                    },
                },
                "required": ["spot_id"],
                "additionalProperties": False,
            },
        },
    },
]


class ToolError(ValueError):
    """工具名称或参数不合法；message 可以直接作为工具结果回给模型。"""


def _as_dict(arguments: Any) -> dict:
    if arguments is None or arguments == "":
        return {}
    if isinstance(arguments, dict):
        return arguments
    if isinstance(arguments, str):
        try:
            value = json.loads(arguments)
        except ValueError as exc:
            raise ToolError("工具参数不是合法 JSON") from exc
        if isinstance(value, dict):
            return value
    raise ToolError("工具参数必须是一个 JSON 对象")


def _text_arg(data: dict, key: str, *, max_len: int = 80) -> str:
    value = data.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    text = value.strip()
    if len(text) > max_len:
        raise ToolError(f"参数 {key} 不能超过 {max_len} 个字符")
    return text


def _int_arg(
    data: dict,
    key: str,
    *,
    default: int | None = None,
    min_val: int = 1,
    max_val: int = 100,
) -> int:
    value = data.get(key, default)
    if value is None:
        raise ToolError(f"缺少参数 {key}")
    if isinstance(value, bool):
        raise ToolError(f"参数 {key} 必须是整数")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ToolError(f"参数 {key} 必须是整数") from exc
    if number < min_val or number > max_val:
        raise ToolError(f"参数 {key} 须在 {min_val}—{max_val} 之间")
    return number


def _bool_arg(data: dict, key: str) -> bool | None:
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower() == "true"
    raise ToolError(f"参数 {key} 必须是布尔值")


def _compact_spot(spot: dict) -> dict:
    """给模型看的精简景点字段，避免把长描述与图片路径塞进工具消息。"""
    return {
        "id": spot.get("id"),
        "name": spot.get("name"),
        "province": spot.get("province"),
        "city": spot.get("city"),
        "district": spot.get("district"),
        "category": spot.get("category"),
        "summary": str(spot.get("summary") or "")[:260],
        "open_time": spot.get("open_time"),
        "ticket": spot.get("ticket"),
        "is_recommend": bool(spot.get("is_recommend")),
    }


def _compact_guide(guide: dict) -> dict:
    return {
        "title": guide.get("title"),
        "content": str(guide.get("content") or "")[:600],
        "source": guide.get("source"),
    }


def _require_spot(spot_id: int) -> dict:
    spot = spots.get_spot(spot_id, published_only=True)
    if not spot:
        raise ToolError("景点不存在或已下架")
    return spot


def _search(args: dict) -> dict:
    limit = _int_arg(
        args,
        "limit",
        default=SEARCH_LIMIT_DEFAULT,
        min_val=1,
        max_val=SEARCH_LIMIT_MAX,
    )
    recommend_only = _bool_arg(args, "recommend_only")
    items, total = spots.list_spots(
        page=1,
        page_size=limit,
        keyword=_text_arg(args, "keyword"),
        province=_text_arg(args, "province", max_len=32),
        city=_text_arg(args, "city", max_len=32),
        category=_text_arg(args, "category", max_len=32),
        recommend=1 if recommend_only else None,
        published_only=True,
    )
    return {
        "total": total,
        "items": [_compact_spot(item) for item in items],
        "note": "仅返回当前上架景点，不代表当地全部景点。",
    }


def _recommend(args: dict) -> dict:
    limit = _int_arg(args, "limit", default=6, min_val=1, max_val=12)
    items, total = spots.list_spots(
        page=1,
        page_size=limit,
        province=_text_arg(args, "province", max_len=32),
        city=_text_arg(args, "city", max_len=32),
        category=_text_arg(args, "category", max_len=32),
        recommend=1,
        published_only=True,
    )
    return {
        "total": total,
        "items": [_compact_spot(item) for item in items],
    }


def _detail(args: dict) -> dict:
    spot_id = _int_arg(args, "spot_id", min_val=1, max_val=MAX_SPOT_ID)
    guide_limit = _int_arg(
        args,
        "guide_limit",
        default=2,
        min_val=1,
        max_val=GUIDE_LIMIT_MAX,
    )
    spot = _require_spot(spot_id)
    return {
        "spot": {
            **_compact_spot(spot),
            "address": spot.get("address"),
            "description": str(spot.get("description") or "")[:1800],
            "tags": spot.get("tags"),
            "lng": spot.get("lng"),
            "lat": spot.get("lat"),
        },
        "guides": [
            _compact_guide(item)
            for item in guides.list_guides_for_spot(spot_id)[:guide_limit]
        ],
    }


def _spot_guides(args: dict) -> dict:
    spot_id = _int_arg(args, "spot_id", min_val=1, max_val=MAX_SPOT_ID)
    limit = _int_arg(
        args,
        "limit",
        default=GUIDE_LIMIT_DEFAULT,
        min_val=1,
        max_val=GUIDE_LIMIT_MAX,
    )
    spot = _require_spot(spot_id)
    return {
        "spot_id": spot_id,
        "spot_name": spot["name"],
        "guides": [
            _compact_guide(item)
            for item in guides.list_guides_for_spot(spot_id)[:limit]
        ],
    }


def _nearby(args: dict) -> dict:
    spot_id = _int_arg(args, "spot_id", min_val=1, max_val=MAX_SPOT_ID)
    limit = _int_arg(args, "limit", default=5, min_val=1, max_val=10)
    origin = _require_spot(spot_id)
    rows, _ = spots.list_spots(page=1, page_size=500, published_only=True)
    candidates = []
    for spot in rows:
        if spot["id"] == spot_id:
            continue
        distance = haversine_m(
            float(origin["lat"]),
            float(origin["lng"]),
            float(spot["lat"]),
            float(spot["lng"]),
        )
        candidates.append((distance, spot))
    candidates.sort(key=lambda item: item[0])
    return {
        "origin": {"id": origin["id"], "name": origin["name"]},
        "items": [
            {
                **_compact_spot(spot),
                "distance_km": round(distance / 1000, 1),
            }
            for distance, spot in candidates[:limit]
        ],
    }


_HANDLERS = {
    "search_spots": _search,
    "recommend_spots": _recommend,
    "get_spot_detail": _detail,
    "get_spot_guides": _spot_guides,
    "nearby_spots": _nearby,
}


def run_tool(name: str, arguments: Any) -> dict:
    """执行白名单工具，返回 {ok, data} 或 {ok:False, error}；不向模型暴露内部异常。"""
    handler = _HANDLERS.get(str(name or ""))
    if handler is None:
        return {"ok": False, "error": "不存在或不支持的景点查询工具"}
    try:
        data = handler(_as_dict(arguments))
        return {"ok": True, "data": data}
    except ToolError as exc:
        return {"ok": False, "error": str(exc)}


def tool_result_text(result: dict) -> str:
    """工具结果转成模型可读的 JSON 文本；中文不转义。"""
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))[:12000]


def retrieval_context(question: str, limit: int = 4) -> str:
    """模型不支持 tools 时的服务端关键词检索兜底。

    只做朴素的名字/省市/类别/标签匹配，并把命中的上架景点压缩成参考资料。
    这不是模型发起的函数调用，调用方会在 SSE 事件中标注 fallback。
    """
    try:
        rows, _ = spots.list_spots(page=1, page_size=500, published_only=True)
    except Exception:  # noqa: BLE001 - 检索失败不应让对话接口崩溃
        rows = []
    if not rows:
        return "当前没有可用的上架景点资料。"

    text = str(question or "")
    scored: list[tuple[int, int, dict]] = []
    for index, spot in enumerate(rows):
        score = 0
        name = str(spot.get("name") or "")
        if name and name in text:
            score += 20
        if spot.get("province") and str(spot["province"]) in text:
            score += 6
        if spot.get("city") and str(spot["city"]) in text:
            score += 6
        if spot.get("category") and str(spot["category"]) in text:
            score += 3
        for tag in str(spot.get("tags") or "").split(","):
            if tag.strip() and tag.strip() in text:
                score += 2
        if score <= 0 and any(word in text for word in ("推荐", "好玩", "必去", "行程", "旅游")):
            if spot.get("is_recommend"):
                score += 1
        if score > 0:
            scored.append((score, -index, spot))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    picked = [item[2] for item in scored[: max(1, min(limit, 6))]]
    if not picked:
        picked = [spot for spot in rows if spot.get("is_recommend")][: max(1, min(limit, 6))]
    lines = ["以下是从景点资料库检索到的相关条目（不是模型工具调用）："]
    for spot in picked:
        lines.append(
            f"- {spot.get('name', '')}（{spot.get('province') or ''}{spot.get('city') or ''}，"
            f"{spot.get('category') or ''}）：{spot.get('summary') or ''} "
            f"开放时间：{spot.get('open_time') or '未提供'}；门票：{spot.get('ticket') or '未提供'}"
        )
    return "\n".join(lines)[:3500]
