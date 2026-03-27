from __future__ import annotations

from pathlib import Path

from ..jsonio import write_json_atomic
from ..schema.events import MediaEventsV2


def write_events(folder_path: str | Path, events_doc: MediaEventsV2 | dict) -> Path:
    target = Path(folder_path) / "events.json"
    model = events_doc if isinstance(events_doc, MediaEventsV2) else MediaEventsV2.model_validate(events_doc)
    return write_json_atomic(target, model.model_dump(mode="json"))
