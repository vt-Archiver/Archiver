from __future__ import annotations

import subprocess
from pathlib import Path

from archiver_core.config.machine import resolve_machine_config
from archiver_core.media.ffmpeg import build_hls_ffmpeg_command
from archiver_core.media.hls import package_hls
from archiver_core.media.thumbnails import save_main_thumbnail
from archiver_core.media.ytdlp import build_twitch_vod_download_command


def test_build_twitch_vod_download_command_uses_dependency_binary() -> None:
    machine = resolve_machine_config()
    command = build_twitch_vod_download_command(
        machine,
        vod_url="https://www.twitch.tv/videos/2125456565",
        output_path=Path("out.mp4"),
    )
    assert command[0].endswith("yt-dlp.exe")
    assert "https://www.twitch.tv/videos/2125456565" in command
    assert "out.mp4" in command


def test_build_hls_ffmpeg_command_targets_master_layout(tmp_path: Path) -> None:
    machine = resolve_machine_config()
    command = build_hls_ffmpeg_command(
        machine,
        input_mp4_path=tmp_path / "source.mp4",
        hls_dir=tmp_path / "hls",
    )
    assert command[0].endswith("ffmpeg.exe")
    assert str(tmp_path / "hls" / "stream.m3u8") in command
    assert str(tmp_path / "source.mp4") in command


def test_package_hls_writes_master_playlist(tmp_path: Path, monkeypatch) -> None:
    machine = resolve_machine_config()
    source = tmp_path / "videos" / "source.mp4"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"video")

    def fake_run(command, check):
        stream_playlist = tmp_path / "hls" / "stream.m3u8"
        stream_playlist.parent.mkdir(parents=True, exist_ok=True)
        stream_playlist.write_text("#EXTM3U\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("archiver_core.media.hls.subprocess.run", fake_run)
    master = package_hls(machine, input_mp4_path=source, hls_dir=tmp_path / "hls")
    assert master.name == "master.m3u8"
    assert master.is_file()
    assert source.is_file()


def test_save_main_thumbnail_normalizes_filename(tmp_path: Path, monkeypatch) -> None:
    class DummyResponse:
        def __init__(self, content: bytes):
            self.content = content

        def raise_for_status(self) -> None:
            return None

    monkeypatch.setattr(
        "archiver_core.media.thumbnails.requests.get",
        lambda url, timeout=30, headers=None: DummyResponse(b"thumb"),
    )
    target = save_main_thumbnail("https://example/thumb.jpg", tmp_path / "thumbnails" / "main.jpg")
    assert target is not None
    assert target.name == "main.jpg"
    assert target.read_bytes() == b"thumb"
