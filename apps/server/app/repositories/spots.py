"""scenic_spot 表的查询与写入：参数化 SQL、分页、唯一键与关联删除保护。"""

from __future__ import annotations

import pymysql

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..errors import BizError
from ..utils import fmt_time


def _row(row: dict | None) -> dict | None:
    """把数据库行裁成接口字段；坐标 Decimal 转 float，时间统一格式化。"""
    if not row:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "province": row.get("province") or "",
        "city": row.get("city") or "",
        "district": row["district"],
        "lng": float(row["lng"]),
        "lat": float(row["lat"]),
        "address": row["address"],
        "open_time": row["open_time"],
        "ticket": row["ticket"],
        "image": row["image"],
        "tags": row.get("tags") or "",
        "summary": row["summary"],
        "description": row["description"],
        "status": row["status"],
        "is_recommend": bool(row["is_recommend"]),
        "is_banner": bool(row.get("is_banner") or 0),
        "sort_order": row["sort_order"],
        "create_time": fmt_time(row["create_time"]),
        "update_time": fmt_time(row["update_time"]),
    }


def list_spots(
    *,
    page: int,
    page_size: int,
    keyword: str = "",
    province: str = "",
    city: str = "",
    district: str = "",
    category: str = "",
    recommend: int | None = None,
    banner: int | None = None,
    status: int | None = None,
    published_only: bool = True,
) -> tuple[list[dict], int]:
    """按条件分页查景点；COUNT 与列表共用同一套 WHERE/params。"""
    clauses: list[str] = []
    params: list = []
    if published_only:
        clauses.append("status = 1")
    elif status is not None:
        clauses.append("status = %s")
        params.append(status)
    if keyword:
        clauses.append(
            "(name LIKE %s OR summary LIKE %s OR address LIKE %s "
            "OR province LIKE %s OR city LIKE %s)"
        )
        like = f"%{keyword}%"
        params.extend([like, like, like, like, like])
    if province:
        clauses.append("province = %s")
        params.append(province)
    if city:
        clauses.append("city = %s")
        params.append(city)
    if district:
        clauses.append("district = %s")
        params.append(district)
    if category:
        clauses.append("category = %s")
        params.append(category)
    if recommend is not None:
        clauses.append("is_recommend = %s")
        params.append(recommend)
    if banner is not None:
        clauses.append("is_banner = %s")
        params.append(banner)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = int(
        fetch_value(
            f"SELECT COUNT(*) FROM scenic_spot {where_sql}",
            params,
            default=0,
        )
    )
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT * FROM scenic_spot {where_sql} "
        "ORDER BY sort_order ASC, id ASC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total


def get_spot(spot_id: int, *, published_only: bool = False) -> dict | None:
    """按 id 取景点；公开接口传 published_only=True，下架资源返回 None。"""
    sql = "SELECT * FROM scenic_spot WHERE id=%s"
    if published_only:
        sql += " AND status=1"
    return _row(fetch_one(sql, (spot_id,)))


def get_filter_options() -> dict:
    """公开筛选项：只统计上架景点的类型、区域、省份与城市。"""
    categories = fetch_all(
        "SELECT DISTINCT category FROM scenic_spot "
        "WHERE status=1 ORDER BY category ASC"
    )
    districts = fetch_all(
        "SELECT DISTINCT district FROM scenic_spot "
        "WHERE status=1 ORDER BY district ASC"
    )
    region_rows = fetch_all(
        "SELECT DISTINCT province, city FROM scenic_spot "
        "WHERE status=1 AND province<>'' ORDER BY province ASC, city ASC"
    )
    provinces: list[str] = []
    cities: list[str] = []
    regions: list[dict] = []
    for row in region_rows:
        province = row["province"]
        city = row["city"]
        if province not in provinces:
            provinces.append(province)
            regions.append({"province": province, "cities": []})
        if city:
            cities.append(city)
            regions[-1]["cities"].append(city)
    return {
        "categories": [row["category"] for row in categories],
        "districts": [row["district"] for row in districts],
        "provinces": provinces,
        "cities": list(dict.fromkeys(cities)),
        "regions": regions,
    }


def _spot_values(data: dict) -> tuple:
    """把已校验的接口字段按 INSERT/UPDATE 列顺序排好。"""
    return (
        data["name"],
        data["category"],
        data["province"],
        data["city"],
        data["district"],
        data["lng"],
        data["lat"],
        data["address"],
        data["open_time"],
        data["ticket"],
        data["image"],
        data["summary"],
        data["description"],
        data.get("tags", ""),
        data["status"],
        data["is_recommend"],
        data["is_banner"],
        data["sort_order"],
    )


def create_spot(data: dict) -> int:
    """新增景点；name 的 UNIQUE 冲突转 409，不把 1062 变成 500。"""
    try:
        return insert(
            """INSERT INTO scenic_spot
               (name, category, province, city, district, lng, lat, address,
                open_time, ticket, image, summary, description, tags, status,
                is_recommend, is_banner, sort_order)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            _spot_values(data),
        )
    except pymysql.err.IntegrityError as exc:
        if exc.args and exc.args[0] == 1062:
            raise BizError(409, "景点名称已存在") from exc
        raise


def update_spot(spot_id: int, data: dict) -> None:
    """整条更新景点；不存在 404，重名 409。"""
    if not fetch_one("SELECT id FROM scenic_spot WHERE id=%s", (spot_id,)):
        raise BizError(404, "景点不存在")
    try:
        execute(
            """UPDATE scenic_spot SET
               name=%s, category=%s, province=%s, city=%s, district=%s, lng=%s,
               lat=%s, address=%s, open_time=%s, ticket=%s, image=%s,
               summary=%s, description=%s, tags=%s, status=%s, is_recommend=%s,
               is_banner=%s, sort_order=%s
               WHERE id=%s""",
            (*_spot_values(data), spot_id),
        )
    except pymysql.err.IntegrityError as exc:
        if exc.args and exc.args[0] == 1062:
            raise BizError(409, "景点名称已存在") from exc
        raise


def delete_spot(spot_id: int) -> None:
    """删除景点；有讲解词/收藏/打卡/问答记录时返回 409 与各项计数。"""
    if not fetch_one("SELECT id FROM scenic_spot WHERE id=%s", (spot_id,)):
        raise BizError(404, "景点不存在")
    table_map = (
        ("guides", "guide_text"),
        ("favorites", "favorite"),
        ("checkins", "checkin"),
        ("chats", "chat_log"),
    )
    counts = {
        key: int(
            fetch_value(
                f"SELECT COUNT(*) FROM {table} WHERE spot_id=%s",
                (spot_id,),
                default=0,
            )
        )
        for key, table in table_map
    }
    if sum(counts.values()) > 0:
        detail = "、".join(f"{label} {counts[key]}" for key, label in table_map if counts[key])
        raise BizError(
            409,
            f"景点存在关联数据，请先清理后再删除（{detail}）",
            data=counts,
        )
    execute("DELETE FROM scenic_spot WHERE id=%s", (spot_id,))


def set_status(spot_id: int, status: int) -> None:
    """上下架；不存在 404。"""
    if not fetch_one("SELECT id FROM scenic_spot WHERE id=%s", (spot_id,)):
        raise BizError(404, "景点不存在")
    execute("UPDATE scenic_spot SET status=%s WHERE id=%s", (status, spot_id))


def set_sort_order(spot_id: int, sort_order: int) -> None:
    """修改排序值；不存在 404。"""
    if not fetch_one("SELECT id FROM scenic_spot WHERE id=%s", (spot_id,)):
        raise BizError(404, "景点不存在")
    execute("UPDATE scenic_spot SET sort_order=%s WHERE id=%s", (sort_order, spot_id))


def list_banners(limit: int = 8) -> list[dict]:
    """首页轮播：优先启用 is_banner 的上架景点，不足 5 个时用推荐景点补齐。"""
    limit = max(1, min(int(limit), 10))
    rows = fetch_all(
        "SELECT * FROM scenic_spot WHERE status=1 AND is_banner=1 "
        "ORDER BY sort_order ASC, id ASC LIMIT %s",
        (limit,),
    )
    banners = [_row(row) for row in rows]
    if len(banners) < 5:
        seen = {item["id"] for item in banners}
        fallback = fetch_all(
            "SELECT * FROM scenic_spot WHERE status=1 AND is_recommend=1 "
            "ORDER BY sort_order ASC, id ASC LIMIT %s",
            (limit + len(seen),),
        )
        for row in fallback:
            if len(banners) >= 5:
                break
            if row["id"] not in seen:
                banners.append(_row(row))
                seen.add(row["id"])
    return banners
