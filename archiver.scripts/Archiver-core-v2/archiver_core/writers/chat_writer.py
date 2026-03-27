from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from ..schema.chat import CHAT_SCHEMA_VERSION, read_chat_schema_sql
from ..sqliteio import apply_sql_schema, connect_sqlite


def init_chat_db(db_path: str | Path) -> Path:
    target = Path(db_path)
    apply_sql_schema(target, read_chat_schema_sql())
    upsert_chat_schema_meta(target, {"chat_schema_version": str(CHAT_SCHEMA_VERSION)})
    return target


def upsert_chat_schema_meta(db_path: str | Path, values: Mapping[str, str]) -> None:
    connection = connect_sqlite(db_path)
    try:
        connection.executemany(
            """
            INSERT INTO schema_meta(key, value)
            VALUES(?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            list(values.items()),
        )
        connection.commit()
    finally:
        connection.close()


def insert_messages(db_path: str | Path, messages: Iterable[Mapping[str, Any]]) -> int:
    rows = [
        (
            message["sequence"],
            message.get("message_id"),
            message["occurred_at"],
            message.get("offset_seconds"),
            message.get("author_id"),
            message.get("author_login"),
            message.get("author_display_name"),
            message["body_text"],
            message.get("body_runs_json", "[]"),
            message.get("badges_json", "[]"),
            message.get("emotes_json", "[]"),
            message.get("reply_to_message_id"),
            int(bool(message.get("is_deleted", 0))),
            message.get("extra_json", "{}"),
        )
        for message in messages
    ]
    if not rows:
        return 0

    connection = connect_sqlite(db_path)
    try:
        connection.executemany(
            """
            INSERT OR REPLACE INTO messages(
                sequence,
                message_id,
                occurred_at,
                offset_seconds,
                author_id,
                author_login,
                author_display_name,
                body_text,
                body_runs_json,
                badges_json,
                emotes_json,
                reply_to_message_id,
                is_deleted,
                extra_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.commit()
    finally:
        connection.close()
    return len(rows)
