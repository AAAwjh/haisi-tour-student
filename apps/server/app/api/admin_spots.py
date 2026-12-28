"""管理端景点接口：列表/新增/修改/删除、上下架、排序。"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import spots
from ..response import ok, page_data
from ..utils import json_body, parse_int, require_fields

admin_spots_bp = Blueprint("admin_spots", __name__)

REQUIRED_SPOT_FIELDS = ["name", "category", "district", "lng", "lat", "summary"]
SORT_MIN, SORT_MAX = -2_000_000_000, 2_000_000_000


def _float_field(value, field: str, min_val: float, max_val: float) -> float:
    """坐标类字段：能转 float 且落在合法范围，否则 400 带字段名。"""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "必须是数字"}],
        ) from exc
    if not (min_val <= number <= max_val):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"须在 {min_val}—{max_val} 之间"}],
        )
    return number


def _text_field(data: dict, field: str, max_len: int, default: str = "") -> str:
    """可选字符串字段：去空白、默认空串，并限制长度避免数据库报 500。"""
    value = data.get(field, default)
    text = default if value is None else str(value).strip()
    if len(text) > max_len:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"不能超过 {max_len} 个字符"}],
        )
    return text


def _spot_payload(data: dict) -> dict:
    """把 JSON body 规范化成景点字段；缺必填 400，坐标/状态非法 400。"""
    require_fields(data, REQUIRED_SPOT_FIELDS)
    status = int(parse_int(data.get("status", 1), "status", 1, min_val=0, max_val=1))
    is_recommend = int(
        parse_int(
            data.get("is_recommend", 0),
            "is_recommend",
            0,
            min_val=0,
            max_val=1,
        )
    )
    is_banner = int(
        parse_int(
            data.get("is_banner", 0),
            "is_banner",
            0,
            min_val=0,
            max_val=1,
        )
    )
    sort_order = int(
        parse_int(
            data.get("sort_order", 0),
            "sort_order",
            0,
            min_val=SORT_MIN,
            max_val=SORT_MAX,
        )
    )
    return {
        "name": _text_field(data, "name", 100),
        "category": _text_field(data, "category", 32),
        "province": _text_field(data, "province", 32),
        "city": _text_field(data, "city", 32),
        "district": _text_field(data, "district", 32),
        "lng": _float_field(data["lng"], "lng", -180.0, 180.0),
        "lat": _float_field(data["lat"], "lat", -90.0, 90.0),
        "address": _text_field(data, "address", 255),
        "open_time": _text_field(data, "open_time", 120),
        "ticket": _text_field(data, "ticket", 120),
        "image": _text_field(data, "image", 255),
        "summary": _text_field(data, "summary", 500),
        "description": _text_field(data, "description", 20000),
        "tags": _text_field(data, "tags", 255),
        "status": status,
        "is_recommend": is_recommend,
        "is_banner": is_banner,
        "sort_order": sort_order,
    }


@admin_spots_bp.get("/admin/spots")
@admin_required
def admin_list():
    """GET /api/admin/spots：含下架；支持关键词、省份、城市、区域、类型、状态筛选。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    status = parse_int(
        request.args.get("status"), "status", None, min_val=0, max_val=1
    )
    items, total = spots.list_spots(
        page=page,
        page_size=page_size,
        keyword=(request.args.get("keyword") or "").strip(),
        province=(request.args.get("province") or "").strip(),
        city=(request.args.get("city") or "").strip(),
        district=(request.args.get("district") or "").strip(),
        category=(request.args.get("category") or "").strip(),
        status=status,
        published_only=False,
    )
    return ok(page_data(items, page, page_size, total))


@admin_spots_bp.post("/admin/spots")
@admin_required
def create_spot():
    """POST /api/admin/spots：新增景点，返回 {id}；重名 409。"""
    payload = _spot_payload(json_body())
    spot_id = spots.create_spot(payload)
    return ok({"id": spot_id})


@admin_spots_bp.put("/admin/spots/<int:spot_id>")
@admin_required
def update_spot(spot_id: int):
    """PUT /api/admin/spots/{id}：整条更新；不存在 404，重名 409。"""
    payload = _spot_payload(json_body())
    spots.update_spot(spot_id, payload)
    return ok({"id": spot_id})


@admin_spots_bp.delete("/admin/spots/<int:spot_id>")
@admin_required
def delete_spot(spot_id: int):
    """DELETE /api/admin/spots/{id}：有关联数据返回 409 + counts。"""
    spots.delete_spot(spot_id)
    return ok({"deleted": True})


@admin_spots_bp.patch("/admin/spots/<int:spot_id>/status")
@admin_required
def change_status(spot_id: int):
    """PATCH /api/admin/spots/{id}/status：只改 status，0/1。"""
    data = json_body()
    require_fields(data, ["status"])
    status = int(parse_int(data["status"], "status", None, min_val=0, max_val=1))
    spots.set_status(spot_id, status)
    return ok({"id": spot_id, "status": status})


@admin_spots_bp.patch("/admin/spots/<int:spot_id>/sort")
@admin_required
def change_sort(spot_id: int):
    """PATCH /api/admin/spots/{id}/sort：只改 sort_order。"""
    data = json_body()
    require_fields(data, ["sort_order"])
    sort_order = int(
        parse_int(
            data["sort_order"],
            "sort_order",
            None,
            min_val=SORT_MIN,
            max_val=SORT_MAX,
        )
    )
    spots.set_sort_order(spot_id, sort_order)
    return ok({"id": spot_id, "sort_order": sort_order})
