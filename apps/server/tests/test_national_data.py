"""全国景点种子数据验收：数量、省级覆盖、讲解词、封面与推荐标记。"""

from __future__ import annotations

import csv
import hashlib
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SERVER_DIR = ROOT / "apps" / "server"
MAINLAND_PROVINCES = {
    "北京市", "天津市", "河北省", "山西省", "内蒙古自治区", "辽宁省", "吉林省",
    "黑龙江省", "上海市", "江苏省", "浙江省", "安徽省", "福建省", "江西省",
    "山东省", "河南省", "湖北省", "湖南省", "广东省", "广西壮族自治区", "海南省",
    "重庆市", "四川省", "贵州省", "云南省", "西藏自治区", "陕西省", "甘肃省",
    "青海省", "宁夏回族自治区", "新疆维吾尔自治区",
}
ORIGINAL_QUANZHOU_SPOTS = {
    "洛阳桥", "六胜塔", "江口码头", "石湖码头", "天后宫",
    "真武庙", "蟳埔民俗村", "开元寺", "清净寺", "九日山祈风石刻",
}
MANIFEST_REQUIRED_FIELDS = (
    "spot_name", "province", "city", "slug", "old_image", "new_image", "status",
    "source_type", "source_title", "source_page", "original_file_url", "author",
    "license", "license_url", "retrieved_at", "notes",
)
CRITICAL_SOURCE_TERMS = {
    "江口码头": "Wenxing Pier",
    "石湖码头": "Shihu",
    "天后宫": "泉州天后宫",
    "开元寺": "Kaiyuan Temple",
    "蟳埔民俗村": "蟳埔女",
    "九日山祈风石刻": "Jiuri Shan",
    "故宫博物院": "Shenwumen Gate",
    "沈阳故宫": "沈阳故宫大政殿",
    "哈尔滨冰雪大世界": "Harbin Ice Snow World",
    "杭州西湖": "West Lake",
    "黄鹤楼": "Yellow Crane Tower",
    "庐山风景区": "Lushan",
    "沙坡头": "沙坡头",
    "三亚亚龙湾": "Yalong Bay",
    "日月潭": "日月潭",
}


def _read(name: str) -> list[dict[str, str]]:
    with (ROOT / "data" / name).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _jpeg_size(data: bytes) -> tuple[int, int]:
    assert data[:2] == b"\xff\xd8" and data[-2:] == b"\xff\xd9", "不是完整 JPEG"
    index = 2
    while index < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        while index < len(data) and data[index] == 0xFF:
            index += 1
        marker = data[index]
        index += 1
        if marker in (0xD8, 0xD9):
            continue
        length = int.from_bytes(data[index:index + 2], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            height = int.from_bytes(data[index + 3:index + 5], "big")
            width = int.from_bytes(data[index + 5:index + 7], "big")
            return width, height
        index += length
    raise AssertionError("JPEG 缺少 SOF 尺寸信息")


def test_spot_count_province_coverage_and_original_rows():
    spots = _read("scenic_spots.csv")
    names = [row["name"].strip() for row in spots]
    assert len(spots) >= 50
    assert len(names) == len(set(names)), "景点名称必须唯一"
    assert ORIGINAL_QUANZHOU_SPOTS <= set(names)

    provinces = {row["province"].strip() for row in spots if row["province"].strip()}
    assert MAINLAND_PROVINCES <= provinces
    assert len(provinces) >= 31

    for name in ORIGINAL_QUANZHOU_SPOTS:
        row = next(item for item in spots if item["name"] == name)
        assert row["province"] == "福建省"
        assert row["city"] == "泉州市"


def test_rows_have_coordinates_images_and_recommendations():
    spots = _read("scenic_spots.csv")
    for row in spots:
        lng = float(row["lng"])
        lat = float(row["lat"])
        assert 73 <= lng <= 135 and 18 <= lat <= 54, row["name"]
        assert math.isfinite(lng) and math.isfinite(lat)
        assert row["province"].strip()
        assert row["city"].strip()
        assert row["category"].strip()
        assert row["summary"].strip()
        assert row["address"].strip()
        image = row["image"].strip()
        assert image.startswith(("/static/scenes/", "/static/covers/")), row["name"]
        assert (SERVER_DIR / image.lstrip("/")).is_file(), f"封面不存在: {image}"

    recommended = [row for row in spots if row["is_recommend"] == "1"]
    assert len(recommended) >= math.ceil(len(spots) / 3)
    banners = [row for row in spots if row["is_banner"] == "1"]
    assert 5 <= len(banners) <= 8
    assert all(row["is_recommend"] == "1" for row in banners)


def test_scene_manifest_and_images_are_complete_unique():
    spots = _read("scenic_spots.csv")
    manifest = _read("spot_scene_manifest.csv")
    spot_by_name = {row["name"]: row for row in spots}
    assert len(spots) == 53
    assert len(manifest) == len(spots)
    assert {row["spot_name"] for row in manifest} == set(spot_by_name)

    seen_slugs: set[str] = set()
    seen_images: set[str] = set()
    seen_titles: set[str] = set()
    seen_hashes: set[str] = set()
    allowed_licenses = {
        "CC0", "CC BY 2.0", "CC BY 3.0", "CC BY 4.0",
        "CC BY-SA 2.0", "CC BY-SA 2.5", "CC BY-SA 3.0", "CC BY-SA 4.0",
    }
    for entry in manifest:
        name = entry["spot_name"]
        for field in MANIFEST_REQUIRED_FIELDS:
            assert entry.get(field, "").strip(), f"{name} 清单缺少 {field}"
        assert entry["province"] == spot_by_name[name]["province"]
        assert entry["city"] == spot_by_name[name]["city"]
        assert entry["status"] == "matched", f"{name} 仍为 fallback"
        assert entry["source_type"] == "photo"
        assert entry["license"] in allowed_licenses, f"{name} 授权异常: {entry['license']}"
        assert entry["source_page"].startswith("https://commons.wikimedia.org/wiki/File:")
        assert entry["original_file_url"].startswith("https://upload.wikimedia.org/")
        assert entry["license_url"].startswith(
            ("https://creativecommons.org/", "http://creativecommons.org/")
        )
        assert entry["new_image"] == f"/static/scenes/{entry['slug']}.jpg"
        assert entry["slug"] not in seen_slugs and entry["new_image"] not in seen_images
        assert entry["source_title"] not in seen_titles, f"不同景点复用了同一张图: {name}"
        seen_slugs.add(entry["slug"])
        seen_images.add(entry["new_image"])
        seen_titles.add(entry["source_title"])
        assert spot_by_name[name]["image"] == entry["new_image"]
        old_file = SERVER_DIR / entry["old_image"].lstrip("/")
        assert entry["old_image"].startswith("/static/covers/") and old_file.is_file()
        new_file = SERVER_DIR / entry["new_image"].lstrip("/")
        data = new_file.read_bytes()
        assert _jpeg_size(data) == (1500, 1000), name
        assert 50_000 <= len(data) <= 800_000, name
        digest = hashlib.sha256(data).hexdigest()
        assert digest == entry["output_sha256"] and digest not in seen_hashes
        seen_hashes.add(digest)

    for name, term in CRITICAL_SOURCE_TERMS.items():
        entry = next(row for row in manifest if row["spot_name"] == name)
        haystack = f"{entry['source_title']} {entry.get('source_description', '')}"
        assert term in haystack, f"{name} 可能配错图: {entry['source_title']}"


def test_every_spot_has_guides_with_sources():
    spots = _read("scenic_spots.csv")
    guides = _read("guide_texts.csv")
    by_spot: dict[str, list[dict[str, str]]] = {}
    for guide in guides:
        by_spot.setdefault(guide["spot_name"], []).append(guide)
        assert guide["source"].strip()
        assert guide["content"].strip()
        assert guide["title"].strip()
    for spot in spots:
        assert len(by_spot.get(spot["name"], [])) >= 2, spot["name"]
    assert {guide["spot_name"] for guide in guides} <= {spot["name"] for spot in spots}


def test_cover_branding_and_national_categories():
    spots = _read("scenic_spots.csv")
    categories = {row["category"] for row in spots}
    assert {"博物馆", "古建筑", "山岳", "湖泊", "古城", "海滨"}.issubset(categories)
    for row in spots:
        path = SERVER_DIR / row["image"].lstrip("/")
        if path.suffix.lower() == ".svg":
            text = path.read_text(encoding="utf-8")
            assert "海丝智游 · 泉州" not in text
        else:
            data = path.read_bytes()
            assert data.startswith(b"\xff\xd8"), row["name"]
