from __future__ import annotations

from typing import Any

from ...config import MachineConfig
from ...media import run_ytdlp_json


def _video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def get_youtube_item_by_id(machine_config: MachineConfig, video_id: str) -> dict[str, Any]:
    return run_ytdlp_json(
        machine_config,
        url=_video_url(video_id),
    )


def discover_youtube_items(
    machine_config: MachineConfig,
    url: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    document = run_ytdlp_json(
        machine_config,
        url=url,
        limit=limit,
        flat_playlist=True,
    )

    entries = document.get("entries")
    if not entries:
        return [document]

    discovered: list[dict[str, Any]] = []
    for entry in entries[:limit]:
        video_id = entry.get("id")
        if not video_id:
            entry_url = entry.get("url") or entry.get("webpage_url")
            if isinstance(entry_url, str) and "watch?v=" in entry_url:
                video_id = entry_url.split("watch?v=", 1)[1].split("&", 1)[0]
        if not video_id:
            continue
        discovered.append(get_youtube_item_by_id(machine_config, str(video_id)))
    return discovered
