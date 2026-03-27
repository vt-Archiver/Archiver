from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from ..aliases import build_default_aliases
from ..config import resolve_streamer_context
from ..ids import build_media_key
from ..models import ArtifactInput, MediaBundle
from ..paths import build_media_folder_name, get_platform_kind_directory, slugify_title
from ..schema.events import MediaEventsV2
from ..schema.manifest import ManifestV2
from ..timeutil import normalize_timestamp, utc_now_z
from ..writers import register_artifact, write_events, write_manifest
from ..index import open_index, upsert_media_bundle
from ..zipio import safe_extract_zip


def _event(event_id: str, event_type: str, message: str, *, level: str = "info", data: dict | None = None) -> dict:
    return {
        "event_id": event_id,
        "at": utc_now_z(),
        "event_type": event_type,
        "level": level,
        "message": message,
        "data": data or {},
    }


def _generated_source_id(import_path: Path) -> str:
    return f"import-{hashlib.sha1(str(import_path).encode('utf-8')).hexdigest()[:10]}"


def _materialize_archive(archive_path: Path) -> tuple[Path, tempfile.TemporaryDirectory[str] | None]:
    if archive_path.is_dir():
        return archive_path, None
    temp_dir = tempfile.TemporaryDirectory()
    extract_root = Path(temp_dir.name)
    with zipfile.ZipFile(archive_path, "r") as archive:
        safe_extract_zip(archive, extract_root)
    return extract_root, temp_dir


def _first_file(root: Path, patterns: tuple[str, ...]) -> Path | None:
    for pattern in patterns:
        candidates = list(root.rglob(pattern))
        if candidates:
            return candidates[0]
    return None


def _prepare_metadata(source_root: Path, metadata: dict[str, Any] | None) -> dict[str, Any]:
    if metadata:
        return dict(metadata)
    for candidate_name in ("manifest.json", "metadata.json", "metadata.vod.json", "metadata.yt-vod.json"):
        candidate_path = _first_file(source_root, (candidate_name,))
        if candidate_path and candidate_path.is_file():
            return json.loads(candidate_path.read_text(encoding="utf-8"))
    return {}


def _write_import_manifest(folder: Path, payload: dict) -> None:
    write_events(
        folder,
        MediaEventsV2.model_validate(
            {
                "schema_version": 2,
                "events_type": "media_events",
                "media_key": payload["media_key"],
                "events": [
                    _event("evt_000001", "legacy_indexed", "Legacy archive imported"),
                    _event("evt_000002", "ingest_completed", "Legacy import completed"),
                ],
            }
        ),
    )
    write_manifest(folder, payload)


def _bundle_from_manifest(context, folder: Path, manifest: ManifestV2, artifacts, aliases) -> MediaBundle:
    folder_relpath = folder.relative_to(context.streamer_root).as_posix()
    return MediaBundle(
        media_key=manifest.media_key,
        streamer_slug=context.streamer_slug,
        streamer_display_name=context.streamer_dir_name,
        platform=manifest.source.platform.value,
        kind=manifest.source.kind.value,
        source_id=manifest.source.source_id,
        source_url=manifest.source.source_url,
        canonical_url=manifest.source.canonical_url,
        folder_relpath=folder_relpath,
        folder_name=folder.name,
        manifest_relpath=f"{folder_relpath}/manifest.json",
        title=manifest.content.title,
        title_slug=manifest.naming.title_slug,
        description=manifest.content.description,
        language=manifest.content.language,
        published_at=manifest.timing.published_at,
        started_at=manifest.timing.started_at,
        ended_at=manifest.timing.ended_at,
        archived_at=manifest.timing.archived_at,
        folder_timestamp=manifest.naming.folder_timestamp,
        duration_seconds=manifest.timing.duration_seconds,
        visibility=manifest.status.visibility.value,
        ingest_status=manifest.status.ingest_status.value,
        has_chat=manifest.status.has_chat,
        has_hls=manifest.status.has_hls,
        main_thumbnail_relpath=f"{folder_relpath}/thumbnails/main.jpg" if (folder / "thumbnails" / "main.jpg").is_file() else None,
        primary_playback_relpath=f"{folder_relpath}/videos/source.mp4" if (folder / "videos" / "source.mp4").is_file() else None,
        chat_relpath=f"{folder_relpath}/chat.sqlite" if (folder / "chat.sqlite").is_file() else None,
        events_relpath=f"{folder_relpath}/events.json",
        record_origin=manifest.record_origin,
        is_legacy=manifest.record_origin != "native_v2",
        legacy_contract=manifest.legacy.legacy_contract if manifest.legacy else None,
        created_at=manifest.timing.archived_at,
        updated_at=manifest.timing.archived_at,
        tags=list(manifest.content.tags),
        artifacts=artifacts,
        aliases=aliases,
    )


def import_legacy_archive(
    streamer: str,
    archive_path: str | Path,
    *,
    metadata: dict[str, Any] | None = None,
    persons_root: str | Path | None = None,
) -> dict[str, object]:
    context = resolve_streamer_context(streamer, persons_root, create_if_missing=True)
    archive = Path(archive_path)
    source_root, temp_dir = _materialize_archive(archive)
    try:
        meta = _prepare_metadata(source_root, metadata)
        explicit_platform = meta.get("platform") or meta.get("source", {}).get("platform")
        explicit_kind = meta.get("kind") or meta.get("source", {}).get("kind")
        explicit_source_id = meta.get("source_id") or meta.get("id") or meta.get("vod_id")

        platform = str(explicit_platform or "twitch").lower()
        kind = str(explicit_kind or "vod").lower()
        source_id = str(explicit_source_id or _generated_source_id(archive))
        title = str(meta.get("title") or archive.stem)
        folder_timestamp = (
            normalize_timestamp(meta.get("started_at"))
            or normalize_timestamp(meta.get("published_at"))
            or normalize_timestamp(meta.get("archived_at"))
            or utc_now_z()
        )
        folder_timestamp_safe = folder_timestamp.replace(":", "-")
        title_slug = slugify_title(title)

        enough_metadata = all(
            [
                explicit_platform in {"twitch", "youtube"},
                explicit_kind in {"vod", "video", "livestream", "short", "clip"},
                bool(explicit_source_id),
                bool(title),
            ]
        )
        if enough_metadata:
            folder_relbase = get_platform_kind_directory(platform, kind if platform == "youtube" or kind != "video" else "vod")
            folder_name = build_media_folder_name(folder_timestamp_safe, source_id, title_slug)
            folder = context.streamer_root / folder_relbase / folder_name
        else:
            folder_name = build_media_folder_name(folder_timestamp_safe, source_id, title_slug)
            folder = context.streamer_root / "_legacy" / "imports" / folder_name
        folder.mkdir(parents=True, exist_ok=True)

        source_video_src = _first_file(source_root, ("source.mp4", "vod.mp4", "*.mp4"))
        if source_video_src is not None:
            target_video = folder / "videos" / "source.mp4"
            target_video.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_video_src, target_video)

        thumbnail_src = _first_file(source_root, ("thumbnail_main.jpg", "main.jpg", "*.jpg", "*.png"))
        if thumbnail_src is not None:
            thumb_target = folder / "thumbnails" / "main.jpg"
            thumb_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(thumbnail_src, thumb_target)

        now = utc_now_z()
        media_key = build_media_key(platform if platform in {"twitch", "youtube"} else "twitch", kind if kind in {"vod", "video", "livestream", "short", "clip"} else "vod", source_id)
        manifest_payload = ManifestV2.model_validate(
            {
                "schema_version": 2,
                "manifest_type": "media",
                "record_origin": "migrated_legacy",
                "media_key": media_key,
                "streamer": {"slug": context.streamer_slug, "display_name": context.streamer_dir_name},
                "source": {
                    "platform": platform if platform in {"twitch", "youtube"} else "twitch",
                    "kind": kind if kind in {"vod", "video", "livestream", "short", "clip"} else "vod",
                    "source_id": source_id,
                    "source_url": meta.get("url"),
                    "canonical_url": meta.get("canonical_url") or meta.get("url"),
                    "channel_id": meta.get("channel_id"),
                    "channel_login": meta.get("channel_login"),
                    "channel_display_name": meta.get("channel_display_name"),
                },
                "naming": {
                    "folder_timestamp": folder_timestamp_safe,
                    "folder_name": folder.name,
                    "title_slug": title_slug,
                },
                "content": {
                    "title": title,
                    "description": meta.get("description"),
                    "language": meta.get("language"),
                    "tags": list(meta.get("tags") or []),
                },
                "timing": {
                    "published_at": normalize_timestamp(meta.get("published_at")) or normalize_timestamp(meta.get("created_at")) or now,
                    "started_at": normalize_timestamp(meta.get("started_at")) or normalize_timestamp(meta.get("created_at")) or now,
                    "ended_at": normalize_timestamp(meta.get("ended_at")) or normalize_timestamp(meta.get("end_time")),
                    "archived_at": now,
                    "duration_seconds": int(meta.get("duration_seconds") or meta.get("duration") or 0),
                },
                "status": {
                    "ingest_status": "complete" if source_video_src is not None else "partial",
                    "visibility": str(meta.get("visibility") or "unknown"),
                    "has_chat": False,
                    "has_hls": False,
                    "is_live_source": kind == "livestream",
                },
                "artifacts": [],
                "legacy": {
                    "legacy_contract": "generic_legacy_import",
                    "legacy_folder_relpath": f"_legacy/imports/{archive.stem}",
                    "notes": "Imported from generic legacy archive",
                },
                "extra": {"import_source": str(archive)},
            }
        )
        _write_import_manifest(folder, manifest_payload.model_dump(mode="json"))

        artifact_inputs = [
            ArtifactInput("manifest", "manifest_json", "manifest.json", role="primary"),
            ArtifactInput("events", "events_json", "events.json", role="primary"),
        ]
        if source_video_src is not None:
            artifact_inputs.append(ArtifactInput("source_video", "source_video", "videos/source.mp4", role="primary"))
        if (folder / "thumbnails" / "main.jpg").is_file():
            artifact_inputs.append(ArtifactInput("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", role="primary"))
        artifacts = [register_artifact(folder, artifact) for artifact in artifact_inputs]

        aliases = build_default_aliases(
            platform=manifest_payload.source.platform.value,
            kind=manifest_payload.source.kind.value,
            source_id=source_id,
            folder_name=folder.name,
        )
        bundle = _bundle_from_manifest(context, folder, manifest_payload, artifacts, aliases)
        connection = open_index(context.streamer_root)
        try:
            upsert_media_bundle(connection, bundle)
            connection.commit()
        finally:
            connection.close()
        return {"media_key": media_key, "folder": str(folder), "manifest_path": str(folder / "manifest.json")}
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()


def migrate_legacy_folder(
    streamer: str,
    folder_path: str | Path,
    *,
    metadata: dict[str, Any] | None = None,
    persons_root: str | Path | None = None,
) -> dict[str, object]:
    return import_legacy_archive(streamer, folder_path, metadata=metadata, persons_root=persons_root)
