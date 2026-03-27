PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    sequence INTEGER PRIMARY KEY,
    message_id TEXT,
    occurred_at TEXT NOT NULL,
    offset_seconds REAL,
    author_id TEXT,
    author_login TEXT,
    author_display_name TEXT,
    body_text TEXT NOT NULL,
    body_runs_json TEXT NOT NULL DEFAULT '[]',
    badges_json TEXT NOT NULL DEFAULT '[]',
    emotes_json TEXT NOT NULL DEFAULT '[]',
    reply_to_message_id TEXT,
    is_deleted INTEGER NOT NULL DEFAULT 0 CHECK (is_deleted IN (0,1)),
    extra_json TEXT NOT NULL DEFAULT '{}'
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_message_id
ON messages(message_id)
WHERE message_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_messages_occurred_at
ON messages(occurred_at, sequence);
