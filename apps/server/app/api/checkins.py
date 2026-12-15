"""用户端 GPS 打卡接口：后端重算球面距离、读服务端半径配置并落库。"""

from __future__ import annotations

from math import ceil

from flask import Blueprint, g, request

from ..auth import device_required
from ..config import settings
from ..errors import BizError
from ..repositories import checkins, spots
from ..response import ok, page_data
from ..utils import json_body, parse_float, parse_int, require_fields
from ..utils_geo import haversine_m

checkins_bp = Blueprint("checkins", __name__)

ID_MAX = 9_223_372_036_854_775_807


@checkins_bp.post("/checkins")
@device_required(write=True)
def create_checkin():
    """POST /api/checkins：只取 spot_id/lat/lng，忽略前端传来的距离，超半径 400。"""
    data = json_body()
    require_fields(data, ["spot_id", "lat", "lng"])
    spot_id = int(
        parse_int(data.get("spot_id"), "spot_id", None, min_val=1, max_val=ID_MAX)
    )
    lat = parse_float(data.get("lat"), "lat", min_val=-90.0, max_val=90.0)
    lng = parse_float(data.get("lng"), "lng", min_val=-180.0, max_val=180.0)

    spot = spots.get_spot(spot_id, published_only=True)
    if not spot:
        raise BizError(404, "景点不存在或已下架")

    radius = settings.checkin_radius_m
    raw_distance = haversine_m(lat, lng, float(spot["lat"]), float(spot["lng"]))
    if raw_distance > radius:
        # 拒绝时向上取整，避免“距离 500 米却超出 500 米半径”的矛盾文案
        distance_m = ceil(raw_distance)
        raise BizError(
            400,
            f"距离景点 {distance_m} 米，超出打卡半径 {radius} 米",
            data={"distance_m": distance_m, "radius_m": radius, "within_radius": False},
        )

    distance_m = round(raw_distance)
    checkin_id = checkins.create_checkin(
        user_id=g.user["id"],
        spot_id=spot_id,
        lat=lat,
        lng=lng,
        distance_m=distance_m,
        radius_m=radius,
    )
    return ok(
        {
            "id": checkin_id,
            "spot_id": spot_id,
            "distance_m": distance_m,
            "radius_m": radius,
        }
    )


@checkins_bp.get("/checkins/mine")
@device_required()
def list_my_checkins():
    """GET /api/checkins/mine：我的打卡分页，时间倒序，附景点名。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    items, total = checkins.list_mine(g.user["id"], page=page, page_size=page_size)
    return ok(page_data(items, page, page_size, total))
