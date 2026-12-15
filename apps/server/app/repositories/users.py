"""user 表的设备身份查询；任务二详情页用 get_by_device，任务三再用建号能力。"""

from __future__ import annotations

from ..db import fetch_one, insert
from ..utils import fmt_time


def _row(row: dict | None) -> dict | None:
    if not row:
        return None
    return {
        "id": row["id"],
        "device_id": row["device_id"],
        "nickname": row["nickname"],
        "avatar": row["avatar"],
        "status": row["status"],
        "create_time": fmt_time(row["create_time"]),
        "last_active_time": fmt_time(row["last_active_time"]),
    }


def get_by_device(device_id: str) -> dict | None:
    """按设备 UUID 找用户；不存在返回 None。"""
    return _row(
        fetch_one(
            "SELECT id, device_id, nickname, avatar, status, create_time, last_active_time "
            "FROM `user` WHERE device_id=%s",
            (device_id,),
        )
    )


def get_or_create_by_device(device_id: str) -> dict:
    """首次访问自动建游客；INSERT IGNORE 避免并发首次建号的 1062。"""
    user = get_by_device(device_id)
    if user:
        return user
    insert("INSERT IGNORE INTO `user` (device_id) VALUES (%s)", (device_id,))
    created = get_by_device(device_id)
    if not created:
        raise RuntimeError("设备用户创建失败")
    return created
