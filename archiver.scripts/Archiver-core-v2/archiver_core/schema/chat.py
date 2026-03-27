from __future__ import annotations

from pathlib import Path

from .shared import CHAT_SCHEMA_VERSION


CHAT_SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "001_chat.sql"


def read_chat_schema_sql() -> str:
    return CHAT_SQL_PATH.read_text(encoding="utf-8")


__all__ = ["CHAT_SCHEMA_VERSION", "CHAT_SQL_PATH", "read_chat_schema_sql"]
