"""管理端用户接口：设备用户分页、昵称/设备号搜索与启停。"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..repositories import users
from ..response import ok, page_data
from ..utils import json_body, parse_int, require_fields

admin_users_bp = Blueprint("admin_users", __name__)


@admin_users_bp.get("/admin/users")
@admin_required
def admin_list_users():
    """GET /api/admin/users：分页用户列表，device_id 已脱敏。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    status = parse_int(
        request.args.get("status"), "status", None, min_val=0, max_val=1
    )
    keyword = (request.args.get("keyword") or "").strip()
    items, total = users.list_users(
        page=page, page_size=page_size, keyword=keyword, status=status
    )
    safe_items = [users.public_user(item) for item in items]
    return ok(page_data(safe_items, page, page_size, total))


@admin_users_bp.patch("/admin/users/<int:user_id>/status")
@admin_required
def change_user_status(user_id: int):
    """PATCH /api/admin/users/{id}/status：只改 status 0|1；不存在 404。"""
    data = json_body()
    require_fields(data, ["status"])
    status = int(parse_int(data.get("status"), "status", None, min_val=0, max_val=1))
    users.set_status(user_id, status)
    return ok({"id": user_id, "status": status})
