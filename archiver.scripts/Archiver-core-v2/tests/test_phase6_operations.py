from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path
from types import SimpleNamespace

from archiver_core.adapters.emotes.write import refresh_emotes
from archiver_core.adapters.twitch.ingest_live import (
    append_live_chat_messages,
    finalize_twitch_live_session,
    ingest_twitch_live_session,
    poll_twitch_live_status,
    reconcile_live_sessions,
)
from archiver_core.config import resolve_twitch_streamer_config
from archiver_core.importers import import_archive_org_twitch_zip, import_legacy_archive
from archiver_core.index import get_media_item, open_index
from archiver_core.operations import (
    append_error_record,
    append_run_record,
    enqueue_job,
    get_live_monitor_state,
    get_live_sessions,
    list_error_records,
    list_run_records,
    load_queue,
    move_queue_item,
    remove_queue_item,
    set_queue_item_status,
)


class DummyResponse:
    def __init__(self, payload=None, content: bytes = b""):
        self._payload = payload or {}
        self.content = content

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


def test_poll_twitch_live_status(monkeypatch) -> None:
    captured = {}

    def fake_get(url, headers, params, timeout):
        captured["params"] = params
        return DummyResponse({"data": [{"id": "stream-1"}]})

    monkeypatch.setattr("archiver_core.adapters.twitch.ingest_live.requests.get", fake_get)
    from archiver_core.config.streamer import TwitchAuthConfig

    rows = poll_twitch_live_status(TwitchAuthConfig("client", "token"), ["michimochievee", "other"])
    assert rows[0]["id"] == "stream-1"
    assert ("user_login", "michimochievee") in captured["params"]


def _stub_live_media(monkeypatch) -> None:
    def fake_start(channel_login, output_path):
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"live-video")
        return SimpleNamespace(pid=1234)

    def fake_thumb(thumbnail_url, output_path):
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"thumb")
        return target

    def fake_hls(machine, *, input_mp4_path, hls_dir):
        output_dir = Path(hls_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "stream.m3u8").write_text("#EXTM3U\n", encoding="utf-8")
        master = output_dir / "master.m3u8"
        master.write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nstream.m3u8\n", encoding="utf-8")
        return master

    monkeypatch.setattr("archiver_core.adapters.twitch.ingest_live.start_live_recording", fake_start)
    monkeypatch.setattr("archiver_core.adapters.twitch.ingest_live.save_main_thumbnail", fake_thumb)
    monkeypatch.setattr("archiver_core.adapters.twitch.ingest_live.package_hls", fake_hls)


def test_ingest_and_finalize_twitch_live_session(tmp_path: Path, monkeypatch) -> None:
    _stub_live_media(monkeypatch)
    config = resolve_twitch_streamer_config(
        "MichiMochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
        create_if_missing=True,
    )

    session = ingest_twitch_live_session(
        config,
        {
            "id": "314452023401",
            "user_id": "123",
            "user_login": "michimochievee",
            "user_name": "MichiMochievee",
            "title": "Live Test Session",
            "started_at": "2026-03-19T00:00:00Z",
            "thumbnail_url": "https://example/thumb.jpg",
            "language": "en",
        },
    )
    assert Path(session["chat_db_path"]).is_file()
    assert "314452023401" in get_live_sessions(config.context)

    append_live_chat_messages(
        session["chat_db_path"],
        [
            {
                "sequence": 1,
                "message_id": "m1",
                "occurred_at": "2026-03-19T00:00:10Z",
                "offset_seconds": 10,
                "author_id": "u1",
                "author_display_name": "viewer",
                "body_text": "hello live",
            }
        ],
    )
    result = finalize_twitch_live_session(config, session)
    assert Path(result["manifest_path"]).is_file()
    assert "314452023401" not in get_live_sessions(config.context)

    connection = open_index(config.context.streamer_root)
    try:
        item = get_media_item(connection, "twitch:livestream:314452023401")
        assert item is not None
        assert item["record_origin"] == "native_v2"
    finally:
        connection.close()


def test_reconcile_live_sessions_starts_and_finalizes(tmp_path: Path, monkeypatch) -> None:
    _stub_live_media(monkeypatch)
    states = [
        [
            {
                "id": "999999",
                "user_id": "123",
                "user_login": "michimochievee",
                "user_name": "MichiMochievee",
                "title": "Reconcile Live",
                "started_at": "2026-03-19T00:00:00Z",
                "thumbnail_url": "https://example/thumb.jpg",
                "language": "en",
            }
        ],
        [],
    ]
    monkeypatch.setattr(
        "archiver_core.adapters.twitch.ingest_live.poll_twitch_live_status",
        lambda auth, channels: states.pop(0),
    )

    first = reconcile_live_sessions(
        "MichiMochievee",
        ["michimochievee"],
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )
    second = reconcile_live_sessions(
        "MichiMochievee",
        ["michimochievee"],
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )
    assert first["started"] == ["999999"]
    assert second["finalized"] == ["999999"]


def test_refresh_emotes_and_rerun(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "archiver_core.adapters.emotes.write.fetch_7tv_emotes",
        lambda config: [
            {"name": "OMEGALUL", "id": "7tv1", "source": "7tv", "animated": True, "owner": "owner", "download_url": "https://example/7tv.webp", "extension": "webp", "tags": []}
        ],
    )
    monkeypatch.setattr(
        "archiver_core.adapters.emotes.write.fetch_twitch_emotes",
        lambda config: [
            {"name": "Kappa", "id": "25", "source": "official", "animated": False, "owner": "Twitch", "download_url": "https://example/kappa.png", "extension": "png", "tags": []}
        ],
    )
    monkeypatch.setattr(
        "archiver_core.adapters.emotes.write.requests.get",
        lambda url, timeout=30: DummyResponse(content=b"img"),
    )

    first = refresh_emotes(
        "MichiMochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )
    second = refresh_emotes(
        "MichiMochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )

    streamer_root = tmp_path / "persons" / "MichiMochievee"
    assert (streamer_root / "emotes" / "7tv" / "metadata.json").is_file()
    assert (streamer_root / "emotes" / "official" / "metadata.json").is_file()
    assert first["7tv"]["added"] == 1
    assert second["official"]["unchanged"] == 1


def test_archive_org_and_generic_importers(tmp_path: Path) -> None:
    archive_dir = tmp_path / "archive_src"
    archive_dir.mkdir()
    info_payload = {
        "id": "2125456565",
        "title": "Archive Import VOD",
        "timestamp": 1713758402,
        "duration": 120,
        "webpage_url": "https://www.twitch.tv/videos/2125456565",
        "language": "en",
        "tags": ["imported"],
    }
    (archive_dir / "vod.info.json").write_text(json.dumps(info_payload), encoding="utf-8")
    (archive_dir / "vod.mp4").write_bytes(b"archive-video")
    (archive_dir / "vod.jpg").write_bytes(b"thumb")
    (archive_dir / "vod - Chat.json").write_text(
        json.dumps(
            {
                "comments": [
                    {
                        "_id": "c1",
                        "created_at": "2025-02-01T00:00:10Z",
                        "content_offset_seconds": 10,
                        "commenter": {"display_name": "viewer", "_id": "u1", "logo": ""},
                        "message": {"body": "hello", "bits_spent": 0, "user_color": "#fff"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    zip_path = tmp_path / "archive.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for file_path in archive_dir.iterdir():
            archive.write(file_path, arcname=file_path.name)

    archive_result = import_archive_org_twitch_zip("MichiMochievee", zip_path, persons_root=tmp_path / "persons")
    assert Path(archive_result["manifest_path"]).is_file()

    generic_root = tmp_path / "generic_import"
    generic_root.mkdir()
    (generic_root / "random.mp4").write_bytes(b"generic-video")
    generic_result = import_legacy_archive("MichiMochievee", generic_root, persons_root=tmp_path / "persons")
    assert "_legacy/imports" in generic_result["folder"].replace("\\", "/")


def test_operation_state_helpers(tmp_path: Path) -> None:
    context = resolve_twitch_streamer_config(
        "MichiMochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
        create_if_missing=True,
    ).context
    item = enqueue_job(context, "twitch_vod_ingest", {"vod_id": "123"})
    assert load_queue(context)[0]["job_id"] == item["job_id"]
    moved = move_queue_item(context, item["job_id"], 0)
    assert moved[0]["job_id"] == item["job_id"]
    set_queue_item_status(context, item["job_id"], "running")
    append_run_record(context, {"run_id": "r1", "job_type": "twitch_vod_ingest"})
    append_error_record(context, {"run_id": "r1", "job_type": "twitch_vod_ingest", "error": "boom"})
    assert list_run_records(context)[0]["run_id"] == "r1"
    assert list_error_records(context)[0]["error"] == "boom"
    assert remove_queue_item(context, item["job_id"]) is True
