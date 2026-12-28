"""任务二及后续接口测试的公共 fixture。

- 每个用例建独立 Flask app/test_client；
- 管理员 token 用临时 admin 行签发，不依赖默认密码；
- 测试景点自动清理，避免污染开发库；
- require_db 在 MySQL 不可用时跳过依赖库的用例。
"""

from __future__ import annotations

import uuid

import pytest
from app import create_app
from app.auth import create_token
from app.db import execute, fetch_one, fetch_value, insert


@pytest.fixture()
def app():
    return create_app()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def require_db():
    """只给需要真实 MySQL 的用例用；连不上时跳过，而不是报一堆 500。"""
    try:
        with create_app().app_context():
            fetch_value("SELECT 1")
    except Exception:  # noqa: BLE001 - 连不上数据库就跳过
        pytest.skip("需要可用的 MySQL")
    return True


@pytest.fixture()
def admin_headers(app):
    """临时插入一个测试管理员并直接签发 JWT；用例结束删除。"""
    username = f"_test_admin_{uuid.uuid4().hex[:10]}"
    with app.app_context():
        admin_id = insert(
            "INSERT INTO admin (username, password_hash, name, status) "
            "VALUES (%s, %s, %s, 1)",
            (username, "test-only", "测试管理员"),
        )
        token, _ = create_token({"id": admin_id, "username": username})
    yield {"Authorization": f"Bearer {token}"}
    with app.app_context():
        execute("DELETE FROM admin WHERE id=%s", (admin_id,))


@pytest.fixture()
def spots_factory(app, client, admin_headers):
    """创建唯一名称的测试景点；用例结束删除关联子表与景点本身。"""
    created: list[int] = []

    def _create(**overrides) -> tuple[int, dict]:
        payload = {
            "name": f"测试景点-{uuid.uuid4().hex[:10]}",
            "category": "测试类型",
            "province": "测试省",
            "city": "测试市",
            "district": "测试区域",
            "lng": 118.67,
            "lat": 24.95,
            "address": "测试地址",
            "open_time": "全天",
            "ticket": "免费",
            "image": "",
            "tags": "测试,标签",
            "summary": "用于接口测试的景点",
            "description": "测试描述",
            "status": 1,
            "is_recommend": 0,
            "is_banner": 0,
            "sort_order": 999,
        }
        payload.update(overrides)
        response = client.post(
            "/api/admin/spots", json=payload, headers=admin_headers
        )
        assert response.status_code == 200, response.get_json()
        spot_id = int(response.get_json()["data"]["id"])
        created.append(spot_id)
        return spot_id, payload

    yield _create

    with app.app_context():
        for spot_id in created:
            for child in ("guide_text", "favorite", "checkin", "chat_log"):
                execute(f"DELETE FROM {child} WHERE spot_id=%s", (spot_id,))
            execute("DELETE FROM scenic_spot WHERE id=%s", (spot_id,))


@pytest.fixture()
def device_headers_factory(app, require_db):
    """为需要 X-Device-Id 的用例生成 uuid 头；用例结束删除游客及其子表记录。"""
    devices: list[str] = []

    def _make(device_id: str | None = None) -> dict[str, str]:
        value = (device_id or str(uuid.uuid4())).lower()
        devices.append(value)
        return {"X-Device-Id": value}

    yield _make

    with app.app_context():
        for device_id in devices:
            row = fetch_one("SELECT id FROM `user` WHERE device_id=%s", (device_id,))
            if not row:
                continue
            user_id = row["id"]
            for child in ("chat_log", "checkin", "favorite"):
                execute(f"DELETE FROM {child} WHERE user_id=%s", (user_id,))
            execute("DELETE FROM `user` WHERE id=%s", (user_id,))
