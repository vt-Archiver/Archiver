from __future__ import annotations

from pathlib import Path

from ..config import MachineConfig, resolve_ffmpeg_exe


def build_hls_ffmpeg_command(
    machine_config: MachineConfig,
    *,
    input_mp4_path: str | Path,
    hls_dir: str | Path,
) -> list[str]:
    ffmpeg = resolve_ffmpeg_exe(machine_config)
    input_path = Path(input_mp4_path)
    output_dir = Path(hls_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    playlist_path = output_dir / "stream.m3u8"
    segment_path = output_dir / "segment_%05d.ts"
    return [
        str(ffmpeg),
        "-y",
        "-i",
        str(input_path),
        "-codec",
        "copy",
        "-start_number",
        "0",
        "-hls_time",
        str(machine_config.hls_time_seconds),
        "-hls_list_size",
        "0",
        "-f",
        "hls",
        "-hls_segment_filename",
        str(segment_path),
        str(playlist_path),
    ]
