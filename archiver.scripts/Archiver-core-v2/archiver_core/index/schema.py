from __future__ import annotations

from pathlib import Path

from ..schema.shared import INDEX_SCHEMA_VERSION


INDEX_SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "001_init_index.sql"
INDEX_RECORD_ORIGINS = ("native_v2", "legacy_scan", "migrated_legacy")
INDEX_INGEST_STATUSES = (
    "complete",
    "partial",
    "failed",
    "in_progress",
    "indexed_legacy",
)


def read_index_schema_sql() -> str:
    return INDEX_SQL_PATH.read_text(encoding="utf-8")


__all__ = [
    "INDEX_SCHEMA_VERSION",
    "INDEX_SQL_PATH",
    "INDEX_RECORD_ORIGINS",
    "INDEX_INGEST_STATUSES",
    "read_index_schema_sql",
]
