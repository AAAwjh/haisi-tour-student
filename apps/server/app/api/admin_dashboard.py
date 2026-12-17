"""管理端运营看板接口（只读聚合，Bearer JWT）。"""

from __future__ import annotations

from flask import Blueprint

from ..auth import admin_required
from ..repositories import dashboard
from ..response import ok

admin_dashboard_bp = Blueprint("admin_dashboard", __name__)


@admin_dashboard_bp.get("/admin/dashboard")
@admin_required
def get_dashboard():
    """GET /api/admin/dashboard：总览、近 7 天打卡趋势、景点 TOP5 与最近打卡。"""
    return ok(dashboard.get_dashboard())
