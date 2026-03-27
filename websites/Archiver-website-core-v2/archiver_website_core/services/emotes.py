from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .index_db import WebsiteRuntime


def _split_name(stem: str) -> tuple[str, str]:
    if "_" not in stem:
        return stem, stem
    return stem.rsplit("_", 1)


def _stat_mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return 0


def _emote_cache_token(streamer_root: Path) -> tuple[int, int, int]:
    return (
        _stat_mtime_ns(streamer_root / "emotes" / "official" / "metadata.json"),
        _stat_mtime_ns(streamer_root / "emotes" / "7tv" / "metadata.json"),
        _stat_mtime_ns(streamer_root / "twitch" / "emotes"),
    )


def _build_emote_index(streamer_root: str):
    root = Path(streamer_root)
    id_to_path: dict[str, Path] = {}
    name_to_id: dict[str, str] = {}
    display_names: dict[str, str] = {}
    for emote_root in (root / "emotes", root / "twitch" / "emotes"):
        if not emote_root.is_dir():
            continue
        for pattern in ("*.webp", "*.png"):
            for file_path in emote_root.rglob(pattern):
                if not file_path.is_file():
                    continue
                emote_id, emote_name = _split_name(file_path.stem)
                lowered_id = emote_id.lower()
                id_to_path.setdefault(lowered_id, file_path)
                name_to_id.setdefault(emote_name.lower(), lowered_id)
                display_names.setdefault(lowered_id, emote_name)
    return id_to_path, name_to_id, display_names


@lru_cache(maxsize=8)
def _build_emote_index_cached(streamer_root: str, token: tuple[int, int, int]):
    return _build_emote_index(streamer_root)


def resolve_emote(runtime: WebsiteRuntime, identifier: str) -> Path | None:
    token = _emote_cache_token(runtime.streamer_context.streamer_root)
    id_to_path, name_to_id, _ = _build_emote_index_cached(
        str(runtime.streamer_context.streamer_root),
        token,
    )
    lowered = identifier.lower()
    if lowered in id_to_path:
        return id_to_path[lowered]
    if lowered in name_to_id:
        return id_to_path.get(name_to_id[lowered])
    return None


def list_emotes(runtime: WebsiteRuntime) -> list[dict[str, str]]:
    token = _emote_cache_token(runtime.streamer_context.streamer_root)
    _, _, display_names = _build_emote_index_cached(
        str(runtime.streamer_context.streamer_root),
        token,
    )
    return [
        {"id": emote_id, "name": display_name}
        for emote_id, display_name in sorted(display_names.items(), key=lambda item: item[1].lower())
    ]
