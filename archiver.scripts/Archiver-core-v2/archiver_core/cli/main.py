from __future__ import annotations

import argparse

from .emotes import register_emote_subcommands
from .index import register_index_subcommands
from .twitch import register_twitch_subcommands
from .youtube import register_youtube_subcommands


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="archiver-core")
    subparsers = parser.add_subparsers(dest="command", required=True)
    register_index_subcommands(subparsers)
    register_twitch_subcommands(subparsers)
    register_youtube_subcommands(subparsers)
    register_emote_subcommands(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
