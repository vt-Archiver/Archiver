from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .machine import MachineConfig, resolve_machine_config
from .models import StreamerContext, resolve_streamer_context


@dataclass(slots=True, frozen=True)
class TwitchAuthConfig:
    client_id: str
    access_token: str


@dataclass(slots=True, frozen=True)
class TwitchStreamerConfig:
    context: StreamerContext
    machine: MachineConfig
    auth: TwitchAuthConfig


@dataclass(slots=True, frozen=True)
class YouTubeStreamerConfig:
    context: StreamerContext
    machine: MachineConfig


def _env_first(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def resolve_twitch_auth_config(
    *,
    client_id: str | None = None,
    access_token: str | None = None,
) -> TwitchAuthConfig:
    resolved_client_id = client_id or _env_first("CLIENT_ID", "TWITCH_CLIENT_ID")
    resolved_access_token = access_token or _env_first("ACCESS_TOKEN", "TWITCH_ACCESS_TOKEN")

    if not resolved_client_id:
        raise RuntimeError("Missing Twitch client ID. Set CLIENT_ID or TWITCH_CLIENT_ID.")
    if not resolved_access_token:
        raise RuntimeError("Missing Twitch access token. Set ACCESS_TOKEN or TWITCH_ACCESS_TOKEN.")

    return TwitchAuthConfig(
        client_id=resolved_client_id,
        access_token=resolved_access_token,
    )


def resolve_twitch_streamer_config(
    streamer: str,
    *,
    persons_root: str | Path | None = None,
    client_id: str | None = None,
    access_token: str | None = None,
    create_if_missing: bool = False,
) -> TwitchStreamerConfig:
    return TwitchStreamerConfig(
        context=resolve_streamer_context(
            streamer,
            persons_root,
            create_if_missing=create_if_missing,
        ),
        machine=resolve_machine_config(),
        auth=resolve_twitch_auth_config(client_id=client_id, access_token=access_token),
    )


def resolve_youtube_streamer_config(
    streamer: str,
    *,
    persons_root: str | Path | None = None,
    create_if_missing: bool = False,
) -> YouTubeStreamerConfig:
    return YouTubeStreamerConfig(
        context=resolve_streamer_context(
            streamer,
            persons_root,
            create_if_missing=create_if_missing,
        ),
        machine=resolve_machine_config(),
    )
