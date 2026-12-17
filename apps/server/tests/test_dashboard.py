"""选做拓展：管理端运营看板接口回归（鉴权、聚合一致性、增量变化）。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from app.db import fetch_value

pytestmark = pytest.mark.usefixtures("require_db")


def _get_dashboard(client, headers):
    response = client.get("/api/admin/dashboard", headers=headers)
    assert response.status_code == 200
    body = response.get_json()
    assert body["code"] == 0
    return body["data"]


def test_dashboard_requires_admin_token(client):
    response = client.get("/api/admin/dashboard")
    assert response.status_code == 401
    assert response.get_json()["code"] == 401


def test_dashboard_overview_matches_database(client, app, admin_headers):
    data = _get_dashboard(client, admin_headers)
    expected_sql = {
        "user_total": "SELECT COUNT(*) FROM `user`",
        "user_active": "SELECT COUNT(*) FROM `user` WHERE status = 1",
        "spot_total": "SELECT COUNT(*) FROM scenic_spot",
        "spot_online": "SELECT COUNT(*) FROM scenic_spot WHERE status = 1",
        "guide_total": "SELECT COUNT(*) FROM guide_text",
        "favorite_total": "SELECT COUNT(*) FROM favorite",
        "checkin_total": "SELECT COUNT(*) FROM checkin",
        "ai_total": "SELECT COUNT(*) FROM chat_log",
        "ai_bad": "SELECT COUNT(*) FROM chat_log WHERE is_bad = 1",
        "ai_error": "SELECT COUNT(*) FROM chat_log WHERE error_msg <> ''",
    }
    with app.app_context():
        for key, sql in expected_sql.items():
            assert data["overview"][key] == int(fetch_value(sql)), key
            assert isinstance(data["overview"][key], int)

    trend = data["checkin_trend"]
    today = date.today()
    assert len(trend) == 7
    assert [row["date"] for row in trend] == [
        (today - timedelta(days=6 - offset)).isoformat() for offset in range(7)
    ]
    assert all(isinstance(row["count"], int) and row["count"] >= 0 for row in trend)

    for key in ("top_checkin_spots", "top_favorite_spots"):
        rows = data[key]
        assert len(rows) <= 5
        counts = [row["count"] for row in rows]
        assert counts == sorted(counts, reverse=True)
        for row in rows:
            assert set(row) == {"id", "name", "district", "count"}
            assert row["name"]

    recent = data["recent_checkins"]
    assert len(recent) <= 5
    for row in recent:
        assert set(row) == {"id", "spot_id", "spot_name", "nickname", "checkin_time"}
        assert row["spot_name"]


def test_dashboard_tracks_new_favorite_and_checkin(
    client, admin_headers, spots_factory, device_headers_factory
):
    before = _get_dashboard(client, admin_headers)
    spot_id, payload = spots_factory()
    headers = device_headers_factory()

    favorite = client.post("/api/favorites", json={"spot_id": spot_id}, headers=headers)
    assert favorite.status_code == 200
    checkin = client.post(
        "/api/checkins",
        json={"spot_id": spot_id, "lat": payload["lat"], "lng": payload["lng"]},
        headers=headers,
    )
    assert checkin.status_code == 200

    after = _get_dashboard(client, admin_headers)
    assert after["overview"]["favorite_total"] == before["overview"]["favorite_total"] + 1
    assert after["overview"]["checkin_total"] == before["overview"]["checkin_total"] + 1
    assert after["checkin_trend"][-1]["date"] == date.today().isoformat()
    assert after["checkin_trend"][-1]["count"] == before["checkin_trend"][-1]["count"] + 1
    assert after["recent_checkins"][0]["spot_id"] == spot_id
    assert after["recent_checkins"][0]["spot_name"] == payload["name"]
