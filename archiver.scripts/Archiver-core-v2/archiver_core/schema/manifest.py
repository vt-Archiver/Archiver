from __future__ import annotations

from typing import Any

from pydantic import Field, model_validator

from ..ids import build_media_key
from ..paths import build_media_folder_name
from .shared import (
    ArtifactKind,
    MANIFEST_TYPE_MEDIA,
    SCHEMA_VERSION_V2,
    SHA256_PATTERN,
    STREAMER_SLUG_PATTERN,
    MediaKind,
    NativeIngestStatus,
    Platform,
    StrictModel,
    Visibility,
    validate_folder_timestamp,
    validate_relative_posix_path,
    validate_utc_timestamp,
)


class StreamerInfo(StrictModel):
    slug: str
    display_name: str

    @model_validator(mode="after")
    def validate_streamer(self) -> "StreamerInfo":
        if not STREAMER_SLUG_PATTERN.fullmatch(self.slug):
            raise ValueError("streamer.slug must be lowercase and URL-safe")
        if not self.display_name:
            raise ValueError("streamer.display_name must not be empty")
        return self


class SourceInfo(StrictModel):
    platform: Platform
    kind: MediaKind
    source_id: str
    source_url: str | None
    canonical_url: str | None
    channel_id: str | None = None
    channel_login: str | None = None
    channel_display_name: str | None = None

    @model_validator(mode="after")
    def validate_source(self) -> "SourceInfo":
        if not self.source_id:
            raise ValueError("source.source_id must not be empty")
        if ":" in self.source_id:
            raise ValueError("source.source_id must not contain ':'")
        return self


class NamingInfo(StrictModel):
    folder_timestamp: str
    folder_name: str
    title_slug: str

    @model_validator(mode="after")
    def validate_naming(self) -> "NamingInfo":
        validate_folder_timestamp(self.folder_timestamp)
        if not self.folder_name:
            raise ValueError("naming.folder_name must not be empty")
        if "/" in self.folder_name or "\\" in self.folder_name:
            raise ValueError("naming.folder_name must not contain path separators")
        if not self.title_slug:
            raise ValueError("naming.title_slug must not be empty")
        if "/" in self.title_slug or "\\" in self.title_slug:
            raise ValueError("naming.title_slug must not contain path separators")
        return self


class ContentInfo(StrictModel):
    title: str
    description: str | None = None
    language: str | None = None
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_content(self) -> "ContentInfo":
        if not self.title:
            raise ValueError("content.title must not be empty")
        return self


class TimingInfo(StrictModel):
    published_at: str | None = None
    started_at: str | None = None
    ended_at: str | None = None
    archived_at: str
    duration_seconds: int | None

    @model_validator(mode="after")
    def validate_timing(self) -> "TimingInfo":
        if self.published_at is not None:
            validate_utc_timestamp(self.published_at)
        if self.started_at is not None:
            validate_utc_timestamp(self.started_at)
        if self.ended_at is not None:
            validate_utc_timestamp(self.ended_at)
        validate_utc_timestamp(self.archived_at)
        if self.duration_seconds is not None and self.duration_seconds < 0:
            raise ValueError("timing.duration_seconds must be >= 0")
        return self


class StatusInfo(StrictModel):
    ingest_status: NativeIngestStatus
    visibility: Visibility
    has_chat: bool
    has_hls: bool
    is_live_source: bool


class ArtifactInfo(StrictModel):
    artifact_key: str
    artifact_kind: ArtifactKind
    relative_path: str
    mime_type: str | None
    byte_size: int | None
    sha256: str | None
    width: int | None
    height: int | None
    duration_seconds: float | None
    sort_order: int
    created_at: str | None
    role: str | None

    @model_validator(mode="after")
    def validate_artifact(self) -> "ArtifactInfo":
        if not self.artifact_key:
            raise ValueError("artifact.artifact_key must not be empty")
        validate_relative_posix_path(self.relative_path)
        if self.byte_size is not None and self.byte_size < 0:
            raise ValueError("artifact.byte_size must be >= 0")
        if self.width is not None and self.width < 0:
            raise ValueError("artifact.width must be >= 0")
        if self.height is not None and self.height < 0:
            raise ValueError("artifact.height must be >= 0")
        if self.duration_seconds is not None and self.duration_seconds < 0:
            raise ValueError("artifact.duration_seconds must be >= 0")
        if self.sha256 is not None and not SHA256_PATTERN.fullmatch(self.sha256):
            raise ValueError("artifact.sha256 must be a lowercase 64-character hex digest")
        if self.created_at is not None:
            validate_utc_timestamp(self.created_at)
        return self


class LegacyInfo(StrictModel):
    legacy_contract: str
    legacy_folder_relpath: str
    notes: str | None = None

    @model_validator(mode="after")
    def validate_legacy(self) -> "LegacyInfo":
        if not self.legacy_contract:
            raise ValueError("legacy.legacy_contract must not be empty")
        validate_relative_posix_path(self.legacy_folder_relpath)
        return self


class ManifestV2(StrictModel):
    schema_version: int
    manifest_type: str
    record_origin: str
    media_key: str
    streamer: StreamerInfo
    source: SourceInfo
    naming: NamingInfo
    content: ContentInfo
    timing: TimingInfo
    status: StatusInfo
    artifacts: list[ArtifactInfo]
    legacy: LegacyInfo | None
    extra: dict[str, Any]

    @model_validator(mode="after")
    def validate_manifest(self) -> "ManifestV2":
        if self.schema_version != SCHEMA_VERSION_V2:
            raise ValueError("schema_version must be 2")
        if self.manifest_type != MANIFEST_TYPE_MEDIA:
            raise ValueError("manifest_type must be 'media'")
        if self.record_origin not in {"native_v2", "migrated_legacy"}:
            raise ValueError("record_origin must be 'native_v2' or 'migrated_legacy'")

        expected_media_key = build_media_key(
            self.source.platform.value,
            self.source.kind.value,
            self.source.source_id,
        )
        if self.media_key != expected_media_key:
            raise ValueError("media_key must match source.platform, source.kind, and source.source_id")

        expected_folder_name = build_media_folder_name(
            self.naming.folder_timestamp,
            self.source.source_id,
            self.naming.title_slug,
        )
        if self.naming.folder_name != expected_folder_name:
            raise ValueError("naming.folder_name must match folder_timestamp, source_id, and title_slug")

        artifact_keys = {artifact.artifact_key for artifact in self.artifacts}
        if len(artifact_keys) != len(self.artifacts):
            raise ValueError("artifacts.artifact_key values must be unique")

        artifact_paths = {artifact.relative_path for artifact in self.artifacts}
        if len(artifact_paths) != len(self.artifacts):
            raise ValueError("artifacts.relative_path values must be unique")

        if self.record_origin == "native_v2" and self.legacy is not None:
            raise ValueError("legacy must be null when record_origin is 'native_v2'")
        if self.record_origin == "migrated_legacy" and self.legacy is None:
            raise ValueError("legacy must be present when record_origin is 'migrated_legacy'")

        return self
