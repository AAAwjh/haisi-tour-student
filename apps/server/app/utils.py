"""接口层的小工具：JSON 请求体、时间格式、必填字段。

分层位置：api 与 repositories 共用，不包含具体业务规则。
依赖方向：utils 只依赖 errors，不导入 api / repositories。
关键约束：
- 时间统一输出 'YYYY-MM-DD HH:mm:ss'，与数据库字段和接口约定保持一致；
- 参数校验失败抛 BizError(400)，errors 里带字段名，前端可以直接标红。
"""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

from flask import request

from .errors import BizError

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def json_body() -> dict:
    """读取 JSON 请求体并要求顶层是对象；不是 JSON 或类型不对时抛 BizError(400)。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BizError(400, "请求体必须是 JSON 对象")
    return data


def fmt_time(value: Any) -> str | None:
    """把库里的时间转成接口约定的 'YYYY-MM-DD HH:mm:ss'。

    不转的后果：Flask 的 JSON 编码器会把 datetime 写成
    "Fri, 06 Nov 2026 02:15:23 GMT"（HTTP 日期格式），前端拿到的时间
    既不是约定的格式，也没法直接比较大小。
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (datetime, date)):
        return value.strftime(TIME_FORMAT)
    return str(value)


def require_fields(data: dict, fields: list[str]) -> None:
    """检查必填字段；缺失、None、纯空白都算空，抛 BizError(400, errors=[...])。

    一次收集所有缺失字段，前端可以一次提示完，不用逐个试。
    """
    errors = []
    for field in fields:
        value = data.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append({"field": field, "message": "不能为空"})
    if errors:
        raise BizError(400, "参数错误", errors=errors)


def parse_int(
    value: Any,
    field: str,
    default: int | None,
    *,
    min_val: int,
    max_val: int,
) -> int | None:
    """解析整数字符串/数字；空值回退 default，非法或越界抛 BizError(400)。

    查询参数通常以字符串到达，这里统一转换成 int；错误里带 field，前端可定位。
    """
    if value is None or value == "":
        return default
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "必须是整数"}],
        ) from exc
    if not (min_val <= number <= max_val):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"须在 {min_val}—{max_val} 之间"}],
        )
    return number


def parse_float(
    value: Any,
    field: str,
    *,
    min_val: float,
    max_val: float,
) -> float:
    """解析必填浮点数；空值、非数字、NaN/Infinity 或越界都抛 BizError(400)。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "不能为空"}],
        )
    if isinstance(value, bool):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "必须是数字"}],
        )
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": "必须是数字"}],
        ) from exc
    if not math.isfinite(number) or not (min_val <= number <= max_val):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": field, "message": f"须在 {min_val}—{max_val} 之间"}],
        )
    return number


def mask_device_id(value: Any) -> str:
    """设备标识脱敏：前 4 位 + **** + 后 4 位，避免接口回传完整设备号。"""
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) <= 8:
        return f"{text[:1]}****"
    return f"{text[:4]}****{text[-4:]}"
