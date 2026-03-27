from __future__ import annotations

import re
from typing import Any

from ...models import TwitchVODRecord
from ...timeutil import normalize_timestamp


_DURATION_RE = re.compile(r"^((?P<hours>\d+)h)?((?P<minutes>\d+)m)?((?P<seconds>\d+)s)?$")


def parse_twitch_duration(duration_str: str) -> int:
    match = _DURATION_RE.match(duration_str or "")
    if not match:
        return 0
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return hours * 3600 + minutes * 60 + seconds


def normalize_twitch_visibility(viewable: str | None) -> str:
    normalized = (viewable or "").strip().lower()
    if normalized in {"public", "private"}:
        return normalized
    return "unknown"


def normalize_twitch_vod(vod_payload: dict[str, Any], channel_payload: dict[str, Any] | None = None) -> TwitchVODRecord:
    channel_id = str(vod_payload.get("user_id") or (channel_payload or {}).get("id") or "")
    channel_login = str(vod_payload.get("user_login") or (channel_payload or {}).get("login") or "")
    channel_display_name = str(
        vod_payload.get("user_name")
        or (channel_payload or {}).get("display_name")
        or channel_login
    )
    source_id = str(vod_payload["id"])
    created_at = normalize_timestamp(vod_payload.get("created_at")) or ""
    published_at = normalize_timestamp(vod_payload.get("published_at")) or created_at
    if not created_at:
        raise ValueError("Twitch VOD payload is missing created_at")

    return TwitchVODRecord(
        source_id=source_id,
        channel_id=channel_id,
        channel_login=channel_login,
        channel_display_name=channel_display_name,
        title=str(vod_payload.get("title") or f"Twitch VOD {source_id}"),
        description=vod_payload.get("description"),
        created_at=created_at,
        published_at=published_at,
        source_url=str(vod_payload.get("url") or f"https://www.twitch.tv/videos/{source_id}"),
        canonical_url=str(vod_payload.get("url") or f"https://www.twitch.tv/videos/{source_id}"),
        thumbnail_url=vod_payload.get("thumbnail_url"),
        language=vod_payload.get("language"),
        visibility=normalize_twitch_visibility(vod_payload.get("viewable")),
        duration_seconds=parse_twitch_duration(str(vod_payload.get("duration") or "")),
    )
