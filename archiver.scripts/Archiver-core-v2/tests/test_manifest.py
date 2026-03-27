from __future__ import annotations

from copy import deepcopy

import pytest
from pydantic import ValidationError

from archiver_core.schema.manifest import ManifestV2


def manifest_payload() -> dict:
    return {
        "schema_version": 2,
        "manifest_type": "media",
        "record_origin": "native_v2",
        "media_key": "twitch:vod:2125456565",
        "streamer": {
            "slug": "michimochievee",
            "display_name": "MichiMochievee",
        },
        "source": {
            "platform": "twitch",
            "kind": "vod",
            "source_id": "2125456565",
            "channel_id": "123456789",
            "channel_login": "michimochievee",
            "channel_display_name": "MichiMochievee",
            "source_url": "https://www.twitch.tv/videos/2125456565",
            "canonical_url": "https://www.twitch.tv/videos/2125456565",
        },
        "naming": {
            "folder_timestamp": "2025-02-23T03-11-53Z",
            "folder_name": "2025-02-23T03-11-53Z_2125456565_some-title",
            "title_slug": "some-title",
        },
        "content": {
            "title": "Some Title",
            "description": "Optional description",
            "language": "ja",
            "tags": ["karaoke", "singing"],
        },
        "timing": {
            "published_at": "2025-02-23T03:11:53Z",
            "started_at": "2025-02-23T03:11:53Z",
            "ended_at": "2025-02-23T06:40:12Z",
            "archived_at": "2026-03-18T14:22:31Z",
            "duration_seconds": 12499,
        },
        "status": {
            "ingest_status": "complete",
            "visibility": "public",
            "has_chat": True,
            "has_hls": True,
            "is_live_source": False,
        },
        "artifacts": [
            {
                "artifact_key": "manifest",
                "artifact_kind": "manifest_json",
                "relative_path": "manifest.json",
                "mime_type": "application/json",
                "byte_size": 4096,
                "sha256": None,
                "width": None,
                "height": None,
                "duration_seconds": None,
                "sort_order": 0,
                "created_at": "2026-03-18T14:22:31Z",
                "role": "primary",
            },
            {
                "artifact_key": "events",
                "artifact_kind": "events_json",
                "relative_path": "events.json",
                "mime_type": "application/json",
                "byte_size": 2048,
                "sha256": None,
                "width": None,
                "height": None,
                "duration_seconds": None,
                "sort_order": 0,
                "created_at": "2026-03-18T14:22:31Z",
                "role": "primary",
            },
            {
                "artifact_key": "chat",
                "artifact_kind": "chat_sqlite",
                "relative_path": "chat.sqlite",
                "mime_type": "application/x-sqlite3",
                "byte_size": 10485760,
                "sha256": None,
                "width": None,
                "height": None,
                "duration_seconds": None,
                "sort_order": 0,
                "created_at": "2026-03-18T14:22:31Z",
                "role": "primary",
            },
            {
                "artifact_key": "source_video",
                "artifact_kind": "source_video",
                "relative_path": "videos/source.mp4",
                "mime_type": "video/mp4",
                "byte_size": 4587340032,
                "sha256": None,
                "width": 1920,
                "height": 1080,
                "duration_seconds": 12499,
                "sort_order": 0,
                "created_at": "2026-03-18T14:22:31Z",
                "role": "primary",
            },
            {
                "artifact_key": "hls_master",
                "artifact_kind": "hls_playlist",
                "relative_path": "hls/master.m3u8",
                "mime_type": "application/vnd.apple.mpegurl",
                "byte_size": 16384,
                "sha256": None,
                "width": None,
                "height": None,
                "duration_seconds": 12499,
                "sort_order": 0,
                "created_at": "2026-03-18T14:22:31Z",
                "role": "playback",
            },
            {
                "artifact_key": "thumb_main",
                "artifact_kind": "thumbnail_main",
                "relative_path": "thumbnails/main.jpg",
                "mime_type": "image/jpeg",
                "byte_size": 182734,
                "sha256": None,
                "width": 1280,
                "height": 720,
                "duration_seconds": None,
                "sort_order": 0,
                "created_at": "2026-03-18T14:22:31Z",
                "role": "primary",
            },
        ],
        "legacy": None,
        "extra": {},
    }


def test_manifest_example_passes() -> None:
    manifest = ManifestV2.model_validate(manifest_payload())
    assert manifest.media_key == "twitch:vod:2125456565"


def test_manifest_rejects_missing_required_field() -> None:
    payload = manifest_payload()
    del payload["extra"]
    with pytest.raises(ValidationError):
        ManifestV2.model_validate(payload)


def test_manifest_rejects_negative_duration() -> None:
    payload = manifest_payload()
    payload["timing"]["duration_seconds"] = -1
    with pytest.raises(ValidationError):
        ManifestV2.model_validate(payload)


def test_manifest_rejects_windows_style_artifact_paths() -> None:
    payload = manifest_payload()
    payload["artifacts"][0]["relative_path"] = "videos\\source.mp4"
    with pytest.raises(ValidationError):
        ManifestV2.model_validate(payload)


def test_manifest_rejects_bad_enum_value() -> None:
    payload = manifest_payload()
    payload["status"]["visibility"] = "members_only"
    with pytest.raises(ValidationError):
        ManifestV2.model_validate(payload)


def test_manifest_requires_legacy_block_for_migrated_legacy() -> None:
    payload = manifest_payload()
    payload["record_origin"] = "migrated_legacy"
    payload["legacy"] = {
        "legacy_contract": "twitch_v1_livestream_metadata_json",
        "legacy_folder_relpath": "twitch/livestreams/old-folder-name",
        "notes": "Indexed from legacy layout without rewrite",
    }
    manifest = ManifestV2.model_validate(payload)
    assert manifest.legacy is not None


def test_manifest_rejects_incorrect_media_key() -> None:
    payload = manifest_payload()
    payload["media_key"] = "twitch:vod:wrong"
    with pytest.raises(ValidationError):
        ManifestV2.model_validate(payload)


def test_manifest_rejects_duplicate_artifact_keys() -> None:
    payload = manifest_payload()
    duplicate = deepcopy(payload["artifacts"][0])
    duplicate["relative_path"] = "manifest-copy.json"
    payload["artifacts"].append(duplicate)
    with pytest.raises(ValidationError):
        ManifestV2.model_validate(payload)
