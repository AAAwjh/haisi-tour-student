"""管理端 AI 问答日志：列表、详情与差评标记（Bearer JWT）。"""

from __future__ import annotations

from typing import Any

from flask import Blueprint, request

from ..auth import admin_required
from ..errors import BizError
from ..repositories import chat_logs
from ..response import ok, page_data
from ..utils import json_body, mask_device_id, parse_int, require_fields

admin_ai_logs_bp = Blueprint("admin_ai_logs", __name__)

ID_MAX = 9_223_372_036_854_775_807


def _flag(value: Any, field: str, *, required: bool = False) -> int | None:
    """把 true/false、1/0 或 "all"/空串解析为 1/0/None；非法值抛 400。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise BizError(
                400,
                "参数错误",
                errors=[{"field": field, "message": "不能为空"}],
            )
        return None
    if isinstance(value, str) and value.strip().lower() == "all":
        if required:
            raise BizError(
                400,
                "参数错误",
                errors=[{"field": field, "message": "必须是 true/false 或 1/0"}],
            )
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("1", "true"):
            return 1
        if lowered in ("0", "false"):
            return 0
    if isinstance(value, int) and value in (0, 1):
        return value
    raise BizError(
        400,
        "参数错误",
        errors=[{"field": field, "message": "必须是 true/false 或 1/0"}],
    )


def _public_log(row: dict) -> dict:
    """对外响应：设备号只给脱敏值，差评用布尔值。"""
    return {**row, "device_id": mask_device_id(row.get("device_id"))}


@admin_ai_logs_bp.get("/admin/ai-logs")
@admin_required
def list_ai_logs():
    """GET /api/admin/ai-logs?page&page_size&spot_id&is_bad&keyword。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    spot_id = parse_int(
        request.args.get("spot_id"), "spot_id", None, min_val=1, max_val=ID_MAX
    )
    is_bad = _flag(request.args.get("is_bad"), "is_bad")
    keyword = (request.args.get("keyword") or "").strip() or None
    rows, total = chat_logs.list_logs(
        page=page,
        page_size=page_size,
        spot_id=spot_id,
        is_bad=is_bad,
        keyword=keyword,
    )
    return ok(page_data([_public_log(row) for row in rows], page, page_size, total))


@admin_ai_logs_bp.get("/admin/ai-logs/<int:log_id>")
@admin_required
def get_ai_log(log_id: int):
    """GET /api/admin/ai-logs/{id}：含问题、回答、provider、model、error_msg。"""
    row = chat_logs.get_log_detail(log_id)
    if not row:
        raise BizError(404, "问答日志不存在")
    return ok(_public_log(row))


@admin_ai_logs_bp.patch("/admin/ai-logs/<int:log_id>/bad")
@admin_required
def mark_ai_log_bad(log_id: int):
    """PATCH /api/admin/ai-logs/{id}/bad：body {is_bad: true|false}，幂等。"""
    data = json_body()
    require_fields(data, ["is_bad"])
    is_bad = _flag(data.get("is_bad"), "is_bad", required=True)
    if not chat_logs.get_log_detail(log_id):
        raise BizError(404, "问答日志不存在")
    chat_logs.set_bad(log_id, int(is_bad))
    return ok({"id": log_id, "is_bad": bool(is_bad)})
