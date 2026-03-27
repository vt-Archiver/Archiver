from __future__ import annotations

import json
from pathlib import Path

from .schema.events import MediaEventsV2
from .schema.manifest import ManifestV2


def build_schema_documents() -> dict[str, dict]:
    return {
        "manifest.schema.json": ManifestV2.model_json_schema(),
        "events.schema.json": MediaEventsV2.model_json_schema(),
    }


def write_json_schemas(base_dir: Path | None = None) -> list[Path]:
    project_root = base_dir or Path(__file__).resolve().parents[1]
    schemas_dir = project_root / "schemas"
    schemas_dir.mkdir(parents=True, exist_ok=True)

    written_paths: list[Path] = []
    for filename, document in build_schema_documents().items():
        target = schemas_dir / filename
        target.write_text(
            json.dumps(document, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        written_paths.append(target)
    return written_paths


def main() -> None:
    for path in write_json_schemas():
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
