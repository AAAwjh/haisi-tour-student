"""checkin 表的打卡写入、我的记录与管理端筛选查询。"""

from __future__ import annotations

from datetime import date, timedelta

from ..db import fetch_all, fetch_value, insert
from ..utils import fmt_time


def _mine_row(row: dict) -> dict:
    """用户端我的打卡行：附景点名，坐标转 float。"""
    return {
        "id": row["id"],
        "spot_id": row["spot_id"],
        "spot_name": row["spot_name"],
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "distance_m": int(row["distance_m"]),
        "radius_m": int(row["radius_m"]),
        "checkin_time": fmt_time(row["checkin_time"]),
    }


def _admin_row(row: dict) -> dict:
    """管理端全量行：保留完整 device_id 暂由 API 统一脱敏，避免散落实现。"""
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "nickname": row["nickname"],
        "device_id": row["device_id"],
        "spot_id": row["spot_id"],
        "spot_name": row["spot_name"],
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "distance_m": int(row["distance_m"]),
        "radius_m": int(row["radius_m"]),
        "checkin_time": fmt_time(row["checkin_time"]),
    }


def create_checkin(
    *,
    user_id: int,
    spot_id: int,
    lat: float,
    lng: float,
    distance_m: int,
    radius_m: int,
) -> int:
    """写入一次合法打卡；行为日志允许同一用户多次打卡。"""
    return insert(
        "INSERT INTO checkin (user_id, spot_id, lat, lng, distance_m, radius_m) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (user_id, spot_id, lat, lng, distance_m, radius_m),
    )


def list_mine(
    user_id: int, *, page: int, page_size: int
) -> tuple[list[dict], int]:
    """我的打卡分页：时间倒序，附 spot_name。"""
    total = int(
        fetch_value(
            "SELECT COUNT(*) FROM checkin WHERE user_id=%s",
            (user_id,),
            default=0,
        )
    )
    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT c.id, c.spot_id, c.lat, c.lng, c.distance_m, c.radius_m, "
        "c.checkin_time, s.name AS spot_name "
        "FROM checkin c JOIN scenic_spot s ON c.spot_id = s.id "
        "WHERE c.user_id=%s ORDER BY c.checkin_time DESC, c.id DESC "
        "LIMIT %s OFFSET %s",
        (user_id, page_size, offset),
    )
    return [_mine_row(row) for row in rows], total


def list_admin(
    *,
    spot_id: int | None = None,
    keyword: str = "",
    start_date: date | None = None,
    end_date: date | None = None,
    page: int | None = None,
    page_size: int | None = None,
) -> tuple[list[dict], int]:
    """管理端与导出共用查询；page=None 时不分页，返回全部匹配记录。"""
    clauses: list[str] = []
    params: list = []
    if spot_id is not None:
        clauses.append("c.spot_id = %s")
        params.append(spot_id)
    if keyword:
        clauses.append("(u.nickname LIKE %s OR s.name LIKE %s OR u.device_id LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like, like])
    if start_date is not None:
        clauses.append("c.checkin_time >= %s")
        params.append(f"{start_date.isoformat()} 00:00:00")
    if end_date is not None:
        clauses.append("c.checkin_time < %s")
        params.append(f"{(end_date + timedelta(days=1)).isoformat()} 00:00:00")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    join_sql = (
        "FROM checkin c JOIN scenic_spot s ON c.spot_id = s.id "
        "JOIN `user` u ON c.user_id = u.id"
    )
    total = int(
        fetch_value(f"SELECT COUNT(*) {join_sql} {where_sql}", params, default=0)
    )
    select_sql = (
        "SELECT c.id, c.user_id, c.spot_id, c.lat, c.lng, c.distance_m, c.radius_m, "
        "c.checkin_time, s.name AS spot_name, u.nickname, u.device_id "
        f"{join_sql} {where_sql} ORDER BY c.checkin_time DESC, c.id DESC"
    )
    query_params = list(params)
    if page is not None and page_size is not None:
        select_sql += " LIMIT %s OFFSET %s"
        query_params.extend([page_size, (page - 1) * page_size])
    rows = fetch_all(select_sql, query_params)
    return [_admin_row(row) for row in rows], total
