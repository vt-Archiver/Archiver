from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

import pytest


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def phase0_selection() -> dict:
    selection_path = repo_root() / "testing" / "golden-data" / "phase0" / "selection.json"
    return json.loads(selection_path.read_text(encoding="utf-8"))


def sample_path(item_id: str) -> Path:
    selection = phase0_selection()
    for item in selection["items"]:
        if item["id"] == item_id:
            return repo_root() / item["path_rel"]
    raise KeyError(item_id)


def local_phase2_samples_available() -> bool:
    try:
        selection = phase0_selection()
    except FileNotFoundError:
        return False

    item_ids = {
        "twitch_vod_rich",
        "twitch_livestream_capture",
        "twitch_vod_old_chat",
        "broken_incomplete_vod",
        "youtube_vod",
        "testing_fixture_twitch_vod",
    }
    available = {item["id"]: repo_root() / item["path_rel"] for item in selection.get("items", [])}
    for item_id in item_ids:
        path = available.get(item_id)
        if path is None or not path.exists():
            return False

    try:
        title_path = title_first_livestream_path()
    except (FileNotFoundError, IndexError):
        return False
    return title_path.exists()


def title_first_livestream_path() -> Path:
    livestreams_root = repo_root() / "persons" / "MichiMochievee" / "twitch" / "livestreams"
    return sorted(livestreams_root.glob("3D MODEL USAGE TIME*314452023401"))[0]


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def _touch_file(path: Path, content: str | bytes = b"") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")


def _create_legacy_twitch_chat_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE chat_messages (
                message_id TEXT PRIMARY KEY,
                message_sent_absolute TEXT,
                message_sent_offset INTEGER,
                user_name TEXT,
                user_id TEXT,
                user_logo TEXT,
                message_body TEXT,
                bits INTEGER,
                color TEXT
            )
            """
        )
        connection.executemany(
            """
            INSERT INTO chat_messages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("msg-1", "2025-02-23T03:12:00Z", 7, "user1", "u1", "", "hello", 0, "#FFFFFF"),
                ("msg-2", "2025-02-23T03:13:00Z", 67, "user2", "u2", "", "world", 100, "#00FF00"),
            ],
        )
        connection.commit()
    finally:
        connection.close()


def _create_legacy_youtube_chat_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE chat_messages (
              message_id TEXT PRIMARY KEY,
              message_sent_absolute TEXT,
              message_sent_offset INTEGER,
              user_name TEXT,
              user_id TEXT,
              user_logo TEXT,
              message_body TEXT,
              donation TEXT,
              color TEXT,
              message_type TEXT,
              is_pinned INTEGER,
              author_badges TEXT
            )
            """
        )
        connection.executemany(
            """
            INSERT INTO chat_messages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("yt-1", "2024-04-22T04:01:00Z", 58, "viewer1", "yv1", "", "hello youtube", None, None, "text", 0, ""),
                ("yt-2", "2024-04-22T04:02:00Z", 118, "viewer2", "yv2", "", "super chat", "5.00; USD; #f00", "#f00", "paid", 1, "MOD"),
            ],
        )
        connection.commit()
    finally:
        connection.close()


def _create_live_events_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE viewer_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                elapsed_sec REAL,
                viewer_count INTEGER
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE chapter_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                elapsed_sec REAL,
                game_name TEXT
            )
            """
        )
        connection.executemany(
            "INSERT INTO viewer_events(elapsed_sec, viewer_count) VALUES (?, ?)",
            [(0, 100), (60, 120)],
        )
        connection.executemany(
            "INSERT INTO chapter_events(elapsed_sec, game_name) VALUES (?, ?)",
            [(0, "Just Chatting"), (600, "Hitman")],
        )
        connection.commit()
    finally:
        connection.close()


def _build_synthetic_streamer_root(base_dir: Path) -> Path:
    streamer_root = base_dir / "persons" / "MichiMochievee"

    rich_src = sample_path("twitch_vod_rich")
    rich_dst = streamer_root / "twitch" / "vods" / rich_src.name
    _copy_file(rich_src / "metadata.vod.json", rich_dst / "metadata.vod.json")
    _copy_file(rich_src / "events.vod.json", rich_dst / "events.vod.json")
    _create_legacy_twitch_chat_db(rich_dst / "chat.vod.sqlite")
    _touch_file(rich_dst / "hls" / "vod.m3u8", "#EXTM3U\n")
    _touch_file(rich_dst / "hls" / "vod.mp4")
    rich_meta = json.loads((rich_src / "metadata.vod.json").read_text(encoding="utf-8"))
    preferred_thumb = rich_meta.get("thumbnail_filename", "thumbnail_main.jpg")
    _touch_file(rich_dst / "thumbnails" / preferred_thumb)
    _touch_file(rich_dst / "thumbnails" / "thumbnail_main.jpg")

    title_src = title_first_livestream_path()
    title_dst = streamer_root / "twitch" / "livestreams" / title_src.name
    _copy_file(title_src / "metadata.json", title_dst / "metadata.json")
    _touch_file(title_dst / "videos" / "vod.mp4")

    live_src = sample_path("twitch_livestream_capture")
    live_dst = streamer_root / "twitch" / "livestreams" / live_src.name
    _copy_file(live_src / "metadata.json", live_dst / "metadata.json")
    _create_live_events_db(live_dst / "events.sqlite")
    _touch_file(live_dst / "chat.live.log", "[2025-07-13T13:22:15Z] <user> hi\n")
    _touch_file(live_dst / "videos" / "live.mp4")

    old_src = sample_path("twitch_vod_old_chat")
    old_dst = streamer_root / "twitch" / "old_chat_vods" / old_src.name
    _copy_file(old_src / "metadata.json", old_dst / "metadata.json")
    _touch_file(old_dst / "chat.vod.log", "[2025-02-07T04:00:37Z] <user> hello\n")
    _touch_file(old_dst / "videos" / "vod.mp4")

    broken_src = sample_path("broken_incomplete_vod")
    broken_dst = streamer_root / "twitch" / "old_chat_vods" / broken_src.name
    _copy_file(broken_src / "metadata.json", broken_dst / "metadata.json")
    _touch_file(broken_dst / "videos" / "vod.mp4.part")
    _touch_file(broken_dst / "videos" / "vod.mp4.ytdl")

    youtube_src = sample_path("youtube_vod")
    youtube_dst = streamer_root / "youtube" / "vods" / youtube_src.name
    _copy_file(youtube_src / "metadata.yt-vod.json", youtube_dst / "metadata.yt-vod.json")
    _copy_file(youtube_src / "description.yt-vod.txt", youtube_dst / "description.yt-vod.txt")
    _create_legacy_youtube_chat_db(youtube_dst / "chat.yt-vod.sqlite")
    _touch_file(youtube_dst / "vod.mp4")
    _touch_file(youtube_dst / "thumbnails" / "thumbnail_main.jpg")

    testing_src = sample_path("testing_fixture_twitch_vod")
    testing_dst = streamer_root / "twitch" / "vods" / testing_src.name
    _copy_file(testing_src / "metadata.json", testing_dst / "metadata.json")
    _touch_file(testing_dst / "videos" / "vod.mp4")

    return streamer_root


@pytest.fixture
def synthetic_streamer_root() -> Path:
    base_dir = Path(tempfile.mkdtemp(prefix="p2_", dir=repo_root()))
    try:
        yield _build_synthetic_streamer_root(base_dir)
    finally:
        shutil.rmtree(base_dir, ignore_errors=True)
