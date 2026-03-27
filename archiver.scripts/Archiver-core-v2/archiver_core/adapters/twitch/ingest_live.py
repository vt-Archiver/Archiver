from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import requests

from ...aliases import build_default_aliases
from ...config import TwitchAuthConfig, TwitchStreamerConfig, resolve_twitch_streamer_config
from ...ids import build_media_key
from ...models import ArtifactInput, MediaBundle
from ...operations.state import clear_live_session, get_live_sessions, save_live_session
from ...paths import build_media_folder_name, choose_folder_timestamp, slugify_title
from ...timeutil import normalize_timestamp, utc_now_z
from ...writers import init_chat_db, insert_messages, register_artifact, write_events, write_manifest
from ...index import open_index, upsert_media_bundle
from ...legacy.common import read_chat_stats_sqlite
from ...media import package_hls, save_main_thumbnail
from ...schema.events import MediaEventsV2
from ...schema.manifest import ManifestV2


TWITCH_STREAMS_ENDPOINT = "https://api.twitch.tv/helix/streams"


def _event(event_id: str, event_type: str, message: str, *, level: str = "info", data: dict | None = None) -> dict:
    return {
        "event_id": event_id,
        "at": utc_now_z(),
        "event_type": event_type,
        "level": level,
        "message": message,
        "data": data or {},
    }


def _headers(auth: TwitchAuthConfig) -> dict[str, str]:
    return {
        "Client-ID": auth.client_id,
        "Authorization": f"Bearer {auth.access_token}",
    }


def poll_twitch_live_status(auth: TwitchAuthConfig, channel_logins: list[str]) -> list[dict[str, Any]]:
    if not channel_logins:
        return []
    response = requests.get(
        TWITCH_STREAMS_ENDPOINT,
        headers=_headers(auth),
        params=[("user_login", login) for login in channel_logins],
        timeout=30,
    )
    response.raise_for_status()
    return response.json().get("data", [])


def build_streamlink_command(channel_login: str, output_path: str | Path) -> list[str]:
    streamlink_binary = os.getenv("STREAMLINK_PATH") or "streamlink"
    return [
        streamlink_binary,
        "--twitch-disable-ads",
        f"twitch.tv/{channel_login}",
        "best",
        "-o",
        str(output_path),
    ]


def start_live_recording(channel_login: str, output_path: str | Path):
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        return None
    command = build_streamlink_command(channel_login, target)
    return subprocess.Popen(command)


def append_live_chat_messages(chat_db_path: str | Path, messages: list[dict[str, Any]]) -> int:
    return insert_messages(chat_db_path, messages)


def ingest_twitch_live_session(config: TwitchStreamerConfig, stream_payload: dict[str, Any]) -> dict[str, Any]:
    stream_id = str(stream_payload["id"])
    title = str(stream_payload.get("title") or f"Live Stream - {config.context.streamer_dir_name}")
    started_at = normalize_timestamp(stream_payload.get("started_at")) or utc_now_z()
    folder_timestamp = choose_folder_timestamp(started_at, started_at, utc_now_z())
    folder_name = build_media_folder_name(folder_timestamp, stream_id, slugify_title(title))
    folder = config.context.streamer_root / "twitch" / "livestreams" / folder_name
    folder.mkdir(parents=True, exist_ok=True)

    chat_db_path = folder / "chat.sqlite"
    init_chat_db(chat_db_path)
    thumbnail_path = save_main_thumbnail(stream_payload.get("thumbnail_url"), folder / "thumbnails" / "main.jpg")
    recording_process = start_live_recording(str(stream_payload.get("user_login") or config.context.streamer_slug), folder / "videos" / "source.mp4")

    session = {
        "stream_id": stream_id,
        "channel_id": stream_payload.get("user_id"),
        "channel_login": stream_payload.get("user_login") or config.context.streamer_slug,
        "channel_display_name": stream_payload.get("user_name") or config.context.streamer_dir_name,
        "title": title,
        "started_at": started_at,
        "thumbnail_url": stream_payload.get("thumbnail_url"),
        "language": stream_payload.get("language"),
        "folder": str(folder),
        "source_video_path": str(folder / "videos" / "source.mp4"),
        "chat_db_path": str(chat_db_path),
        "thumbnail_path": str(thumbnail_path) if thumbnail_path else None,
        "process_pid": recording_process.pid if recording_process is not None else None,
        "events": [
            _event("evt_000001", "ingest_started", "Twitch live capture started", data={"stream_id": stream_id}),
            _event("evt_000002", "metadata_written", "Twitch live session initialized"),
        ],
    }
    if thumbnail_path:
        session["events"].append(
            _event("evt_000003", "thumbnail_saved", "Live thumbnail saved", data={"relative_path": "thumbnails/main.jpg"})
        )
    save_live_session(config.context, stream_id, session)
    return session


def finalize_twitch_live_session(config: TwitchStreamerConfig, session: dict[str, Any]) -> dict[str, Any]:
    folder = Path(session["folder"])
    source_video_path = Path(session["source_video_path"])
    chat_db_path = Path(session["chat_db_path"])
    stream_id = str(session["stream_id"])
    media_key = build_media_key("twitch", "livestream", stream_id)
    events = list(session.get("events", []))
    now = utc_now_z()

    if source_video_path.is_file():
        events.append(_event("evt_000010", "video_downloaded", "Live source video retained", data={"relative_path": "videos/source.mp4"}))
        master_playlist = package_hls(
            config.machine,
            input_mp4_path=source_video_path,
            hls_dir=folder / "hls",
        )
        events.append(_event("evt_000011", "hls_packaged", "Live HLS package created", data={"relative_path": "hls/master.m3u8"}))
        ingest_status = "complete"
        has_hls = True
        primary_playback_relpath = f"twitch/livestreams/{folder.name}/{master_playlist.relative_to(folder).as_posix()}"
    else:
        master_playlist = None
        ingest_status = "partial"
        has_hls = False
        primary_playback_relpath = None

    events.append(_event("evt_000012", "ingest_completed", "Twitch live session finalized"))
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
    ]
    if master_playlist is not None:
        artifact_inputs.append(ArtifactInput("hls_master", "hls_playlist", "hls/master.m3u8", role="playback"))
    if (folder / "thumbnails" / "main.jpg").is_file():
        artifact_inputs.append(ArtifactInput("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", role="primary"))
    if chat_db_path.is_file():
        artifact_inputs.append(ArtifactInput("chat", "chat_sqlite", "chat.sqlite", role="primary"))
    artifacts = [register_artifact(folder, artifact_input) for artifact_input in artifact_inputs if (folder / artifact_input.relative_path).exists() or artifact_input.relative_path in {"manifest.json", "events.json"}]

    folder_relpath = f"twitch/livestreams/{folder.name}"
    manifest = ManifestV2.model_validate(
        {
            "schema_version": 2,
            "manifest_type": "media",
            "record_origin": "native_v2",
            "media_key": media_key,
            "streamer": {"slug": config.context.streamer_slug, "display_name": config.context.streamer_dir_name},
            "source": {
                "platform": "twitch",
                "kind": "livestream",
                "source_id": stream_id,
                "channel_id": session.get("channel_id"),
                "channel_login": session.get("channel_login"),
                "channel_display_name": session.get("channel_display_name"),
                "source_url": f"https://www.twitch.tv/{session.get('channel_login')}",
                "canonical_url": f"https://www.twitch.tv/{session.get('channel_login')}",
            },
            "naming": {
                "folder_timestamp": folder.name.split("_", 1)[0],
                "folder_name": folder.name,
                "title_slug": folder.name.split("_", 2)[-1],
            },
            "content": {
                "title": session.get("title") or folder.name,
                "description": None,
                "language": session.get("language"),
                "tags": [],
            },
            "timing": {
                "published_at": session.get("started_at"),
                "started_at": session.get("started_at"),
                "ended_at": now,
                "archived_at": now,
                "duration_seconds": None,
            },
            "status": {
                "ingest_status": ingest_status,
                "visibility": "public",
                "has_chat": chat_db_path.is_file(),
                "has_hls": has_hls,
                "is_live_source": True,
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
    write_manifest(folder, manifest)

    bundle = MediaBundle(
        media_key=media_key,
        streamer_slug=config.context.streamer_slug,
        streamer_display_name=config.context.streamer_dir_name,
        platform="twitch",
        kind="livestream",
        source_id=stream_id,
        source_url=f"https://www.twitch.tv/{session.get('channel_login')}",
        canonical_url=f"https://www.twitch.tv/{session.get('channel_login')}",
        folder_relpath=folder_relpath,
        folder_name=folder.name,
        manifest_relpath=f"{folder_relpath}/manifest.json",
        title=session.get("title") or folder.name,
        title_slug=folder.name.split("_", 2)[-1],
        description=None,
        language=session.get("language"),
        published_at=session.get("started_at"),
        started_at=session.get("started_at"),
        ended_at=now,
        archived_at=now,
        folder_timestamp=folder.name.split("_", 1)[0],
        duration_seconds=None,
        visibility="public",
        ingest_status=ingest_status,
        has_chat=chat_db_path.is_file(),
        has_hls=has_hls,
        main_thumbnail_relpath=f"{folder_relpath}/thumbnails/main.jpg" if (folder / "thumbnails" / "main.jpg").is_file() else None,
        primary_playback_relpath=primary_playback_relpath,
        chat_relpath=f"{folder_relpath}/chat.sqlite" if chat_db_path.is_file() else None,
        events_relpath=f"{folder_relpath}/events.json",
        record_origin="native_v2",
        is_legacy=False,
        legacy_contract=None,
        created_at=now,
        updated_at=now,
        tags=[],
        artifacts=artifacts,
        aliases=build_default_aliases(
            platform="twitch",
            kind="livestream",
            source_id=stream_id,
            folder_name=folder.name,
        ),
        chat_stats=read_chat_stats_sqlite(
            chat_db_path,
            occurred_column="occurred_at",
            user_columns=("author_id", "author_display_name"),
        ),
    )
    connection = open_index(config.context.streamer_root)
    try:
        upsert_media_bundle(connection, bundle)
        connection.commit()
    finally:
        connection.close()
    clear_live_session(config.context, stream_id)
    return {
        "media_key": media_key,
        "folder": str(folder),
        "manifest_path": str(folder / "manifest.json"),
    }


def reconcile_live_sessions(
    streamer: str,
    channel_logins: list[str],
    *,
    persons_root: str | Path | None = None,
    client_id: str | None = None,
    access_token: str | None = None,
) -> dict[str, Any]:
    config = resolve_twitch_streamer_config(
        streamer,
        persons_root=persons_root,
        client_id=client_id,
        access_token=access_token,
        create_if_missing=True,
    )
    active_streams = poll_twitch_live_status(config.auth, channel_logins)
    active_ids = {str(stream["id"]) for stream in active_streams}
    sessions = get_live_sessions(config.context)

    started = []
    finalized = []
    for stream in active_streams:
        stream_id = str(stream["id"])
        if stream_id not in sessions:
            session = ingest_twitch_live_session(config, stream)
            sessions[stream_id] = session
            started.append(stream_id)

    for stream_id, session in list(sessions.items()):
        if stream_id not in active_ids:
            finalize_twitch_live_session(config, session)
            finalized.append(stream_id)

    return {
        "started": started,
        "finalized": finalized,
        "active_ids": sorted(active_ids),
    }
