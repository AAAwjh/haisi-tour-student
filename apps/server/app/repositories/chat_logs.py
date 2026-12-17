"""chat_log 表的读写：AI 问答日志、管理端筛选与同会话历史。

分层位置：repository 层，只写 SQL。
依赖方向：api → repositories.chat_logs → db。
关键约束：
- 失败请求也落库（answer 可为空、error_msg 记脱敏摘要）；
- 历史只取同一 user_id + conversation_id 的成功问答，最多最近 6 轮；
- 管理端查询 LEFT JOIN 用户/景点，日志不因展示关联而丢失。
"""

from __future__ import annotations

from typing import Any

from ..db import execute, fetch_all, fetch_one, fetch_value, insert
from ..utils import fmt_time

_LOG_COLUMNS = (
    "c.id, c.user_id, c.spot_id, c.conversation_id, c.question, c.answer, "
    "c.provider, c.model, c.is_bad, c.error_msg, c.create_time, "
    "u.nickname AS user_nickname, u.device_id AS user_device_id, "
    "s.name AS spot_name"
)
_LOG_FROM = (
    "FROM chat_log c "
    "LEFT JOIN `user` u ON u.id = c.user_id "
    "LEFT JOIN scenic_spot s ON s.id = c.spot_id"
)


def _row(row: dict | None) -> dict | None:
    """数据库行 → 接口字段；device_id 原样返回，由 API 层统一脱敏。"""
    if not row:
        return None
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "nickname": row.get("user_nickname") or "",
        "device_id": row.get("user_device_id") or "",
        "spot_id": row["spot_id"],
        "spot_name": row.get("spot_name"),
        "conversation_id": row["conversation_id"],
        "question": row["question"],
        "answer": row.get("answer") or "",
        "provider": row.get("provider") or "",
        "model": row.get("model") or "",
        "is_bad": bool(row["is_bad"]),
        "error_msg": row.get("error_msg") or "",
        "create_time": fmt_time(row["create_time"]),
    }


def create_log(
    *,
    user_id: int,
    spot_id: int | None,
    conversation_id: str,
    question: str,
    answer: str,
    provider: str,
    model: str,
    is_bad: int = 0,
    error_msg: str = "",
) -> int:
    """写入一条问答记录并返回 id；字段按表长度截断，避免上游长文本导致 500。"""
    return insert(
        """
        INSERT INTO chat_log
            (user_id, spot_id, conversation_id, question, answer, provider, model, is_bad, error_msg)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        [
            user_id,
            spot_id,
            str(conversation_id or "")[:36],
            question,
            answer,
            str(provider or "")[:32],
            str(model or "")[:64],
            1 if is_bad else 0,
            str(error_msg or "")[:500],
        ],
    )


def list_logs(
    *,
    page: int,
    page_size: int,
    spot_id: int | None = None,
    is_bad: int | None = None,
    keyword: str | None = None,
) -> tuple[list[dict], int]:
    """管理端分页列表；支持景点、差评状态与问题/回答关键词筛选。"""
    clauses = ["1 = 1"]
    params: list[Any] = []
    if spot_id is not None:
        clauses.append("c.spot_id = %s")
        params.append(spot_id)
    if is_bad is not None:
        clauses.append("c.is_bad = %s")
        params.append(is_bad)
    if keyword:
        clauses.append("(c.question LIKE %s OR c.answer LIKE %s)")
        like = f"%{keyword}%"
        params.extend([like, like])
    where = " AND ".join(clauses)

    total = int(
        fetch_value(f"SELECT COUNT(*) FROM chat_log c WHERE {where}", params, default=0)
    )
    offset = (page - 1) * page_size
    rows = fetch_all(
        f"SELECT {_LOG_COLUMNS} {_LOG_FROM} WHERE {where} "
        "ORDER BY c.create_time DESC, c.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, offset],
    )
    return [row for row in (_row(item) for item in rows) if row], total


def get_log_detail(log_id: int) -> dict | None:
    """管理端详情：按 id 取日志并带用户昵称、设备号与景点名。"""
    return _row(
        fetch_one(
            f"SELECT {_LOG_COLUMNS} {_LOG_FROM} WHERE c.id = %s",
            [log_id],
        )
    )


def set_bad(log_id: int, is_bad: int) -> int:
    """标记/取消差评，返回影响行数。"""
    return execute("UPDATE chat_log SET is_bad = %s WHERE id = %s", [is_bad, log_id])


def recent_pairs(user_id: int, conversation_id: str, limit: int = 6) -> list[dict]:
    """同会话最近 limit 轮成功问答，转成上游 messages 所需的 user/assistant 对。"""
    rows = fetch_all(
        """
        SELECT question, answer
        FROM chat_log
        WHERE user_id = %s AND conversation_id = %s
          AND error_msg = '' AND answer <> ''
        ORDER BY id DESC
        LIMIT %s
        """,
        [user_id, conversation_id, limit],
    )
    messages: list[dict] = []
    for row in reversed(rows):
        messages.append({"role": "user", "content": row["question"]})
        messages.append({"role": "assistant", "content": row["answer"]})
    return messages
