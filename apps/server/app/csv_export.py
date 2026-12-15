"""CSV 导出工具：UTF-8 BOM 防止 Excel 中文乱码，危险公式前缀前置单引号。"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from csv import writer
from io import StringIO
from typing import Any

from flask import Response

DANGEROUS_PREFIXES = ("=", "+", "-", "@")


def csv_safe(value: Any) -> str:
    """以 =+-@ 开头时前置单引号，让表格软件按纯文本展示，不执行公式。"""
    text = "" if value is None else str(value)
    if text.startswith(DANGEROUS_PREFIXES):
        return f"'{text}"
    return text


def build_csv_response(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    filename: str,
) -> Response:
    """构造带 BOM 的 UTF-8 CSV 附件响应；每个数据单元格都经过公式前缀转义。"""
    buffer = StringIO()
    buffer.write("\ufeff")
    csv_writer = writer(buffer, lineterminator="\r\n")
    csv_writer.writerow(headers)
    for row in rows:
        csv_writer.writerow([csv_safe(cell) for cell in row])
    response = Response(
        buffer.getvalue().encode("utf-8"),
        content_type="text/csv; charset=utf-8",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
