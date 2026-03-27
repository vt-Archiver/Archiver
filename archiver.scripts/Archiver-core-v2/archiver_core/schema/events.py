from __future__ import annotations

from typing import Any

from pydantic import model_validator

from ..ids import split_media_key
from .shared import (
    EVENTS_TYPE_MEDIA_EVENTS,
    SCHEMA_VERSION_V2,
    EventLevel,
    EventType,
    StrictModel,
    validate_utc_timestamp,
)


class MediaEvent(StrictModel):
    event_id: str
    at: str
    event_type: EventType
    level: EventLevel
    message: str
    data: dict[str, Any]

    @model_validator(mode="after")
    def validate_event(self) -> "MediaEvent":
        if not self.event_id:
            raise ValueError("event_id must not be empty")
        validate_utc_timestamp(self.at)
        if not self.message:
            raise ValueError("message must not be empty")
        return self


class MediaEventsV2(StrictModel):
    schema_version: int
    events_type: str
    media_key: str
    events: list[MediaEvent]

    @model_validator(mode="after")
    def validate_events(self) -> "MediaEventsV2":
        if self.schema_version != SCHEMA_VERSION_V2:
            raise ValueError("schema_version must be 2")
        if self.events_type != EVENTS_TYPE_MEDIA_EVENTS:
            raise ValueError("events_type must be 'media_events'")
        split_media_key(self.media_key)
        event_ids = {event.event_id for event in self.events}
        if len(event_ids) != len(self.events):
            raise ValueError("event_id values must be unique within events.json")
        return self
