"""user 表的设备身份查询、资料、启停与活跃时间更新。"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, fetch_value
from ..errors import BizError
from ..utils import fmt_time, mask_device_id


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


def public_user(user: dict) -> dict:
    """对外返回用户资料时统一脱敏 device_id，绝不把完整设备号交给客户端。"""
    result = dict(user)
    result["device_id"] = mask_device_id(result.get("device_id"))
    return result


def get_by_device(device_id: str) -> dict | None:
    """按设备 UUID 找用户；不存在返回 None。"""
    return _row(
        fetch_one(
            "SELECT id, device_id, nickname, avatar, status, create_time, last_active_time "
            "FROM `user` WHERE device_id=%s",
            (device_id,),
        )
    )


def get_by_id(user_id: int) -> dict | None:
    """按主键找用户；管理端改状态与用户资料更新后复查时使用。"""
    return _row(
        fetch_one(
            "SELECT id, device_id, nickname, avatar, status, create_time, last_active_time "
            "FROM `user` WHERE id=%s",
            (user_id,),
        )
    )


def get_or_create_by_device(device_id: str) -> dict:
    """首次访问自动建游客，已有设备则刷新 last_active_time。

    使用唯一键上的 upsert，避免并发首次建号同时 INSERT 时抛出 1062。
    """
    execute(
        "INSERT INTO `user` (device_id, last_active_time) VALUES (%s, NOW()) "
        "ON DUPLICATE KEY UPDATE last_active_time=NOW()",
        (device_id,),
    )
    current = get_by_device(device_id)
    if not current:
        raise RuntimeError("设备用户创建失败")
    return current


def update_profile(user_id: int, *, nickname: str | None = None, avatar: str | None = None) -> None:
    """只更新允许的资料字段；动态 SQL 只拼接固定列名，值全部参数化。"""
    sets: list[str] = []
    params: list = []
    if nickname is not None:
        sets.append("nickname=%s")
        params.append(nickname)
    if avatar is not None:
        sets.append("avatar=%s")
        params.append(avatar)
    if not sets:
        return
    params.append(user_id)
    execute(f"UPDATE `user` SET {', '.join(sets)} WHERE id=%s", params)


def list_users(
    *,
    page: int,
    page_size: int,
    keyword: str = "",
    status: int | None = None,
) -> tuple[list[dict], int]:
    """管理端分页查询用户；keyword 匹配昵称或设备号（返回前统一脱敏）。"""
    clauses: list[str] = []
    params: list = []
    if keyword:
        clauses.append("(nickname LIKE %s OR device_id LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])
    if status is not None:
        clauses.append("status = %s")
        params.append(status)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = int(fetch_value(f"SELECT COUNT(*) FROM `user` {where_sql}", params, default=0))
    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT id, device_id, nickname, avatar, status, create_time, last_active_time "
        f"FROM `user` {where_sql} ORDER BY id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total


def set_status(user_id: int, status: int) -> None:
    """管理端启停用户；不存在抛 404，避免 UPDATE 0 行被误判成成功。"""
    if not get_by_id(user_id):
        raise BizError(404, "用户不存在")
    execute("UPDATE `user` SET status=%s WHERE id=%s", (status, user_id))
