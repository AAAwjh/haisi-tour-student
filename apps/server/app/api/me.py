"""用户资料接口：设备身份自动建号，读取与修改昵称/头像。"""

from __future__ import annotations

from flask import Blueprint, g

from ..auth import device_required
from ..errors import BizError
from ..repositories import users
from ..response import ok
from ..utils import json_body

me_bp = Blueprint("me", __name__)


@me_bp.get("/me")
@device_required()
def get_me():
    """GET /api/me：当前设备用户资料，device_id 对外脱敏。"""
    return ok(users.public_user(g.user))


@me_bp.put("/me")
@device_required(write=True)
def update_me():
    """PUT /api/me：只接受 nickname/avatar；status 等字段一律忽略，不能越权改状态。"""
    data = json_body()
    updates: dict[str, str] = {}
    if "nickname" in data:
        nickname = "" if data["nickname"] is None else str(data["nickname"]).strip()
        if not nickname:
            raise BizError(
                400,
                "参数错误",
                errors=[{"field": "nickname", "message": "不能为空"}],
            )
        if len(nickname) > 50:
            raise BizError(
                400,
                "参数错误",
                errors=[{"field": "nickname", "message": "不能超过 50 个字符"}],
            )
        updates["nickname"] = nickname
    if "avatar" in data:
        avatar = "" if data["avatar"] is None else str(data["avatar"]).strip()
        if len(avatar) > 255:
            raise BizError(
                400,
                "参数错误",
                errors=[{"field": "avatar", "message": "不能超过 255 个字符"}],
            )
        updates["avatar"] = avatar
    if updates:
        users.update_profile(g.user["id"], **updates)
        refreshed = users.get_by_id(g.user["id"]) or g.user
        return ok(users.public_user(refreshed))
    return ok(users.public_user(g.user))
