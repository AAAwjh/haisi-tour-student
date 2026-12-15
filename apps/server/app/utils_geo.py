"""球面距离工具：Haversine，供 GPS 打卡校验使用。

参数顺序固定为 (lat1, lng1, lat2, lng2)，纬度在前、经度在后；
CSV 中的 `lng,lat` 与前端对象字段不能直接按顺序传入，必须显式按字段名取值。
"""

from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """计算两点球面距离（米）；对浮点误差夹紧 a 的值，避免 asin 域错误。"""
    d_lat = radians(lat2 - lat1)
    d_lng = radians(lng2 - lng1)
    a = (
        sin(d_lat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lng / 2) ** 2
    )
    a = min(1.0, max(0.0, a))
    return 2 * EARTH_RADIUS_M * asin(sqrt(a))
