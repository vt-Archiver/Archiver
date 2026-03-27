from __future__ import annotations

import sqlite3
from pathlib import Path
from urllib.parse import quote

from archiver_core.index import open_index, upsert_media_bundle
from archiver_core.models import AliasRecord, ArtifactRecord, ChatStatsRecord, MediaBundle
from archiver_core.writers.chat_writer import init_chat_db, insert_messages
from archiver_core.writers.events_writer import write_events
from archiver_core.writers.manifest_writer import write_manifest


def _write_bytes(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _add_native_youtube_item(website_fixture) -> None:
    streamer_root = website_fixture["streamer_root"]
    folder = streamer_root / "youtube" / "videos" / "2025-02-23T03-11-53Z_K6BCs9-f0Qc_test-video"
    _write_bytes(folder / "videos" / "source.mp4", b"yt-video")
    _write_bytes(folder / "thumbnails" / "main.jpg", b"thumb")
    (folder / "hls").mkdir(parents=True, exist_ok=True)
    (folder / "hls" / "master.m3u8").write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nstream.m3u8\n", encoding="utf-8")
    (folder / "hls" / "stream.m3u8").write_text("#EXTM3U\n#EXTINF:6.0,\nsegment_00000.ts\n", encoding="utf-8")
    _write_bytes(folder / "hls" / "segment_00000.ts", b"segment")

    chat_path = folder / "chat.sqlite"
    init_chat_db(chat_path)
    insert_messages(
        chat_path,
        [
            {
                "sequence": 1,
                "message_id": "yt-1",
                "occurred_at": "2025-02-23T03:12:00Z",
                "offset_seconds": 7.0,
                "author_id": "yv1",
                "author_display_name": "ytviewer",
                "body_text": "hello youtube",
            }
        ],
    )

    write_events(
        folder,
        {
            "schema_version": 2,
            "events_type": "media_events",
            "media_key": "youtube:video:K6BCs9-f0Qc",
            "events": [],
        },
    )
    write_manifest(
        folder,
        {
            "schema_version": 2,
            "manifest_type": "media",
            "record_origin": "native_v2",
            "media_key": "youtube:video:K6BCs9-f0Qc",
            "streamer": {"slug": "michimochievee", "display_name": "MichiMochievee"},
            "source": {
                "platform": "youtube",
                "kind": "video",
                "source_id": "K6BCs9-f0Qc",
                "source_url": "https://www.youtube.com/watch?v=K6BCs9-f0Qc",
                "canonical_url": "https://www.youtube.com/watch?v=K6BCs9-f0Qc",
                "channel_id": "UC123",
                "channel_login": None,
                "channel_display_name": "MichiMochievee",
            },
            "naming": {
                "folder_timestamp": "2025-02-23T03-11-53Z",
                "folder_name": folder.name,
                "title_slug": "test-video",
            },
            "content": {"title": "Native YouTube Video", "description": "YT description", "language": "en", "tags": ["yt"]},
            "timing": {
                "published_at": "2025-02-23T03:11:53Z",
                "started_at": "2025-02-23T03:11:53Z",
                "ended_at": None,
                "archived_at": "2026-03-19T00:00:00Z",
                "duration_seconds": 1800,
            },
            "status": {
                "ingest_status": "complete",
                "visibility": "public",
                "has_chat": True,
                "has_hls": True,
                "is_live_source": False,
            },
            "artifacts": [
                {"artifact_key": "manifest", "artifact_kind": "manifest_json", "relative_path": "manifest.json", "mime_type": "application/json", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": None, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"},
                {"artifact_key": "events", "artifact_kind": "events_json", "relative_path": "events.json", "mime_type": "application/json", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": None, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"},
                {"artifact_key": "source_video", "artifact_kind": "source_video", "relative_path": "videos/source.mp4", "mime_type": "video/mp4", "byte_size": 8, "sha256": None, "width": None, "height": None, "duration_seconds": 1800, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"},
                {"artifact_key": "hls_master", "artifact_kind": "hls_playlist", "relative_path": "hls/master.m3u8", "mime_type": "application/vnd.apple.mpegurl", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": 1800, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "playback"},
                {"artifact_key": "thumbnail_main", "artifact_kind": "thumbnail_main", "relative_path": "thumbnails/main.jpg", "mime_type": "image/jpeg", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": None, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"},
                {"artifact_key": "chat", "artifact_kind": "chat_sqlite", "relative_path": "chat.sqlite", "mime_type": "application/x-sqlite3", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": None, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"}
            ],
            "legacy": None,
            "extra": {"view_count": 4321},
        },
    )

    connection = open_index(streamer_root)
    try:
        upsert_media_bundle(
            connection,
            MediaBundle(
                media_key="youtube:video:K6BCs9-f0Qc",
                streamer_slug="michimochievee",
                streamer_display_name="MichiMochievee",
                platform="youtube",
                kind="video",
                source_id="K6BCs9-f0Qc",
                source_url="https://www.youtube.com/watch?v=K6BCs9-f0Qc",
                canonical_url="https://www.youtube.com/watch?v=K6BCs9-f0Qc",
                folder_relpath="youtube/videos/2025-02-23T03-11-53Z_K6BCs9-f0Qc_test-video",
                folder_name=folder.name,
                manifest_relpath="youtube/videos/2025-02-23T03-11-53Z_K6BCs9-f0Qc_test-video/manifest.json",
                title="Native YouTube Video",
                title_slug="test-video",
                description="YT description",
                language="en",
                published_at="2025-02-23T03:11:53Z",
                started_at="2025-02-23T03:11:53Z",
                ended_at=None,
                archived_at="2026-03-19T00:00:00Z",
                folder_timestamp="2025-02-23T03-11-53Z",
                duration_seconds=1800,
                visibility="public",
                ingest_status="complete",
                has_chat=True,
                has_hls=True,
                main_thumbnail_relpath="youtube/videos/2025-02-23T03-11-53Z_K6BCs9-f0Qc_test-video/thumbnails/main.jpg",
                primary_playback_relpath="youtube/videos/2025-02-23T03-11-53Z_K6BCs9-f0Qc_test-video/hls/master.m3u8",
                chat_relpath="youtube/videos/2025-02-23T03-11-53Z_K6BCs9-f0Qc_test-video/chat.sqlite",
                events_relpath="youtube/videos/2025-02-23T03-11-53Z_K6BCs9-f0Qc_test-video/events.json",
                record_origin="native_v2",
                is_legacy=False,
                legacy_contract=None,
                created_at="2026-03-19T00:00:00Z",
                updated_at="2026-03-19T00:00:00Z",
                tags=["yt"],
                artifacts=[
                    ArtifactRecord("manifest", "manifest_json", "manifest.json", "manifest.json", "application/json", 0, None, None, None, None, 0, "2026-03-19T00:00:00Z", "primary"),
                    ArtifactRecord("events", "events_json", "events.json", "events.json", "application/json", 0, None, None, None, None, 0, "2026-03-19T00:00:00Z", "primary"),
                    ArtifactRecord("source_video", "source_video", "videos/source.mp4", "source.mp4", "video/mp4", 8, None, None, None, 1800, 0, "2026-03-19T00:00:00Z", "primary"),
                    ArtifactRecord("hls_master", "hls_playlist", "hls/master.m3u8", "master.m3u8", "application/vnd.apple.mpegurl", 0, None, None, None, 1800, 0, "2026-03-19T00:00:00Z", "playback"),
                    ArtifactRecord("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", "main.jpg", "image/jpeg", 0, None, None, None, None, 0, "2026-03-19T00:00:00Z", "primary"),
                    ArtifactRecord("chat", "chat_sqlite", "chat.sqlite", "chat.sqlite", "application/x-sqlite3", 0, None, None, None, None, 0, "2026-03-19T00:00:00Z", "primary"),
                ],
                aliases=[
                    AliasRecord("legacy_vod_id", "yt-vK6BCs9-f0Qc"),
                    AliasRecord("legacy_website_media_id", "yt-vK6BCs9-f0Qc"),
                    AliasRecord("folder_name", folder.name),
                ],
                chat_stats=ChatStatsRecord(1, "2025-02-23T03:12:00Z", "2025-02-23T03:12:00Z", 1, "2026-03-19T00:00:00Z"),
            ),
        )
        connection.commit()
    finally:
        connection.close()


def test_youtube_items_visible_in_browse_and_player(website_fixture) -> None:
    _add_native_youtube_item(website_fixture)
    client = website_fixture["client"]

    browse_response = client.get("/api/browse?type=vods&limit=20")
    assert browse_response.status_code == 200
    payload = browse_response.get_json()
    youtube_items = [item for item in payload["results"] if item["platform"] == "youtube"]
    assert youtube_items
    assert any(item["media_key"] == "youtube:video:K6BCs9-f0Qc" for item in youtube_items)

    item_response = client.get("/api/item/yt-vK6BCs9-f0Qc")
    assert item_response.status_code == 200
    item = item_response.get_json()
    assert item["media_key"] == "youtube:video:K6BCs9-f0Qc"
    assert item["platform"] == "youtube"

    media_response = client.get(f"/api/media/vod/{quote('youtube:video:K6BCs9-f0Qc', safe='')}")
    assert media_response.status_code == 200
    assert b"/api/media/file/" in media_response.data

    chat_response = client.get("/api/chat/yt-vK6BCs9-f0Qc?limit=10")
    assert chat_response.status_code == 200
    assert len(chat_response.get_json()["messages"]) == 1

    player_response = client.get("/player.html?id=yt-vK6BCs9-f0Qc&type=vod")
    assert player_response.status_code == 200
    assert b"player-script-main.js" in player_response.data
