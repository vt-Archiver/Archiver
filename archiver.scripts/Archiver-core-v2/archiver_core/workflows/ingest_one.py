from __future__ import annotations

from pathlib import Path

from ..adapters.twitch.ingest_vod import ingest_twitch_vod
from ..adapters.youtube.ingest_video import ingest_youtube_item
from ..config import resolve_twitch_streamer_config, resolve_youtube_streamer_config


def ingest_twitch_vod_once(
    streamer: str,
    vod_id: str,
    *,
    channel_login: str | None = None,
    persons_root: str | Path | None = None,
    client_id: str | None = None,
    access_token: str | None = None,
) -> dict[str, object]:
    config = resolve_twitch_streamer_config(
        streamer,
        persons_root=persons_root,
        client_id=client_id,
        access_token=access_token,
        create_if_missing=True,
    )
    return ingest_twitch_vod(config, vod_id=vod_id, channel_login=channel_login)


def ingest_youtube_item_once(
    streamer: str,
    item_or_url_or_id,
    *,
    persons_root: str | Path | None = None,
) -> dict[str, object]:
    config = resolve_youtube_streamer_config(
        streamer,
        persons_root=persons_root,
        create_if_missing=True,
    )
    return ingest_youtube_item(config, item_or_url_or_id)
