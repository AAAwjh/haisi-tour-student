"""favorite 表的查询与幂等增删；依赖 UNIQUE(user_id, spot_id)。"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, fetch_value
from ..utils import fmt_time


def _row(row: dict) -> dict:
    """收藏列表行：带景点摘要与上下架状态，点位数字转普通类型。"""
    return {
        "id": row["id"],
        "spot_id": row["spot_id"],
        "spot_name": row["spot_name"],
        "image": row["image"],
        "category": row["category"],
        "district": row["district"],
        "summary": row["summary"],
        "spot_status": row["spot_status"],
        "create_time": fmt_time(row["create_time"]),
    }


def is_favorite(user_id: int, spot_id: int) -> bool:
    """某个用户是否已收藏某个景点；GET 状态与详情页 is_favorite 都复用。"""
    return bool(
        fetch_one(
            "SELECT id FROM favorite WHERE user_id=%s AND spot_id=%s",
            (user_id, spot_id),
        )
    )


def list_favorites(user_id: int, *, page: int, page_size: int) -> tuple[list[dict], int]:
    """我的收藏分页，按收藏时间倒序；保留已下架景点并返回 spot_status 供前端提示。"""
    total = int(
        fetch_value(
            "SELECT COUNT(*) FROM favorite WHERE user_id=%s",
            (user_id,),
            default=0,
        )
    )
    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT f.id, f.spot_id, f.create_time, s.name AS spot_name, s.image, "
        "s.category, s.district, s.summary, s.status AS spot_status "
        "FROM favorite f JOIN scenic_spot s ON f.spot_id = s.id "
        "WHERE f.user_id=%s ORDER BY f.create_time DESC, f.id DESC "
        "LIMIT %s OFFSET %s",
        (user_id, page_size, offset),
    )
    return [_row(row) for row in rows], total


def add_favorite(user_id: int, spot_id: int) -> None:
    """幂等收藏：UNIQUE(user_id, spot_id) + INSERT IGNORE，重复调用仍成功。"""
    execute(
        "INSERT IGNORE INTO favorite (user_id, spot_id) VALUES (%s, %s)",
        (user_id, spot_id),
    )


def remove_favorite(user_id: int, spot_id: int) -> None:
    """幂等取消收藏：记录不存在时 DELETE 0 行也算成功。"""
    execute("DELETE FROM favorite WHERE user_id=%s AND spot_id=%s", (user_id, spot_id))
