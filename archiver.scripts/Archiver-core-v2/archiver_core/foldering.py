from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .index import get_media_item, open_index
from .paths import build_media_folder_name


_LEGACY_MARKER_FILES = (
    "metadata.json",
    "metadata.vod.json",
    "metadata.yt-vod.json",
    "events.vod.json",
    "chat.vod.sqlite",
    "chat.yt-vod.sqlite",
    "events.sqlite",
)


def _looks_like_legacy_folder(folder: Path) -> bool:
    if not folder.exists():
        return False
    if (folder / "manifest.json").is_file():
        return False
    return any((folder / marker).exists() for marker in _LEGACY_MARKER_FILES)


def _append_title_slug_suffix(base_slug: str, counter: int) -> str:
    suffix = "-v2" if counter == 1 else f"-v2-{counter}"
    if len(base_slug) + len(suffix) <= 80:
        return f"{base_slug}{suffix}"
    truncated = base_slug[: max(0, 80 - len(suffix))].rstrip("-")
    return f"{truncated or 'untitled'}{suffix}"


@dataclass(slots=True, frozen=True)
class MediaFolderIdentity:
    folder_timestamp: str
    title_slug: str
    folder_name: str
    folder_relpath: str
    folder_path: Path


def resolve_media_folder_identity(
    streamer_root: str | Path,
    *,
    media_key: str,
    folder_relbase: str,
    computed_folder_timestamp: str,
    source_id: str,
    computed_title_slug: str,
    existing_media_item: dict[str, Any] | None = None,
) -> MediaFolderIdentity:
    streamer_root_path = Path(streamer_root)
    if existing_media_item is None:
        connection = open_index(streamer_root_path)
        try:
            existing = get_media_item(connection, media_key)
        finally:
            connection.close()
    else:
        existing = existing_media_item

    if existing is not None and existing.get("record_origin") == "native_v2":
        folder_relpath = existing["folder_relpath"]
        folder_name = existing["folder_name"]
        folder_timestamp = existing["folder_timestamp"]
        title_slug = existing["title_slug"]
    else:
        folder_timestamp = computed_folder_timestamp
        base_title_slug = computed_title_slug
        title_slug = base_title_slug
        counter = 0
        while True:
            folder_name = build_media_folder_name(folder_timestamp, source_id, title_slug)
            folder_relpath = f"{folder_relbase}/{folder_name}"
            folder_path = streamer_root_path / folder_relpath

            if existing is not None and existing.get("record_origin") == "legacy_scan":
                if folder_relpath == existing.get("folder_relpath"):
                    counter += 1
                    title_slug = _append_title_slug_suffix(base_title_slug, counter)
                    continue

            if _looks_like_legacy_folder(folder_path):
                counter += 1
                title_slug = _append_title_slug_suffix(base_title_slug, counter)
                continue

            break

    return MediaFolderIdentity(
        folder_timestamp=folder_timestamp,
        title_slug=title_slug,
        folder_name=folder_name,
        folder_relpath=folder_relpath,
        folder_path=streamer_root_path / folder_relpath,
    )
