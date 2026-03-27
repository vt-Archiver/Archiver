from __future__ import annotations

import argparse
from pathlib import Path

from ..adapters.youtube.discover import discover_youtube_items, get_youtube_item_by_id
from ..adapters.youtube.ingest_video import ingest_youtube_item
from ..adapters.youtube.normalize import normalize_youtube_item
from ..config import resolve_machine_config, resolve_youtube_streamer_config
from ..workflows.ingest_batch import ingest_youtube_discovery_batch


def register_youtube_subcommands(subparsers) -> None:
    youtube_parser = subparsers.add_parser("youtube", help="YouTube commands")
    youtube_subparsers = youtube_parser.add_subparsers(dest="youtube_command", required=True)

    discover_parser = youtube_subparsers.add_parser("discover", help="Discover YouTube items")
    discover_parser.add_argument("--url", required=True, help="Channel, playlist, or video URL")
    discover_parser.add_argument("--limit", type=int, default=20, help="Max discovered items")
    discover_parser.set_defaults(handler=_handle_discover)

    ingest_parser = youtube_subparsers.add_parser("ingest", help="Ingest one URL or a discovered set")
    ingest_parser.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    ingest_parser.add_argument("--url", required=True, help="Video, channel, or playlist URL")
    ingest_parser.add_argument("--persons-root", help="Override persons root path")
    ingest_parser.add_argument("--limit", type=int, default=20, help="Max discovered items when ingesting a collection URL")
    ingest_parser.set_defaults(handler=_handle_ingest)

    ingest_id_parser = youtube_subparsers.add_parser("ingest-id", help="Ingest exactly one YouTube video ID")
    ingest_id_parser.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    ingest_id_parser.add_argument("--video-id", required=True, help="YouTube video ID")
    ingest_id_parser.add_argument("--persons-root", help="Override persons root path")
    ingest_id_parser.set_defaults(handler=_handle_ingest_id)


def _handle_discover(args: argparse.Namespace) -> int:
    machine = resolve_machine_config()
    limit = max(1, min(args.limit, machine.youtube_discovery_limit))
    for item in discover_youtube_items(machine, args.url, limit=limit):
        normalized = normalize_youtube_item(item)
        print(f"{normalized.source_id}\t{normalized.kind}\t{normalized.published_at}\t{normalized.title}")
    return 0


def _handle_ingest(args: argparse.Namespace) -> int:
    results = ingest_youtube_discovery_batch(
        args.streamer,
        args.url,
        persons_root=Path(args.persons_root) if args.persons_root else None,
        limit=args.limit,
    )
    for result in results:
        print(f"media_key={result['media_key']}")
        print(f"folder={result['folder']}")
    return 0


def _handle_ingest_id(args: argparse.Namespace) -> int:
    config = resolve_youtube_streamer_config(
        args.streamer,
        persons_root=Path(args.persons_root) if args.persons_root else None,
        create_if_missing=True,
    )
    metadata = get_youtube_item_by_id(config.machine, args.video_id)
    result = ingest_youtube_item(config, metadata)
    print(f"media_key={result['media_key']}")
    print(f"folder={result['folder']}")
    return 0
