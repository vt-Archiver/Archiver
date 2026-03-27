from __future__ import annotations

from pathlib import Path

from ..adapters.youtube.discover import discover_youtube_items
from ..adapters.youtube.ingest_video import ingest_youtube_item
from ..config import resolve_youtube_streamer_config


def ingest_youtube_discovery_batch(
    streamer: str,
    url: str,
    *,
    persons_root: str | Path | None = None,
    limit: int | None = None,
) -> list[dict[str, object]]:
    config = resolve_youtube_streamer_config(
        streamer,
        persons_root=persons_root,
        create_if_missing=True,
    )
    discovery_limit = limit or config.machine.youtube_discovery_limit
    items = discover_youtube_items(config.machine, url, limit=discovery_limit)
    return [ingest_youtube_item(config, item) for item in items]
