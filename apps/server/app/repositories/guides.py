"""guide_text 表的查询与写入；列表带景点名，详情按 sort_order,id 排序。"""

from __future__ import annotations

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time


def _row(row: dict | None) -> dict | None:
    """数据库行 → 接口字段；保留 spot_name 便于管理端直接展示。"""
    if not row:
        return None
    return {
        "id": row["id"],
        "spot_id": row["spot_id"],
        "spot_name": row.get("spot_name"),
        "title": row["title"],
        "content": row["content"],
        "source": row["source"],
        "sort_order": row["sort_order"],
        "create_time": fmt_time(row["create_time"]),
        "update_time": fmt_time(row["update_time"]),
    }


def list_guides(
    *,
    spot_id: int | None = None,
    keyword: str = "",
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """管理端/公开端分页查询；spot_id 与 keyword 都可选。"""
    clauses: list[str] = []
    params: list = []
    if spot_id is not None:
        clauses.append("g.spot_id = %s")
        params.append(spot_id)
    if keyword:
        clauses.append("(g.title LIKE %s OR g.content LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = int(
        fetch_value(
            f"SELECT COUNT(*) FROM guide_text g {where_sql}",
            params,
            default=0,
        )
    )
    offset = (page - 1) * page_size
    rows = fetch_all(
        "SELECT g.*, s.name AS spot_name FROM guide_text g "
        "JOIN scenic_spot s ON g.spot_id = s.id "
        f"{where_sql} ORDER BY g.sort_order ASC, g.id ASC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [_row(row) for row in rows], total


def list_guides_for_spot(spot_id: int) -> list[dict]:
    """详情页用：返回某个景点的全部讲解词。"""
    rows = fetch_all(
        "SELECT g.*, s.name AS spot_name FROM guide_text g "
        "JOIN scenic_spot s ON g.spot_id = s.id "
        "WHERE g.spot_id = %s ORDER BY g.sort_order ASC, g.id ASC",
        (spot_id,),
    )
    return [_row(row) for row in rows]


def get_guide(guide_id: int) -> dict | None:
    """按 id 取讲解词；管理端更新/删除前用它判断 404。"""
    return _row(
        fetch_one(
            "SELECT g.*, s.name AS spot_name FROM guide_text g "
            "JOIN scenic_spot s ON g.spot_id = s.id WHERE g.id=%s",
            (guide_id,),
        )
    )


def create_guide(data: dict) -> int:
    """新增讲解词；调用方已确认 scenic_spot 存在。"""
    return insert(
        """INSERT INTO guide_text (spot_id, title, content, source, sort_order)
           VALUES (%s,%s,%s,%s,%s)""",
        (
            data["spot_id"],
            data["title"],
            data["content"],
            data["source"],
            data["sort_order"],
        ),
    )


def update_guide(guide_id: int, data: dict) -> None:
    """整条更新讲解词；调用方已确认记录与景点存在。"""
    execute(
        """UPDATE guide_text SET spot_id=%s, title=%s, content=%s,
           source=%s, sort_order=%s WHERE id=%s""",
        (
            data["spot_id"],
            data["title"],
            data["content"],
            data["source"],
            data["sort_order"],
            guide_id,
        ),
    )


def delete_guide(guide_id: int) -> None:
    """删除讲解词；调用方已确认记录存在。"""
    execute("DELETE FROM guide_text WHERE id=%s", (guide_id,))
