from __future__ import annotations

from pathlib import Path

from ..config import resolve_streamer_context
from ..index.rebuild import rebuild_streamer_index


def rebuild_index_for_streamer(streamer: str, persons_root: str | Path | None = None) -> dict[str, object]:
    context = resolve_streamer_context(streamer, persons_root)
    return rebuild_streamer_index(context.streamer_root)
