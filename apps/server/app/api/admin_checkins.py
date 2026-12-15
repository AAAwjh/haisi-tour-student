"""管理端打卡接口：复用筛选条件的分页列表与带 BOM/防公式注入的 CSV 导出。"""

from __future__ import annotations

from datetime import date, datetime

from flask import Blueprint, request

from ..auth import admin_required
from ..csv_export import build_csv_response
from ..errors import BizError
from ..repositories import checkins
from ..response import ok, page_data
from ..utils import mask_device_id, parse_int

admin_checkins_bp = Blueprint("admin_checkins", __name__)

ID_MAX = 9_223_372_036_854_775_807
CSV_HEADERS = [
    "打卡ID",
    "景点ID",
    "景点名称",
    "用户ID",
    "昵称",
    "设备标识",
    "纬度",
    "经度",
    "距离(米)",
    "半径(米)",
    "打卡时间",
]


def _parse_date(value: str | None, field: str) -> date | None:
    """解析可选 YYYY-MM-DD 日期；非法日期抛 BizError(400)。"""
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "日期格式应为 YYYY-MM-DD"}],
        ) from exc


def _filters() -> dict:
    """列表与导出共用同一套筛选条件；日期为闭区间。"""
    raw_spot = request.args.get("spot_id")
    spot_id = None
    if raw_spot is not None and raw_spot.strip():
        spot_id = int(
            parse_int(raw_spot, "spot_id", None, min_val=1, max_val=ID_MAX)
        )
    keyword = (request.args.get("keyword") or "").strip()
    start_date = _parse_date(request.args.get("start_date"), "start_date")
    end_date = _parse_date(request.args.get("end_date"), "end_date")
    if start_date and end_date and start_date > end_date:
        raise BizError(
            400,
            "开始日期不能晚于结束日期",
            errors=[{"field": "end_date", "message": "不能早于开始日期"}],
        )
    return {
        "spot_id": spot_id,
        "keyword": keyword,
        "start_date": start_date,
        "end_date": end_date,
    }


def _safe_row(row: dict) -> dict:
    """管理端打卡行统一脱敏设备标识，避免完整 UUID 出现在列表或导出。"""
    safe = dict(row)
    safe["device_id"] = mask_device_id(safe.get("device_id"))
    return safe


@admin_checkins_bp.get("/admin/checkins")
@admin_required
def admin_list_checkins():
    """GET /api/admin/checkins：分页查询打卡记录，可按景点/关键词/日期筛选。"""
    page = parse_int(request.args.get("page"), "page", 1, min_val=1, max_val=10000)
    page_size = parse_int(
        request.args.get("page_size"), "page_size", 10, min_val=1, max_val=100
    )
    filters = _filters()
    rows, total = checkins.list_admin(page=page, page_size=page_size, **filters)
    return ok(page_data([_safe_row(row) for row in rows], page, page_size, total))


@admin_checkins_bp.get("/admin/checkins/export")
@admin_required
def export_checkins():
    """GET /api/admin/checkins/export：复用筛选、不分页，带 UTF-8 BOM 与公式转义。"""
    filters = _filters()
    rows, _total = checkins.list_admin(page=None, page_size=None, **filters)
    csv_rows = []
    for raw in rows:
        row = _safe_row(raw)
        csv_rows.append(
            [
                row["id"],
                row["spot_id"],
                row["spot_name"],
                row["user_id"],
                row["nickname"],
                row["device_id"],
                row["lat"],
                row["lng"],
                row["distance_m"],
                row["radius_m"],
                row["checkin_time"],
            ]
        )
    return build_csv_response(CSV_HEADERS, csv_rows, "checkins.csv")
