from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True, frozen=True)
class ArtifactInput:
    artifact_key: str
    artifact_kind: str
    relative_path: str
    sort_order: int = 0
    role: str | None = None
    mime_type: str | None = None
    sha256: str | None = None
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    created_at: str | None = None
    compute_sha256: bool = False


@dataclass(slots=True, frozen=True)
class ArtifactRecord:
    artifact_key: str
    artifact_kind: str
    relative_path: str
    basename: str
    mime_type: str | None
    byte_size: int | None
    sha256: str | None
    width: int | None
    height: int | None
    duration_seconds: float | None
    sort_order: int
    created_at: str | None
    role: str | None


@dataclass(slots=True, frozen=True)
class AliasRecord:
    alias_kind: str
    alias_value: str


@dataclass(slots=True, frozen=True)
class ChatStatsRecord:
    message_count: int
    first_message_at: str | None
    last_message_at: str | None
    unique_author_count: int
    indexed_at: str


@dataclass(slots=True)
class MediaBundle:
    media_key: str
    streamer_slug: str
    streamer_display_name: str
    platform: str
    kind: str
    source_id: str
    source_url: str | None
    canonical_url: str | None
    folder_relpath: str
    folder_name: str
    manifest_relpath: str | None
    title: str
    title_slug: str
    description: str | None
    language: str | None
    published_at: str | None
    started_at: str | None
    ended_at: str | None
    archived_at: str
    folder_timestamp: str
    duration_seconds: int | None
    visibility: str
    ingest_status: str
    has_chat: bool
    has_hls: bool
    main_thumbnail_relpath: str | None
    primary_playback_relpath: str | None
    chat_relpath: str | None
    events_relpath: str | None
    record_origin: str
    is_legacy: bool
    legacy_contract: str | None
    created_at: str
    updated_at: str
    tags: list[str] = field(default_factory=list)
    artifacts: list[ArtifactRecord] = field(default_factory=list)
    aliases: list[AliasRecord] = field(default_factory=list)
    chat_stats: ChatStatsRecord | None = None
    events: list[dict[str, object]] = field(default_factory=list)


@dataclass(slots=True, frozen=True)
class TwitchVODRecord:
    source_id: str
    channel_id: str
    channel_login: str
    channel_display_name: str
    title: str
    description: str | None
    created_at: str
    published_at: str
    source_url: str
    canonical_url: str
    thumbnail_url: str | None
    language: str | None
    visibility: str
    duration_seconds: int


@dataclass(slots=True, frozen=True)
class YouTubeItemRecord:
    source_id: str
    kind: str
    channel_id: str | None
    channel_name: str | None
    channel_url: str | None
    title: str
    description: str | None
    created_at: str
    published_at: str
    source_url: str
    canonical_url: str
    thumbnail_url: str | None
    language: str | None
    visibility: str
    duration_seconds: int
    tags: list[str]
