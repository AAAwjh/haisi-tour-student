"""管理端讲解词接口：分页查询、新增、修改、删除。"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import guides, spots
from ..response import ok, page_data
from ..utils import json_body, parse_int, require_fields

admin_guides_bp = Blueprint("admin_guides", __name__)

MAX_ID = 2_000_000_000


def _text_field(data: dict, field: str, max_len: int) -> str:
    """必填文本去空白并限长；缺字段由 require_fields 先拦截。"""
    value = data.get(field)
    text = "" if value is None else str(value).strip()
    if len(text) > max_len:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"不能超过 {max_len} 个字符"}],
        )
    return text


def _guide_payload(data: dict) -> dict:
    """规范化讲解词字段：必填、整数 spot_id、排序值、文本限长。"""
    require_fields(data, ["spot_id", "title", "content", "source"])
    spot_id = int(
        parse_int(data["spot_id"], "spot_id", None, min_val=1, max_val=MAX_ID)
    )
    sort_order = int(
        parse_int(
            data.get("sort_order", 0),
            "sort_order",
            0,
            min_val=-2_000_000_000,
            max_val=2_000_000_000,
        )
    )
    return {
        "spot_id": spot_id,
        "title": _text_field(data, "title", 150),
        "content": _text_field(data, "content", 100000),
        "source": _text_field(data, "source", 255),
        "sort_order": sort_order,
    }


@admin_guides_bp.get("/admin/guides")
@admin_required
def admin_list():
    """GET /api/admin/guides：按景点/关键词分页，附 spot_name。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    spot_id = parse_int(
        request.args.get("spot_id"),
        "spot_id",
        None,
        min_val=1,
        max_val=MAX_ID,
    )
    items, total = guides.list_guides(
        spot_id=spot_id,
        keyword=(request.args.get("keyword") or "").strip(),
        page=page,
        page_size=page_size,
    )
    return ok(page_data(items, page, page_size, total))


@admin_guides_bp.post("/admin/guides")
@admin_required
def create_guide():
    """POST /api/admin/guides：新增讲解词；引用不存在的景点 404。"""
    payload = _guide_payload(json_body())
    if not spots.get_spot(payload["spot_id"]):
        raise BizError(404, "景点不存在")
    guide_id = guides.create_guide(payload)
    return ok({"id": guide_id})


@admin_guides_bp.put("/admin/guides/<int:guide_id>")
@admin_required
def update_guide(guide_id: int):
    """PUT /api/admin/guides/{id}：整条更新；记录或景点不存在 404。"""
    if not guides.get_guide(guide_id):
        raise BizError(404, "讲解词不存在")
    payload = _guide_payload(json_body())
    if not spots.get_spot(payload["spot_id"]):
        raise BizError(404, "景点不存在")
    guides.update_guide(guide_id, payload)
    return ok({"id": guide_id})


@admin_guides_bp.delete("/admin/guides/<int:guide_id>")
@admin_required
def delete_guide(guide_id: int):
    """DELETE /api/admin/guides/{id}：不存在 404。"""
    if not guides.get_guide(guide_id):
        raise BizError(404, "讲解词不存在")
    guides.delete_guide(guide_id)
    return ok({"deleted": True})
