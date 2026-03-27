from __future__ import annotations

import sqlite3
from collections import OrderedDict
from pathlib import Path
from typing import Iterable

from ..config import StreamerContext
from ..ids import build_media_key
from ..jsonio import read_json
from ..models import AliasRecord, ArtifactInput, ArtifactRecord, ChatStatsRecord, MediaBundle
from ..paths import choose_folder_timestamp, slugify_title, to_streamer_relative_path
from ..timeutil import file_mtime_z, normalize_timestamp, utc_now_z
from ..writers.artifact_writer import register_artifact


_CHAT_TABLE_CANDIDATES = ("chat", "messages", "chat_messages", "chatlog", "Chat", "ChatMessages")


def read_json_dict(path: Path) -> dict:
    return read_json(path, default={}) or {}


def add_alias(alias_map: OrderedDict[tuple[str, str], AliasRecord], alias_kind: str, alias_value: str | None) -> None:
    if not alias_value:
        return
    value = alias_value.strip()
    if not value:
        return
    key = (alias_kind, value)
    if key not in alias_map:
        alias_map[key] = AliasRecord(alias_kind=alias_kind, alias_value=value)


def make_folder_aliases(
    folder_name: str,
    _normalized_source_id: str,
    *,
    raw_vod_id: str | None = None,
    raw_stream_id: str | None = None,
    website_media_id: str | None = None,
) -> list[AliasRecord]:
    aliases: OrderedDict[tuple[str, str], AliasRecord] = OrderedDict()
    add_alias(aliases, "folder_name", folder_name)
    add_alias(aliases, "legacy_vod_id", raw_vod_id)
    add_alias(aliases, "legacy_stream_id", raw_stream_id)
    add_alias(aliases, "legacy_website_media_id", website_media_id)
    return list(aliases.values())


def infer_archived_at(folder: Path, *candidates: str | None) -> str:
    for candidate in candidates:
        normalized = normalize_timestamp(candidate)
        if normalized is not None:
            return normalized
    return file_mtime_z(folder)


def find_existing_relative_path(folder: Path, candidates: Iterable[str]) -> str | None:
    for candidate in candidates:
        if (folder / candidate).is_file():
            return candidate.replace("\\", "/")
    return None


def detect_thumbnail_relative_path(folder: Path, preferred_filename: str | None = None) -> str | None:
    thumbnail_dir = folder / "thumbnails"
    if not thumbnail_dir.is_dir():
        return None
    if preferred_filename:
        preferred = thumbnail_dir / preferred_filename
        if preferred.is_file():
            return f"thumbnails/{preferred.name}"
    for ext in ("jpg", "png", "jpeg", "webp"):
        candidate = thumbnail_dir / f"thumbnail_main.{ext}"
        if candidate.is_file():
            return f"thumbnails/{candidate.name}"
    candidates = sorted(thumbnail_dir.glob("thumbnail_*"))
    if candidates:
        return f"thumbnails/{candidates[0].name}"
    return None


def detect_playback_relative_path(folder: Path) -> str | None:
    return find_existing_relative_path(
        folder,
        (
            "hls/vod.m3u8",
            "hls/master.m3u8",
            "hls/vod_f0.m3u8",
            "hls/vod.mp4",
            "vod.mp4",
            "live.mp4",
            "videos/vod.mp4",
            "videos/live.mp4",
        ),
    )


def _detect_chat_table(connection: sqlite3.Connection) -> str | None:
    rows = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    names = {row[0] for row in rows}
    lowered = {name.lower(): name for name in names}
    for candidate in _CHAT_TABLE_CANDIDATES:
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    return None


def read_chat_stats_sqlite(
    db_path: Path,
    *,
    occurred_column: str,
    user_columns: tuple[str, ...],
) -> ChatStatsRecord | None:
    if not db_path.is_file():
        return None
    connection = sqlite3.connect(db_path)
    try:
        table = _detect_chat_table(connection)
        if table is None:
            return None
        user_expr = "COALESCE(" + ", ".join(user_columns) + ")"
        query = f"""
            SELECT
                COUNT(*) AS message_count,
                MIN({occurred_column}) AS first_message_at,
                MAX({occurred_column}) AS last_message_at,
                COUNT(DISTINCT {user_expr}) AS unique_author_count
            FROM {table}
        """
        row = connection.execute(query).fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    return ChatStatsRecord(
        message_count=int(row[0] or 0),
        first_message_at=normalize_timestamp(row[1]),
        last_message_at=normalize_timestamp(row[2]),
        unique_author_count=int(row[3] or 0),
        indexed_at=utc_now_z(),
    )


def collect_artifacts(folder: Path, inputs: Iterable[ArtifactInput]) -> list[ArtifactRecord]:
    artifacts: list[ArtifactRecord] = []
    for artifact_input in inputs:
        artifacts.append(register_artifact(folder, artifact_input))
    return artifacts


def collect_thumbnail_artifacts(folder: Path, main_relative_path: str | None) -> list[ArtifactRecord]:
    thumbnail_dir = folder / "thumbnails"
    if not thumbnail_dir.is_dir():
        return []

    artifacts: list[ArtifactRecord] = []
    for thumbnail_file in sorted(thumbnail_dir.iterdir()):
        if not thumbnail_file.is_file():
            continue
        relative_path = f"thumbnails/{thumbnail_file.name}"
        artifacts.append(
            register_artifact(
                folder,
                ArtifactInput(
                    artifact_key=f"thumbnail:{thumbnail_file.name}",
                    artifact_kind="thumbnail_main" if relative_path == main_relative_path else "thumbnail_aux",
                    relative_path=relative_path,
                    role="primary" if relative_path == main_relative_path else "auxiliary",
                ),
            )
        )
    return artifacts


def make_legacy_bundle(
    *,
    context: StreamerContext,
    folder: Path,
    platform: str,
    kind: str,
    source_id: str,
    title: str,
    description: str | None,
    language: str | None,
    published_at: str | None,
    started_at: str | None,
    ended_at: str | None,
    archived_at: str,
    duration_seconds: int | None,
    source_url: str | None,
    canonical_url: str | None,
    visibility: str,
    ingest_status: str,
    has_chat: bool,
    has_hls: bool,
    main_thumbnail_relpath: str | None,
    primary_playback_relpath: str | None,
    chat_relpath: str | None,
    events_relpath: str | None,
    legacy_contract: str,
    tags: list[str],
    artifacts: list[ArtifactRecord],
    aliases: list[AliasRecord],
    chat_stats: ChatStatsRecord | None = None,
    events: list[dict[str, object]] | None = None,
) -> MediaBundle:
    folder_relpath = to_streamer_relative_path(folder, context.streamer_root)
    normalized_archived_at = normalize_timestamp(archived_at) or infer_archived_at(folder)
    normalized_published_at = normalize_timestamp(published_at)
    normalized_started_at = normalize_timestamp(started_at)
    normalized_ended_at = normalize_timestamp(ended_at)
    folder_timestamp = choose_folder_timestamp(
        normalized_started_at,
        normalized_published_at,
        normalized_archived_at,
    )
    title_value = title or folder.name
    return MediaBundle(
        media_key=build_media_key(platform, kind, source_id),
        streamer_slug=context.streamer_slug,
        streamer_display_name=context.streamer_dir_name,
        platform=platform,
        kind=kind,
        source_id=source_id,
        source_url=source_url,
        canonical_url=canonical_url or source_url,
        folder_relpath=folder_relpath,
        folder_name=folder.name,
        manifest_relpath=None,
        title=title_value,
        title_slug=slugify_title(title_value),
        description=description,
        language=language,
        published_at=normalized_published_at,
        started_at=normalized_started_at,
        ended_at=normalized_ended_at,
        archived_at=normalized_archived_at,
        folder_timestamp=folder_timestamp,
        duration_seconds=duration_seconds,
        visibility=visibility,
        ingest_status=ingest_status,
        has_chat=has_chat,
        has_hls=has_hls,
        main_thumbnail_relpath=(
            f"{folder_relpath}/{main_thumbnail_relpath}" if main_thumbnail_relpath else None
        ),
        primary_playback_relpath=(
            f"{folder_relpath}/{primary_playback_relpath}" if primary_playback_relpath else None
        ),
        chat_relpath=(f"{folder_relpath}/{chat_relpath}" if chat_relpath else None),
        events_relpath=(f"{folder_relpath}/{events_relpath}" if events_relpath else None),
        record_origin="legacy_scan",
        is_legacy=True,
        legacy_contract=legacy_contract,
        created_at=normalized_archived_at,
        updated_at=normalized_archived_at,
        tags=tags,
        artifacts=artifacts,
        aliases=aliases,
        chat_stats=chat_stats,
        events=list(events or []),
    )
