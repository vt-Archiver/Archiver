from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from ..config import StreamerContext
from ..models import MediaBundle
from .native import read_native_v2_folder
from .twitch import (
    read_twitch_live_session,
    read_twitch_livestream_vod,
    read_twitch_minimal_vod,
    read_twitch_old_chat_vod,
    read_twitch_rich_vod,
)
from .youtube import read_youtube_vod


Reader = Callable[[StreamerContext, Path], MediaBundle]

_MARKER_FILES = {
    "manifest.json",
    "metadata.vod.json",
    "metadata.yt-vod.json",
    "metadata.json",
}

_SKIP_DIRNAMES = {
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "videos",
    "hls",
    "thumbnails",
    "subtitles",
    "raw",
}


def _select_reader(folder: Path) -> Reader | None:
    parts = {part.casefold() for part in folder.parts}

    if (folder / "manifest.json").is_file():
        return read_native_v2_folder
    if (folder / "metadata.vod.json").is_file():
        return read_twitch_rich_vod
    if (folder / "metadata.yt-vod.json").is_file():
        return read_youtube_vod
    if "emotes" in parts:
        return None
    if (folder / "metadata.json").is_file():
        if "old_chat_vods" in parts:
            return read_twitch_old_chat_vod
        if (
            (folder / "events.sqlite").is_file()
            or (folder / "chat.live.log").is_file()
            or (folder / "videos" / "live.mp4").is_file()
            or (folder / "live.mp4").is_file()
        ):
            return read_twitch_live_session
        if "livestreams" in parts:
            return read_twitch_livestream_vod
        if "vods" in parts:
            return read_twitch_minimal_vod
    return None


def iter_candidate_folders(streamer_root: Path):
    scan_roots = [streamer_root / "twitch", streamer_root / "youtube", streamer_root / "_legacy"]
    candidates: set[Path] = set()
    for root in scan_roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [
                dirname
                for dirname in dirnames
                if dirname.casefold() not in _SKIP_DIRNAMES
            ]
            lowered_filenames = {name.casefold() for name in filenames}
            if not (lowered_filenames & _MARKER_FILES):
                continue
            folder = Path(dirpath)
            reader = _select_reader(folder)
            if reader is not None:
                candidates.add(folder)

    for folder in sorted(candidates):
        yield folder


def read_folder_bundle(context: StreamerContext, folder: Path) -> MediaBundle:
    reader = _select_reader(folder)
    if reader is None:
        raise ValueError(f"No reader available for folder: {folder}")
    return reader(context, folder)
