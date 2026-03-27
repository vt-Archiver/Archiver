from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def dumps_pretty_json(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def read_json(path: str | Path, *, default: Any | None = None) -> Any:
    file_path = Path(path)
    if not file_path.is_file():
        return default
    with file_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json_atomic(path: str | Path, payload: Any) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = dumps_pretty_json(payload)

    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=target.parent,
        text=True,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return target
