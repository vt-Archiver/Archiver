from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ...models import YouTubeItemRecord
from ...timeutil import normalize_timestamp


def _iso_from_upload_date(upload_date: str | None) -> str | None:
    if not upload_date:
        return None
    try:
        return datetime.strptime(upload_date, "%Y%m%d").replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
    except ValueError:
        return None


def _normalize_visibility(value: object) -> str:
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"public", "unlisted", "private"}:
            return lowered
    return "unknown"


def _infer_kind(metadata: dict[str, Any]) -> str:
    url = str(metadata.get("webpage_url") or metadata.get("original_url") or "")
    live_status = str(metadata.get("live_status") or "").lower()
    if metadata.get("is_live") or live_status in {"is_live", "was_live", "post_live"}:
        return "livestream"
    if "/shorts/" in url:
        return "short"
    return "video"


def normalize_youtube_item(metadata: dict[str, Any]) -> YouTubeItemRecord:
    source_id = str(metadata["id"])
    source_url = str(metadata.get("webpage_url") or f"https://www.youtube.com/watch?v={source_id}")
    canonical_url = source_url
    created_at = (
        normalize_timestamp(metadata.get("release_timestamp"))
        or normalize_timestamp(metadata.get("timestamp"))
        or _iso_from_upload_date(metadata.get("upload_date"))
    )
    published_at = (
        normalize_timestamp(metadata.get("release_timestamp"))
        or normalize_timestamp(metadata.get("timestamp"))
        or _iso_from_upload_date(metadata.get("upload_date"))
        or created_at
    )
    if created_at is None:
        raise ValueError(f"Unable to determine created_at for YouTube item {source_id}")
    if published_at is None:
        published_at = created_at

    return YouTubeItemRecord(
        source_id=source_id,
        kind=_infer_kind(metadata),
        channel_id=metadata.get("channel_id"),
        channel_name=metadata.get("channel") or metadata.get("uploader"),
        channel_url=metadata.get("channel_url") or metadata.get("uploader_url"),
        title=str(metadata.get("title") or source_id),
        description=metadata.get("description"),
        created_at=created_at,
        published_at=published_at,
        source_url=source_url,
        canonical_url=canonical_url,
        thumbnail_url=metadata.get("thumbnail"),
        language=metadata.get("language"),
        visibility=_normalize_visibility(metadata.get("availability")),
        duration_seconds=int(metadata.get("duration") or 0),
        tags=list(metadata.get("tags") or []),
    )
