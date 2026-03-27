from __future__ import annotations

import json
from pathlib import Path

from archiver_core.generate_schemas import build_schema_documents


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_generated_manifest_schema_matches_checked_in_artifact() -> None:
    generated = build_schema_documents()["manifest.schema.json"]
    checked_in = json.loads(
        (project_root() / "schemas" / "manifest.schema.json").read_text(encoding="utf-8")
    )
    assert generated == checked_in


def test_generated_events_schema_matches_checked_in_artifact() -> None:
    generated = build_schema_documents()["events.schema.json"]
    checked_in = json.loads(
        (project_root() / "schemas" / "events.schema.json").read_text(encoding="utf-8")
    )
    assert generated == checked_in
