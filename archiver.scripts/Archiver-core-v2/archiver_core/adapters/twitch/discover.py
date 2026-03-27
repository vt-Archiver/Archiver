from __future__ import annotations

from typing import Any

import requests

from ...config import TwitchAuthConfig


TWITCH_USERS_ENDPOINT = "https://api.twitch.tv/helix/users"
TWITCH_VIDEOS_ENDPOINT = "https://api.twitch.tv/helix/videos"


def _headers(auth: TwitchAuthConfig) -> dict[str, str]:
    return {
        "Client-ID": auth.client_id,
        "Authorization": f"Bearer {auth.access_token}",
    }


def get_channel_by_login(auth: TwitchAuthConfig, channel_login: str) -> dict[str, Any] | None:
    response = requests.get(
        TWITCH_USERS_ENDPOINT,
        headers=_headers(auth),
        params={"login": channel_login},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json().get("data", [])
    return data[0] if data else None


def list_channel_vods(
    auth: TwitchAuthConfig,
    channel_id: str,
    *,
    limit: int = 20,
    after_cursor: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "user_id": channel_id,
        "first": limit,
        "type": "archive",
    }
    if after_cursor:
        params["after"] = after_cursor

    response = requests.get(
        TWITCH_VIDEOS_ENDPOINT,
        headers=_headers(auth),
        params=params,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def get_vod_by_id(auth: TwitchAuthConfig, vod_id: str) -> dict[str, Any]:
    response = requests.get(
        TWITCH_VIDEOS_ENDPOINT,
        headers=_headers(auth),
        params={"id": vod_id},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json().get("data", [])
    if not data:
        raise ValueError(f"No Twitch VOD found for id {vod_id}")
    return data[0]
