from __future__ import annotations

import requests

from ...config import TwitchStreamerConfig
from ..twitch.discover import get_channel_by_login


def fetch_7tv_emotes(config: TwitchStreamerConfig) -> list[dict]:
    channel = get_channel_by_login(config.auth, config.context.streamer_slug)
    if channel is None:
        raise ValueError(f"No Twitch channel found for {config.context.streamer_slug}")
    response = requests.get(
        f"https://7tv.io/v3/users/twitch/{channel['id']}",
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    emote_set = payload.get("emote_set") or {}
    items = []
    for emote in emote_set.get("emotes", []):
        items.append(
            {
                "name": emote["name"],
                "id": emote["id"],
                "source": "7tv",
                "animated": bool(emote.get("data", {}).get("animated")),
                "owner": emote.get("data", {}).get("owner", {}).get("display_name"),
                "download_url": f"https:{emote['data']['host']['url']}/4x.webp",
                "extension": "webp",
                "tags": list(emote.get("data", {}).get("tags", [])),
            }
        )
    return items


def fetch_twitch_emotes(config: TwitchStreamerConfig) -> list[dict]:
    channel = get_channel_by_login(config.auth, config.context.streamer_slug)
    if channel is None:
        raise ValueError(f"No Twitch channel found for {config.context.streamer_slug}")
    headers = {
        "Client-ID": config.auth.client_id,
        "Authorization": f"Bearer {config.auth.access_token}",
    }
    global_response = requests.get(
        "https://api.twitch.tv/helix/chat/emotes/global",
        headers=headers,
        timeout=30,
    )
    global_response.raise_for_status()
    channel_response = requests.get(
        "https://api.twitch.tv/helix/chat/emotes",
        headers=headers,
        params={"broadcaster_id": channel["id"]},
        timeout=30,
    )
    channel_response.raise_for_status()
    items = []
    for emote in global_response.json().get("data", []) + channel_response.json().get("data", []):
        items.append(
            {
                "name": emote["name"],
                "id": emote["id"],
                "source": "official",
                "animated": False,
                "owner": "Twitch",
                "download_url": f"https://static-cdn.jtvnw.net/emoticons/v2/{emote['id']}/default/dark/3.0",
                "extension": "png",
                "tags": [],
            }
        )
    return items
