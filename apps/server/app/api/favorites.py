"""收藏接口：我的收藏分页、幂等收藏/取消与状态查询。"""

from __future__ import annotations

from flask import Blueprint, g, request

from ..auth import device_required
from ..errors import BizError
from ..repositories import favorites, spots
from ..response import ok, page_data
from ..utils import json_body, parse_int, require_fields

favorites_bp = Blueprint("favorites", __name__)

ID_MAX = 9_223_372_036_854_775_807


def _spot_id(value, field: str = "spot_id") -> int:
    """把请求体/查询参数里的景点 id 转成正整数，非法或越界抛 400。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "不能为空"}],
        )
    return int(parse_int(value, field, None, min_val=1, max_val=ID_MAX))


@favorites_bp.get("/favorites")
@device_required()
def list_my_favorites():
    """GET /api/favorites：我的收藏分页，附景点摘要与上下架状态。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    items, total = favorites.list_favorites(g.user["id"], page=page, page_size=page_size)
    return ok(page_data(items, page, page_size, total))


@favorites_bp.post("/favorites")
@device_required(write=True)
def add_favorite():
    """POST /api/favorites：收藏上架景点；重复收藏仍返回成功（库内仅 1 行）。"""
    data = json_body()
    require_fields(data, ["spot_id"])
    spot_id = _spot_id(data.get("spot_id"))
    if not spots.get_spot(spot_id, published_only=True):
        raise BizError(404, "景点不存在或已下架")
    favorites.add_favorite(g.user["id"], spot_id)
    return ok({"favorited": True, "spot_id": spot_id})


@favorites_bp.delete("/favorites/<int:spot_id>")
@device_required(write=True)
def remove_favorite(spot_id: int):
    """DELETE /api/favorites/{spot_id}：幂等取消收藏（删除 0 行也成功）。"""
    favorites.remove_favorite(g.user["id"], spot_id)
    return ok({"favorited": False, "spot_id": spot_id})


@favorites_bp.get("/favorites/status")
@device_required()
def favorite_status():
    """GET /api/favorites/status?spot_id=：查询当前设备是否已收藏某景点。"""
    spot_id = _spot_id(request.args.get("spot_id"))
    return ok({"spot_id": spot_id, "favorited": favorites.is_favorite(g.user["id"], spot_id)})
