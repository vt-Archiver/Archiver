from __future__ import annotations

import logging
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

_log = logging.getLogger(__name__)

from archiver_core.config import StreamerContext
from archiver_core.jsonio import read_json
from archiver_core.schema.shared import validate_relative_posix_path
from archiver_core.sqliteio import connect_sqlite


ALIAS_PRIORITY = [
    "legacy_website_media_id",
    "legacy_vod_id",
    "legacy_stream_id",
    "folder_name",
]

TYPE_TO_KINDS = {
    "streams": {"livestream"},
    "stream": {"livestream"},
    "vods": {"vod", "video", "short"},
    "vod": {"vod", "video", "short"},
    "videos": {"vod", "video", "short"},
    "clips": {"clip"},
    "clip": {"clip"},
    "highlights": {"clip"},
    "highlight": {"clip"},
}

KIND_TO_UI_TYPE = {
    "livestream": "stream",
    "vod": "vod",
    "video": "vod",
    "clip": "clip",
    "short": "vod",
}

SORT_CLAUSES: dict[str, str] = {
    "newest": "COALESCE(published_at, archived_at) DESC, media_key ASC",
    "oldest": "COALESCE(published_at, archived_at) ASC, media_key ASC",
    "longest": "COALESCE(duration_seconds, 0) DESC, media_key ASC",
    "shortest": "COALESCE(duration_seconds, 0) ASC, media_key ASC",
}


@dataclass(slots=True, frozen=True)
class WebsiteRuntime:
    site_root: Path
    site_config: dict[str, Any]
    streamer_context: StreamerContext
    package_root: Path


@contextmanager
def open_index(runtime: WebsiteRuntime) -> Iterator[sqlite3.Connection]:
    connection = connect_sqlite(runtime.streamer_context.index_db_path)
    try:
        yield connection
    finally:
        connection.close()


def resolve_row_by_lookup(connection: sqlite3.Connection, lookup: str) -> dict[str, Any] | None:
    if ":" in lookup:
        row = connection.execute(
            "SELECT * FROM media_items WHERE media_key = ?",
            (lookup,),
        ).fetchone()
        if row is not None:
            return dict(row)

    rows = connection.execute(
        f"""
        SELECT m.*, a.alias_kind
        FROM legacy_aliases a
        JOIN media_items m ON m.media_key = a.media_key
        WHERE a.alias_value = ?
        ORDER BY CASE a.alias_kind
            {" ".join(f"WHEN '{kind}' THEN {index}" for index, kind in enumerate(ALIAS_PRIORITY))}
            ELSE 999
        END,
        m.media_key
        LIMIT 5
        """,
        (lookup,),
    ).fetchall()
    if not rows:
        return None

    media_keys = {row["media_key"] for row in rows}
    if len(media_keys) != 1:
        return None
    return dict(rows[0])


def get_aliases(connection: sqlite3.Connection, media_key: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT alias_kind, alias_value FROM legacy_aliases WHERE media_key = ? ORDER BY alias_kind, alias_value",
        (media_key,),
    ).fetchall()
    return [dict(row) for row in rows]


def preferred_display_id(connection: sqlite3.Connection, media_key: str, source_id: str) -> str:
    aliases = get_aliases(connection, media_key)
    for alias_kind in ALIAS_PRIORITY:
        for alias in aliases:
            if alias["alias_kind"] == alias_kind:
                return alias["alias_value"]
    return source_id or media_key


def get_artifacts(connection: sqlite3.Connection, media_key: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT * FROM artifacts WHERE media_key = ? ORDER BY sort_order, artifact_kind, relpath",
        (media_key,),
    ).fetchall()
    return [dict(row) for row in rows]


def get_row_artifact_by_kind(connection: sqlite3.Connection, media_key: str, artifact_kind: str) -> dict[str, Any] | None:
    row = connection.execute(
        """
        SELECT *
        FROM artifacts
        WHERE media_key = ? AND artifact_kind = ?
        ORDER BY sort_order, relpath
        LIMIT 1
        """,
        (media_key, artifact_kind),
    ).fetchone()
    return dict(row) if row is not None else None


def manifest_extra(runtime: WebsiteRuntime, row: dict[str, Any]) -> dict[str, Any]:
    manifest_relpath = row.get("manifest_relpath")
    if not manifest_relpath:
        return {}
    try:
        safe_relpath = validate_relative_posix_path(manifest_relpath)
    except ValueError:
        return {}
    root = runtime.streamer_context.streamer_root.resolve()
    parts = PurePosixPath(safe_relpath).parts
    manifest_path = (root / Path(*parts)).resolve()
    try:
        manifest_path.relative_to(root)
    except ValueError:
        return {}
    if not manifest_path.is_file():
        return {}
    manifest = read_json(manifest_path, default={}) or {}
    return manifest.get("extra", {}) if isinstance(manifest, dict) else {}


def ui_type_for_row(row: dict[str, Any]) -> str:
    return KIND_TO_UI_TYPE.get(row["kind"], "vod")


def kinds_for_types(raw_types: list[str]) -> set[str]:
    kinds: set[str] = set()
    for raw_type in raw_types:
        kinds.update(TYPE_TO_KINDS.get(raw_type.lower(), set()))
    return kinds


def published_sort_value(row: dict[str, Any]) -> str:
    return row.get("published_at") or row.get("started_at") or row.get("archived_at") or ""


def suggestion_sort_key(current_row: dict[str, Any], candidate_row: dict[str, Any]) -> tuple[float, float, str]:
    same_platform_penalty = 0.0 if current_row["platform"] == candidate_row["platform"] else 1.0
    current_date = published_sort_value(current_row)
    candidate_date = published_sort_value(candidate_row)
    date_distance = abs(_timestamp_for_sort(current_date) - _timestamp_for_sort(candidate_date))
    title_similarity = SequenceMatcher(
        None,
        current_row.get("title", "").lower(),
        candidate_row.get("title", "").lower(),
    ).ratio()
    return (same_platform_penalty, date_distance - title_similarity, candidate_row["media_key"])



# ── FTS5 full-text search ────────────────────────────────────────────

_FTS_NON_TOKEN = re.compile(r"[^\w\s]", re.UNICODE)


def ensure_fts_index(runtime: WebsiteRuntime) -> bool:
    """(Re)build the FTS5 full-text search index.

    Returns *True* if the index was created, *False* if FTS5 is
    unavailable or the database is read-only.
    """
    try:
        with open_index(runtime) as connection:
            connection.execute("DROP TABLE IF EXISTS media_fts")
            connection.execute(
                """
                CREATE VIRTUAL TABLE media_fts USING fts5(
                    media_key UNINDEXED,
                    title,
                    description,
                    tags,
                    tokenize='unicode61'
                )
                """
            )
            connection.execute(
                """
                INSERT INTO media_fts(media_key, title, description, tags)
                SELECT
                    m.media_key,
                    m.title,
                    COALESCE(m.description, ''),
                    COALESCE(
                        (SELECT GROUP_CONCAT(t.tag, ' ')
                         FROM media_tags t
                         WHERE t.media_key = m.media_key),
                        ''
                    )
                FROM media_items m
                """
            )
            connection.commit()
            count = connection.execute("SELECT COUNT(*) FROM media_fts").fetchone()[0]
            _log.info("FTS5 index built — %d items indexed", count)
            return True
    except Exception as exc:
        _log.warning("FTS5 index unavailable: %s", exc)
        return False


def has_fts_index(connection: sqlite3.Connection) -> bool:
    """Check whether the media_fts virtual table exists."""
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='media_fts'"
    ).fetchone()
    return row is not None


def fts5_user_query(raw: str) -> str | None:
    """Convert a user search string to a safe FTS5 MATCH expression.

    Each word becomes a prefix query and all are ANDed together:
    ``"mine craft"`` → ``mine* craft*``
    """
    cleaned = _FTS_NON_TOKEN.sub(" ", raw)
    tokens = [t for t in cleaned.split() if t]
    if not tokens:
        return None
    return " ".join(f"{t}*" for t in tokens)


def get_tags_for_keys(connection: sqlite3.Connection, media_keys: list[str]) -> dict[str, list[str]]:
    """Return ``{media_key: [tag, ...]}`` for the given keys."""
    if not media_keys:
        return {}
    placeholders = ", ".join("?" for _ in media_keys)
    rows = connection.execute(
        f"SELECT media_key, tag FROM media_tags WHERE media_key IN ({placeholders}) ORDER BY tag",
        media_keys,
    ).fetchall()
    result: dict[str, list[str]] = {}
    for row in rows:
        result.setdefault(row["media_key"], []).append(row["tag"])
    return result


def ensure_stream_history_table(runtime: WebsiteRuntime) -> None:
    """Create the stream_history table if it doesn't exist."""
    with open_index(runtime) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS stream_history (
                source_id TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT 'twitch',
                title TEXT,
                started_at TEXT,
                duration_seconds INTEGER,
                source TEXT DEFAULT 'manual',
                PRIMARY KEY (platform, source_id)
            )
        """)
        connection.commit()


def upsert_stream_history(runtime: WebsiteRuntime, entries: list[dict]) -> int:
    """Insert or update stream history entries. Returns count of new entries added."""
    if not entries:
        return 0
    added = 0
    with open_index(runtime) as connection:
        for entry in entries:
            try:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO stream_history (source_id, platform, title, started_at, duration_seconds, source)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(entry.get("source_id", "")),
                        entry.get("platform", "twitch"),
                        entry.get("title"),
                        entry.get("started_at"),
                        entry.get("duration_seconds"),
                        entry.get("source", "manual"),
                    ),
                )
                added += connection.total_changes
            except Exception:
                pass
        connection.commit()
    return added


def _timestamp_for_sort(value: str) -> float:
    if not value:
        return 0.0
    try:
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        return __import__("datetime").datetime.fromisoformat(value).timestamp()
    except ValueError:
        return 0.0
