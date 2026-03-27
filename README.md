# Archiver

Self-hosted tools for preserving and browsing Twitch and YouTube archives.

[![License: BSD 3-Clause](https://img.shields.io/badge/License-BSD_3--Clause-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB.svg)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000.svg)](https://flask.palletsprojects.com)

## What It Does

- Archive VODs from Twitch and YouTube with metadata, chat logs, and emotes
- Serve a per-streamer website with browse, player, and coverage pages
- Provide an operator panel for discovery, queue management, and live monitoring
- Track archive coverage over time
- Support per-streamer theming through `site.json`

## Quick Start

Prerequisites:

- Python 3.11+
- Git
- Windows 10/11 if you want to use the provided `.bat` scripts
- `ffmpeg.exe` and `ffprobe.exe` in `archiver.scripts/.dependencies/ffmpeg/`
- `yt-dlp.exe` in `archiver.scripts/.dependencies/yt-dlp/`

Clone the repo:

```bash
git clone https://github.com/vt-Archiver/Archiver.git
cd Archiver
```

Set up the Python environment:

```bash
python scripts/setup_environment.py
```

Create a new site:

```bash
python scripts/new_website.py
```

Start an existing site with its generated launcher, or run the thin site directly.

## Architecture

Archiver is a monorepo. Shared runtime code lives in the v2 core packages, while per-streamer sites stay thin.

```text
Archiver/
+-- archiver.scripts/
|   +-- Archiver-core-v2/          # shared backend runtime
|   +-- Archiver-twitch-v2/        # thin Twitch wrapper
|   +-- Archiver-youtube-v2/       # thin YouTube wrapper
|   +-- Archiver-emotes-v2/        # thin emotes wrapper
+-- websites/
|   +-- Archiver-website-core-v2/  # shared Flask site runtime
|   +-- Archiver-website-scaffold/ # template for new sites
|   +-- Archiver-website-<slug>/   # thin per-streamer site
+-- persons/
|   +-- <slug>/
|       +-- person/index.sqlite    # canonical index
|       +-- twitch/
|       +-- youtube/
+-- scripts/
+-- testing/
```

The canonical v2 truth is `persons/<streamer>/person/index.sqlite`.

## Features

### Browse

- SQLite FTS5-backed search
- Platform, date, and duration filters
- Tag include/exclude filters
- Grid and list views

### Player

- HLS.js-based playback
- Synchronized chat replay
- Related item suggestions

### Operator Panel

- Twitch and YouTube discovery
- Queue management
- Live monitor controls
- Coverage sync tools

### Theme System

- Per-streamer branding in `site.json`
- Multiple theme presets with activation dates
- Dark and light mode

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.11+, Flask 3.x |
| Frontend | Vanilla JavaScript and CSS |
| Database | SQLite with FTS5 |
| Ingest | yt-dlp, FFmpeg |
| Packaging | Editable `pip install -e` packages |

## Configuration

Each thin site is configured through its `site.json`.

Common environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `ARCHIVER_HOST` | `127.0.0.1` | Bind address |
| `ARCHIVER_PORT` | `5000` | HTTP port |
| `ARCHIVER_DEBUG` | `false` | Enable Flask debug mode |
| `ARCHIVER_OPERATOR_KEY` | unset | Operator password |
| `PERSONS_ROOT` | `./persons` | Override archive data root |
| `TWITCH_CLIENT_ID` | unset | Twitch API client ID |
| `TWITCH_ACCESS_TOKEN` | unset | Twitch API access token |

## Contributing

1. Create a branch from `main`.
2. Keep changes targeted.
3. Put new shared behavior in the v2 core packages.
4. Treat `persons/` as local production data, not test data.
5. Run the relevant tests before opening a PR.

## License

This project is licensed under the BSD 3-Clause License. See [LICENSE](LICENSE).
