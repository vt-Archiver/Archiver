PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS media_items (
    media_key TEXT PRIMARY KEY,
    streamer_slug TEXT NOT NULL,
    streamer_display_name TEXT NOT NULL,

    platform TEXT NOT NULL CHECK (platform IN ('twitch', 'youtube')),
    kind TEXT NOT NULL CHECK (kind IN ('vod', 'livestream', 'clip', 'video', 'short')),
    source_id TEXT NOT NULL,

    source_url TEXT,
    canonical_url TEXT,

    folder_relpath TEXT NOT NULL,
    folder_name TEXT NOT NULL,
    manifest_relpath TEXT,

    title TEXT NOT NULL,
    title_slug TEXT NOT NULL,
    description TEXT,
    language TEXT,

    published_at TEXT,
    started_at TEXT,
    ended_at TEXT,
    archived_at TEXT NOT NULL,
    folder_timestamp TEXT NOT NULL,

    duration_seconds INTEGER CHECK (duration_seconds IS NULL OR duration_seconds >= 0),

    visibility TEXT NOT NULL DEFAULT 'unknown'
        CHECK (visibility IN ('public', 'unlisted', 'private', 'subscriber_only', 'unknown')),

    ingest_status TEXT NOT NULL
        CHECK (ingest_status IN ('complete', 'partial', 'failed', 'in_progress', 'indexed_legacy')),

    has_chat INTEGER NOT NULL DEFAULT 0 CHECK (has_chat IN (0,1)),
    has_hls INTEGER NOT NULL DEFAULT 0 CHECK (has_hls IN (0,1)),

    main_thumbnail_relpath TEXT,
    primary_playback_relpath TEXT,
    chat_relpath TEXT,
    events_relpath TEXT,

    record_origin TEXT NOT NULL
        CHECK (record_origin IN ('native_v2', 'legacy_scan', 'migrated_legacy')),

    is_legacy INTEGER NOT NULL DEFAULT 0 CHECK (is_legacy IN (0,1)),
    legacy_contract TEXT,

    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,

    UNIQUE (platform, kind, source_id),
    UNIQUE (folder_relpath)
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id INTEGER PRIMARY KEY AUTOINCREMENT,
    media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,

    artifact_key TEXT NOT NULL,
    artifact_kind TEXT NOT NULL,

    relpath TEXT NOT NULL,
    basename TEXT NOT NULL,
    mime_type TEXT,

    byte_size INTEGER CHECK (byte_size IS NULL OR byte_size >= 0),
    sha256 TEXT,

    width INTEGER CHECK (width IS NULL OR width >= 0),
    height INTEGER CHECK (height IS NULL OR height >= 0),
    duration_seconds REAL CHECK (duration_seconds IS NULL OR duration_seconds >= 0),

    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT NOT NULL,

    UNIQUE (media_key, artifact_key),
    UNIQUE (media_key, relpath)
);

CREATE TABLE IF NOT EXISTS media_tags (
    media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    PRIMARY KEY (media_key, tag)
);

CREATE TABLE IF NOT EXISTS legacy_aliases (
    alias_id INTEGER PRIMARY KEY AUTOINCREMENT,
    media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK (platform IN ('twitch', 'youtube')),
    kind TEXT NOT NULL CHECK (kind IN ('vod', 'livestream', 'clip', 'video', 'short')),
    alias_kind TEXT NOT NULL,
    alias_value TEXT NOT NULL,
    UNIQUE (platform, kind, alias_kind, alias_value)
);

CREATE TABLE IF NOT EXISTS chat_stats (
    media_key TEXT PRIMARY KEY REFERENCES media_items(media_key) ON DELETE CASCADE,
    message_count INTEGER NOT NULL DEFAULT 0 CHECK (message_count >= 0),
    first_message_at TEXT,
    last_message_at TEXT,
    unique_author_count INTEGER NOT NULL DEFAULT 0 CHECK (unique_author_count >= 0),
    indexed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id TEXT PRIMARY KEY,
    streamer_slug TEXT NOT NULL,
    platform TEXT,
    workflow TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'complete', 'failed', 'cancelled')),
    log_relpath TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS ingest_run_items (
    run_id TEXT NOT NULL REFERENCES ingest_runs(run_id) ON DELETE CASCADE,
    media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,
    PRIMARY KEY (run_id, media_key)
);

CREATE INDEX IF NOT EXISTS idx_media_items_platform_kind_published
ON media_items(platform, kind, published_at DESC);

CREATE INDEX IF NOT EXISTS idx_media_items_archived_at
ON media_items(archived_at DESC);

CREATE INDEX IF NOT EXISTS idx_artifacts_media_kind
ON artifacts(media_key, artifact_kind);

CREATE INDEX IF NOT EXISTS idx_legacy_aliases_value
ON legacy_aliases(alias_value);

CREATE INDEX IF NOT EXISTS idx_chat_stats_count
ON chat_stats(message_count DESC);
