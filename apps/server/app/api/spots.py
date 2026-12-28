"""景点公开接口：列表、筛选项、详情（含讲解词/收藏态）、讲解词分页。"""

from __future__ import annotations

import re

from flask import Blueprint, request

from ..errors import BizError
from ..repositories import favorites, guides, spots, users
from ..response import ok, page_data
from ..utils import parse_int

spots_bp = Blueprint("spots", __name__)

DEVICE_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.I,
)


def _optional_favorite(spot_id: int) -> bool:
    """详情页可选 X-Device-Id：没有/非法/未建号都按未收藏处理，不阻断公开浏览。"""
    device_id = (request.headers.get("X-Device-Id") or "").strip()
    if not device_id or not DEVICE_ID_RE.match(device_id):
        return False
    user = users.get_by_device(device_id.lower())
    if not user:
        return False
    return favorites.is_favorite(user["id"], spot_id)


@spots_bp.get("/spots")
def public_list():
    """GET /api/spots：只返回上架景点，支持搜索/全国筛选/分页。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    recommend = parse_int(
        request.args.get("recommend"), "recommend", None, min_val=0, max_val=1
    )
    banner = parse_int(
        request.args.get("banner"), "banner", None, min_val=0, max_val=1
    )
    items, total = spots.list_spots(
        page=page,
        page_size=page_size,
        keyword=(request.args.get("keyword") or "").strip(),
        province=(request.args.get("province") or "").strip(),
        city=(request.args.get("city") or "").strip(),
        district=(request.args.get("district") or "").strip(),
        category=(request.args.get("category") or "").strip(),
        recommend=recommend,
        banner=banner,
        published_only=True,
    )
    return ok(page_data(items, page, page_size, total))


@spots_bp.get("/spots/banners")
def public_banners():
    """GET /api/spots/banners：首页轮播图，取后台轮播标记或推荐景点。"""
    limit = parse_int(
        request.args.get("limit"), "limit", 8, min_val=1, max_val=10
    )
    return ok({"list": spots.list_banners(limit=limit)})


@spots_bp.get("/spots/filters")
def public_filters():
    """GET /api/spots/filters：给用户端筛选栏提供类型、省市与区域候选。"""
    return ok(spots.get_filter_options())


@spots_bp.get("/spots/<int:spot_id>")
def public_detail(spot_id: int):
    """GET /api/spots/{id}：详情含 guides；下架/不存在 404。"""
    spot = spots.get_spot(spot_id, published_only=True)
    if not spot:
        raise BizError(404, "景点不存在或已下架")
    spot["guides"] = guides.list_guides_for_spot(spot_id)
    spot["is_favorite"] = _optional_favorite(spot_id)
    return ok(spot)


@spots_bp.get("/spots/<int:spot_id>/guides")
def public_guides(spot_id: int):
    """GET /api/spots/{id}/guides：上架景点的讲解词分页；无数据返回空列表。"""
    if not spots.get_spot(spot_id, published_only=True):
        raise BizError(404, "景点不存在或已下架")
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    items, total = guides.list_guides(spot_id=spot_id, page=page, page_size=page_size)
    return ok(page_data(items, page, page_size, total))
