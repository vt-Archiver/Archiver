from __future__ import annotations

from pathlib import Path

from ...aliases import build_default_aliases, merge_aliases
from ...config import YouTubeStreamerConfig
from ...foldering import resolve_media_folder_identity
from ...ids import build_media_key
from ...models import ArtifactInput, MediaBundle
from ...paths import choose_folder_timestamp, get_platform_kind_directory, slugify_title
from ...timeutil import utc_now_z
from ...writers import register_artifact, write_events, write_manifest
from ...index import get_aliases, get_media_item, open_index, upsert_media_bundle
from ...schema.events import MediaEventsV2
from ...schema.manifest import ManifestV2
from ...media import download_source_video, download_youtube_chat_raw, package_hls, save_main_thumbnail
from .chat import import_youtube_chat
from .discover import discover_youtube_items, get_youtube_item_by_id
from .normalize import normalize_youtube_item


def _event(event_id: str, event_type: str, message: str, *, level: str = "info", data: dict | None = None) -> dict:
    return {
        "event_id": event_id,
        "at": utc_now_z(),
        "event_type": event_type,
        "level": level,
        "message": message,
        "data": data or {},
    }


def _source_url_from_input(input_value: str) -> str:
    if input_value.startswith("http://") or input_value.startswith("https://"):
        return input_value
    return f"https://www.youtube.com/watch?v={input_value}"


def ingest_youtube_item(
    config: YouTubeStreamerConfig,
    metadata_or_id_or_url,
) -> dict[str, object]:
    if isinstance(metadata_or_id_or_url, dict):
        metadata = metadata_or_id_or_url
    elif isinstance(metadata_or_id_or_url, str):
        if metadata_or_id_or_url.startswith("http://") or metadata_or_id_or_url.startswith("https://"):
            discovered = discover_youtube_items(config.machine, metadata_or_id_or_url, limit=1)
            if not discovered:
                raise ValueError(f"No YouTube item discovered for {metadata_or_id_or_url}")
            metadata = discovered[0]
        else:
            metadata = get_youtube_item_by_id(config.machine, metadata_or_id_or_url)
    else:
        raise TypeError("metadata_or_id_or_url must be a dict or string")

    normalized = normalize_youtube_item(metadata)
    media_key = build_media_key("youtube", normalized.kind, normalized.source_id)
    now = utc_now_z()
    folder_relbase = get_platform_kind_directory("youtube", normalized.kind)

    connection = open_index(config.context.streamer_root)
    try:
        existing_item = get_media_item(connection, media_key)
        existing_aliases = get_aliases(connection, media_key) if existing_item else []
    finally:
        connection.close()

    folder_identity = resolve_media_folder_identity(
        config.context.streamer_root,
        media_key=media_key,
        folder_relbase=folder_relbase,
        computed_folder_timestamp=choose_folder_timestamp(
            normalized.created_at,
            normalized.published_at,
            now,
        ),
        source_id=normalized.source_id,
        computed_title_slug=slugify_title(normalized.title),
        existing_media_item=existing_item,
    )
    folder_timestamp = folder_identity.folder_timestamp
    title_slug = folder_identity.title_slug
    folder_name = folder_identity.folder_name
    folder_relpath = folder_identity.folder_relpath
    folder = folder_identity.folder_path
    folder.mkdir(parents=True, exist_ok=True)

    events: list[dict] = [
        _event("evt_000001", "ingest_started", "YouTube ingest started", data={"source_id": normalized.source_id}),
        _event("evt_000002", "metadata_written", "YouTube metadata normalized"),
    ]

    try:
        source_video = download_source_video(
            config.machine,
            media_url=normalized.source_url,
            output_path=folder / "videos" / "source.mp4",
        )
        events.append(_event("evt_000003", "video_downloaded", "Source video is available", data={"relative_path": "videos/source.mp4"}))

        master_playlist = package_hls(
            config.machine,
            input_mp4_path=source_video,
            hls_dir=folder / "hls",
        )
        events.append(_event("evt_000004", "hls_packaged", "HLS package is available", data={"relative_path": "hls/master.m3u8"}))

        thumbnail_path = save_main_thumbnail(
            normalized.thumbnail_url,
            folder / "thumbnails" / "main.jpg",
        )
        if thumbnail_path is not None:
            events.append(_event("evt_000005", "thumbnail_saved", "Main thumbnail is available", data={"relative_path": "thumbnails/main.jpg"}))

        raw_chat_path = download_youtube_chat_raw(
            config.machine,
            media_url=normalized.source_url,
            raw_chat_path=folder / "raw" / "chat_raw.live_chat.json",
        )
        chat_path = folder / "chat.sqlite"
        if raw_chat_path is not None:
            imported = import_youtube_chat(raw_chat_path, chat_path)
            if imported > 0:
                events.append(_event("evt_000006", "chat_imported", "YouTube chat imported", data={"message_count": imported}))
            raw_chat_path.unlink(missing_ok=True)
    except Exception as exc:
        events.append(_event("evt_999999", "ingest_failed", "YouTube ingest failed", level="error", data={"error": str(exc)}))
        write_events(
            folder,
            MediaEventsV2.model_validate(
                {
                    "schema_version": 2,
                    "events_type": "media_events",
                    "media_key": media_key,
                    "events": events,
                }
            ),
        )
        raise

    events.append(_event("evt_000010", "ingest_completed", "YouTube ingest completed"))
    write_events(
        folder,
        MediaEventsV2.model_validate(
            {
                "schema_version": 2,
                "events_type": "media_events",
                "media_key": media_key,
                "events": events,
            }
        ),
    )

    artifact_inputs = [
        ArtifactInput("manifest", "manifest_json", "manifest.json", role="primary"),
        ArtifactInput("events", "events_json", "events.json", role="primary"),
        ArtifactInput("source_video", "source_video", "videos/source.mp4", role="primary"),
        ArtifactInput("hls_master", "hls_playlist", "hls/master.m3u8", role="playback"),
    ]
    if thumbnail_path is not None:
        artifact_inputs.append(ArtifactInput("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", role="primary"))
    if chat_path.is_file():
        artifact_inputs.append(ArtifactInput("chat", "chat_sqlite", "chat.sqlite", role="primary"))

    artifacts = [register_artifact(folder, artifact_input) for artifact_input in artifact_inputs]
    has_chat = chat_path.is_file()

    manifest_payload = ManifestV2.model_validate(
        {
            "schema_version": 2,
            "manifest_type": "media",
            "record_origin": "native_v2",
            "media_key": media_key,
            "streamer": {
                "slug": config.context.streamer_slug,
                "display_name": config.context.streamer_dir_name,
            },
            "source": {
                "platform": "youtube",
                "kind": normalized.kind,
                "source_id": normalized.source_id,
                "channel_id": normalized.channel_id,
                "channel_login": None,
                "channel_display_name": normalized.channel_name,
                "source_url": normalized.source_url,
                "canonical_url": normalized.canonical_url,
            },
            "naming": {
                "folder_timestamp": folder_timestamp,
                "folder_name": folder_name,
                "title_slug": title_slug,
            },
            "content": {
                "title": normalized.title,
                "description": normalized.description,
                "language": normalized.language,
                "tags": normalized.tags,
            },
            "timing": {
                "published_at": normalized.published_at,
                "started_at": normalized.created_at,
                "ended_at": None,
                "archived_at": now,
                "duration_seconds": normalized.duration_seconds,
            },
            "status": {
                "ingest_status": "complete",
                "visibility": normalized.visibility,
                "has_chat": has_chat,
                "has_hls": True,
                "is_live_source": normalized.kind == "livestream",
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
            "legacy": None,
            "extra": {
                "channel_name": normalized.channel_name,
                "channel_url": normalized.channel_url,
                "view_count": metadata.get("view_count"),
                "like_count": metadata.get("like_count"),
                "comment_count": metadata.get("comment_count"),
            },
        }
    )
    write_manifest(folder, manifest_payload)

    bundle = MediaBundle(
        media_key=media_key,
        streamer_slug=config.context.streamer_slug,
        streamer_display_name=config.context.streamer_dir_name,
        platform="youtube",
        kind=normalized.kind,
        source_id=normalized.source_id,
        source_url=normalized.source_url,
        canonical_url=normalized.canonical_url,
        folder_relpath=folder_relpath,
        folder_name=folder_name,
        manifest_relpath=f"{folder_relpath}/manifest.json",
        title=normalized.title,
        title_slug=title_slug,
        description=normalized.description,
        language=normalized.language,
        published_at=normalized.published_at,
        started_at=normalized.created_at,
        ended_at=None,
        archived_at=now,
        folder_timestamp=folder_timestamp,
        duration_seconds=normalized.duration_seconds,
        visibility=normalized.visibility,
        ingest_status="complete",
        has_chat=has_chat,
        has_hls=True,
        main_thumbnail_relpath=f"{folder_relpath}/thumbnails/main.jpg" if thumbnail_path else None,
        primary_playback_relpath=f"{folder_relpath}/{master_playlist.relative_to(folder).as_posix()}",
        chat_relpath=f"{folder_relpath}/chat.sqlite" if has_chat else None,
        events_relpath=f"{folder_relpath}/events.json",
        record_origin="native_v2",
        is_legacy=False,
        legacy_contract=None,
        created_at=now,
        updated_at=now,
        tags=normalized.tags,
        artifacts=artifacts,
        aliases=merge_aliases(
            build_default_aliases(
                platform="youtube",
                kind=normalized.kind,
                source_id=normalized.source_id,
                folder_name=folder_name,
            ),
            existing_aliases,
        ),
        chat_stats=None,
    )

    connection = open_index(config.context.streamer_root)
    try:
        upsert_media_bundle(connection, bundle)
        connection.commit()
    finally:
        connection.close()

    return {
        "media_key": media_key,
        "folder": str(folder),
        "manifest_path": str(folder / "manifest.json"),
        "events_path": str(folder / "events.json"),
        "source_video_path": str(source_video),
        "master_playlist_path": str(master_playlist),
        "chat_path": str(chat_path) if has_chat else None,
    }
