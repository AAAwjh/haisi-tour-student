"""图片上传的四道关：文件非空、大小、扩展名、文件头魔数，最后随机命名落盘。"""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import settings
from .errors import BizError

EXT_TO_KIND = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}


def detect_image_kind(head: bytes) -> str | None:
    """根据文件头判断真实图片类型；不依赖扩展名。"""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def save_uploaded_image(file: Any) -> dict:
    """校验并保存一张图片，返回 {url, filename, size}。

    四道关顺序：有文件/非空 → 大小 → 扩展名 → 魔数与扩展名一致。
    超过上限的文件只读取到上限+1字节就拒绝，不会先写满磁盘。
    """
    if file is None or not getattr(file, "filename", ""):
        raise BizError(400, "请选择要上传的图片")

    max_bytes = settings.upload_max_mb * 1024 * 1024
    raw = file.read(max_bytes + 1)
    if not raw:
        raise BizError(400, "上传文件不能为空")
    if len(raw) > max_bytes:
        raise BizError(413, f"图片不能超过 {settings.upload_max_mb}MB")

    ext = Path(file.filename).suffix.lower()
    expected_kind = EXT_TO_KIND.get(ext)
    if not expected_kind:
        raise BizError(415, "仅支持 jpg/jpeg/png/webp 图片")
    if detect_image_kind(raw[:16]) != expected_kind:
        raise BizError(415, "文件内容与图片格式不符")

    month = datetime.now().strftime("%Y%m")
    target_dir = Path(settings.upload_dir) / month
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (target_dir / filename).write_bytes(raw)
    return {
        "url": f"/uploads/{month}/{filename}",
        "filename": filename,
        "size": len(raw),
    }
