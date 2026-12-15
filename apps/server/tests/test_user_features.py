"""任务三回归：设备身份、资料、收藏幂等、GPS 打卡、用户启停与打卡 CSV。"""

from __future__ import annotations

import csv
import io
from datetime import date
from types import SimpleNamespace

import pytest
from app.config import settings
from app.db import fetch_value
from app.utils import mask_device_id

pytestmark = pytest.mark.usefixtures("require_db")


def _create_me(client, headers, **data):
    response = client.put("/api/me", json=data, headers=headers)
    assert response.status_code == 200, response.get_json()
    return response.get_json()["data"]


def test_me_auto_creation_masks_device_and_protects_status(client, device_headers_factory):
    assert client.get("/api/me").status_code == 400
    assert client.get("/api/me", headers={"X-Device-Id": "not-a-uuid"}).status_code == 400

    headers = device_headers_factory()
    device_id = headers["X-Device-Id"]
    first = client.get("/api/me", headers=headers)
    assert first.status_code == 200
    body = first.get_json()
    user = body["data"]
    assert body["code"] == 0
    assert user["nickname"] == "海丝游客"
    assert user["status"] == 1
    assert user["device_id"] == mask_device_id(device_id)
    assert "****" in user["device_id"]
    assert device_id not in first.get_data(as_text=True)

    updated = _create_me(
        client,
        headers,
        nickname=" 测试游客 ",
        status=0,
        avatar="/static/avatar.png",
    )
    assert updated["nickname"] == "测试游客"
    assert updated["status"] == 1
    assert updated["avatar"] == "/static/avatar.png"

    ignored = _create_me(client, headers, status=0)
    assert ignored["status"] == 1
    assert client.put("/api/me", json={"nickname": "  "}, headers=headers).status_code == 400
    assert (
        client.put("/api/me", json={"nickname": "x" * 51}, headers=headers).status_code
        == 400
    )


def test_favorites_are_idempotent_and_masked(
    client, app, device_headers_factory, spots_factory
):
    spot_id, _ = spots_factory()
    headers = device_headers_factory()

    status = client.get(
        "/api/favorites/status",
        query_string={"spot_id": spot_id},
        headers=headers,
    )
    assert status.status_code == 200
    assert status.get_json()["data"] == {"spot_id": spot_id, "favorited": False}

    for _ in range(2):
        added = client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers)
        assert added.status_code == 200
        assert added.get_json()["data"] == {"favorited": True, "spot_id": spot_id}

    with app.app_context():
        count = fetch_value(
            "SELECT COUNT(*) FROM favorite WHERE spot_id=%s",
            (spot_id,),
        )
    assert int(count) == 1

    listed = client.get("/api/favorites", headers=headers)
    assert listed.status_code == 200
    data = listed.get_json()["data"]
    assert data["total"] == 1
    assert data["list"][0]["spot_id"] == spot_id
    assert data["list"][0]["spot_name"]
    assert client.get("/api/favorites/status", query_string={"spot_id": spot_id}, headers=headers).get_json()["data"]["favorited"] is True

    for _ in range(2):
        removed = client.delete(f"/api/favorites/{spot_id}", headers=headers)
        assert removed.status_code == 200
        assert removed.get_json()["data"] == {"favorited": False, "spot_id": spot_id}

    assert client.get("/api/favorites", headers=headers).get_json()["data"]["total"] == 0
    assert client.get("/api/favorites/status", query_string={"spot_id": spot_id}, headers=headers).get_json()["data"]["favorited"] is False

    assert client.post("/api/favorites", json={}, headers=headers).status_code == 400
    assert (
        client.post("/api/favorites", json={"spot_id": "abc"}, headers=headers).status_code
        == 400
    )
    assert (
        client.post(
            "/api/favorites", json={"spot_id": 999_999_999}, headers=headers
        ).status_code
        == 404
    )


def test_checkin_recomputes_distance_and_enforces_radius(
    client, app, device_headers_factory, spots_factory
):
    spot_id, payload = spots_factory()
    headers = device_headers_factory()
    near_lat = payload["lat"] + 0.0009

    accepted = client.post(
        "/api/checkins",
        json={
            "spot_id": spot_id,
            "lat": near_lat,
            "lng": payload["lng"],
            "distance_m": 0,
            "radius_m": 1,
        },
        headers=headers,
    )
    assert accepted.status_code == 200, accepted.get_json()
    data = accepted.get_json()["data"]
    assert data["spot_id"] == spot_id
    assert data["radius_m"] == settings.checkin_radius_m
    assert 0 < data["distance_m"] <= settings.checkin_radius_m
    assert isinstance(data["id"], int)

    mine = client.get("/api/checkins/mine", headers=headers)
    assert mine.status_code == 200
    page = mine.get_json()["data"]
    assert page["total"] == 1
    assert page["list"][0]["spot_name"]
    assert page["list"][0]["spot_id"] == spot_id

    far = client.post(
        "/api/checkins",
        json={
            "spot_id": spot_id,
            "lat": payload["lat"] + 0.02,
            "lng": payload["lng"],
            "distance_m": 0,
            "radius_m": 1,
        },
        headers=headers,
    )
    assert far.status_code == 400
    far_body = far.get_json()
    assert far_body["code"] == 400
    assert "超出打卡半径" in far_body["message"]
    assert far_body["data"]["within_radius"] is False
    assert far_body["data"]["radius_m"] == settings.checkin_radius_m
    assert far_body["data"]["distance_m"] > settings.checkin_radius_m

    with app.app_context():
        count = fetch_value(
            "SELECT COUNT(*) FROM checkin WHERE spot_id=%s",
            (spot_id,),
        )
    assert int(count) == 1

    assert (
        client.post("/api/checkins", json={"spot_id": spot_id}, headers=headers).status_code
        == 400
    )
    assert (
        client.post(
            "/api/checkins",
            json={"spot_id": spot_id, "lat": 91, "lng": payload["lng"]},
            headers=headers,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/checkins",
            json={"spot_id": 999_999_999, "lat": payload["lat"], "lng": payload["lng"]},
            headers=headers,
        ).status_code
        == 404
    )


def test_checkin_radius_comes_from_settings(
    client, device_headers_factory, spots_factory, monkeypatch
):
    import app.api.checkins as checkins_api

    monkeypatch.setattr(checkins_api, "settings", SimpleNamespace(checkin_radius_m=50))
    spot_id, payload = spots_factory()
    headers = device_headers_factory()
    response = client.post(
        "/api/checkins",
        json={
            "spot_id": spot_id,
            "lat": payload["lat"] + 0.0009,
            "lng": payload["lng"],
        },
        headers=headers,
    )
    assert response.status_code == 400
    body = response.get_json()
    assert body["data"]["radius_m"] == 50
    assert "半径 50 米" in body["message"]


def test_disabled_user_can_read_but_cannot_write(
    client, app, admin_headers, device_headers_factory, spots_factory
):
    spot_id, payload = spots_factory()
    headers = device_headers_factory()
    me = client.get("/api/me", headers=headers).get_json()["data"]
    user_id = me["id"]

    assert (
        client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers).status_code
        == 200
    )
    assert (
        client.post(
            "/api/checkins",
            json={"spot_id": spot_id, "lat": payload["lat"], "lng": payload["lng"]},
            headers=headers,
        ).status_code
        == 200
    )

    disabled = client.patch(
        f"/api/admin/users/{user_id}/status",
        json={"status": 0},
        headers=admin_headers,
    )
    assert disabled.status_code == 200
    assert disabled.get_json()["data"] == {"id": user_id, "status": 0}

    assert client.get("/api/me", headers=headers).status_code == 200
    assert client.get("/api/favorites", headers=headers).status_code == 200
    assert client.get("/api/checkins/mine", headers=headers).status_code == 200
    assert (
        client.get(
            "/api/favorites/status",
            query_string={"spot_id": spot_id},
            headers=headers,
        ).status_code
        == 200
    )
    assert client.get(f"/api/spots/{spot_id}", headers=headers).status_code == 200

    assert (
        client.put("/api/me", json={"nickname": "新昵称"}, headers=headers).status_code
        == 403
    )
    assert (
        client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers).status_code
        == 403
    )
    assert client.delete(f"/api/favorites/{spot_id}", headers=headers).status_code == 403
    assert (
        client.post(
            "/api/checkins",
            json={"spot_id": spot_id, "lat": payload["lat"], "lng": payload["lng"]},
            headers=headers,
        ).status_code
        == 403
    )

    with app.app_context():
        favorites_count = fetch_value(
            "SELECT COUNT(*) FROM favorite WHERE user_id=%s", (user_id,)
        )
        checkins_count = fetch_value(
            "SELECT COUNT(*) FROM checkin WHERE user_id=%s", (user_id,)
        )
    assert int(favorites_count) == 1
    assert int(checkins_count) == 1


def test_admin_users_masking_filters_status_and_auth(
    client, admin_headers, device_headers_factory
):
    first = device_headers_factory()
    second = device_headers_factory()
    first_nick = f"用户甲-{first['X-Device-Id'][:8]}"
    second_nick = f"用户乙-{second['X-Device-Id'][:8]}"
    _create_me(client, first, nickname=first_nick)
    second_me = _create_me(client, second, nickname=second_nick)

    assert client.get("/api/admin/users").status_code == 401
    listed = client.get(
        "/api/admin/users",
        headers=admin_headers,
        query_string={"keyword": first_nick},
    )
    assert listed.status_code == 200
    data = listed.get_json()["data"]
    assert data["total"] == 1
    row = data["list"][0]
    assert row["nickname"] == first_nick
    assert row["device_id"] == mask_device_id(first["X-Device-Id"])
    assert first["X-Device-Id"] not in listed.get_data(as_text=True)

    assert (
        client.patch(
            f"/api/admin/users/{second_me['id']}/status",
            json={"status": 0},
            headers=admin_headers,
        ).status_code
        == 200
    )
    off = client.get(
        "/api/admin/users",
        headers=admin_headers,
        query_string={"keyword": second_nick, "status": 0},
    )
    assert off.status_code == 200
    assert off.get_json()["data"]["total"] == 1
    assert off.get_json()["data"]["list"][0]["status"] == 0

    assert (
        client.get(
            "/api/admin/users",
            headers=admin_headers,
            query_string={"status": 2},
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/admin/users/{second_me['id']}/status",
            json={"status": 2},
            headers=admin_headers,
        ).status_code
        == 400
    )
    assert (
        client.patch(
            "/api/admin/users/999999999/status",
            json={"status": 0},
            headers=admin_headers,
        ).status_code
        == 404
    )


def test_admin_checkins_filters_export_bom_and_formula_sanitizing(
    client, admin_headers, device_headers_factory, spots_factory
):
    spot_id, payload = spots_factory()
    headers = device_headers_factory()
    _create_me(client, headers, nickname="=1+1")
    for _ in range(11):
        response = client.post(
            "/api/checkins",
            json={"spot_id": spot_id, "lat": payload["lat"], "lng": payload["lng"]},
            headers=headers,
        )
        assert response.status_code == 200

    assert client.get("/api/admin/checkins").status_code == 401
    today = date.today().isoformat()
    listed = client.get(
        "/api/admin/checkins",
        headers=admin_headers,
        query_string={"spot_id": spot_id, "page": 1, "page_size": 5, "start_date": today},
    )
    assert listed.status_code == 200
    data = listed.get_json()["data"]
    assert data["total"] == 11
    assert len(data["list"]) == 5
    row = data["list"][0]
    assert row["nickname"] == "=1+1"
    assert row["device_id"] == mask_device_id(headers["X-Device-Id"])
    assert headers["X-Device-Id"] not in listed.get_data(as_text=True)

    filtered = client.get(
        "/api/admin/checkins",
        headers=admin_headers,
        query_string={"spot_id": spot_id, "keyword": "=1+1"},
    )
    assert filtered.status_code == 200
    assert filtered.get_json()["data"]["total"] == 11

    raw_export = client.get(
        "/api/admin/checkins/export",
        headers=admin_headers,
        query_string={
            "spot_id": spot_id,
            "keyword": "=1+1",
            "start_date": today,
            "end_date": today,
        },
    )
    assert raw_export.status_code == 200
    content_type = raw_export.headers["Content-Type"].lower()
    assert "text/csv" in content_type and "charset=utf-8" in content_type
    assert "checkins.csv" in raw_export.headers["Content-Disposition"]
    if raw_export.data.startswith(b"\xef\xbb\xbf"):
        text = raw_export.data.decode("utf-8-sig")
    else:
        raise AssertionError("CSV 缺少 UTF-8 BOM")
    assert "'=1+1" in text
    assert headers["X-Device-Id"] not in text

    records = list(csv.reader(io.StringIO(text)))
    assert len(records) == 12
    header = records[0]
    assert header[0] == "打卡ID"
    nickname_index = header.index("昵称")
    device_index = header.index("设备标识")
    assert all(row[nickname_index] == "'=1+1" for row in records[1:])
    assert all("****" in row[device_index] for row in records[1:])

    assert client.get("/api/admin/checkins/export").status_code == 401
    assert (
        client.get(
            "/api/admin/checkins",
            headers=admin_headers,
            query_string={"start_date": "2026-13-01"},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/admin/checkins",
            headers=admin_headers,
            query_string={"start_date": "2026-12-16", "end_date": "2026-12-15"},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/admin/checkins",
            headers=admin_headers,
            query_string={"spot_id": "abc"},
        ).status_code
        == 400
    )
