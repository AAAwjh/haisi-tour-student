"""景点/讲解词接口回归：公开列表、管理 CRUD、上下架、排序、409 与 401。"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.usefixtures("require_db")


def _get_spot(client, spot_id: int):
    return client.get(f"/api/spots/{spot_id}")


def _auth_list(client, headers, **params):
    return client.get("/api/admin/spots", headers=headers, query_string=params)


def test_public_list_shape_and_bad_params(client, spots_factory):
    spot_id, payload = spots_factory()
    response = client.get(
        "/api/spots",
        query_string={"page": 1, "page_size": 5, "keyword": payload["name"]},
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["code"] == 0
    data = body["data"]
    assert data["page"] == 1 and data["page_size"] == 5
    assert isinstance(data["list"], list) and data["total"] >= 1
    item = next((row for row in data["list"] if row["id"] == spot_id), None)
    assert item is not None
    assert item["name"] == payload["name"]
    assert "lng" in item and "lat" in item
    assert "province" in item and "city" in item
    assert "tags" in item and "is_banner" in item

    for query in (
        {"page": "abc"},
        {"page": 0},
        {"page_size": 0},
        {"page_size": 101},
        {"recommend": 2},
    ):
        bad = client.get("/api/spots", query_string=query)
        assert bad.status_code == 400, query
        assert bad.get_json()["code"] == 400


def test_spot_crud_status_sort_lifecycle(client, admin_headers, spots_factory):
    spot_id, payload = spots_factory()
    name = payload["name"]

    assert client.get("/api/admin/spots").status_code == 401

    public_list = client.get("/api/spots", query_string={"keyword": name})
    assert public_list.status_code == 200
    assert any(row["id"] == spot_id for row in public_list.get_json()["data"]["list"])

    detail = _get_spot(client, spot_id)
    assert detail.status_code == 200
    data = detail.get_json()["data"]
    assert data["name"] == name
    assert data["guides"] == []
    assert data["is_favorite"] is False

    admin_list = _auth_list(client, admin_headers, keyword=name, status=1)
    assert admin_list.status_code == 200
    assert any(row["id"] == spot_id for row in admin_list.get_json()["data"]["list"])

    off = client.patch(
        f"/api/admin/spots/{spot_id}/status",
        json={"status": 0},
        headers=admin_headers,
    )
    assert off.status_code == 200
    assert off.get_json()["data"] == {"id": spot_id, "status": 0}
    assert _get_spot(client, spot_id).status_code == 404
    hidden = client.get("/api/spots", query_string={"keyword": name})
    assert all(row["id"] != spot_id for row in hidden.get_json()["data"]["list"])
    admin_off = _auth_list(client, admin_headers, keyword=name, status=0)
    assert any(row["id"] == spot_id for row in admin_off.get_json()["data"]["list"])

    back = client.patch(
        f"/api/admin/spots/{spot_id}/status",
        json={"status": 1},
        headers=admin_headers,
    )
    assert back.status_code == 200
    assert _get_spot(client, spot_id).status_code == 200

    sorted_resp = client.patch(
        f"/api/admin/spots/{spot_id}/sort",
        json={"sort_order": 5},
        headers=admin_headers,
    )
    assert sorted_resp.status_code == 200
    assert sorted_resp.get_json()["data"] == {"id": spot_id, "sort_order": 5}

    updated_payload = dict(payload)
    updated_payload.update({"summary": "更新后的简介", "is_recommend": 1})
    updated = client.put(
        f"/api/admin/spots/{spot_id}", json=updated_payload, headers=admin_headers
    )
    assert updated.status_code == 200
    assert _get_spot(client, spot_id).get_json()["data"]["summary"] == "更新后的简介"

    deleted = client.delete(f"/api/admin/spots/{spot_id}", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.get_json()["data"] == {"deleted": True}
    assert _get_spot(client, spot_id).status_code == 404


def test_spot_validation_duplicates_and_unauthenticated(client, admin_headers, spots_factory):
    _, payload = spots_factory()

    duplicate = client.post(
        "/api/admin/spots", json=payload, headers=admin_headers
    )
    assert duplicate.status_code == 409
    assert duplicate.get_json()["code"] == 409

    missing = client.post(
        "/api/admin/spots", json={"name": "只有名字"}, headers=admin_headers
    )
    assert missing.status_code == 400
    error_fields = {item["field"] for item in missing.get_json()["errors"]}
    assert {"category", "district", "lng", "lat", "summary"} <= error_fields

    bad_lng = dict(payload)
    bad_lng["name"] = "经度越界测试"
    bad_lng["lng"] = 181
    invalid = client.post("/api/admin/spots", json=bad_lng, headers=admin_headers)
    assert invalid.status_code == 400
    assert invalid.get_json()["errors"][0]["field"] == "lng"

    missing_id = 999_999_999
    endpoint = f"/api/admin/spots/{missing_id}"
    assert client.put(endpoint, json=payload, headers=admin_headers).status_code == 404
    assert client.delete(endpoint, headers=admin_headers).status_code == 404
    assert (
        client.patch(
            f"{endpoint}/status", json={"status": 1}, headers=admin_headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"{endpoint}/sort", json={"sort_order": 1}, headers=admin_headers
        ).status_code
        == 404
    )
    assert client.get("/api/admin/spots?status=2", headers=admin_headers).status_code == 400


def test_delete_spot_with_guides_returns_409(client, admin_headers, spots_factory):
    spot_id, _ = spots_factory()
    guide = client.post(
        "/api/admin/guides",
        json={
            "spot_id": spot_id,
            "title": "测试讲解词",
            "content": "这是一条测试讲解词",
            "source": "测试来源",
        },
        headers=admin_headers,
    )
    assert guide.status_code == 200
    guide_id = guide.get_json()["data"]["id"]

    blocked = client.delete(
        f"/api/admin/spots/{spot_id}", headers=admin_headers
    )
    assert blocked.status_code == 409
    assert blocked.get_json()["data"]["guides"] >= 1

    removed_guide = client.delete(
        f"/api/admin/guides/{guide_id}", headers=admin_headers
    )
    assert removed_guide.status_code == 200
    removed_spot = client.delete(
        f"/api/admin/spots/{spot_id}", headers=admin_headers
    )
    assert removed_spot.status_code == 200


def test_public_detail_guides_and_off_shelf_404(client, admin_headers, spots_factory):
    spot_id, _ = spots_factory()
    for index in range(2):
        response = client.post(
            "/api/admin/guides",
            json={
                "spot_id": spot_id,
                "title": f"讲解词 {index}",
                "content": f"内容 {index}",
                "source": "测试来源",
                "sort_order": index,
            },
            headers=admin_headers,
        )
        assert response.status_code == 200

    detail = _get_spot(client, spot_id)
    assert detail.status_code == 200
    guides = detail.get_json()["data"]["guides"]
    assert [item["title"] for item in guides] == ["讲解词 0", "讲解词 1"]

    page = client.get(
        f"/api/spots/{spot_id}/guides", query_string={"page": 1, "page_size": 1}
    )
    assert page.status_code == 200
    page_data = page.get_json()["data"]
    assert page_data["total"] == 2 and len(page_data["list"]) == 1

    bad = client.get(
        f"/api/spots/{spot_id}/guides", query_string={"page": "abc"}
    )
    assert bad.status_code == 400

    client.patch(
        f"/api/admin/spots/{spot_id}/status",
        json={"status": 0},
        headers=admin_headers,
    )
    assert _get_spot(client, spot_id).status_code == 404
    assert client.get(f"/api/spots/{spot_id}/guides").status_code == 404
    assert (
        client.get(f"/api/spots/{spot_id}/guides?page=1&page_size=1").status_code
        == 404
    )


def test_admin_guides_crud_search_and_spot_check(client, admin_headers, spots_factory):
    spot_id, payload = spots_factory()
    created = client.post(
        "/api/admin/guides",
        json={
            "spot_id": spot_id,
            "title": "搜索目标讲解词",
            "content": "包含唯一关键词",
            "source": "测试来源",
            "sort_order": 7,
        },
        headers=admin_headers,
    )
    assert created.status_code == 200
    guide_id = created.get_json()["data"]["id"]

    listed = client.get(
        "/api/admin/guides",
        query_string={"spot_id": spot_id, "keyword": "唯一关键词"},
        headers=admin_headers,
    )
    assert listed.status_code == 200
    listed_data = listed.get_json()["data"]
    assert listed_data["total"] == 1
    assert listed_data["list"][0]["id"] == guide_id
    assert listed_data["list"][0]["spot_name"] == payload["name"]

    updated = client.put(
        f"/api/admin/guides/{guide_id}",
        json={
            "spot_id": spot_id,
            "title": "更新后的讲解词",
            "content": "更新后的内容",
            "source": "更新来源",
            "sort_order": 3,
        },
        headers=admin_headers,
    )
    assert updated.status_code == 200

    nonexistent = client.post(
        "/api/admin/guides",
        json={
            "spot_id": 999_999_999,
            "title": "引用不存在的景点",
            "content": "x",
            "source": "测试来源",
        },
        headers=admin_headers,
    )
    assert nonexistent.status_code == 404

    bad_page = client.get(
        "/api/admin/guides", query_string={"page": "abc"}, headers=admin_headers
    )
    assert bad_page.status_code == 400

    removed = client.delete(
        f"/api/admin/guides/{guide_id}", headers=admin_headers
    )
    assert removed.status_code == 200
    again = client.delete(f"/api/admin/guides/{guide_id}", headers=admin_headers)
    assert again.status_code == 404


def test_public_filter_options(client, spots_factory):
    _, payload = spots_factory()
    response = client.get("/api/spots/filters")
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert payload["category"] in data["categories"]
    assert payload["district"] in data["districts"]
    assert payload["province"] in data["provinces"]
    assert payload["city"] in data["cities"]
    region = next(item for item in data["regions"] if item["province"] == payload["province"])
    assert payload["city"] in region["cities"]


def test_public_province_city_search_and_banner_marking(
    client, spots_factory, admin_headers
):
    spot_id, _payload = spots_factory(
        province="测试省",
        city="测试市",
        is_recommend=1,
        is_banner=1,
        sort_order=-999,
    )
    detail = _get_spot(client, spot_id).get_json()["data"]
    assert detail["province"] == "测试省"
    assert detail["city"] == "测试市"
    assert detail["is_banner"] is True
    assert detail["tags"] == "测试,标签"

    by_region = client.get(
        "/api/spots",
        query_string={"province": "测试省", "city": "测试市", "page_size": 10},
    )
    assert by_region.status_code == 200
    assert any(row["id"] == spot_id for row in by_region.get_json()["data"]["list"])

    by_address = client.get(
        "/api/spots", query_string={"keyword": "测试地址"}
    )
    assert any(row["id"] == spot_id for row in by_address.get_json()["data"]["list"])

    banners = client.get("/api/spots/banners", query_string={"limit": 10})
    assert banners.status_code == 200
    items = banners.get_json()["data"]["list"]
    assert 5 <= len(items) <= 10
    assert any(row["id"] == spot_id for row in items)

    admin_list = client.get(
        "/api/admin/spots",
        headers=admin_headers,
        query_string={"province": "测试省", "city": "测试市"},
    )
    assert admin_list.status_code == 200
    admin_data = admin_list.get_json()["data"]
    assert any(row["id"] == spot_id for row in admin_data["list"])
    assert admin_data["list"][0]["province"] == "测试省"
