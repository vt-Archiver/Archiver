from __future__ import annotations

from pathlib import Path

from ..config import resolve_streamer_context
from ..ids import split_media_key
from ..legacy import iter_candidate_folders, read_folder_bundle
from ..logging import get_logger
from ..schema.shared import validate_relative_posix_path
from ..sqliteio import transaction
from ..timeutil import utc_now_z
from .schema import INDEX_SCHEMA_VERSION
from .upsert import delete_stale_media_items, open_index, upsert_media_bundle


log = get_logger(__name__)


REQUIRED_TABLES = {
    "schema_meta",
    "media_items",
    "artifacts",
    "media_tags",
    "legacy_aliases",
    "chat_stats",
    "ingest_runs",
    "ingest_run_items",
}


def rebuild_streamer_index(streamer_root: str | Path) -> dict[str, object]:
    root = Path(streamer_root).resolve()
    context = resolve_streamer_context(root.name, root.parent)
    connection = open_index(context.streamer_root)

    indexed_count = 0
    deleted_count = 0
    errors: list[str] = []
    active_folder_relpaths: set[str] = set()

    try:
        for folder in iter_candidate_folders(context.streamer_root):
            try:
                bundle = read_folder_bundle(context, folder)
                upsert_media_bundle(connection, bundle)
                active_folder_relpaths.add(bundle.folder_relpath)
                indexed_count += 1
            except Exception as exc:  # pragma: no cover - exercised in acceptance runs, not unit tests
                message = f"{folder}: {exc}"
                log.exception("Failed reading legacy folder: %s", folder)
                errors.append(message)

        with transaction(connection):
            if errors:
                deleted_count = 0
            else:
                deleted_count = delete_stale_media_items(connection, active_folder_relpaths)
            connection.executemany(
                """
                INSERT INTO schema_meta(key, value)
                VALUES(?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                [
                    ("index_schema_version", str(INDEX_SCHEMA_VERSION)),
                    ("updated_at", utc_now_z()),
                ],
            )
    finally:
        connection.close()

    return {
        "indexed_count": indexed_count,
        "deleted_count": deleted_count,
        "active_folder_count": len(active_folder_relpaths),
        "errors": errors,
        "index_db_path": str(context.index_db_path),
    }


def validate_streamer_index(streamer_root: str | Path) -> dict[str, object]:
    root = Path(streamer_root).resolve()
    index_db_path = root / "person" / "index.sqlite"
    issues: list[str] = []

    if not index_db_path.is_file():
        return {"valid": False, "issues": [f"Missing index DB: {index_db_path}"]}

    connection = open_index(root)
    try:
        table_rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        table_names = {row[0] for row in table_rows}
        missing_tables = REQUIRED_TABLES - table_names
        for table_name in sorted(missing_tables):
            issues.append(f"Missing required table: {table_name}")

        duplicate_alias_rows = connection.execute(
            """
            SELECT platform, kind, alias_kind, alias_value, COUNT(*) AS row_count
            FROM legacy_aliases
            GROUP BY platform, kind, alias_kind, alias_value
            HAVING COUNT(*) > 1
            """
        ).fetchall()
        for row in duplicate_alias_rows:
            issues.append(
                f"Duplicate alias collision: {row['platform']}:{row['kind']} {row['alias_kind']}={row['alias_value']} ({row['row_count']})"
            )

        media_rows = connection.execute("SELECT * FROM media_items ORDER BY media_key").fetchall()
        for row in media_rows:
            try:
                platform, kind, source_id = split_media_key(row["media_key"])
                if platform != row["platform"] or kind != row["kind"] or source_id != row["source_id"]:
                    issues.append(f"media_key mismatch for {row['media_key']}")
            except Exception as exc:
                issues.append(f"Invalid media_key {row['media_key']}: {exc}")

            for column_name in (
                "folder_relpath",
                "manifest_relpath",
                "main_thumbnail_relpath",
                "primary_playback_relpath",
                "chat_relpath",
                "events_relpath",
            ):
                value = row[column_name]
                if value is None:
                    continue
                try:
                    validate_relative_posix_path(value)
                except Exception as exc:
                    issues.append(f"{row['media_key']} invalid {column_name}: {exc}")
                    continue
                if not (root / value).exists():
                    issues.append(f"{row['media_key']} missing file for {column_name}: {value}")

            if row["record_origin"] == "native_v2" and row["manifest_relpath"] is None:
                issues.append(f"{row['media_key']} missing manifest_relpath for native_v2 record")
            if row["record_origin"] == "legacy_scan" and row["manifest_relpath"] is not None:
                issues.append(f"{row['media_key']} has manifest_relpath despite legacy_scan origin")

        artifact_rows = connection.execute("SELECT media_key, relpath FROM artifacts").fetchall()
        for row in artifact_rows:
            try:
                validate_relative_posix_path(row["relpath"])
            except Exception as exc:
                issues.append(f"{row['media_key']} invalid artifact relpath {row['relpath']}: {exc}")
                continue
            if not (root / row["relpath"]).exists():
                issues.append(f"{row['media_key']} missing artifact file: {row['relpath']}")
    finally:
        connection.close()

    return {"valid": not issues, "issues": issues}
