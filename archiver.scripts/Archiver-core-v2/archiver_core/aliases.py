from __future__ import annotations

from collections import OrderedDict
from typing import Iterable

from .models import AliasRecord


def _add_alias(
    alias_map: OrderedDict[tuple[str, str], AliasRecord],
    alias_kind: str,
    alias_value: str | None,
) -> None:
    if not alias_value:
        return
    value = alias_value.strip()
    if not value:
        return
    key = (alias_kind, value)
    if key not in alias_map:
        alias_map[key] = AliasRecord(alias_kind=alias_kind, alias_value=value)


def build_default_aliases(
    *,
    platform: str,
    kind: str,
    source_id: str,
    folder_name: str,
    website_media_id: str | None = None,
) -> list[AliasRecord]:
    aliases: OrderedDict[tuple[str, str], AliasRecord] = OrderedDict()
    _add_alias(aliases, "folder_name", folder_name)

    normalized_platform = platform.strip().lower()
    normalized_kind = kind.strip().lower()

    if normalized_platform == "twitch":
        if normalized_kind == "vod":
            _add_alias(aliases, "legacy_vod_id", f"v{source_id}")
            _add_alias(aliases, "legacy_website_media_id", website_media_id or f"v{source_id}")
        elif normalized_kind == "livestream":
            _add_alias(aliases, "legacy_stream_id", source_id)
    elif normalized_platform == "youtube" and normalized_kind in {"video", "livestream", "short"}:
        _add_alias(aliases, "legacy_vod_id", f"yt-v{source_id}")
        _add_alias(aliases, "legacy_website_media_id", website_media_id or f"yt-v{source_id}")

    return list(aliases.values())


def merge_aliases(*groups: Iterable[AliasRecord]) -> list[AliasRecord]:
    merged: OrderedDict[tuple[str, str], AliasRecord] = OrderedDict()
    for group in groups:
        for alias in group:
            _add_alias(merged, alias.alias_kind, alias.alias_value)
    return list(merged.values())
