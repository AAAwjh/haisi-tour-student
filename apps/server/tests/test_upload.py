"""上传接口回归：401、空文件 400、伪造/非法类型 415、超限 413、正常落盘。"""

from __future__ import annotations

from contextlib import suppress
from io import BytesIO
from pathlib import Path

import pytest
from app.config import settings

pytestmark = pytest.mark.usefixtures("require_db")

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_upload_requires_token(client):
    response = client.post("/api/admin/upload")
    assert response.status_code == 401
    assert response.get_json()["code"] == 401


def test_upload_valid_png_saves_file(client, admin_headers):
    response = client.post(
        "/api/admin/upload",
        data={"file": (BytesIO(PNG_BYTES), "cover.png")},
        headers=admin_headers,
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["url"].startswith("/uploads/")
    assert data["filename"].endswith(".png")
    assert data["size"] == len(PNG_BYTES)

    relative = data["url"].split("/uploads/", 1)[1]
    saved = Path(settings.upload_dir) / relative
    try:
        assert saved.is_file()
        assert saved.read_bytes() == PNG_BYTES
    finally:
        saved.unlink(missing_ok=True)
        with suppress(OSError):
            saved.parent.rmdir()


def test_upload_rejects_invalid_files(client, admin_headers):
    cases = [
        (BytesIO(b""), "empty.png", 400),
        (BytesIO(b"not an image"), "fake.jpg", 415),
        (BytesIO(PNG_BYTES), "cover.txt", 415),
        (BytesIO(PNG_BYTES), "wrong.jpg", 415),
        (
            BytesIO(PNG_BYTES + b"0" * (settings.upload_max_mb * 1024 * 1024 + 1)),
            "huge.png",
            413,
        ),
    ]
    for stream, filename, expected in cases:
        response = client.post(
            "/api/admin/upload",
            data={"file": (stream, filename)},
            headers=admin_headers,
            content_type="multipart/form-data",
        )
        assert response.status_code == expected, filename

    no_file = client.post(
        "/api/admin/upload",
        data={},
        headers=admin_headers,
        content_type="multipart/form-data",
    )
    assert no_file.status_code == 400
