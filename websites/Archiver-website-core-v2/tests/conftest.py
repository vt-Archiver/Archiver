from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from archiver_core.index import open_index, upsert_media_bundle
from archiver_core.models import AliasRecord, ArtifactRecord, ChatStatsRecord, MediaBundle
from archiver_core.writers.events_writer import write_events
from archiver_core.writers.manifest_writer import write_manifest
from archiver_website_core.app_factory import create_app


def _write_bytes(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _create_legacy_chat_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE chat_messages (
                message_id TEXT PRIMARY KEY,
                message_sent_absolute TEXT,
                message_sent_offset INTEGER,
                user_name TEXT,
                user_id TEXT,
                user_logo TEXT,
                message_body TEXT,
                bits INTEGER,
                color TEXT
            )
            """
        )
        connection.executemany(
            "INSERT INTO chat_messages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("legacy-1", "2025-02-01T00:00:10Z", 10, "legacyUser", "u1", "", "hello legacy", 0, "#FFFFFF"),
                ("legacy-2", "2025-02-01T00:01:10Z", 70, "legacyUser2", "u2", "", "world legacy", 100, "#00FF00"),
            ],
        )
        connection.commit()
    finally:
        connection.close()


def _site_config() -> dict:
    return {
        "site_name": "Michi Mochievee Archive",
        "streamer_slug": "MichiMochievee",
        "api_base_url": "/api",
        "streamer": {
            "name": "Michi Mochievee",
            "pfp_url": "https://example.com/pfp.png",
            "socials": {},
            "language": ["en"],
        },
        "resources": {},
        "themes": [],
    }


@pytest.fixture
def website_fixture(tmp_path: Path):
    persons_root = tmp_path / "persons"
    streamer_root = persons_root / "MichiMochievee"
    (streamer_root / "person").mkdir(parents=True, exist_ok=True)

    native_folder = streamer_root / "twitch" / "vods" / "2025-02-23T03-11-53Z_2125456565_test-vod"
    _write_bytes(native_folder / "videos" / "source.mp4", b"native-video")
    _write_bytes(native_folder / "thumbnails" / "main.jpg", b"thumb")
    (native_folder / "hls").mkdir(parents=True, exist_ok=True)
    (native_folder / "hls" / "master.m3u8").write_text(
        "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nstream.m3u8\n",
        encoding="utf-8",
    )
    (native_folder / "hls" / "stream.m3u8").write_text(
        "#EXTM3U\n#EXTINF:6.0,\nsegment_00000.ts\n",
        encoding="utf-8",
    )
    _write_bytes(native_folder / "hls" / "segment_00000.ts", b"segment")

    write_events(
        native_folder,
        {
            "schema_version": 2,
            "events_type": "media_events",
            "media_key": "twitch:vod:2125456565",
            "events": [],
        },
    )
    write_manifest(
        native_folder,
        {
            "schema_version": 2,
            "manifest_type": "media",
            "record_origin": "native_v2",
            "media_key": "twitch:vod:2125456565",
            "streamer": {"slug": "michimochievee", "display_name": "MichiMochievee"},
            "source": {
                "platform": "twitch",
                "kind": "vod",
                "source_id": "2125456565",
                "source_url": "https://www.twitch.tv/videos/2125456565",
                "canonical_url": "https://www.twitch.tv/videos/2125456565",
                "channel_id": "123",
                "channel_login": "michimochievee",
                "channel_display_name": "MichiMochievee",
            },
            "naming": {
                "folder_timestamp": "2025-02-23T03-11-53Z",
                "folder_name": native_folder.name,
                "title_slug": "test-vod",
            },
            "content": {"title": "Native Test VOD", "description": "Native description", "language": "en", "tags": []},
            "timing": {
                "published_at": "2025-02-23T03:11:53Z",
                "started_at": "2025-02-23T03:11:53Z",
                "ended_at": None,
                "archived_at": "2026-03-19T00:00:00Z",
                "duration_seconds": 3723,
            },
            "status": {
                "ingest_status": "complete",
                "visibility": "public",
                "has_chat": False,
                "has_hls": True,
                "is_live_source": False,
            },
            "artifacts": [
                {"artifact_key": "manifest", "artifact_kind": "manifest_json", "relative_path": "manifest.json", "mime_type": "application/json", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": None, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"},
                {"artifact_key": "events", "artifact_kind": "events_json", "relative_path": "events.json", "mime_type": "application/json", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": None, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"},
                {"artifact_key": "source_video", "artifact_kind": "source_video", "relative_path": "videos/source.mp4", "mime_type": "video/mp4", "byte_size": 11, "sha256": None, "width": None, "height": None, "duration_seconds": 3723, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"},
                {"artifact_key": "hls_master", "artifact_kind": "hls_playlist", "relative_path": "hls/master.m3u8", "mime_type": "application/vnd.apple.mpegurl", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": 3723, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "playback"},
                {"artifact_key": "thumbnail_main", "artifact_kind": "thumbnail_main", "relative_path": "thumbnails/main.jpg", "mime_type": "image/jpeg", "byte_size": 0, "sha256": None, "width": None, "height": None, "duration_seconds": None, "sort_order": 0, "created_at": "2026-03-19T00:00:00Z", "role": "primary"}
            ],
            "legacy": None,
            "extra": {"view_count": 1234},
        },
    )

    legacy_folder = streamer_root / "twitch" / "vods" / "2025-02-01T00-00-00Z_1111111111_legacy-vod"
    _write_bytes(legacy_folder / "videos" / "source.mp4", b"legacy-video")
    _write_bytes(legacy_folder / "thumbnails" / "main.jpg", b"thumb")
    _create_legacy_chat_db(legacy_folder / "chat.vod.sqlite")

    suggestion_folder = streamer_root / "twitch" / "vods" / "2025-02-24T03-11-53Z_3333333333_second-vod"
    _write_bytes(suggestion_folder / "videos" / "source.mp4", b"suggestion")
    _write_bytes(suggestion_folder / "thumbnails" / "main.jpg", b"thumb")

    emote_root = streamer_root / "twitch" / "emotes" / "official"
    _write_bytes(emote_root / "25_Kappa.webp", b"webp")

    connection = open_index(streamer_root)
    try:
        upsert_media_bundle(
            connection,
            MediaBundle(
                media_key="twitch:vod:2125456565",
                streamer_slug="michimochievee",
                streamer_display_name="MichiMochievee",
                platform="twitch",
                kind="vod",
                source_id="2125456565",
                source_url="https://www.twitch.tv/videos/2125456565",
                canonical_url="https://www.twitch.tv/videos/2125456565",
                folder_relpath="twitch/vods/2025-02-23T03-11-53Z_2125456565_test-vod",
                folder_name=native_folder.name,
                manifest_relpath="twitch/vods/2025-02-23T03-11-53Z_2125456565_test-vod/manifest.json",
                title="Native Test VOD",
                title_slug="test-vod",
                description="Native description",
                language="en",
                published_at="2025-02-23T03:11:53Z",
                started_at="2025-02-23T03:11:53Z",
                ended_at=None,
                archived_at="2026-03-19T00:00:00Z",
                folder_timestamp="2025-02-23T03-11-53Z",
                duration_seconds=3723,
                visibility="public",
                ingest_status="complete",
                has_chat=False,
                has_hls=True,
                main_thumbnail_relpath="twitch/vods/2025-02-23T03-11-53Z_2125456565_test-vod/thumbnails/main.jpg",
                primary_playback_relpath="twitch/vods/2025-02-23T03-11-53Z_2125456565_test-vod/hls/master.m3u8",
                chat_relpath=None,
                events_relpath="twitch/vods/2025-02-23T03-11-53Z_2125456565_test-vod/events.json",
                record_origin="native_v2",
                is_legacy=False,
                legacy_contract=None,
                created_at="2026-03-19T00:00:00Z",
                updated_at="2026-03-19T00:00:00Z",
                artifacts=[
                    ArtifactRecord("manifest", "manifest_json", "manifest.json", "manifest.json", "application/json", 0, None, None, None, None, 0, "2026-03-19T00:00:00Z", "primary"),
                    ArtifactRecord("events", "events_json", "events.json", "events.json", "application/json", 0, None, None, None, None, 0, "2026-03-19T00:00:00Z", "primary"),
                    ArtifactRecord("source_video", "source_video", "videos/source.mp4", "source.mp4", "video/mp4", 11, None, None, None, 3723, 0, "2026-03-19T00:00:00Z", "primary"),
                    ArtifactRecord("hls_master", "hls_playlist", "hls/master.m3u8", "master.m3u8", "application/vnd.apple.mpegurl", 0, None, None, None, 3723, 0, "2026-03-19T00:00:00Z", "playback"),
                    ArtifactRecord("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", "main.jpg", "image/jpeg", 0, None, None, None, None, 0, "2026-03-19T00:00:00Z", "primary"),
                ],
                aliases=[
                    AliasRecord("legacy_vod_id", "v2125456565"),
                    AliasRecord("legacy_website_media_id", "v2125456565"),
                    AliasRecord("folder_name", native_folder.name),
                ],
            ),
        )
        upsert_media_bundle(
            connection,
            MediaBundle(
                media_key="twitch:vod:1111111111",
                streamer_slug="michimochievee",
                streamer_display_name="MichiMochievee",
                platform="twitch",
                kind="vod",
                source_id="1111111111",
                source_url="https://www.twitch.tv/videos/1111111111",
                canonical_url="https://www.twitch.tv/videos/1111111111",
                folder_relpath="twitch/vods/2025-02-01T00-00-00Z_1111111111_legacy-vod",
                folder_name=legacy_folder.name,
                manifest_relpath=None,
                title="Legacy Indexed VOD",
                title_slug="legacy-vod",
                description="Legacy description",
                language="en",
                published_at="2025-02-01T00:00:00Z",
                started_at="2025-02-01T00:00:00Z",
                ended_at=None,
                archived_at="2026-03-18T00:00:00Z",
                folder_timestamp="2025-02-01T00-00-00Z",
                duration_seconds=1800,
                visibility="public",
                ingest_status="indexed_legacy",
                has_chat=True,
                has_hls=False,
                main_thumbnail_relpath="twitch/vods/2025-02-01T00-00-00Z_1111111111_legacy-vod/thumbnails/main.jpg",
                primary_playback_relpath="twitch/vods/2025-02-01T00-00-00Z_1111111111_legacy-vod/videos/source.mp4",
                chat_relpath="twitch/vods/2025-02-01T00-00-00Z_1111111111_legacy-vod/chat.vod.sqlite",
                events_relpath=None,
                record_origin="legacy_scan",
                is_legacy=True,
                legacy_contract="twitch_rich_vod_metadata_vod_json",
                created_at="2026-03-18T00:00:00Z",
                updated_at="2026-03-18T00:00:00Z",
                artifacts=[
                    ArtifactRecord("source_video", "source_video", "videos/source.mp4", "source.mp4", "video/mp4", 12, None, None, None, 1800, 0, "2026-03-18T00:00:00Z", "primary"),
                    ArtifactRecord("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", "main.jpg", "image/jpeg", 0, None, None, None, None, 0, "2026-03-18T00:00:00Z", "primary"),
                    ArtifactRecord("chat_sqlite", "chat_sqlite", "chat.vod.sqlite", "chat.vod.sqlite", "application/x-sqlite3", 0, None, None, None, None, 0, "2026-03-18T00:00:00Z", "primary"),
                ],
                aliases=[
                    AliasRecord("legacy_vod_id", "v1111111111"),
                    AliasRecord("legacy_website_media_id", "v1111111111"),
                    AliasRecord("folder_name", legacy_folder.name),
                ],
                chat_stats=ChatStatsRecord(2, "2025-02-01T00:00:10Z", "2025-02-01T00:01:10Z", 2, "2026-03-18T00:00:00Z"),
            ),
        )
        upsert_media_bundle(
            connection,
            MediaBundle(
                media_key="twitch:vod:3333333333",
                streamer_slug="michimochievee",
                streamer_display_name="MichiMochievee",
                platform="twitch",
                kind="vod",
                source_id="3333333333",
                source_url="https://www.twitch.tv/videos/3333333333",
                canonical_url="https://www.twitch.tv/videos/3333333333",
                folder_relpath="twitch/vods/2025-02-24T03-11-53Z_3333333333_second-vod",
                folder_name=suggestion_folder.name,
                manifest_relpath=None,
                title="Suggestion VOD",
                title_slug="second-vod",
                description="Suggestion description",
                language="en",
                published_at="2025-02-24T03:11:53Z",
                started_at="2025-02-24T03:11:53Z",
                ended_at=None,
                archived_at="2026-03-18T00:00:00Z",
                folder_timestamp="2025-02-24T03-11-53Z",
                duration_seconds=1200,
                visibility="public",
                ingest_status="indexed_legacy",
                has_chat=False,
                has_hls=False,
                main_thumbnail_relpath="twitch/vods/2025-02-24T03-11-53Z_3333333333_second-vod/thumbnails/main.jpg",
                primary_playback_relpath="twitch/vods/2025-02-24T03-11-53Z_3333333333_second-vod/videos/source.mp4",
                chat_relpath=None,
                events_relpath=None,
                record_origin="legacy_scan",
                is_legacy=True,
                legacy_contract="twitch_minimal_vod_metadata_json",
                created_at="2026-03-18T00:00:00Z",
                updated_at="2026-03-18T00:00:00Z",
                artifacts=[
                    ArtifactRecord("source_video", "source_video", "videos/source.mp4", "source.mp4", "video/mp4", 10, None, None, None, 1200, 0, "2026-03-18T00:00:00Z", "primary"),
                    ArtifactRecord("thumbnail_main", "thumbnail_main", "thumbnails/main.jpg", "main.jpg", "image/jpeg", 0, None, None, None, None, 0, "2026-03-18T00:00:00Z", "primary"),
                ],
                aliases=[
                    AliasRecord("legacy_vod_id", "v3333333333"),
                    AliasRecord("legacy_website_media_id", "v3333333333"),
                    AliasRecord("folder_name", suggestion_folder.name),
                ],
            ),
        )
        connection.commit()
    finally:
        connection.close()

    site_root = tmp_path / "site"
    site_root.mkdir(parents=True, exist_ok=True)
    (site_root / "site.json").write_text(json.dumps(_site_config(), indent=2), encoding="utf-8")

    app = create_app(site_root, persons_root=persons_root)
    app.config["TESTING"] = True

    return {
        "app": app,
        "client": app.test_client(),
        "persons_root": persons_root,
        "streamer_root": streamer_root,
        "site_root": site_root,
    }
