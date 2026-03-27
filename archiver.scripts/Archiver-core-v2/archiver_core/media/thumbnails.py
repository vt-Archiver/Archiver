from __future__ import annotations

from pathlib import Path

import requests


_TWITCH_THUMBNAIL_DEFAULT_WIDTH = 1280
_TWITCH_THUMBNAIL_DEFAULT_HEIGHT = 720


def _normalize_thumbnail_url(value: str) -> str:
    url = value.strip()
    if url.startswith("//"):
        url = f"https:{url}"
    replacements = {
        "{width}": str(_TWITCH_THUMBNAIL_DEFAULT_WIDTH),
        "{height}": str(_TWITCH_THUMBNAIL_DEFAULT_HEIGHT),
        "%{width}": str(_TWITCH_THUMBNAIL_DEFAULT_WIDTH),
        "%{height}": str(_TWITCH_THUMBNAIL_DEFAULT_HEIGHT),
    }
    for key, replacement in replacements.items():
        url = url.replace(key, replacement)
    return url


def save_main_thumbnail(thumbnail_url: str | None, output_path: str | Path) -> Path | None:
    if not thumbnail_url:
        return None
    normalized_url = _normalize_thumbnail_url(thumbnail_url)
    target = Path(output_path)
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        response = requests.get(
            normalized_url,
            timeout=30,
            headers={"User-Agent": "Archiver-core-v2"},
        )
        response.raise_for_status()
    except Exception:
        return None
    target.write_bytes(response.content)
    return target if target.is_file() else None
