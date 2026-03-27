from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from archiver_core.jsonio import write_json_atomic
from archiver_core.models import ArtifactInput
from archiver_core.writers.artifact_writer import register_artifact
from archiver_core.writers.chat_writer import init_chat_db, insert_messages
from archiver_core.writers.events_writer import write_events
from archiver_core.writers.manifest_writer import write_manifest

from .test_events import events_payload
from .test_manifest import manifest_payload


def test_write_json_atomic_is_pretty_utf8_and_sorted(tmp_path: Path) -> None:
    target = tmp_path / "sample.json"
    write_json_atomic(target, {"b": 2, "a": 1, "title": "Michi"})
    text = target.read_text(encoding="utf-8")
    assert text.startswith("{\n")
    assert '"a": 1' in text
    assert text.index('"a": 1') < text.index('"b": 2')


def test_manifest_and_events_writers_write_expected_filenames(tmp_path: Path) -> None:
    folder = tmp_path / "media-folder"
    write_manifest(folder, manifest_payload())
    write_events(folder, events_payload())
    assert (folder / "manifest.json").is_file()
    assert (folder / "events.json").is_file()


def test_chat_writer_init_and_insert_messages(tmp_path: Path) -> None:
    db_path = tmp_path / "chat.sqlite"
    init_chat_db(db_path)
    inserted = insert_messages(
        db_path,
        [
            {
                "sequence": 1,
                "message_id": "msg-1",
                "occurred_at": "2026-03-18T14:20:00Z",
                "body_text": "hello",
                "author_display_name": "MichiFan",
            }
        ],
    )
    assert inserted == 1
    with sqlite3.connect(db_path) as connection:
        row = connection.execute("SELECT COUNT(*) FROM messages").fetchone()
        assert row[0] == 1


def test_register_artifact_derives_metadata(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    artifact_path = folder / "videos" / "source.mp4"
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_bytes(b"phase2")

    artifact = register_artifact(
        folder,
        ArtifactInput(
            artifact_key="source",
            artifact_kind="source_video",
            relative_path="videos/source.mp4",
            compute_sha256=True,
        ),
    )

    assert artifact.basename == "source.mp4"
    assert artifact.byte_size == 6
    assert artifact.sha256 is not None
