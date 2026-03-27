from __future__ import annotations

from typing import Final


VALID_PLATFORMS: Final[set[str]] = {"twitch", "youtube"}
VALID_KINDS: Final[set[str]] = {"vod", "livestream", "clip", "video", "short"}


def _normalize_platform(platform: str) -> str:
    value = platform.strip().lower()
    if value not in VALID_PLATFORMS:
        raise ValueError(f"Unsupported platform: {platform!r}")
    return value


def _normalize_kind(kind: str) -> str:
    value = kind.strip().lower()
    if value not in VALID_KINDS:
        raise ValueError(f"Unsupported media kind: {kind!r}")
    return value


def _normalize_source_id(source_id: str) -> str:
    value = source_id.strip()
    if not value:
        raise ValueError("source_id must not be empty")
    if ":" in value:
        raise ValueError("source_id must not contain ':'")
    return value


def build_media_key(platform: str, kind: str, source_id: str) -> str:
    normalized_platform = _normalize_platform(platform)
    normalized_kind = _normalize_kind(kind)
    normalized_source_id = _normalize_source_id(source_id)
    return f"{normalized_platform}:{normalized_kind}:{normalized_source_id}"


def split_media_key(media_key: str) -> tuple[str, str, str]:
    parts = media_key.split(":")
    if len(parts) != 3:
        raise ValueError(f"Invalid media_key: {media_key!r}")
    platform, kind, source_id = parts
    return (
        _normalize_platform(platform),
        _normalize_kind(kind),
        _normalize_source_id(source_id),
    )


def normalize_legacy_source_id(platform: str, raw_id: str) -> str:
    normalized_platform = _normalize_platform(platform)
    value = raw_id.strip()
    if not value:
        raise ValueError("raw_id must not be empty")

    if normalized_platform == "twitch":
        if value.lower().startswith("v") and len(value) > 1:
            value = value[1:]
        return _normalize_source_id(value)

    if value.lower().startswith("yt-"):
        value = value[3:]
    if value.lower().startswith("v") and len(value) > 1:
        value = value[1:]
    return _normalize_source_id(value)
