from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from .library import resolve_chat_source


def _connect_chat_db(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path).resolve()
    connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def _detect_table(connection: sqlite3.Connection) -> str | None:
    rows = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    names = {row[0] for row in rows}
    lowered = {name.lower(): name for name in names}
    for candidate in ("messages", "chat_messages", "chat", "chatlog", "ChatMessages"):
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    return None


def _query_v2_messages(connection: sqlite3.Connection, table: str, after, before, limit, direction):
    order = "ASC" if direction == "asc" else "DESC"
    where = "1=1"
    params: list[Any] = []
    if after is not None:
        where = "COALESCE(offset_seconds, sequence) > ?"
        params.append(after)
    elif before is not None:
        where = "COALESCE(offset_seconds, sequence) < ?"
        params.append(before)

    rows = connection.execute(
        f"""
        SELECT sequence, message_id, occurred_at, offset_seconds,
               author_id, author_login, author_display_name, body_text
        FROM {table}
        WHERE {where}
        ORDER BY COALESCE(offset_seconds, sequence) {order}
        LIMIT ?
        """,
        (*params, limit),
    ).fetchall()
    messages = [
        {
            "id": row["message_id"] or f"seq-{row['sequence']}",
            "t": row["offset_seconds"] if row["offset_seconds"] is not None else row["sequence"],
            "abs": row["occurred_at"],
            "user": {
                "id": row["author_id"],
                "name": row["author_display_name"] or row["author_login"] or "UnknownUser",
                "logo": None,
                "color": None,
            },
            "body": row["body_text"],
        }
        for row in rows
    ]
    return messages if order == "ASC" else list(reversed(messages))


def _query_legacy_messages(connection: sqlite3.Connection, table: str, after, before, limit, direction):
    order = "ASC" if direction == "asc" else "DESC"
    where = "1=1"
    params: list[Any] = []
    if after is not None:
        where = "message_sent_offset > ?"
        params.append(after)
    elif before is not None:
        where = "message_sent_offset < ?"
        params.append(before)

    columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
    bits_column = "bits" if "bits" in columns else "donation"
    color_column = "color" if "color" in columns else "NULL"
    rows = connection.execute(
        f"""
        SELECT message_id, message_sent_absolute, message_sent_offset,
               user_name, user_id, user_logo, {color_column} AS color,
               message_body, {bits_column} AS bits
        FROM {table}
        WHERE {where}
        ORDER BY message_sent_offset {order}
        LIMIT ?
        """,
        (*params, limit),
    ).fetchall()
    messages = [
        {
            "id": row["message_id"],
            "t": row["message_sent_offset"],
            "abs": row["message_sent_absolute"],
            "user": {
                "id": row["user_id"],
                "name": row["user_name"] or "UnknownUser",
                "logo": row["user_logo"],
                "color": row["color"],
            },
            "body": row["message_body"],
            **({"bits": row["bits"]} if row["bits"] else {}),
        }
        for row in rows
    ]
    return messages if order == "ASC" else list(reversed(messages))


def query_chat(runtime, lookup: str, after, before, limit: int, direction: str) -> dict[str, Any]:
    db_path = resolve_chat_source(runtime, lookup)
    if db_path is None:
        return {"messages": [], "next_after": None, "prev_before": None, "has_more": False}

    connection = _connect_chat_db(db_path)
    try:
        table = _detect_table(connection)
        if table is None:
            return {"messages": [], "next_after": None, "prev_before": None, "has_more": False}
        if table.lower() == "messages":
            messages = _query_v2_messages(connection, table, after, before, limit, direction)
        else:
            messages = _query_legacy_messages(connection, table, after, before, limit, direction)
    finally:
        connection.close()

    return {
        "messages": messages,
        "next_after": messages[-1]["t"] if messages and direction == "asc" else None,
        "prev_before": messages[0]["t"] if messages and direction == "desc" else None,
        "has_more": len(messages) == limit,
    }
