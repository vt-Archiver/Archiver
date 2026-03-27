from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from archiver_core.adapters.twitch.ingest_vod import ingest_twitch_vod
from archiver_core.config.streamer import TwitchAuthConfig, TwitchStreamerConfig
from archiver_core.index import get_media_item, open_index
from archiver_core.workflows.ingest_one import ingest_twitch_vod_once


class DummyHTTPResponse:
    def __init__(self, content: bytes = b"thumbnail"):
        self.content = content

    def raise_for_status(self) -> None:
        return None


def _stub_discovery(monkeypatch) -> None:
    monkeypatch.setattr(
        "archiver_core.adapters.twitch.ingest_vod.get_channel_by_login",
        lambda auth, channel_login: {"id": "123", "login": channel_login, "display_name": "MichiMochievee"},
    )
    monkeypatch.setattr(
        "archiver_core.adapters.twitch.ingest_vod.get_vod_by_id",
        lambda auth, vod_id: {
            "id": vod_id,
            "user_id": "123",
            "user_login": "michimochievee",
            "user_name": "MichiMochievee",
            "title": "Test VOD Title",
            "description": "Test description",
            "created_at": "2025-02-23T03:11:53Z",
            "published_at": "2025-02-23T03:11:53Z",
            "url": f"https://www.twitch.tv/videos/{vod_id}",
            "thumbnail_url": "https://example/thumb.jpg",
            "language": "en",
            "viewable": "public",
            "duration": "1h2m3s",
        },
    )


def _stub_media(monkeypatch) -> None:
    def fake_download_source_video(machine, *, vod_url, output_path):
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"video")
        return target

    def fake_package_hls(machine, *, input_mp4_path, hls_dir):
        output_dir = Path(hls_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "stream.m3u8").write_text("#EXTM3U\n", encoding="utf-8")
        master = output_dir / "master.m3u8"
        master.write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nstream.m3u8\n", encoding="utf-8")
        return master

    monkeypatch.setattr("archiver_core.adapters.twitch.ingest_vod.download_source_video", fake_download_source_video)
    monkeypatch.setattr("archiver_core.adapters.twitch.ingest_vod.package_hls", fake_package_hls)
    monkeypatch.setattr(
        "archiver_core.media.thumbnails.requests.get",
        lambda url, timeout=30, headers=None: DummyHTTPResponse(),
    )


def test_ingest_twitch_vod_writes_native_layout(tmp_path: Path, monkeypatch) -> None:
    _stub_discovery(monkeypatch)
    _stub_media(monkeypatch)

    from archiver_core.config import resolve_machine_config, resolve_streamer_context

    streamer_root = tmp_path / "persons" / "MichiMochievee"
    (streamer_root / "person").mkdir(parents=True, exist_ok=True)
    config = TwitchStreamerConfig(
        context=resolve_streamer_context("MichiMochievee", tmp_path / "persons"),
        machine=resolve_machine_config(),
        auth=TwitchAuthConfig(client_id="client", access_token="token"),
    )

    result = ingest_twitch_vod(config, vod_id="2125456565", channel_login="michimochievee")
    folder = Path(result["folder"])
    assert (folder / "videos" / "source.mp4").is_file()
    assert (folder / "hls" / "master.m3u8").is_file()
    assert (folder / "thumbnails" / "main.jpg").is_file()
    assert (folder / "events.json").is_file()
    assert (folder / "manifest.json").is_file()

    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["media_key"] == "twitch:vod:2125456565"
    assert manifest["status"]["has_chat"] is False
    assert manifest["status"]["has_hls"] is True

    connection = open_index(config.context.streamer_root)
    try:
        item = get_media_item(connection, "twitch:vod:2125456565")
        assert item is not None
        assert item["record_origin"] == "native_v2"
    finally:
        connection.close()


def test_ingest_twitch_vod_is_restart_safe(tmp_path: Path, monkeypatch) -> None:
    _stub_discovery(monkeypatch)
    _stub_media(monkeypatch)

    result1 = ingest_twitch_vod_once(
        "MichiMochievee",
        "2125456565",
        channel_login="michimochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )
    result2 = ingest_twitch_vod_once(
        "MichiMochievee",
        "2125456565",
        channel_login="michimochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )
    assert result1["folder"] == result2["folder"]
    assert Path(result1["manifest_path"]).is_file()


def test_ingest_twitch_vod_reuses_existing_folder_when_title_changes(tmp_path: Path, monkeypatch) -> None:
    _stub_media(monkeypatch)

    monkeypatch.setattr(
        "archiver_core.adapters.twitch.ingest_vod.get_channel_by_login",
        lambda auth, channel_login: {"id": "123", "login": channel_login, "display_name": "MichiMochievee"},
    )
    titles = iter(["First Title", "Corrected Title"])
    monkeypatch.setattr(
        "archiver_core.adapters.twitch.ingest_vod.get_vod_by_id",
        lambda auth, vod_id: {
            "id": vod_id,
            "user_id": "123",
            "user_login": "michimochievee",
            "user_name": "MichiMochievee",
            "title": next(titles),
            "description": "Test description",
            "created_at": "2025-02-23T03:11:53Z",
            "published_at": "2025-02-23T03:11:53Z",
            "url": f"https://www.twitch.tv/videos/{vod_id}",
            "thumbnail_url": "https://example/thumb.jpg",
            "language": "en",
            "viewable": "public",
            "duration": "1h2m3s",
        },
    )

    result1 = ingest_twitch_vod_once(
        "MichiMochievee",
        "2125456565",
        channel_login="michimochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )
    result2 = ingest_twitch_vod_once(
        "MichiMochievee",
        "2125456565",
        channel_login="michimochievee",
        persons_root=tmp_path / "persons",
        client_id="client",
        access_token="token",
    )

    assert result1["folder"] == result2["folder"]
    manifest = json.loads(Path(result2["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["content"]["title"] == "Corrected Title"
    assert manifest["naming"]["title_slug"] == "first-title"


def test_ingest_failure_does_not_write_completed_manifest(tmp_path: Path, monkeypatch) -> None:
    _stub_discovery(monkeypatch)

    def failing_download(*args, **kwargs):
        raise RuntimeError("download failed")

    monkeypatch.setattr("archiver_core.adapters.twitch.ingest_vod.download_source_video", failing_download)

    from archiver_core.config import resolve_machine_config, resolve_streamer_context

    streamer_root = tmp_path / "persons" / "MichiMochievee"
    (streamer_root / "person").mkdir(parents=True, exist_ok=True)
    config = TwitchStreamerConfig(
        context=resolve_streamer_context("MichiMochievee", tmp_path / "persons"),
        machine=resolve_machine_config(),
        auth=TwitchAuthConfig(client_id="client", access_token="token"),
    )

    try:
        ingest_twitch_vod(config, vod_id="2125456565", channel_login="michimochievee")
    except RuntimeError as exc:
        assert "download failed" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("Expected ingest to fail")

    vod_root = streamer_root / "twitch" / "vods"
    assert vod_root.exists()
    folder = next(vod_root.iterdir())
    assert not (folder / "manifest.json").exists()


def test_cli_discover_and_ingest(monkeypatch, tmp_path: Path, capsys) -> None:
    _stub_discovery(monkeypatch)
    _stub_media(monkeypatch)

    monkeypatch.setattr(
        "archiver_core.cli.twitch.get_channel_by_login",
        lambda auth, channel: {"id": "123", "login": channel, "display_name": "MichiMochievee"},
    )
    monkeypatch.setattr(
        "archiver_core.cli.twitch.list_channel_vods",
        lambda auth, channel_id, limit=20: {
            "data": [
                {"id": "2125456565", "created_at": "2025-02-23T03:11:53Z", "title": "Test VOD Title"}
            ]
        },
    )

    from archiver_core.cli.main import main

    discover_code = main(
        [
            "twitch",
            "discover",
            "--channel",
            "michimochievee",
            "--client-id",
            "client",
            "--access-token",
            "token",
        ]
    )
    discover_output = capsys.readouterr().out
    assert discover_code == 0
    assert "2125456565" in discover_output

    ingest_code = main(
        [
            "twitch",
            "ingest-vod",
            "--streamer",
            "MichiMochievee",
            "--vod-id",
            "2125456565",
            "--channel",
            "michimochievee",
            "--persons-root",
            str(tmp_path / "persons"),
            "--client-id",
            "client",
            "--access-token",
            "token",
        ]
    )
    ingest_output = capsys.readouterr().out
    assert ingest_code == 0
    assert "media_key=twitch:vod:2125456565" in ingest_output
