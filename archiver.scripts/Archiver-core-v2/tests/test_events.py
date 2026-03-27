from __future__ import annotations

import pytest
from pydantic import ValidationError

from archiver_core.schema.events import MediaEventsV2


def events_payload() -> dict:
    return {
        "schema_version": 2,
        "events_type": "media_events",
        "media_key": "twitch:vod:2125456565",
        "events": [
            {
                "event_id": "evt_000001",
                "at": "2026-03-18T14:20:00Z",
                "event_type": "ingest_started",
                "level": "info",
                "message": "Ingest started",
                "data": {},
            }
        ],
    }


def test_events_example_passes() -> None:
    events = MediaEventsV2.model_validate(events_payload())
    assert events.events[0].event_type == "ingest_started"


def test_events_reject_missing_required_field() -> None:
    payload = events_payload()
    del payload["events"][0]["message"]
    with pytest.raises(ValidationError):
        MediaEventsV2.model_validate(payload)


def test_events_reject_bad_enum_value() -> None:
    payload = events_payload()
    payload["events"][0]["level"] = "fatal"
    with pytest.raises(ValidationError):
        MediaEventsV2.model_validate(payload)


def test_events_reject_duplicate_event_ids() -> None:
    payload = events_payload()
    payload["events"].append(dict(payload["events"][0]))
    with pytest.raises(ValidationError):
        MediaEventsV2.model_validate(payload)
