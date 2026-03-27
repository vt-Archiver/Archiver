"""
New Archiver Website Wizard
============================
Interactive setup wizard to create a new streamer archive website.
Copies the scaffold template, generates site.json, and initializes the database.
"""

import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAFFOLD_DIR = REPO_ROOT / "websites" / "Archiver-website-scaffold"
WEBSITES_DIR = REPO_ROOT / "websites"
PERSONS_DIR = REPO_ROOT / "persons"


def banner(text):
    print(f"\n{'=' * 60}")
    print(f"  {text}")
    print(f"{'=' * 60}\n")


def ask(prompt, default=None, required=True):
    suffix = f" [{default}]" if default else ""
    while True:
        value = input(f"  {prompt}{suffix}: ").strip()
        if not value and default:
            return default
        if value:
            return value
        if not required:
            return ""
        print("  This field is required. Please enter a value.")


def ask_yn(prompt, default=True):
    d = "Y/n" if default else "y/N"
    value = input(f"  {prompt} [{d}]: ").strip().lower()
    if not value:
        return default
    return value in ("y", "yes", "1", "true")


def main():
    banner("New Archiver Website Wizard")

    if not SCAFFOLD_DIR.exists():
        print(f"  ERROR: Scaffold template not found at {SCAFFOLD_DIR}")
        print(f"  Make sure you're running this from the Archiver repository root.")
        sys.exit(1)

    # Step 1: Streamer info
    print("  Let's set up a new archive website.\n")

    streamer_name = ask("Streamer display name (e.g. 'Michi Mochievee')")
    streamer_slug = ask("Streamer slug (folder name, no spaces)", default=streamer_name.replace(" ", ""))
    site_name = ask("Site title (shown in browser tab)", default=f"{streamer_name} Archive")

    # Step 2: Platform info
    print()
    twitch_url = ask("Twitch channel URL (or leave blank)", required=False)
    youtube_url = ask("YouTube channel URL (or leave blank)", required=False)

    # Step 3: Check for conflicts
    site_dir = WEBSITES_DIR / f"Archiver-website-{streamer_slug.lower()}"
    persons_dir = PERSONS_DIR / streamer_slug

    if site_dir.exists():
        print(f"\n  WARNING: Site directory already exists at {site_dir}")
        if not ask_yn("Overwrite it?", default=False):
            print("  Aborted.")
            sys.exit(0)
        shutil.rmtree(site_dir)

    # Step 4: Copy scaffold
    banner("Creating Website Files")
    print(f"  Copying scaffold to {site_dir} ...")
    shutil.copytree(SCAFFOLD_DIR, site_dir, dirs_exist_ok=True)
    print("  Done.\n")

    # Step 5: Generate site.json
    socials = {}
    if twitch_url:
        socials["twitch"] = twitch_url
    if youtube_url:
        socials["youtube"] = youtube_url

    config = {
        "site_name": site_name,
        "streamer_slug": streamer_slug,
        "api_base_url": "/api",
        "streamer": {
            "name": streamer_name,
            "pfp_url": "",
            "socials": socials,
            "language": [],
        },
        "resources": {},
        "branding": {
            "fonts": {
                "stylesheets": [
                    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"
                ],
                "body": "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
                "display": "",
            },
            "landing": {
                "kicker": "Independent creator archive",
                "asset_url": "",
                "asset_alt": "",
                "badge_labels": ["Streams", "VODs", "Clips"],
                "meta_bits": [],
            },
        },
        "themes": [
            {
                "name": "default",
                "start_time": 0,
                "dark": {
                    "primary": ["#191521"],
                    "secondary": ["#43444F"],
                    "highlight": ["#E4E1E2", "#CD95E7"],
                },
            }
        ],
    }

    config_path = site_dir / "site.json"
    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Generated {config_path}\n")

    # Step 6: Create persons directory and initialize database
    banner("Initializing Archive Data")
    persons_dir.mkdir(parents=True, exist_ok=True)
    person_dir = persons_dir / "person"
    person_dir.mkdir(parents=True, exist_ok=True)

    index_path = person_dir / "index.sqlite"
    if index_path.exists():
        print(f"  Database already exists at {index_path}")
    else:
        print(f"  Creating empty database at {index_path} ...")
        # Try to use archiver_core's schema if available
        try:
            from archiver_core.index import open_index
            conn = open_index(persons_dir)
            conn.commit()
            conn.close()
            print("  Database initialized with full schema.\n")
        except ImportError:
            # Fallback: create minimal SQLite with required tables
            conn = sqlite3.connect(str(index_path))
            conn.execute("""
                CREATE TABLE IF NOT EXISTS media_items (
                    media_key TEXT PRIMARY KEY,
                    streamer_slug TEXT,
                    streamer_display_name TEXT,
                    platform TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    source_url TEXT,
                    canonical_url TEXT,
                    folder_relpath TEXT UNIQUE,
                    folder_name TEXT,
                    folder_timestamp TEXT,
                    manifest_relpath TEXT,
                    title TEXT NOT NULL,
                    title_slug TEXT,
                    description TEXT,
                    language TEXT,
                    published_at TEXT,
                    started_at TEXT,
                    ended_at TEXT,
                    archived_at TEXT NOT NULL,
                    duration_seconds INTEGER,
                    visibility TEXT DEFAULT 'public',
                    ingest_status TEXT DEFAULT 'complete',
                    has_chat INTEGER DEFAULT 0,
                    has_hls INTEGER DEFAULT 0,
                    is_live_source INTEGER DEFAULT 0,
                    main_thumbnail_relpath TEXT,
                    primary_playback_relpath TEXT,
                    chat_relpath TEXT,
                    events_relpath TEXT,
                    record_origin TEXT DEFAULT 'native_v2',
                    is_legacy INTEGER DEFAULT 0,
                    legacy_contract TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(platform, kind, source_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS media_tags (
                    media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,
                    tag TEXT NOT NULL,
                    PRIMARY KEY (media_key, tag)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS artifacts (
                    artifact_key TEXT NOT NULL,
                    media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,
                    artifact_kind TEXT NOT NULL,
                    relpath TEXT NOT NULL,
                    filename TEXT,
                    mime_type TEXT,
                    byte_size INTEGER,
                    sha256 TEXT,
                    width INTEGER,
                    height INTEGER,
                    duration_seconds REAL,
                    sort_order INTEGER DEFAULT 0,
                    created_at TEXT,
                    role TEXT,
                    UNIQUE (media_key, relpath)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS legacy_aliases (
                    alias_kind TEXT NOT NULL,
                    alias_value TEXT NOT NULL,
                    media_key TEXT NOT NULL REFERENCES media_items(media_key) ON DELETE CASCADE,
                    created_at TEXT,
                    PRIMARY KEY (alias_kind, alias_value, media_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chat_stats (
                    media_key TEXT PRIMARY KEY REFERENCES media_items(media_key) ON DELETE CASCADE,
                    message_count INTEGER,
                    first_message_at TEXT,
                    last_message_at TEXT,
                    unique_author_count INTEGER,
                    indexed_at TEXT
                )
            """)
            conn.commit()
            conn.close()
            print("  Database initialized with minimal schema.\n")

    # Step 7: Create archival_progress directory
    progress_dir = persons_dir / "archival_progress"
    progress_dir.mkdir(parents=True, exist_ok=True)
    ui_cache = progress_dir / "ui_cache"
    ui_cache.mkdir(parents=True, exist_ok=True)

    # Step 8: Generate a start script for this specific site
    banner("Creating Start Script")

    if os.name == "nt":
        start_name = f"start-{streamer_slug.lower()}.bat"
        start_content = f"""@echo off
echo Starting {site_name}...
echo.

set PERSONS_ROOT=../../persons
set ARCHIVER_PORT=5001
set ARCHIVER_DEBUG=true

echo Set ARCHIVER_OPERATOR_KEY to enable the operator panel.
echo Set TWITCH_CLIENT_ID and TWITCH_ACCESS_TOKEN for Twitch integration.
echo.

cd /d "%~dp0websites\\Archiver-website-{streamer_slug.lower()}"

if exist "../../.venv/Scripts/python.exe" (
    "../../.venv/Scripts/python.exe" app.py
) else (
    python app.py
)

pause
"""
    else:
        start_name = f"start-{streamer_slug.lower()}.sh"
        start_content = f"""#!/bin/bash
echo "Starting {site_name}..."
echo

export PERSONS_ROOT=../../persons
export ARCHIVER_PORT=5001
export ARCHIVER_DEBUG=true

echo "Set ARCHIVER_OPERATOR_KEY to enable the operator panel."
echo "Set TWITCH_CLIENT_ID and TWITCH_ACCESS_TOKEN for Twitch integration."
echo

cd "$(dirname "$0")/websites/Archiver-website-{streamer_slug.lower()}"

if [ -f "../../.venv/bin/python" ]; then
    ../../.venv/bin/python app.py
else
    python3 app.py
fi
"""

    start_path = REPO_ROOT / start_name
    start_path.write_text(start_content, encoding="utf-8")
    if os.name != "nt":
        start_path.chmod(0o755)
    print(f"  Created {start_path}\n")

    # Done!
    banner("Website Created Successfully!")
    print(f"  Site directory:  {site_dir}")
    print(f"  Data directory:  {persons_dir}")
    print(f"  Config file:     {config_path}")
    print(f"  Start script:    {start_path}")
    print()
    print("  Next steps:")
    print(f"    1. Edit {config_path} to customize branding, themes, and socials")
    print(f"    2. Add a favicon to {site_dir / 'assets' / 'favicon.ico'}")
    print(f"    3. Run '{start_name}' to launch the website")
    print(f"    4. Open http://127.0.0.1:5001 in your browser")
    print()
    print("  Optional:")
    print(f"    - Set ARCHIVER_OPERATOR_KEY=<password> to enable the operator panel")
    print(f"    - Set TWITCH_CLIENT_ID and TWITCH_ACCESS_TOKEN for VOD discovery")
    print()


if __name__ == "__main__":
    main()
