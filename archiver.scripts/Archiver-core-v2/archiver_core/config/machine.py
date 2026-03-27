from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .models import DependencyPaths, repo_root


DEFAULT_HLS_TIME_SECONDS = 6
DEFAULT_TWITCH_DISCOVERY_LIMIT = 20
DEFAULT_YOUTUBE_DISCOVERY_LIMIT = 20


@dataclass(slots=True, frozen=True)
class MachineConfig:
    dependencies: DependencyPaths
    hls_time_seconds: int = DEFAULT_HLS_TIME_SECONDS
    twitch_discovery_limit: int = DEFAULT_TWITCH_DISCOVERY_LIMIT
    youtube_discovery_limit: int = DEFAULT_YOUTUBE_DISCOVERY_LIMIT


def resolve_machine_config() -> MachineConfig:
    archiver_scripts_root = repo_root() / "archiver.scripts"
    dependencies = DependencyPaths(
        archiver_scripts_root=archiver_scripts_root,
        ffmpeg_dir=archiver_scripts_root / ".dependencies" / "ffmpeg",
        yt_dlp_path=archiver_scripts_root / ".dependencies" / "yt-dlp" / "yt-dlp.exe",
    )
    return MachineConfig(dependencies=dependencies)


def resolve_ffmpeg_exe(machine_config: MachineConfig) -> Path:
    ffmpeg_path = machine_config.dependencies.ffmpeg_dir / "ffmpeg.exe"
    if not ffmpeg_path.is_file():
        raise FileNotFoundError(f"ffmpeg.exe not found at {ffmpeg_path}")
    return ffmpeg_path


def resolve_ffprobe_exe(machine_config: MachineConfig) -> Path:
    ffprobe_path = machine_config.dependencies.ffmpeg_dir / "ffprobe.exe"
    if not ffprobe_path.is_file():
        raise FileNotFoundError(f"ffprobe.exe not found at {ffprobe_path}")
    return ffprobe_path


def resolve_ytdlp_exe(machine_config: MachineConfig) -> Path:
    yt_dlp_path = machine_config.dependencies.yt_dlp_path
    if not yt_dlp_path.is_file():
        raise FileNotFoundError(f"yt-dlp.exe not found at {yt_dlp_path}")
    return yt_dlp_path
