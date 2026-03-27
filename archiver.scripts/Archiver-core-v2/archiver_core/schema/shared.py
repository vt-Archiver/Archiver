from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


SCHEMA_VERSION_V2 = 2
MANIFEST_TYPE_MEDIA = "media"
EVENTS_TYPE_MEDIA_EVENTS = "media_events"
INDEX_SCHEMA_VERSION = 2
CHAT_SCHEMA_VERSION = 2

FOLDER_TIMESTAMP_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z$")
UTC_TIMESTAMP_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
STREAMER_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Platform(StrEnum):
    TWITCH = "twitch"
    YOUTUBE = "youtube"


class MediaKind(StrEnum):
    VOD = "vod"
    LIVESTREAM = "livestream"
    CLIP = "clip"
    VIDEO = "video"
    SHORT = "short"


class Visibility(StrEnum):
    PUBLIC = "public"
    UNLISTED = "unlisted"
    PRIVATE = "private"
    SUBSCRIBER_ONLY = "subscriber_only"
    UNKNOWN = "unknown"


class NativeIngestStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"
    IN_PROGRESS = "in_progress"


class IndexIngestStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"
    IN_PROGRESS = "in_progress"
    INDEXED_LEGACY = "indexed_legacy"


class RecordOrigin(StrEnum):
    NATIVE_V2 = "native_v2"
    LEGACY_SCAN = "legacy_scan"
    MIGRATED_LEGACY = "migrated_legacy"


class ArtifactKind(StrEnum):
    MANIFEST_JSON = "manifest_json"
    EVENTS_JSON = "events_json"
    CHAT_SQLITE = "chat_sqlite"
    SOURCE_VIDEO = "source_video"
    PLAYBACK_VIDEO = "playback_video"
    HLS_PLAYLIST = "hls_playlist"
    HLS_SEGMENT = "hls_segment"
    THUMBNAIL_MAIN = "thumbnail_main"
    THUMBNAIL_AUX = "thumbnail_aux"
    DESCRIPTION_TEXT = "description_text"
    SUBTITLE_TEXT = "subtitle_text"
    INTRO_VIDEO = "intro_video"
    RAW_CAPTURE = "raw_capture"
    TRANSCRIPT_TEXT = "transcript_text"


class EventLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class EventType(StrEnum):
    INGEST_STARTED = "ingest_started"
    INGEST_COMPLETED = "ingest_completed"
    INGEST_FAILED = "ingest_failed"
    METADATA_WRITTEN = "metadata_written"
    CHAT_IMPORTED = "chat_imported"
    VIDEO_DOWNLOADED = "video_downloaded"
    HLS_PACKAGED = "hls_packaged"
    THUMBNAIL_SAVED = "thumbnail_saved"
    LEGACY_INDEXED = "legacy_indexed"
    VALIDATION_WARNING = "validation_warning"


def validate_utc_timestamp(value: str) -> str:
    if not UTC_TIMESTAMP_PATTERN.fullmatch(value):
        raise ValueError("Timestamp must be UTC ISO 8601 with trailing 'Z'")
    return value


def validate_folder_timestamp(value: str) -> str:
    if not FOLDER_TIMESTAMP_PATTERN.fullmatch(value):
        raise ValueError("Folder timestamp must use the filesystem-safe UTC format")
    return value


def validate_relative_posix_path(value: str) -> str:
    if not value:
        raise ValueError("Relative path must not be empty")
    if "\\" in value:
        raise ValueError("Relative path must use forward slashes only")
    if value.startswith("/"):
        raise ValueError("Relative path must not be absolute")
    if re.match(r"^[A-Za-z]:", value):
        raise ValueError("Relative path must not include a drive prefix")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Relative path must not contain empty, '.', or '..' segments")
    return value
