from __future__ import annotations

import sys
from pathlib import Path


def _core_main():
    try:
        from archiver_core.cli.main import main as core_main

        return core_main
    except ModuleNotFoundError:
        root = Path(__file__).resolve().parents[3]
        sys.path.insert(0, str(root / "archiver.scripts" / "Archiver-core-v2"))
        from archiver_core.cli.main import main as core_main

        return core_main


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    return _core_main()(["youtube", *args])


__all__ = ["main"]
