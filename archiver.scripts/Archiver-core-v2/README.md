# Archiver-core-v2

`Archiver-core-v2` is the contract-first foundation for the near-greenfield Archiver v2 rebuild.

Current implemented surface:
- contract-owned paths, IDs, manifest/events/chat/index schema
- native writer and SQLite/JSON I/O layers
- index rebuild, query, and validation services
- legacy scan readers for Twitch and YouTube media
- native Twitch and YouTube ingest adapters
- native emote refresh and import/migration services
- operational queue/live/import state helpers
- CLI entrypoints for index, Twitch, YouTube, and emotes

## Package layout

- `archiver_core/ids.py`: canonical media key helpers and legacy source ID normalization
- `archiver_core/paths.py`: folder timestamp, slug, folder name, and relative path helpers
- `archiver_core/config/`: shared runtime and streamer resolution
- `archiver_core/schema/`: strict manifest/events/chat/index contracts
- `archiver_core/writers/`: native v2 sidecar and artifact writers
- `archiver_core/index/`: canonical index ownership, rebuild, and query logic
- `archiver_core/media/`: ffmpeg, yt-dlp, thumbnails, and HLS helpers
- `archiver_core/adapters/`: Twitch, YouTube, and emote adapters
- `archiver_core/importers/`: archive.org and generic legacy import services
- `archiver_core/operations/`: queue/run/error/live session operational state
- `archiver_core/workflows/`: higher-level ingest and rebuild orchestration
- `archiver_core/cli/`: shared CLI subcommands
- `schemas/`: generated JSON Schema artifacts
- `sql/`: checked-in SQLite DDL
- `tests/`: contract and SQL verification suite

## Contract defaults

- canonical truth is `persons/<streamer>/person/index.sqlite`
- filesystem is storage, not browse truth
- native v2 writers only emit `manifest.json`, `events.json`, `chat.sqlite`, and normalized artifact layout
- all stored index paths are relative to `persons/<streamer>/` and use `/`
- legacy compatibility is represented in explicit fields, not filename branching
- thin wrappers and websites must delegate into this core rather than owning storage rules

## Development

```bash
python -m pip install -e .[dev]
python -m pytest
```

Tests marked `integration` require local sample archive data under `persons/` and `testing/`.
