from __future__ import annotations

import argparse
from pathlib import Path

from ..adapters.emotes.write import refresh_emotes


def register_emote_subcommands(subparsers) -> None:
    emotes_parser = subparsers.add_parser("emotes", help="Emote commands")
    emote_subparsers = emotes_parser.add_subparsers(dest="emotes_command", required=True)

    refresh_parser = emote_subparsers.add_parser("refresh", help="Refresh Twitch/7TV emotes")
    refresh_parser.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    refresh_parser.add_argument("--source", choices=("7tv", "official", "both"), default="both")
    refresh_parser.add_argument("--persons-root")
    refresh_parser.add_argument("--client-id")
    refresh_parser.add_argument("--access-token")
    refresh_parser.set_defaults(handler=_handle_refresh)


def _handle_refresh(args: argparse.Namespace) -> int:
    result = refresh_emotes(
        args.streamer,
        source=args.source,
        persons_root=Path(args.persons_root) if args.persons_root else None,
        client_id=args.client_id,
        access_token=args.access_token,
    )
    print(result)
    return 0
