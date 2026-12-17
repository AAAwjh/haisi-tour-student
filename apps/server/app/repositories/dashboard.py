"""管理端运营看板只读聚合：总览、近 7 天打卡趋势、景点排行与最近打卡。

分层位置：repository 层，只写 SQL；不新增表，不写业务库。
关键约束：
- 仅返回聚合统计和非敏感展示字段，不返回设备号/完整用户信息；
- 所有用户值都走 %s；日期和 limit 均为固定逻辑参数；
- 排行只展示有对应记录的景点，按记录数倒序、再按 sort_order/id 稳定排序。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from ..db import fetch_all, fetch_one
from ..utils import fmt_time

TREND_DAYS = 7
TOP_LIMIT = 5
RECENT_LIMIT = 5

_OVERVIEW_SQL = """
SELECT
  (SELECT COUNT(*) FROM `user`) AS user_total,
  (SELECT COUNT(*) FROM `user` WHERE status = 1) AS user_active,
  (SELECT COUNT(*) FROM scenic_spot) AS spot_total,
  (SELECT COUNT(*) FROM scenic_spot WHERE status = 1) AS spot_online,
  (SELECT COUNT(*) FROM guide_text) AS guide_total,
  (SELECT COUNT(*) FROM favorite) AS favorite_total,
  (SELECT COUNT(*) FROM checkin) AS checkin_total,
  (SELECT COUNT(*) FROM chat_log) AS ai_total,
  (SELECT COUNT(*) FROM chat_log WHERE is_bad = 1) AS ai_bad,
  (SELECT COUNT(*) FROM chat_log WHERE error_msg <> '') AS ai_error
"""

_TOP_CHECKIN_SQL = """
SELECT s.id, s.name, s.district, COUNT(c.id) AS record_count
FROM scenic_spot s
JOIN checkin c ON c.spot_id = s.id
GROUP BY s.id, s.name, s.district, s.sort_order
ORDER BY record_count DESC, s.sort_order ASC, s.id ASC
LIMIT %s
"""

_TOP_FAVORITE_SQL = """
SELECT s.id, s.name, s.district, COUNT(f.id) AS record_count
FROM scenic_spot s
JOIN favorite f ON f.spot_id = s.id
GROUP BY s.id, s.name, s.district, s.sort_order
ORDER BY record_count DESC, s.sort_order ASC, s.id ASC
LIMIT %s
"""

_RECENT_CHECKIN_SQL = """
SELECT c.id, c.spot_id, c.checkin_time, s.name AS spot_name, u.nickname
FROM checkin c
JOIN scenic_spot s ON s.id = c.spot_id
JOIN `user` u ON u.id = c.user_id
ORDER BY c.checkin_time DESC, c.id DESC
LIMIT %s
"""

_OVERVIEW_KEYS = (
    "user_total",
    "user_active",
    "spot_total",
    "spot_online",
    "guide_total",
    "favorite_total",
    "checkin_total",
    "ai_total",
    "ai_bad",
    "ai_error",
)


def overview() -> dict:
    """返回总览统计；库为空时每一项都是 0。"""
    row = fetch_one(_OVERVIEW_SQL) or {}
    return {key: int(row.get(key) or 0) for key in _OVERVIEW_KEYS}


def _as_day(value) -> date | None:
    """把 MySQL DATE 返回的 date/datetime/str 归一成 date，异常值返回 None。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def checkin_trend(days: int = TREND_DAYS) -> list[dict]:
    """返回含今天在内的最近 days 天打卡数；没有记录的日期补 0。"""
    days = max(1, min(int(days), 31))
    today = date.today()
    start = today - timedelta(days=days - 1)
    rows = fetch_all(
        """
        SELECT DATE(checkin_time) AS checkin_day, COUNT(*) AS count
        FROM checkin
        WHERE checkin_time >= %s
        GROUP BY DATE(checkin_time)
        ORDER BY checkin_day ASC
        """,
        (start,),
    )
    counts = {}
    for row in rows:
        day = _as_day(row.get("checkin_day"))
        if day is not None:
            counts[day] = int(row.get("count") or 0)
    return [
        {
            "date": (start + timedelta(days=offset)).isoformat(),
            "count": counts.get(start + timedelta(days=offset), 0),
        }
        for offset in range(days)
    ]


def _top_rows(sql: str, limit: int = TOP_LIMIT) -> list[dict]:
    """执行固定排行 SQL，按统一字段返回前 limit 个景点。"""
    rows = fetch_all(sql, (limit,))
    return [
        {
            "id": int(row["id"]),
            "name": row.get("name") or "",
            "district": row.get("district") or "",
            "count": int(row.get("record_count") or 0),
        }
        for row in rows
    ]


def top_checkin_spots(limit: int = TOP_LIMIT) -> list[dict]:
    """打卡记录数排行；只包含至少一条打卡记录的景点。"""
    return _top_rows(_TOP_CHECKIN_SQL, limit)


def top_favorite_spots(limit: int = TOP_LIMIT) -> list[dict]:
    """收藏记录数排行；只包含至少一条收藏记录的景点。"""
    return _top_rows(_TOP_FAVORITE_SQL, limit)


def recent_checkins(limit: int = RECENT_LIMIT) -> list[dict]:
    """最近 limit 条打卡，按时间倒序；只取展示所需字段。"""
    rows = fetch_all(_RECENT_CHECKIN_SQL, (limit,))
    return [
        {
            "id": int(row["id"]),
            "spot_id": int(row["spot_id"]),
            "spot_name": row.get("spot_name") or "",
            "nickname": row.get("nickname") or "",
            "checkin_time": fmt_time(row.get("checkin_time")),
        }
        for row in rows
    ]


def get_dashboard() -> dict:
    """组合看板响应；全部为只读查询，不打开事务、不写库。"""
    return {
        "overview": overview(),
        "checkin_trend": checkin_trend(),
        "top_checkin_spots": top_checkin_spots(),
        "top_favorite_spots": top_favorite_spots(),
        "recent_checkins": recent_checkins(),
    }
