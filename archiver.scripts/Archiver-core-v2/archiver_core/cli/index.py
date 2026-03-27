from __future__ import annotations

import argparse
from pathlib import Path

from ..config import resolve_streamer_context
from ..index.rebuild import rebuild_streamer_index, validate_streamer_index


def register_index_subcommands(subparsers) -> None:
    index_parser = subparsers.add_parser("index", help="Index commands")
    index_subparsers = index_parser.add_subparsers(dest="index_command", required=True)

    rebuild_parser = index_subparsers.add_parser("rebuild", help="Rebuild a per-streamer index")
    rebuild_parser.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    rebuild_parser.add_argument("--persons-root", help="Override persons root path")
    rebuild_parser.set_defaults(handler=_handle_rebuild)

    validate_parser = index_subparsers.add_parser("validate", help="Validate a per-streamer index")
    validate_parser.add_argument("--streamer", required=True, help="Streamer slug or folder name")
    validate_parser.add_argument("--persons-root", help="Override persons root path")
    validate_parser.set_defaults(handler=_handle_validate)


def _handle_rebuild(args: argparse.Namespace) -> int:
    context = resolve_streamer_context(args.streamer, Path(args.persons_root) if args.persons_root else None)
    result = rebuild_streamer_index(context.streamer_root)
    print(f"Indexed {result['indexed_count']} folders into {result['index_db_path']}")
    print(f"Deleted {result['deleted_count']} stale rows")
    if result["errors"]:
        print("Reader errors:")
        for issue in result["errors"]:
            print(f"- {issue}")
        return 1
    return 0


def _handle_validate(args: argparse.Namespace) -> int:
    context = resolve_streamer_context(args.streamer, Path(args.persons_root) if args.persons_root else None)
    result = validate_streamer_index(context.streamer_root)
    if result["valid"]:
        print("Index is valid")
        return 0
    print("Index validation failed:")
    for issue in result["issues"]:
        print(f"- {issue}")
    return 1
