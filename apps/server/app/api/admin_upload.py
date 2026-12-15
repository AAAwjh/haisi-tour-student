"""管理端图片上传接口：把 multipart 的 file 交给 uploads.save_uploaded_image。"""

from __future__ import annotations

from flask import Blueprint, request

from ..auth import admin_required
from ..response import ok
from ..uploads import save_uploaded_image

admin_upload_bp = Blueprint("admin_upload", __name__)


@admin_upload_bp.post("/admin/upload")
@admin_required
def upload_image():
    """POST /api/admin/upload：表单字段 file；空 400、超限 413、伪造/非法 415。"""
    return ok(save_uploaded_image(request.files.get("file")))
