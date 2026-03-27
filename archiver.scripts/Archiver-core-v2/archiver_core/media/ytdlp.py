from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ..config import MachineConfig, resolve_ytdlp_exe


def build_twitch_vod_download_command(
    machine_config: MachineConfig,
    *,
    vod_url: str,
    output_path: str | Path,
) -> list[str]:
    yt_dlp = resolve_ytdlp_exe(machine_config)
    return [
        str(yt_dlp),
        vod_url,
        "-o",
        str(output_path),
        "--format",
        "best",
        "--concurrent-fragments",
        "10",
    ]


def build_youtube_metadata_command(
    machine_config: MachineConfig,
    *,
    url: str,
    limit: int | None = None,
    flat_playlist: bool = False,
) -> list[str]:
    yt_dlp = resolve_ytdlp_exe(machine_config)
    command = [
        str(yt_dlp),
        "--dump-single-json",
        "--skip-download",
        "--no-warnings",
    ]
    if flat_playlist:
        command.append("--flat-playlist")
    if limit is not None:
        command.extend(["--playlist-end", str(limit)])
    command.append(url)
    return command


def run_ytdlp_json(
    machine_config: MachineConfig,
    *,
    url: str,
    limit: int | None = None,
    flat_playlist: bool = False,
) -> dict:
    command = build_youtube_metadata_command(
        machine_config,
        url=url,
        limit=limit,
        flat_playlist=flat_playlist,
    )
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def build_youtube_download_command(
    machine_config: MachineConfig,
    *,
    media_url: str,
    output_path: str | Path,
) -> list[str]:
    yt_dlp = resolve_ytdlp_exe(machine_config)
    return [
        str(yt_dlp),
        media_url,
        "-o",
        str(output_path),
        "--format",
        "bestvideo+bestaudio/best",
        "--merge-output-format",
        "mp4",
        "--concurrent-fragments",
        "10",
    ]


def download_source_video(
    machine_config: MachineConfig,
    *,
    vod_url: str | None = None,
    media_url: str | None = None,
    output_path: str | Path,
) -> Path:
    target = Path(output_path)
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    source_url = media_url or vod_url
    if not source_url:
        raise ValueError("Either vod_url or media_url must be provided")
    if "youtube.com" in source_url or "youtu.be" in source_url:
        command = build_youtube_download_command(
            machine_config,
            media_url=source_url,
            output_path=target,
        )
    else:
        command = build_twitch_vod_download_command(
            machine_config,
            vod_url=source_url,
            output_path=target,
        )
    subprocess.run(command, check=True)
    return target


def build_youtube_chat_download_command(
    machine_config: MachineConfig,
    *,
    media_url: str,
    output_dir: str | Path,
) -> list[str]:
    yt_dlp = resolve_ytdlp_exe(machine_config)
    return [
        str(yt_dlp),
        media_url,
        "--skip-download",
        "--write-subs",
        "--sub-langs",
        "live_chat",
        "--sub-format",
        "json",
        "--output",
        "chat.%(ext)s",
        "--paths",
        f"home:{Path(output_dir)}",
    ]


def download_youtube_chat_raw(
    machine_config: MachineConfig,
    *,
    media_url: str,
    raw_chat_path: str | Path,
) -> Path | None:
    target = Path(raw_chat_path)
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    command = build_youtube_chat_download_command(
        machine_config,
        media_url=media_url,
        output_dir=target.parent,
    )
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError:
        return None
    for candidate in target.parent.glob("*.live_chat.json"):
        candidate.replace(target)
        return target
    return None
