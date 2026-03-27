from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from ..config import StreamerContext
from ..ids import normalize_legacy_source_id
from ..models import ArtifactInput
from ..timeutil import normalize_timestamp
from .common import (
    collect_artifacts,
    collect_thumbnail_artifacts,
    detect_playback_relative_path,
    detect_thumbnail_relative_path,
    find_existing_relative_path,
    infer_archived_at,
    make_folder_aliases,
    make_legacy_bundle,
    read_chat_stats_sqlite,
    read_json_dict,
)


def _safe_int(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _preferred_thumbnail_filename(metadata: dict) -> str | None:
    filename = metadata.get("thumbnail_filename")
    if isinstance(filename, str) and filename.strip():
        return filename.strip()
    thumbnail_url = metadata.get("thumbnail_url")
    if isinstance(thumbnail_url, str) and thumbnail_url.strip():
        basename = os.path.basename(thumbnail_url)
        return basename or None
    return None


def _read_live_events(events_db_path: Path) -> list[dict[str, object]]:
    if not events_db_path.is_file():
        return []
    rows: list[dict[str, object]] = []
    connection = sqlite3.connect(events_db_path)
    try:
        for elapsed_sec, viewer_count in connection.execute(
            "SELECT elapsed_sec, viewer_count FROM viewer_events ORDER BY elapsed_sec, id"
        ):
            rows.append(
                {
                    "event_type": "viewer_count_sample",
                    "elapsed_seconds": float(elapsed_sec or 0),
                    "viewer_count": int(viewer_count or 0),
                }
            )
        for elapsed_sec, game_name in connection.execute(
            "SELECT elapsed_sec, game_name FROM chapter_events ORDER BY elapsed_sec, id"
        ):
            rows.append(
                {
                    "event_type": "chapter_change",
                    "elapsed_seconds": float(elapsed_sec or 0),
                    "game_name": game_name,
                }
            )
    finally:
        connection.close()
    rows.sort(key=lambda item: (float(item.get("elapsed_seconds", 0)), str(item.get("event_type"))))
    return rows


def read_twitch_rich_vod(context: StreamerContext, folder: Path):
    metadata = read_json_dict(folder / "metadata.vod.json")
    raw_vod_id = str(metadata.get("vod_id") or metadata.get("stream_id") or folder.name)
    raw_stream_id = metadata.get("stream_id")
    source_id = normalize_legacy_source_id("twitch", raw_vod_id)
    title = metadata.get("title") or folder.name
    preferred_thumbnail = _preferred_thumbnail_filename(metadata)
    thumbnail_relpath = detect_thumbnail_relative_path(folder, preferred_thumbnail)
    playback_relpath = detect_playback_relative_path(folder)
    chat_relpath = find_existing_relative_path(folder, ("chat.vod.sqlite",))
    events_relpath = find_existing_relative_path(folder, ("events.vod.json",))

    artifacts = collect_artifacts(
        folder,
        [
            ArtifactInput("source_video", "source_video", "hls/vod.mp4", role="primary"),
            ArtifactInput("hls_playlist", "hls_playlist", "hls/vod.m3u8", role="playback"),
            ArtifactInput("chat_sqlite", "chat_sqlite", "chat.vod.sqlite", role="primary"),
            ArtifactInput("events_json", "events_json", "events.vod.json", role="primary"),
        ],
    )
    artifacts = [artifact for artifact in artifacts if (folder / artifact.relative_path).exists()]
    artifacts.extend(collect_thumbnail_artifacts(folder, thumbnail_relpath))

    return make_legacy_bundle(
        context=context,
        folder=folder,
        platform="twitch",
        kind="vod",
        source_id=source_id,
        title=title,
        description=metadata.get("description"),
        language=metadata.get("language"),
        published_at=metadata.get("published_at") or metadata.get("created_at"),
        started_at=metadata.get("start_time") or metadata.get("created_at"),
        ended_at=metadata.get("end_time"),
        archived_at=infer_archived_at(folder, metadata.get("downloaded_at")),
        duration_seconds=_safe_int(metadata.get("duration") or metadata.get("twitch_duration")),
        source_url=metadata.get("url"),
        canonical_url=metadata.get("url"),
        visibility="unknown",
        ingest_status="indexed_legacy",
        has_chat=chat_relpath is not None,
        has_hls=playback_relpath is not None and playback_relpath.endswith(".m3u8"),
        main_thumbnail_relpath=thumbnail_relpath,
        primary_playback_relpath=playback_relpath,
        chat_relpath=chat_relpath,
        events_relpath=events_relpath,
        legacy_contract="twitch_rich_vod_metadata_vod_json",
        tags=list(metadata.get("tags") or []),
        artifacts=artifacts,
        aliases=make_folder_aliases(
            folder.name,
            source_id,
            raw_vod_id=raw_vod_id,
            raw_stream_id=str(raw_stream_id) if raw_stream_id else None,
            website_media_id=str(metadata.get("vod_id") or metadata.get("stream_id") or folder.name),
        ),
        chat_stats=read_chat_stats_sqlite(
            folder / "chat.vod.sqlite",
            occurred_column="message_sent_absolute",
            user_columns=("user_id", "user_name"),
        ),
    )


def read_twitch_livestream_vod(context: StreamerContext, folder: Path):
    metadata = read_json_dict(folder / "metadata.json")
    raw_stream_id = metadata.get("stream_id")
    raw_vod_id = metadata.get("vod_id")
    source_raw = str(raw_stream_id or raw_vod_id or folder.name)
    source_id = normalize_legacy_source_id("twitch", source_raw)
    title = metadata.get("title") or folder.name
    thumbnail_relpath = detect_thumbnail_relative_path(folder, _preferred_thumbnail_filename(metadata))
    playback_relpath = detect_playback_relative_path(folder)

    candidate_artifacts = [
        ArtifactInput("source_video", "source_video", "videos/vod.mp4", role="primary"),
        ArtifactInput("root_source_video", "source_video", "vod.mp4", role="primary"),
        ArtifactInput("thumbnail_main", "thumbnail_main", thumbnail_relpath or "thumbnails/thumbnail_main.jpg", role="primary"),
    ]
    artifacts = collect_artifacts(folder, candidate_artifacts)
    artifacts = [artifact for artifact in artifacts if (folder / artifact.relative_path).exists()]
    artifacts.extend(collect_thumbnail_artifacts(folder, thumbnail_relpath))

    return make_legacy_bundle(
        context=context,
        folder=folder,
        platform="twitch",
        kind="livestream",
        source_id=source_id,
        title=title,
        description=metadata.get("description"),
        language=metadata.get("language"),
        published_at=metadata.get("published_at") or metadata.get("created_at"),
        started_at=metadata.get("start_time") or metadata.get("created_at"),
        ended_at=metadata.get("end_time"),
        archived_at=infer_archived_at(folder, metadata.get("downloaded_at")),
        duration_seconds=_safe_int(metadata.get("duration") or metadata.get("twitch_duration")),
        source_url=metadata.get("url"),
        canonical_url=metadata.get("url"),
        visibility="unknown",
        ingest_status="indexed_legacy",
        has_chat=False,
        has_hls=playback_relpath is not None and playback_relpath.endswith(".m3u8"),
        main_thumbnail_relpath=thumbnail_relpath,
        primary_playback_relpath=playback_relpath,
        chat_relpath=None,
        events_relpath=None,
        legacy_contract="twitch_livestream_title_first_metadata_json",
        tags=list(metadata.get("tags") or []),
        artifacts=artifacts,
        aliases=make_folder_aliases(
            folder.name,
            source_id,
            raw_vod_id=str(raw_vod_id) if raw_vod_id else None,
            raw_stream_id=str(raw_stream_id) if raw_stream_id else None,
            website_media_id=str(raw_stream_id or raw_vod_id or folder.name),
        ),
    )


def read_twitch_live_session(context: StreamerContext, folder: Path):
    metadata = read_json_dict(folder / "metadata.json")
    raw_stream_id = metadata.get("stream_id")
    raw_vod_id = metadata.get("vod_id")
    source_raw = str(raw_stream_id or raw_vod_id or folder.name)
    source_id = normalize_legacy_source_id("twitch", source_raw)
    title = metadata.get("title") or folder.name
    playback_relpath = detect_playback_relative_path(folder)
    chat_log_relpath = find_existing_relative_path(folder, ("chat.live.log",))
    events_db_relpath = find_existing_relative_path(folder, ("events.sqlite",))

    artifacts = collect_artifacts(
        folder,
        [
            ArtifactInput("live_capture", "source_video", "videos/live.mp4", role="primary"),
            ArtifactInput("legacy_chat_log", "raw_capture", "chat.live.log", role="chat_log"),
            ArtifactInput("legacy_events_db", "raw_capture", "events.sqlite", role="legacy_events_db"),
        ],
    )
    artifacts = [artifact for artifact in artifacts if (folder / artifact.relative_path).exists()]

    ingest_status = "indexed_legacy" if playback_relpath is not None else "partial"

    return make_legacy_bundle(
        context=context,
        folder=folder,
        platform="twitch",
        kind="livestream",
        source_id=source_id,
        title=title,
        description=metadata.get("description"),
        language=metadata.get("language"),
        published_at=metadata.get("published_at") or metadata.get("created_at"),
        started_at=metadata.get("start_time") or metadata.get("created_at"),
        ended_at=metadata.get("end_time"),
        archived_at=infer_archived_at(folder, metadata.get("downloaded_at")),
        duration_seconds=_safe_int(metadata.get("duration") or metadata.get("twitch_duration")),
        source_url=metadata.get("url"),
        canonical_url=metadata.get("url"),
        visibility="unknown",
        ingest_status=ingest_status,
        has_chat=chat_log_relpath is not None,
        has_hls=False,
        main_thumbnail_relpath=None,
        primary_playback_relpath=playback_relpath,
        chat_relpath=None,
        events_relpath=None,
        legacy_contract="twitch_live_session_metadata_json",
        tags=list(metadata.get("tags") or []),
        artifacts=artifacts,
        aliases=make_folder_aliases(
            folder.name,
            source_id,
            raw_vod_id=str(raw_vod_id) if raw_vod_id else None,
            raw_stream_id=str(raw_stream_id) if raw_stream_id else None,
            website_media_id=str(raw_stream_id or raw_vod_id or folder.name),
        ),
        events=_read_live_events(folder / "events.sqlite"),
    )


def read_twitch_old_chat_vod(context: StreamerContext, folder: Path):
    metadata = read_json_dict(folder / "metadata.json")
    raw_vod_id = str(metadata.get("vod_id") or metadata.get("stream_id") or folder.name)
    raw_stream_id = metadata.get("stream_id")
    source_id = normalize_legacy_source_id("twitch", raw_vod_id)
    title = metadata.get("title") or folder.name
    thumbnail_relpath = detect_thumbnail_relative_path(folder, _preferred_thumbnail_filename(metadata))
    playback_relpath = detect_playback_relative_path(folder)
    chat_log_relpath = find_existing_relative_path(folder, ("chat.vod.log", "chat.log"))
    incomplete_marker_relpath = find_existing_relative_path(folder, ("videos/vod.mp4.part", "videos/vod.mp4.ytdl"))

    artifacts = collect_artifacts(
        folder,
        [
            ArtifactInput("source_video", "source_video", "videos/vod.mp4", role="primary"),
            ArtifactInput("fallback_source_video", "source_video", "videos/live.mp4", role="primary"),
            ArtifactInput("legacy_chat_log", "raw_capture", "chat.vod.log", role="chat_log"),
            ArtifactInput("legacy_chat_log_alt", "raw_capture", "chat.log", role="chat_log"),
            ArtifactInput("legacy_incomplete_part", "raw_capture", "videos/vod.mp4.part", role="incomplete_marker"),
            ArtifactInput("legacy_incomplete_ytdl", "raw_capture", "videos/vod.mp4.ytdl", role="incomplete_marker"),
        ],
    )
    artifacts = [artifact for artifact in artifacts if (folder / artifact.relative_path).exists()]
    artifacts.extend(collect_thumbnail_artifacts(folder, thumbnail_relpath))

    ingest_status = "partial" if incomplete_marker_relpath is not None else "indexed_legacy"

    return make_legacy_bundle(
        context=context,
        folder=folder,
        platform="twitch",
        kind="vod",
        source_id=source_id,
        title=title,
        description=metadata.get("description"),
        language=metadata.get("language"),
        published_at=metadata.get("published_at") or metadata.get("created_at"),
        started_at=metadata.get("start_time") or metadata.get("created_at"),
        ended_at=metadata.get("end_time"),
        archived_at=infer_archived_at(folder, metadata.get("downloaded_at")),
        duration_seconds=_safe_int(metadata.get("duration") or metadata.get("twitch_duration")),
        source_url=metadata.get("url"),
        canonical_url=metadata.get("url"),
        visibility="unknown",
        ingest_status=ingest_status,
        has_chat=chat_log_relpath is not None,
        has_hls=playback_relpath is not None and playback_relpath.endswith(".m3u8"),
        main_thumbnail_relpath=thumbnail_relpath,
        primary_playback_relpath=playback_relpath,
        chat_relpath=None,
        events_relpath=None,
        legacy_contract="twitch_old_chat_vod_metadata_json",
        tags=list(metadata.get("tags") or []),
        artifacts=artifacts,
        aliases=make_folder_aliases(
            folder.name,
            source_id,
            raw_vod_id=raw_vod_id,
            raw_stream_id=str(raw_stream_id) if raw_stream_id else None,
            website_media_id=None,
        ),
    )


def read_twitch_minimal_vod(context: StreamerContext, folder: Path):
    metadata = read_json_dict(folder / "metadata.json")
    raw_vod_id = str(metadata.get("vod_id") or metadata.get("stream_id") or folder.name)
    raw_stream_id = metadata.get("stream_id")
    source_id = normalize_legacy_source_id("twitch", raw_vod_id)
    title = metadata.get("title") or folder.name
    playback_relpath = detect_playback_relative_path(folder)

    artifacts = collect_artifacts(
        folder,
        [
            ArtifactInput("source_video", "source_video", "videos/vod.mp4", role="primary"),
            ArtifactInput("root_source_video", "source_video", "vod.mp4", role="primary"),
        ],
    )
    artifacts = [artifact for artifact in artifacts if (folder / artifact.relative_path).exists()]

    return make_legacy_bundle(
        context=context,
        folder=folder,
        platform="twitch",
        kind="vod",
        source_id=source_id,
        title=title,
        description=metadata.get("description"),
        language=metadata.get("language"),
        published_at=metadata.get("published_at") or metadata.get("created_at"),
        started_at=metadata.get("start_time") or metadata.get("created_at"),
        ended_at=metadata.get("end_time"),
        archived_at=infer_archived_at(folder, metadata.get("downloaded_at")),
        duration_seconds=_safe_int(metadata.get("duration") or metadata.get("twitch_duration")),
        source_url=metadata.get("url"),
        canonical_url=metadata.get("url"),
        visibility="unknown",
        ingest_status="indexed_legacy",
        has_chat=False,
        has_hls=playback_relpath is not None and playback_relpath.endswith(".m3u8"),
        main_thumbnail_relpath=None,
        primary_playback_relpath=playback_relpath,
        chat_relpath=None,
        events_relpath=None,
        legacy_contract="twitch_minimal_vod_metadata_json",
        tags=list(metadata.get("tags") or []),
        artifacts=artifacts,
        aliases=make_folder_aliases(
            folder.name,
            source_id,
            raw_vod_id=raw_vod_id,
            raw_stream_id=str(raw_stream_id) if raw_stream_id else None,
            website_media_id=raw_vod_id,
        ),
    )
