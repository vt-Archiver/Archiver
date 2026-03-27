from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Final


PLATFORM_KIND_DIRECTORIES: Final[dict[tuple[str, str], str]] = {
    ("twitch", "vod"): "twitch/vods",
    ("twitch", "livestream"): "twitch/livestreams",
    ("twitch", "clip"): "twitch/clips",
    ("youtube", "video"): "youtube/videos",
    ("youtube", "livestream"): "youtube/livestreams",
    ("youtube", "short"): "youtube/shorts",
}

_SAFE_FOLDER_TIMESTAMP_RE: Final[re.Pattern[str]] = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z$"
)
_CONTROL_CHARS_RE: Final[re.Pattern[str]] = re.compile(r"[\x00-\x1F\x7F]")
_WHITESPACE_RE: Final[re.Pattern[str]] = re.compile(r"\s+")
_REPEATED_HYPHEN_RE: Final[re.Pattern[str]] = re.compile(r"-{2,}")


def _coerce_utc_datetime(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        text = value.strip()
        if _SAFE_FOLDER_TIMESTAMP_RE.fullmatch(text):
            return datetime.strptime(text, "%Y-%m-%dT%H-%M-%SZ").replace(tzinfo=UTC)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _to_safe_folder_timestamp(value: str | datetime) -> str:
    return _coerce_utc_datetime(value).strftime("%Y-%m-%dT%H-%M-%SZ")


def choose_folder_timestamp(
    started_at: str | datetime | None,
    published_at: str | datetime | None,
    archived_at: str | datetime | None,
) -> str:
    for candidate in (started_at, published_at, archived_at):
        if candidate:
            return _to_safe_folder_timestamp(candidate)
    raise ValueError(
        "At least one of started_at, published_at, or archived_at must be provided"
    )


def slugify_title(title: str) -> str:
    text = unicodedata.normalize("NFKC", title).lower()
    text = _CONTROL_CHARS_RE.sub("-", text)
    text = re.sub(r'[\/\\:*?"<>|]', "-", text)
    # Remove remaining punctuation and symbol noise so the helper matches the hard spec example.
    text = re.sub(r"[^\w\s-]", " ", text, flags=re.UNICODE)
    text = _WHITESPACE_RE.sub(" ", text)
    text = text.strip(" .")
    text = text.replace(" ", "-")
    text = _REPEATED_HYPHEN_RE.sub("-", text)
    text = text.strip("-")
    if len(text) > 80:
        text = text[:80].rstrip("-")
    return text or "untitled"


def build_media_folder_name(folder_timestamp: str, source_id: str, title_slug: str) -> str:
    if not _SAFE_FOLDER_TIMESTAMP_RE.fullmatch(folder_timestamp):
        raise ValueError(f"Invalid folder timestamp: {folder_timestamp!r}")
    normalized_source_id = source_id.strip()
    normalized_title_slug = title_slug.strip()
    if not normalized_source_id:
        raise ValueError("source_id must not be empty")
    if not normalized_title_slug:
        raise ValueError("title_slug must not be empty")
    if any(sep in normalized_source_id for sep in ("/", "\\")):
        raise ValueError("source_id must not contain path separators")
    if any(sep in normalized_title_slug for sep in ("/", "\\")):
        raise ValueError("title_slug must not contain path separators")
    return f"{folder_timestamp}_{normalized_source_id}_{normalized_title_slug}"


def to_streamer_relative_path(path: str | Path, streamer_root: str | Path) -> str:
    root = Path(streamer_root).resolve()
    candidate = Path(path)

    if candidate.is_absolute():
        relative_path = candidate.resolve().relative_to(root)
        normalized = PurePosixPath(relative_path.as_posix())
    else:
        normalized = PurePosixPath(str(candidate).replace("\\", "/"))
        if normalized.is_absolute():
            raise ValueError("Relative path must not be absolute")
        if any(part in {"", ".", ".."} for part in normalized.parts):
            raise ValueError("Relative path must not contain empty, '.' or '..' segments")

    return normalized.as_posix()


def get_platform_kind_directory(platform: str, kind: str) -> str:
    key = (platform.strip().lower(), kind.strip().lower())
    try:
        return PLATFORM_KIND_DIRECTORIES[key]
    except KeyError as exc:
        raise ValueError(f"Unsupported platform/kind combination: {key!r}") from exc
