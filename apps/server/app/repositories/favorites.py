"""favorite 表的查询；任务二只查详情页 is_favorite，任务三再补收藏 CRUD。"""

from __future__ import annotations

from ..db import fetch_one


def is_favorite(user_id: int, spot_id: int) -> bool:
    """某个用户是否已收藏某个景点；依赖 UNIQUE(user_id, spot_id)。"""
    return bool(
        fetch_one(
            "SELECT id FROM favorite WHERE user_id=%s AND spot_id=%s",
            (user_id, spot_id),
        )
    )
