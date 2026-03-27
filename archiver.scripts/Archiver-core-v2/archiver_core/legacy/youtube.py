from __future__ import annotations

from pathlib import Path

from ..config import StreamerContext
from ..ids import normalize_legacy_source_id
from ..models import ArtifactInput
from .common import (
    collect_artifacts,
    collect_thumbnail_artifacts,
    detect_thumbnail_relative_path,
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


def _normalize_visibility(value: object) -> str:
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"public", "unlisted", "private"}:
            return lowered
    return "unknown"


def read_youtube_vod(context: StreamerContext, folder: Path):
    metadata = read_json_dict(folder / "metadata.yt-vod.json")
    raw_vod_id = str(metadata.get("vod_id") or folder.name)
    source_id = normalize_legacy_source_id("youtube", raw_vod_id)
    title = metadata.get("title") or folder.name
    description = metadata.get("description")
    if not description and (folder / "description.yt-vod.txt").is_file():
        description = (folder / "description.yt-vod.txt").read_text(encoding="utf-8")
    thumbnail_relpath = detect_thumbnail_relative_path(folder, metadata.get("thumbnail_filename"))
    chat_relpath = "chat.yt-vod.sqlite" if (folder / "chat.yt-vod.sqlite").is_file() else None

    artifacts = collect_artifacts(
        folder,
        [
            ArtifactInput("source_video", "source_video", "vod.mp4", role="primary"),
            ArtifactInput("description_text", "description_text", "description.yt-vod.txt", role="primary"),
            ArtifactInput("chat_sqlite", "chat_sqlite", "chat.yt-vod.sqlite", role="primary"),
        ],
    )
    artifacts = [artifact for artifact in artifacts if (folder / artifact.relative_path).exists()]
    artifacts.extend(collect_thumbnail_artifacts(folder, thumbnail_relpath))

    return make_legacy_bundle(
        context=context,
        folder=folder,
        platform="youtube",
        kind="video",
        source_id=source_id,
        title=title,
        description=description,
        language=metadata.get("language"),
        published_at=metadata.get("published_at") or metadata.get("created_at"),
        started_at=metadata.get("start_time") or metadata.get("created_at"),
        ended_at=metadata.get("end_time"),
        archived_at=infer_archived_at(folder, metadata.get("downloaded_at")),
        duration_seconds=_safe_int(metadata.get("duration")),
        source_url=metadata.get("url"),
        canonical_url=metadata.get("url"),
        visibility=_normalize_visibility(metadata.get("availability")),
        ingest_status="indexed_legacy",
        has_chat=chat_relpath is not None,
        has_hls=False,
        main_thumbnail_relpath=thumbnail_relpath,
        primary_playback_relpath="vod.mp4" if (folder / "vod.mp4").is_file() else None,
        chat_relpath=chat_relpath,
        events_relpath=None,
        legacy_contract="youtube_v1_metadata_yt_vod_json",
        tags=list(metadata.get("tags") or []),
        artifacts=artifacts,
        aliases=make_folder_aliases(
            folder.name,
            source_id,
            raw_vod_id=raw_vod_id,
            raw_stream_id=None,
            website_media_id=raw_vod_id,
        ),
        chat_stats=read_chat_stats_sqlite(
            folder / "chat.yt-vod.sqlite",
            occurred_column="message_sent_absolute",
            user_columns=("user_id", "user_name"),
        ),
    )
