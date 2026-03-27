from __future__ import annotations

from pathlib import Path
from typing import Iterable

from ..models import AliasRecord, ArtifactRecord, MediaBundle
from ..schema.shared import INDEX_SCHEMA_VERSION
from ..sqliteio import connect_sqlite, transaction
from ..timeutil import utc_now_z
from .schema import read_index_schema_sql


def _path_base_for_streamer(streamer_root: Path) -> str:
    return f"persons/{streamer_root.name.casefold()}/"


def _upsert_schema_meta(connection, values: dict[str, str]) -> None:
    connection.executemany(
        """
        INSERT INTO schema_meta(key, value)
        VALUES(?, ?)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value
        """,
        list(values.items()),
    )


def _legacy_alias_schema_columns(connection) -> set[str]:
    rows = connection.execute("PRAGMA table_info(legacy_aliases)").fetchall()
    return {row["name"] for row in rows}


def _migrate_legacy_aliases_schema(connection) -> None:
    columns = _legacy_alias_schema_columns(connection)
    if not columns or {"platform", "kind"} <= columns:
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_legacy_aliases_lookup
            ON legacy_aliases(platform, kind, alias_kind, alias_value)
            """
        )
        return

    connection.execute("DROP TABLE IF EXISTS legacy_aliases__new")
    connection.execute(
        """
        CREATE TABLE legacy_aliases__new (
            alias_id INTEGER PRIMARY KEY AUTOINCREMENT,
            media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,
            platform TEXT NOT NULL CHECK (platform IN ('twitch', 'youtube')),
            kind TEXT NOT NULL CHECK (kind IN ('vod', 'livestream', 'clip', 'video', 'short')),
            alias_kind TEXT NOT NULL,
            alias_value TEXT NOT NULL,
            UNIQUE (platform, kind, alias_kind, alias_value)
        )
        """
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO legacy_aliases__new(media_key, platform, kind, alias_kind, alias_value)
        SELECT a.media_key, m.platform, m.kind, a.alias_kind, a.alias_value
        FROM legacy_aliases a
        JOIN media_items m ON m.media_key = a.media_key
        """
    )
    connection.execute("DROP TABLE legacy_aliases")
    connection.execute("ALTER TABLE legacy_aliases__new RENAME TO legacy_aliases")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_legacy_aliases_value ON legacy_aliases(alias_value)"
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_legacy_aliases_lookup
        ON legacy_aliases(platform, kind, alias_kind, alias_value)
        """
    )


def open_index(streamer_root: str | Path):
    streamer_root_path = Path(streamer_root)
    index_db_path = streamer_root_path / "person" / "index.sqlite"
    connection = connect_sqlite(index_db_path)
    connection.executescript(read_index_schema_sql())
    _migrate_legacy_aliases_schema(connection)

    created_at = connection.execute(
        "SELECT value FROM schema_meta WHERE key='created_at'"
    ).fetchone()
    _upsert_schema_meta(
        connection,
        {
            "index_schema_version": str(INDEX_SCHEMA_VERSION),
            "created_at": created_at[0] if created_at else utc_now_z(),
            "streamer_slug": streamer_root_path.name.casefold(),
            "path_base": _path_base_for_streamer(streamer_root_path),
        },
    )
    connection.commit()
    return connection


def _artifact_relpath(folder_relpath: str, artifact: ArtifactRecord) -> str:
    return f"{folder_relpath}/{artifact.relative_path}"


def _replace_child_rows(connection, table: str, media_key: str) -> None:
    connection.execute(f"DELETE FROM {table} WHERE media_key = ?", (media_key,))


def _insert_artifacts(connection, bundle: MediaBundle) -> None:
    rows = [
        (
            bundle.media_key,
            artifact.artifact_key,
            artifact.artifact_kind,
            _artifact_relpath(bundle.folder_relpath, artifact),
            artifact.basename,
            artifact.mime_type,
            artifact.byte_size,
            artifact.sha256,
            artifact.width,
            artifact.height,
            artifact.duration_seconds,
            artifact.sort_order,
            artifact.created_at,
            bundle.updated_at,
        )
        for artifact in bundle.artifacts
    ]
    if rows:
        connection.executemany(
            """
            INSERT INTO artifacts(
                media_key,
                artifact_key,
                artifact_kind,
                relpath,
                basename,
                mime_type,
                byte_size,
                sha256,
                width,
                height,
                duration_seconds,
                sort_order,
                created_at,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )


def _insert_tags(connection, bundle: MediaBundle) -> None:
    rows = [(bundle.media_key, tag) for tag in bundle.tags]
    if rows:
        connection.executemany(
            "INSERT INTO media_tags(media_key, tag) VALUES(?, ?)",
            rows,
        )


def _insert_aliases(connection, media_key: str, aliases: Iterable[AliasRecord]) -> None:
    media_row = connection.execute(
        "SELECT platform, kind FROM media_items WHERE media_key = ?",
        (media_key,),
    ).fetchone()
    if media_row is None:
        raise ValueError(f"Cannot insert aliases before media item exists: {media_key}")
    rows = [
        (
            media_key,
            media_row["platform"],
            media_row["kind"],
            alias.alias_kind,
            alias.alias_value,
        )
        for alias in aliases
    ]
    if rows:
        connection.executemany(
            """
            INSERT INTO legacy_aliases(media_key, platform, kind, alias_kind, alias_value)
            VALUES(?, ?, ?, ?, ?)
            """,
            rows,
        )


def _upsert_chat_stats(connection, bundle: MediaBundle) -> None:
    if bundle.chat_stats is None:
        return
    connection.execute(
        """
        INSERT INTO chat_stats(
            media_key,
            message_count,
            first_message_at,
            last_message_at,
            unique_author_count,
            indexed_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(media_key) DO UPDATE SET
            message_count=excluded.message_count,
            first_message_at=excluded.first_message_at,
            last_message_at=excluded.last_message_at,
            unique_author_count=excluded.unique_author_count,
            indexed_at=excluded.indexed_at
        """,
        (
            bundle.media_key,
            bundle.chat_stats.message_count,
            bundle.chat_stats.first_message_at,
            bundle.chat_stats.last_message_at,
            bundle.chat_stats.unique_author_count,
            bundle.chat_stats.indexed_at,
        ),
    )


def upsert_media_bundle(connection, bundle: MediaBundle) -> None:
    with transaction(connection):
        connection.execute(
            """
            INSERT INTO media_items(
                media_key,
                streamer_slug,
                streamer_display_name,
                platform,
                kind,
                source_id,
                source_url,
                canonical_url,
                folder_relpath,
                folder_name,
                manifest_relpath,
                title,
                title_slug,
                description,
                language,
                published_at,
                started_at,
                ended_at,
                archived_at,
                folder_timestamp,
                duration_seconds,
                visibility,
                ingest_status,
                has_chat,
                has_hls,
                main_thumbnail_relpath,
                primary_playback_relpath,
                chat_relpath,
                events_relpath,
                record_origin,
                is_legacy,
                legacy_contract,
                created_at,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(media_key) DO UPDATE SET
                streamer_slug=excluded.streamer_slug,
                streamer_display_name=excluded.streamer_display_name,
                platform=excluded.platform,
                kind=excluded.kind,
                source_id=excluded.source_id,
                source_url=excluded.source_url,
                canonical_url=excluded.canonical_url,
                folder_relpath=excluded.folder_relpath,
                folder_name=excluded.folder_name,
                manifest_relpath=excluded.manifest_relpath,
                title=excluded.title,
                title_slug=excluded.title_slug,
                description=excluded.description,
                language=excluded.language,
                published_at=excluded.published_at,
                started_at=excluded.started_at,
                ended_at=excluded.ended_at,
                archived_at=excluded.archived_at,
                folder_timestamp=excluded.folder_timestamp,
                duration_seconds=excluded.duration_seconds,
                visibility=excluded.visibility,
                ingest_status=excluded.ingest_status,
                has_chat=excluded.has_chat,
                has_hls=excluded.has_hls,
                main_thumbnail_relpath=excluded.main_thumbnail_relpath,
                primary_playback_relpath=excluded.primary_playback_relpath,
                chat_relpath=excluded.chat_relpath,
                events_relpath=excluded.events_relpath,
                record_origin=excluded.record_origin,
                is_legacy=excluded.is_legacy,
                legacy_contract=excluded.legacy_contract,
                created_at=excluded.created_at,
                updated_at=excluded.updated_at
            """,
            (
                bundle.media_key,
                bundle.streamer_slug,
                bundle.streamer_display_name,
                bundle.platform,
                bundle.kind,
                bundle.source_id,
                bundle.source_url,
                bundle.canonical_url,
                bundle.folder_relpath,
                bundle.folder_name,
                bundle.manifest_relpath,
                bundle.title,
                bundle.title_slug,
                bundle.description,
                bundle.language,
                bundle.published_at,
                bundle.started_at,
                bundle.ended_at,
                bundle.archived_at,
                bundle.folder_timestamp,
                bundle.duration_seconds,
                bundle.visibility,
                bundle.ingest_status,
                int(bundle.has_chat),
                int(bundle.has_hls),
                bundle.main_thumbnail_relpath,
                bundle.primary_playback_relpath,
                bundle.chat_relpath,
                bundle.events_relpath,
                bundle.record_origin,
                int(bundle.is_legacy),
                bundle.legacy_contract,
                bundle.created_at,
                bundle.updated_at,
            ),
        )

        for table in ("artifacts", "media_tags", "legacy_aliases", "chat_stats"):
            _replace_child_rows(connection, table, bundle.media_key)
        _insert_artifacts(connection, bundle)
        _insert_tags(connection, bundle)
        _insert_aliases(connection, bundle.media_key, bundle.aliases)
        _upsert_chat_stats(connection, bundle)


def delete_stale_media_items(connection, active_folder_relpaths: set[str]) -> int:
    if active_folder_relpaths:
        connection.execute(
            """
            CREATE TEMP TABLE IF NOT EXISTS active_folder_relpaths_temp(
                folder_relpath TEXT PRIMARY KEY
            )
            """
        )
        connection.execute("DELETE FROM active_folder_relpaths_temp")
        connection.executemany(
            "INSERT INTO active_folder_relpaths_temp(folder_relpath) VALUES(?)",
            ((folder_relpath,) for folder_relpath in sorted(active_folder_relpaths)),
        )
        cursor = connection.execute(
            """
            DELETE FROM media_items
            WHERE NOT EXISTS (
                SELECT 1
                FROM active_folder_relpaths_temp active
                WHERE active.folder_relpath = media_items.folder_relpath
            )
            """
        )
        connection.execute("DELETE FROM active_folder_relpaths_temp")
    else:
        cursor = connection.execute("DELETE FROM media_items")
    return cursor.rowcount
