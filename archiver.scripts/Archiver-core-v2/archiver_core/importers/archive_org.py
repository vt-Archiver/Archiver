from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from ..aliases import build_default_aliases
from ..config import resolve_streamer_context
from ..ids import build_media_key, normalize_legacy_source_id
from ..models import ArtifactInput, MediaBundle
from ..paths import build_media_folder_name, choose_folder_timestamp, slugify_title
from ..schema.events import MediaEventsV2
from ..schema.manifest import ManifestV2
from ..timeutil import normalize_timestamp, utc_now_z
from ..writers import init_chat_db, insert_messages, register_artifact, write_events, write_manifest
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


def _read_info_json(extract_root: Path) -> tuple[Path, dict]:
    candidates = list(extract_root.rglob("*.info.json"))
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one .info.json, found {len(candidates)}")
    path = candidates[0]
    return path, json.loads(path.read_text(encoding="utf-8"))


def _import_archive_chat_json(chat_json_path: Path, chat_db_path: Path) -> int:
    data = json.loads(chat_json_path.read_text(encoding="utf-8"))
    comments = data.get("comments", [])
    if not comments:
        return 0
    init_chat_db(chat_db_path)
    messages = []
    sequence = 1
    for comment in comments:
        commenter = comment.get("commenter", {})
        message = comment.get("message", {})
        messages.append(
            {
                "sequence": sequence,
                "message_id": comment.get("_id"),
                "occurred_at": normalize_timestamp(comment.get("created_at")) or "1970-01-01T00:00:00Z",
                "offset_seconds": comment.get("content_offset_seconds"),
                "author_id": commenter.get("_id"),
                "author_login": None,
                "author_display_name": commenter.get("display_name"),
                "body_text": message.get("body", ""),
                "badges_json": "[]",
                "emotes_json": "[]",
                "extra_json": json.dumps({"bits": message.get("bits_spent", 0), "color": message.get("user_color")}, ensure_ascii=False),
            }
        )
        sequence += 1
    insert_messages(chat_db_path, messages)
    return len(messages)


def import_archive_org_twitch_zip(
    streamer: str,
    zip_path: str | Path,
    *,
    persons_root: str | Path | None = None,
) -> dict[str, object]:
    context = resolve_streamer_context(streamer, persons_root, create_if_missing=True)
    zip_file = Path(zip_path)

    with tempfile.TemporaryDirectory() as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        with zipfile.ZipFile(zip_file, "r") as archive:
            safe_extract_zip(archive, temp_dir)

        info_json_path, info = _read_info_json(temp_dir)
        source_id = normalize_legacy_source_id("twitch", str(info.get("id") or info.get("display_id") or "imported"))
        title = str(info.get("title") or info.get("fulltitle") or source_id)
        started_at = normalize_timestamp(info.get("timestamp")) or utc_now_z()
        folder_timestamp = choose_folder_timestamp(started_at, started_at, utc_now_z())
        title_slug = slugify_title(title)
        folder_name = build_media_folder_name(folder_timestamp, source_id, title_slug)
        folder = context.streamer_root / "twitch" / "vods" / folder_name
        folder.mkdir(parents=True, exist_ok=True)

        mp4_src = info_json_path.with_suffix("").with_suffix(".mp4")
        if not mp4_src.is_file():
            mp4_candidates = list(temp_dir.rglob("*.mp4"))
            if not mp4_candidates:
                raise FileNotFoundError("Archive did not contain a VOD mp4")
            mp4_src = mp4_candidates[0]
        source_video_path = folder / "videos" / "source.mp4"
        source_video_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(mp4_src, source_video_path)

        main_thumb = folder / "thumbnails" / "main.jpg"
        thumbnail_candidate = info_json_path.with_suffix("").with_suffix(".jpg")
        if thumbnail_candidate.is_file():
            main_thumb.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(thumbnail_candidate, main_thumb)

        chat_count = 0
        chat_json_candidates = list(temp_dir.rglob("*- Chat.json"))
        chat_path = folder / "chat.sqlite"
        if chat_json_candidates:
            chat_count = _import_archive_chat_json(chat_json_candidates[0], chat_path)

        now = utc_now_z()
        media_key = build_media_key("twitch", "vod", source_id)
        events_payload = MediaEventsV2.model_validate(
            {
                "schema_version": 2,
                "events_type": "media_events",
                "media_key": media_key,
                "events": [
                    _event("evt_000001", "legacy_indexed", "archive.org Twitch zip imported"),
                    _event("evt_000002", "metadata_written", "Archive metadata normalized"),
                    _event("evt_000003", "video_downloaded", "Source video imported", data={"relative_path": "videos/source.mp4"}),
                    _event("evt_000004", "chat_imported", "Chat imported from archive bundle", data={"message_count": chat_count}) if chat_count else _event("evt_000004", "validation_warning", "No chat found in archive bundle"),
                    _event("evt_000005", "ingest_completed", "Archive import completed"),
                ],
            }
        )
        write_events(folder, events_payload)

        artifact_inputs = [
            ArtifactInput("manifest", "manifest_json", "manifest.json", role="primary"),
            ArtifactInput("events", "events_json", "events.json", role="primary"),
            ArtifactInput("source_video", "source_video", "videos/source.mp4", role="primary"),
        ]
        if main_thumb.is_file():
            artifact_inputs.append(ArtifactInput("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", role="primary"))
        if chat_path.is_file():
            artifact_inputs.append(ArtifactInput("chat", "chat_sqlite", "chat.sqlite", role="primary"))

        artifacts = [register_artifact(folder, artifact) for artifact in artifact_inputs]
        manifest_payload = ManifestV2.model_validate(
            {
                "schema_version": 2,
                "manifest_type": "media",
                "record_origin": "migrated_legacy",
                "media_key": media_key,
                "streamer": {"slug": context.streamer_slug, "display_name": context.streamer_dir_name},
                "source": {
                    "platform": "twitch",
                    "kind": "vod",
                    "source_id": source_id,
                    "source_url": info.get("webpage_url"),
                    "canonical_url": info.get("webpage_url"),
                    "channel_id": info.get("channel_id"),
                    "channel_login": info.get("uploader_id") or context.streamer_slug,
                    "channel_display_name": info.get("uploader") or context.streamer_dir_name,
                },
                "naming": {
                    "folder_timestamp": folder_timestamp,
                    "folder_name": folder_name,
                    "title_slug": title_slug,
                },
                "content": {
                    "title": title,
                    "description": info.get("description"),
                    "language": info.get("language"),
                    "tags": list(info.get("tags") or []),
                },
                "timing": {
                    "published_at": started_at,
                    "started_at": started_at,
                    "ended_at": normalize_timestamp((info.get("timestamp") or 0) + int(info.get("duration") or 0)),
                    "archived_at": now,
                    "duration_seconds": int(info.get("duration") or 0),
                },
                "status": {
                    "ingest_status": "complete",
                    "visibility": "public",
                    "has_chat": chat_path.is_file(),
                    "has_hls": False,
                    "is_live_source": False,
                },
                "artifacts": [
                    {
                        "artifact_key": artifact.artifact_key,
                        "artifact_kind": artifact.artifact_kind,
                        "relative_path": artifact.relative_path,
                        "mime_type": artifact.mime_type,
                        "byte_size": artifact.byte_size,
                        "sha256": artifact.sha256,
                        "width": artifact.width,
                        "height": artifact.height,
                        "duration_seconds": artifact.duration_seconds,
                        "sort_order": artifact.sort_order,
                        "created_at": artifact.created_at,
                        "role": artifact.role,
                    }
                    for artifact in artifacts
                ],
                "legacy": {
                    "legacy_contract": "archive_org_twitch_zip",
                    "legacy_folder_relpath": f"_legacy/imports/{zip_file.stem}",
                    "notes": "Imported from archive.org source zip",
                },
                "extra": {"archive_source": str(zip_file)},
            }
        )
        write_manifest(folder, manifest_payload)

        folder_relpath = f"twitch/vods/{folder_name}"
        bundle = MediaBundle(
            media_key=media_key,
            streamer_slug=context.streamer_slug,
            streamer_display_name=context.streamer_dir_name,
            platform="twitch",
            kind="vod",
            source_id=source_id,
            source_url=info.get("webpage_url"),
            canonical_url=info.get("webpage_url"),
            folder_relpath=folder_relpath,
            folder_name=folder_name,
            manifest_relpath=f"{folder_relpath}/manifest.json",
            title=title,
            title_slug=title_slug,
            description=info.get("description"),
            language=info.get("language"),
            published_at=started_at,
            started_at=started_at,
            ended_at=normalize_timestamp((info.get("timestamp") or 0) + int(info.get("duration") or 0)),
            archived_at=now,
            folder_timestamp=folder_timestamp,
            duration_seconds=int(info.get("duration") or 0),
            visibility="public",
            ingest_status="complete",
            has_chat=chat_path.is_file(),
            has_hls=False,
            main_thumbnail_relpath=f"{folder_relpath}/thumbnails/main.jpg" if main_thumb.is_file() else None,
            primary_playback_relpath=f"{folder_relpath}/videos/source.mp4",
            chat_relpath=f"{folder_relpath}/chat.sqlite" if chat_path.is_file() else None,
            events_relpath=f"{folder_relpath}/events.json",
            record_origin="migrated_legacy",
            is_legacy=True,
            legacy_contract="archive_org_twitch_zip",
            created_at=now,
            updated_at=now,
            tags=list(info.get("tags") or []),
            artifacts=artifacts,
            aliases=build_default_aliases(
                platform="twitch",
                kind="vod",
                source_id=source_id,
                folder_name=folder_name,
            ),
        )
        connection = open_index(context.streamer_root)
        try:
            upsert_media_bundle(connection, bundle)
            connection.commit()
        finally:
            connection.close()

        return {
            "media_key": media_key,
            "folder": str(folder),
            "manifest_path": str(folder / "manifest.json"),
        }
