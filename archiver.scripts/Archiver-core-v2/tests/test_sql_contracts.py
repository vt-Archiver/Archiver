from __future__ import annotations

import sqlite3
from pathlib import Path

from archiver_core.index.schema import read_index_schema_sql
from archiver_core.schema.chat import read_chat_schema_sql


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    return {row[0] for row in rows}


def _index_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
    ).fetchall()
    return {row[0] for row in rows}


def test_chat_sql_applies_to_in_memory_sqlite() -> None:
    conn = sqlite3.connect(":memory:")
    conn.executescript(read_chat_schema_sql())
    assert {"schema_meta", "messages"}.issubset(_table_names(conn))
    assert {"idx_messages_message_id", "idx_messages_occurred_at"}.issubset(
        _index_names(conn)
    )


def test_index_sql_applies_to_in_memory_sqlite() -> None:
    conn = sqlite3.connect(":memory:")
    conn.executescript(read_index_schema_sql())
    assert {
        "schema_meta",
        "media_items",
        "artifacts",
        "media_tags",
        "legacy_aliases",
        "chat_stats",
        "ingest_runs",
        "ingest_run_items",
    }.issubset(_table_names(conn))
    assert {
        "idx_media_items_platform_kind_published",
        "idx_media_items_archived_at",
        "idx_artifacts_media_kind",
        "idx_legacy_aliases_value",
        "idx_chat_stats_count",
    }.issubset(_index_names(conn))


def test_sql_contract_files_match_repo_sql_directory() -> None:
    root = Path(__file__).resolve().parents[1]
    assert read_chat_schema_sql().replace("\r\n", "\n").strip() == (root / "sql" / "001_chat.sql").read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    assert read_index_schema_sql().replace("\r\n", "\n").strip() == (root / "sql" / "001_init_index.sql").read_text(encoding="utf-8").replace("\r\n", "\n").strip()
