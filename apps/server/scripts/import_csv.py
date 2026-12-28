"""把 data/scenic_spots.csv 与 data/guide_texts.csv 幂等导入数据库。

用法（项目根目录）:
    uv run python apps/server/scripts/import_csv.py

幂等规则:
- scenic_spot 按 name 判重；已存在则复用其 id 并更新种子字段，不破坏收藏/打卡关联；
- guide_text 没有唯一键，按 (spot_id, title) 显式判重；
- 整批写入在一个事务内完成，失败则整批回滚。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = SERVER_DIR.parents[1]
# 独立脚本运行时 sys.path 默认只有 scripts/，先把 apps/server 补进来。
sys.path.insert(0, str(SERVER_DIR))

from app import create_app
from app.db import transaction


def read_csv(name: str) -> list[dict[str, str]]:
    """读取 data/ 下的 CSV；utf-8-sig 用于消除 Excel 导出可能带上的 BOM。"""
    with (ROOT_DIR / "data" / name).open(
        "r", encoding="utf-8-sig", newline=""
    ) as handle:
        return list(csv.DictReader(handle))


def import_spots(cursor, spots: list[dict[str, str]]) -> dict[str, int]:
    """导入景点，返回 name -> id 映射；已有景点原地更新，id 保持不变。"""
    spot_ids: dict[str, int] = {}
    for row in spots:
        name = row["name"].strip()
        values = (
            row["category"].strip(),
            (row.get("province") or "").strip(),
            (row.get("city") or "").strip(),
            row["district"].strip(),
            float(row["lng"]),
            float(row["lat"]),
            (row.get("address") or "").strip(),
            (row.get("open_time") or "").strip(),
            (row.get("ticket") or "").strip(),
            (row.get("image") or "").strip(),
            row["summary"].strip(),
            (row.get("description") or "").strip(),
            (row.get("tags") or "").strip(),
            int((row.get("status") or "1").strip()),
            int((row.get("is_recommend") or "0").strip()),
            int((row.get("is_banner") or "0").strip()),
            int((row.get("sort_order") or "0").strip()),
        )
        cursor.execute("SELECT id FROM scenic_spot WHERE name=%s", (name,))
        found = cursor.fetchone()
        if found:
            spot_ids[name] = int(found["id"])
            cursor.execute(
                """UPDATE scenic_spot SET
                   category=%s, province=%s, city=%s, district=%s, lng=%s, lat=%s,
                   address=%s, open_time=%s, ticket=%s, image=%s, summary=%s,
                   description=%s, tags=%s, status=%s, is_recommend=%s,
                   is_banner=%s, sort_order=%s
                   WHERE id=%s""",
                (*values, spot_ids[name]),
            )
            continue

        cursor.execute(
            """INSERT INTO scenic_spot
               (name, category, province, city, district, lng, lat, address,
                open_time, ticket, image, summary, description, tags, status,
                is_recommend, is_banner, sort_order)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (name, *values),
        )
        spot_ids[name] = int(cursor.lastrowid)
    return spot_ids


def import_guides(
    cursor, guides: list[dict[str, str]], spot_ids: dict[str, int]
) -> int:
    """导入讲解词；按 (spot_id, title) 判重，返回本次新增条数。"""
    inserted = 0
    for row in guides:
        spot_name = row["spot_name"].strip()
        spot_id = spot_ids.get(spot_name)
        if spot_id is None:
            raise ValueError(f"guide_texts.csv 引用了不存在的景点: {spot_name}")
        title = row["title"].strip()
        cursor.execute(
            "SELECT id FROM guide_text WHERE spot_id=%s AND title=%s",
            (spot_id, title),
        )
        if cursor.fetchone():
            continue

        cursor.execute(
            """INSERT INTO guide_text (spot_id, title, content, source, sort_order)
               VALUES (%s,%s,%s,%s,%s)""",
            (
                spot_id,
                title,
                row["content"].strip(),
                (row.get("source") or "").strip(),
                int((row.get("sort_order") or "0").strip()),
            ),
        )
        inserted += 1
    return inserted


def run() -> tuple[int, int, int, int]:
    """导入两份 CSV，返回 (景点总数, 讲解词总数, 本次新增讲解词数, 覆盖省级行政区数)。

    所有写入在同一个事务里完成；任何一步失败都会整批回滚。
    """
    spots = read_csv("scenic_spots.csv")
    guides = read_csv("guide_texts.csv")
    with create_app().app_context(), transaction() as cursor:
        spot_ids = import_spots(cursor, spots)
        inserted_guides = import_guides(cursor, guides, spot_ids)

        cursor.execute("SELECT COUNT(*) AS c FROM scenic_spot")
        spot_count = int(cursor.fetchone()["c"])
        cursor.execute("SELECT COUNT(*) AS c FROM guide_text")
        guide_count = int(cursor.fetchone()["c"])
        cursor.execute(
            "SELECT COUNT(DISTINCT province) AS c FROM scenic_spot WHERE status=1"
        )
        province_count = int(cursor.fetchone()["c"])

    return spot_count, guide_count, inserted_guides, province_count


if __name__ == "__main__":
    spot_count, guide_count, inserted, province_count = run()
    print(
        f"导入完成：scenic_spot={spot_count}，guide_text={guide_count}，"
        f"本次新增讲解词={inserted}，覆盖省级行政区={province_count}"
    )
