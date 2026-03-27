from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from archiver_core.index import (
    delete_stale_media_items,
    get_artifacts,
    get_media_item,
    list_media_items,
    open_index,
    rebuild_streamer_index,
    resolve_alias,
    upsert_media_bundle,
    validate_streamer_index,
)
from archiver_core.legacy.select import read_folder_bundle
from archiver_core.models import AliasRecord, MediaBundle
from archiver_core.config import resolve_streamer_context
from .conftest import local_phase2_samples_available


requires_local_phase2_samples = pytest.mark.skipif(
    not local_phase2_samples_available(),
    reason="requires local sample archive data under persons/ and testing/",
)


@pytest.mark.integration
@requires_local_phase2_samples
def test_upsert_media_bundle_is_idempotent(synthetic_streamer_root: Path) -> None:
    context = resolve_streamer_context("MichiMochievee", synthetic_streamer_root.parent)
    rich_folder = synthetic_streamer_root / "twitch" / "vods"
    folder = next(path for path in rich_folder.iterdir() if (path / "metadata.vod.json").exists())
    bundle = read_folder_bundle(context, folder)

    connection = open_index(synthetic_streamer_root)
    try:
        upsert_media_bundle(connection, bundle)
        upsert_media_bundle(connection, bundle)
        row = connection.execute("SELECT COUNT(*) FROM media_items").fetchone()
        assert row[0] == 1
        artifact_row = connection.execute("SELECT COUNT(*) FROM artifacts").fetchone()
        assert artifact_row[0] == len(bundle.artifacts)
    finally:
        connection.close()


@pytest.mark.integration
@requires_local_phase2_samples
def test_rebuild_creates_valid_index_and_supports_queries(synthetic_streamer_root: Path) -> None:
    result = rebuild_streamer_index(synthetic_streamer_root)
    assert result["errors"] == []
    validation = validate_streamer_index(synthetic_streamer_root)
    assert validation["valid"] is True

    connection = open_index(synthetic_streamer_root)
    try:
        rich = get_media_item(connection, "twitch:vod:2125456565")
        assert rich is not None
        assert rich["record_origin"] == "legacy_scan"

        rich_alias = resolve_alias(connection, "legacy_vod_id", "v2125456565")
        assert rich_alias is not None
        assert rich_alias["media_key"] == "twitch:vod:2125456565"

        youtube_alias = resolve_alias(connection, "legacy_vod_id", "vK6BCs9-f0Qc")
        assert youtube_alias is not None
        assert youtube_alias["media_key"] == "youtube:video:K6BCs9-f0Qc"

        browse = list_media_items(connection, limit=20)
        assert len(browse) >= 6

        artifacts = get_artifacts(connection, "twitch:vod:2125456565")
        assert any(artifact["artifact_kind"] == "hls_playlist" for artifact in artifacts)
    finally:
        connection.close()


@pytest.mark.integration
@requires_local_phase2_samples
def test_rebuild_removes_stale_rows(synthetic_streamer_root: Path) -> None:
    first = rebuild_streamer_index(synthetic_streamer_root)
    assert first["errors"] == []

    youtube_root = synthetic_streamer_root / "youtube" / "vods"
    shutil.rmtree(next(youtube_root.iterdir()))

    second = rebuild_streamer_index(synthetic_streamer_root)
    assert second["deleted_count"] >= 1

    connection = open_index(synthetic_streamer_root)
    try:
        assert get_media_item(connection, "youtube:video:K6BCs9-f0Qc") is None
    finally:
        connection.close()


@pytest.mark.integration
@requires_local_phase2_samples
def test_rebuild_keeps_legacy_media_folders_free_of_native_sidecars(synthetic_streamer_root: Path) -> None:
    media_folders = [
        path
        for path in synthetic_streamer_root.rglob("*")
        if path.is_dir() and path.name not in {"person", "thumbnails", "videos", "hls"}
        and (
            (path / "metadata.vod.json").exists()
            or (path / "metadata.yt-vod.json").exists()
            or (path / "metadata.json").exists()
        )
    ]
    before = {
        folder: {
            "manifest": (folder / "manifest.json").exists(),
            "events": (folder / "events.json").exists(),
            "chat": (folder / "chat.sqlite").exists(),
        }
        for folder in media_folders
    }

    rebuild_streamer_index(synthetic_streamer_root)

    after = {
        folder: {
            "manifest": (folder / "manifest.json").exists(),
            "events": (folder / "events.json").exists(),
            "chat": (folder / "chat.sqlite").exists(),
        }
        for folder in media_folders
    }
    assert before == after


def test_delete_stale_media_items_handles_more_than_sqlite_variable_limit(tmp_path: Path) -> None:
    streamer_root = tmp_path / "persons" / "MichiMochievee"
    (streamer_root / "person").mkdir(parents=True, exist_ok=True)
    connection = open_index(streamer_root)
    try:
        rows = [
            (
                f"twitch:vod:{index:04d}",
                "michimochievee",
                "MichiMochievee",
                "twitch",
                "vod",
                f"{index:04d}",
                None,
                None,
                f"twitch/vods/folder-{index:04d}",
                f"folder-{index:04d}",
                None,
                f"Title {index}",
                f"title-{index}",
                None,
                None,
                None,
                None,
                None,
                "2026-03-19T00:00:00Z",
                "2026-03-19T00-00-00Z",
                None,
                "unknown",
                "indexed_legacy",
                0,
                0,
                None,
                None,
                None,
                None,
                "legacy_scan",
                1,
                "test",
                "2026-03-19T00:00:00Z",
                "2026-03-19T00:00:00Z",
            )
            for index in range(1105)
        ]
        connection.executemany(
            """
            INSERT INTO media_items(
                media_key, streamer_slug, streamer_display_name, platform, kind, source_id,
                source_url, canonical_url, folder_relpath, folder_name, manifest_relpath,
                title, title_slug, description, language, published_at, started_at, ended_at,
                archived_at, folder_timestamp, duration_seconds, visibility, ingest_status,
                has_chat, has_hls, main_thumbnail_relpath, primary_playback_relpath,
                chat_relpath, events_relpath, record_origin, is_legacy, legacy_contract,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        active = {f"twitch/vods/folder-{index:04d}" for index in range(1001)}
        deleted = delete_stale_media_items(connection, active)
        remaining = connection.execute("SELECT COUNT(*) FROM media_items").fetchone()[0]
        assert deleted == 104
        assert remaining == 1001
    finally:
        connection.close()


def test_alias_rows_can_coexist_across_platforms(tmp_path: Path) -> None:
    streamer_root = tmp_path / "persons" / "MichiMochievee"
    (streamer_root / "person").mkdir(parents=True, exist_ok=True)
    connection = open_index(streamer_root)
    try:
        twitch_bundle = MediaBundle(
            media_key="twitch:vod:12345",
            streamer_slug="michimochievee",
            streamer_display_name="MichiMochievee",
            platform="twitch",
            kind="vod",
            source_id="12345",
            source_url=None,
            canonical_url=None,
            folder_relpath="twitch/vods/folder-a",
            folder_name="folder-a",
            manifest_relpath=None,
            title="Twitch Item",
            title_slug="twitch-item",
            description=None,
            language=None,
            published_at=None,
            started_at=None,
            ended_at=None,
            archived_at="2026-03-19T00:00:00Z",
            folder_timestamp="2026-03-19T00-00-00Z",
            duration_seconds=None,
            visibility="unknown",
            ingest_status="indexed_legacy",
            has_chat=False,
            has_hls=False,
            main_thumbnail_relpath=None,
            primary_playback_relpath=None,
            chat_relpath=None,
            events_relpath=None,
            record_origin="legacy_scan",
            is_legacy=True,
            legacy_contract="test",
            created_at="2026-03-19T00:00:00Z",
            updated_at="2026-03-19T00:00:00Z",
            aliases=[AliasRecord("folder_name", "shared-folder")],
        )
        youtube_bundle = MediaBundle(
            media_key="youtube:video:12345",
            streamer_slug="michimochievee",
            streamer_display_name="MichiMochievee",
            platform="youtube",
            kind="video",
            source_id="12345",
            source_url=None,
            canonical_url=None,
            folder_relpath="youtube/videos/folder-b",
            folder_name="folder-b",
            manifest_relpath=None,
            title="YouTube Item",
            title_slug="youtube-item",
            description=None,
            language=None,
            published_at=None,
            started_at=None,
            ended_at=None,
            archived_at="2026-03-19T00:00:00Z",
            folder_timestamp="2026-03-19T00-00-00Z",
            duration_seconds=None,
            visibility="unknown",
            ingest_status="indexed_legacy",
            has_chat=False,
            has_hls=False,
            main_thumbnail_relpath=None,
            primary_playback_relpath=None,
            chat_relpath=None,
            events_relpath=None,
            record_origin="legacy_scan",
            is_legacy=True,
            legacy_contract="test",
            created_at="2026-03-19T00:00:00Z",
            updated_at="2026-03-19T00:00:00Z",
            aliases=[AliasRecord("folder_name", "shared-folder")],
        )

        upsert_media_bundle(connection, twitch_bundle)
        upsert_media_bundle(connection, youtube_bundle)
        count = connection.execute("SELECT COUNT(*) FROM legacy_aliases").fetchone()[0]
        assert count == 2
    finally:
        connection.close()
