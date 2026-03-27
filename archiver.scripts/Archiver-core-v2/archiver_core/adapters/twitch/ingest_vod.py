from __future__ import annotations

from pathlib import Path

from ...aliases import build_default_aliases, merge_aliases
from ...config import TwitchStreamerConfig
from ...foldering import resolve_media_folder_identity
from ...ids import build_media_key
from ...models import ArtifactInput, MediaBundle
from ...paths import choose_folder_timestamp, slugify_title
from ...timeutil import utc_now_z
from ...writers import register_artifact, write_events, write_manifest
from ...index import get_aliases, get_media_item, open_index, upsert_media_bundle
from ...schema.events import MediaEventsV2
from ...schema.manifest import ManifestV2
from ...media import download_source_video, package_hls, save_main_thumbnail
from .discover import get_channel_by_login, get_vod_by_id
from .normalize import normalize_twitch_vod


def _event(event_id: str, event_type: str, message: str, *, level: str = "info", data: dict | None = None) -> dict:
    return {
        "event_id": event_id,
        "at": utc_now_z(),
        "event_type": event_type,
        "level": level,
        "message": message,
        "data": data or {},
    }


def ingest_twitch_vod(
    config: TwitchStreamerConfig,
    *,
    vod_id: str,
    channel_login: str | None = None,
) -> dict[str, object]:
    now = utc_now_z()
    discovered_channel = get_channel_by_login(config.auth, channel_login) if channel_login else None
    vod_payload = get_vod_by_id(config.auth, vod_id)
    normalized = normalize_twitch_vod(vod_payload, discovered_channel)
    media_key = build_media_key("twitch", "vod", normalized.source_id)

    connection = open_index(config.context.streamer_root)
    try:
        existing_item = get_media_item(connection, media_key)
        existing_aliases = get_aliases(connection, media_key) if existing_item else []
    finally:
        connection.close()

    folder_identity = resolve_media_folder_identity(
        config.context.streamer_root,
        media_key=media_key,
        folder_relbase="twitch/vods",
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
        _event("evt_000001", "ingest_started", "Twitch VOD ingest started", data={"vod_id": normalized.source_id}),
        _event("evt_000002", "metadata_written", "Twitch VOD metadata normalized"),
    ]

    try:
        source_video = download_source_video(
            config.machine,
            vod_url=normalized.source_url,
            output_path=folder / "videos" / "source.mp4",
        )
        events.append(
            _event("evt_000003", "video_downloaded", "Source video is available", data={"relative_path": "videos/source.mp4"})
        )

        master_playlist = package_hls(
            config.machine,
            input_mp4_path=source_video,
            hls_dir=folder / "hls",
        )
        events.append(
            _event("evt_000004", "hls_packaged", "HLS package is available", data={"relative_path": "hls/master.m3u8"})
        )

        thumbnail_path = save_main_thumbnail(
            normalized.thumbnail_url,
            folder / "thumbnails" / "main.jpg",
        )
        if thumbnail_path is not None:
            events.append(
                _event("evt_000005", "thumbnail_saved", "Main thumbnail is available", data={"relative_path": "thumbnails/main.jpg"})
            )
    except Exception as exc:
        events.append(
            _event("evt_999999", "ingest_failed", "Twitch VOD ingest failed", level="error", data={"error": str(exc)})
        )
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

    events.append(_event("evt_000006", "ingest_completed", "Twitch VOD ingest completed"))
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
        artifact_inputs.append(
            ArtifactInput("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", role="primary")
        )

    artifacts = [register_artifact(folder, artifact_input) for artifact_input in artifact_inputs]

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
                "platform": "twitch",
                "kind": "vod",
                "source_id": normalized.source_id,
                "channel_id": normalized.channel_id or None,
                "channel_login": normalized.channel_login or None,
                "channel_display_name": normalized.channel_display_name or None,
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
                "tags": [],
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
                "has_chat": False,
                "has_hls": True,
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
            "legacy": None,
            "extra": {},
        }
    )
    write_manifest(folder, manifest_payload)

    bundle = MediaBundle(
        media_key=media_key,
        streamer_slug=config.context.streamer_slug,
        streamer_display_name=config.context.streamer_dir_name,
        platform="twitch",
        kind="vod",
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
        has_chat=False,
        has_hls=True,
        main_thumbnail_relpath=f"{folder_relpath}/thumbnails/main.jpg" if thumbnail_path else None,
        primary_playback_relpath=f"{folder_relpath}/{master_playlist.relative_to(folder).as_posix()}",
        chat_relpath=None,
        events_relpath=f"{folder_relpath}/events.json",
        record_origin="native_v2",
        is_legacy=False,
        legacy_contract=None,
        created_at=now,
        updated_at=now,
        tags=[],
        artifacts=artifacts,
        aliases=merge_aliases(
            build_default_aliases(
                platform="twitch",
                kind="vod",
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
    }
