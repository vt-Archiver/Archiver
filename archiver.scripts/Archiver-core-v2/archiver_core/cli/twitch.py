from __future__ import annotations

import argparse
from pathlib import Path

from ..adapters.twitch.discover import get_channel_by_login, list_channel_vods
from ..adapters.twitch.ingest_live import finalize_twitch_live_session, reconcile_live_sessions
from ..config import resolve_machine_config, resolve_twitch_auth_config, resolve_twitch_streamer_config
from ..operations import get_live_sessions
from ..workflows.ingest_one import ingest_twitch_vod_once


def register_twitch_subcommands(subparsers) -> None:
    twitch_parser = subparsers.add_parser("twitch", help="Twitch commands")
    twitch_subparsers = twitch_parser.add_subparsers(dest="twitch_command", required=True)

    discover_parser = twitch_subparsers.add_parser("discover", help="Discover Twitch VODs for a channel")
    discover_parser.add_argument("--channel", required=True, help="Twitch channel login")
    discover_parser.add_argument("--limit", type=int, default=20, help="Max VODs to list")
    discover_parser.add_argument("--client-id", help="Optional Twitch client ID override")
    discover_parser.add_argument("--access-token", help="Optional Twitch access token override")
    discover_parser.set_defaults(handler=_handle_discover)

    ingest_parser = twitch_subparsers.add_parser("ingest-vod", help="Ingest one Twitch VOD into native v2 format")
    ingest_parser.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    ingest_parser.add_argument("--vod-id", required=True, help="Twitch VOD ID")
    ingest_parser.add_argument("--channel", help="Optional Twitch channel login")
    ingest_parser.add_argument("--persons-root", help="Override persons root path")
    ingest_parser.add_argument("--client-id", help="Optional Twitch client ID override")
    ingest_parser.add_argument("--access-token", help="Optional Twitch access token override")
    ingest_parser.set_defaults(handler=_handle_ingest_vod)

    live_reconcile = twitch_subparsers.add_parser("live-reconcile", help="Run one live monitor reconcile cycle")
    live_reconcile.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    live_reconcile.add_argument("--channels", required=True, help="Comma-separated Twitch channel logins")
    live_reconcile.add_argument("--persons-root", help="Override persons root path")
    live_reconcile.add_argument("--client-id", help="Optional Twitch client ID override")
    live_reconcile.add_argument("--access-token", help="Optional Twitch access token override")
    live_reconcile.set_defaults(handler=_handle_live_reconcile)

    live_stop = twitch_subparsers.add_parser("live-stop", help="Finalize one tracked live session by stream id")
    live_stop.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    live_stop.add_argument("--stream-id", required=True, help="Tracked Twitch stream id")
    live_stop.add_argument("--persons-root", help="Override persons root path")
    live_stop.add_argument("--client-id", help="Optional Twitch client ID override")
    live_stop.add_argument("--access-token", help="Optional Twitch access token override")
    live_stop.set_defaults(handler=_handle_live_stop)


def _handle_discover(args: argparse.Namespace) -> int:
    machine = resolve_machine_config()
    auth = resolve_twitch_auth_config(client_id=args.client_id, access_token=args.access_token)
    channel = get_channel_by_login(auth, args.channel)
    if channel is None:
        print(f"No Twitch channel found for login {args.channel}")
        return 1
    limit = max(1, min(args.limit, machine.twitch_discovery_limit))
    vods_response = list_channel_vods(auth, channel["id"], limit=limit)
    for vod in vods_response.get("data", []):
        print(f"{vod['id']}\t{vod.get('created_at','')}\t{vod.get('title','')}")
    return 0


def _handle_ingest_vod(args: argparse.Namespace) -> int:
    result = ingest_twitch_vod_once(
        args.streamer,
        args.vod_id,
        channel_login=args.channel,
        persons_root=Path(args.persons_root) if args.persons_root else None,
        client_id=args.client_id,
        access_token=args.access_token,
    )
    print(f"media_key={result['media_key']}")
    print(f"folder={result['folder']}")
    return 0


def _handle_live_reconcile(args: argparse.Namespace) -> int:
    channels = [token.strip() for token in args.channels.split(",") if token.strip()]
    result = reconcile_live_sessions(
        args.streamer,
        channels,
        persons_root=Path(args.persons_root) if args.persons_root else None,
        client_id=args.client_id,
        access_token=args.access_token,
    )
    print(result)
    return 0


def _handle_live_stop(args: argparse.Namespace) -> int:
    config = resolve_twitch_streamer_config(
        args.streamer,
        persons_root=Path(args.persons_root) if args.persons_root else None,
        client_id=args.client_id,
        access_token=args.access_token,
        create_if_missing=True,
    )
    sessions = get_live_sessions(config.context)
    session = sessions.get(args.stream_id)
    if session is None:
        print(f"No tracked live session for {args.stream_id}")
        return 1
    result = finalize_twitch_live_session(config, session)
    print(result)
    return 0
