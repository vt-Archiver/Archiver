from __future__ import annotations

import subprocess
from pathlib import Path

from ..config import MachineConfig
from .ffmpeg import build_hls_ffmpeg_command


def package_hls(
    machine_config: MachineConfig,
    *,
    input_mp4_path: str | Path,
    hls_dir: str | Path,
) -> Path:
    output_dir = Path(hls_dir)
    master_playlist = output_dir / "master.m3u8"
    if master_playlist.is_file():
        return master_playlist

    command = build_hls_ffmpeg_command(
        machine_config,
        input_mp4_path=input_mp4_path,
        hls_dir=output_dir,
    )
    subprocess.run(command, check=True)

    stream_playlist = output_dir / "stream.m3u8"
    master_playlist.write_text(
        "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-STREAM-INF:BANDWIDTH=1\nstream.m3u8\n",
        encoding="utf-8",
    )
    if not stream_playlist.is_file():
        raise RuntimeError(f"Expected stream playlist missing at {stream_playlist}")
    return master_playlist
