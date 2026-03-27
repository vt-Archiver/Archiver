from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from archiver_core.adapters.youtube.chat import import_youtube_chat
from archiver_core.adapters.youtube.discover import discover_youtube_items, get_youtube_item_by_id
from archiver_core.adapters.youtube.ingest_video import ingest_youtube_item
from archiver_core.adapters.youtube.normalize import normalize_youtube_item
from archiver_core.config import resolve_machine_config, resolve_youtube_streamer_config
from archiver_core.index import get_media_item, open_index, resolve_alias
from archiver_core.writers.chat_writer import init_chat_db, insert_messages
from archiver_core.workflows.ingest_batch import ingest_youtube_discovery_batch
from archiver_core.workflows.ingest_one import ingest_youtube_item_once


def _youtube_metadata(
    *,
    source_id: str = "K6BCs9-f0Qc",
    url: str | None = None,
    live_status: str | None = None,
    duration: int = 18758,
) -> dict:
    if url is None:
        url = f"https://www.youtube.com/watch?v={source_id}"
    payload = {
        "id": source_id,
        "title": "YouTube Test Title",
        "description": "YouTube description",
        "release_timestamp": 1713758402,
        "timestamp": 1713758402,
        "upload_date": "20240422",
        "webpage_url": url,
        "thumbnail": "https://example.com/thumb.jpg",
        "language": "en",
        "availability": "public",
        "duration": duration,
        "channel_id": "UC123",
        "channel": "MichiMochievee",
        "channel_url": "https://www.youtube.com/@MichiMochievee",
        "tags": ["karaoke", "vtuber"],
        "view_count": 1234,
        "like_count": 56,
        "comment_count": 7,
    }
    if live_status is not None:
        payload["live_status"] = live_status
    return payload


def _stub_media(monkeypatch) -> None:
    def fake_download_source_video(machine, *, vod_url=None, media_url=None, output_path):
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"video")
        return target

    def fake_package_hls(machine, *, input_mp4_path, hls_dir):
        output_dir = Path(hls_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "stream.m3u8").write_text("#EXTM3U\n", encoding="utf-8")
        master = output_dir / "master.m3u8"
        master.write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nstream.m3u8\n", encoding="utf-8")
        return master

    def fake_save_main_thumbnail(thumbnail_url, output_path):
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"thumb")
        return target

    def fake_download_chat(machine, *, media_url, raw_chat_path):
        target = Path(raw_chat_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('{"replayChatItemAction":{"videoOffsetTimeMsec":"1000","actions":[{"addChatItemAction":{"item":{"liveChatTextMessageRenderer":{"id":"msg-1","timestampUsec":"1713758403000000","authorName":{"simpleText":"viewer"},"authorExternalChannelId":"viewer-1","message":{"runs":[{"text":"hello youtube"}]}}}}}]}}', encoding="utf-8")
        return target

    def fake_import_chat(raw_chat_path, sqlite_path):
        init_chat_db(sqlite_path)
        insert_messages(
            sqlite_path,
            [
                {
                    "sequence": 1,
                    "message_id": "msg-1",
                    "occurred_at": "2024-04-22T04:00:03Z",
                    "offset_seconds": 1.0,
                    "author_id": "viewer-1",
                    "author_display_name": "viewer",
                    "body_text": "hello youtube",
                }
            ],
        )
        return 1

    monkeypatch.setattr("archiver_core.adapters.youtube.ingest_video.download_source_video", fake_download_source_video)
    monkeypatch.setattr("archiver_core.adapters.youtube.ingest_video.package_hls", fake_package_hls)
    monkeypatch.setattr("archiver_core.adapters.youtube.ingest_video.save_main_thumbnail", fake_save_main_thumbnail)
    monkeypatch.setattr("archiver_core.adapters.youtube.ingest_video.download_youtube_chat_raw", fake_download_chat)
    monkeypatch.setattr("archiver_core.adapters.youtube.ingest_video.import_youtube_chat", fake_import_chat)


def test_discover_youtube_items_and_get_by_id(monkeypatch) -> None:
    calls = []

    def fake_run_ytdlp_json(machine, *, url, limit=None, flat_playlist=False):
        calls.append((url, limit, flat_playlist))
        if flat_playlist:
            return {"entries": [{"id": "vid-a"}, {"id": "vid-b"}]}
        return _youtube_metadata(source_id=url.split("v=", 1)[1])

    monkeypatch.setattr("archiver_core.adapters.youtube.discover.run_ytdlp_json", fake_run_ytdlp_json)
    machine = resolve_machine_config()

    item = get_youtube_item_by_id(machine, "vid-a")
    assert item["id"] == "vid-a"

    discovered = discover_youtube_items(machine, "https://www.youtube.com/@michi", limit=2)
    assert [item["id"] for item in discovered] == ["vid-a", "vid-b"]
    assert calls[1][2] is True


def test_normalize_youtube_item_variants() -> None:
    normal = normalize_youtube_item(_youtube_metadata(source_id="video1"))
    live = normalize_youtube_item(_youtube_metadata(source_id="live1", live_status="was_live"))
    short = normalize_youtube_item(_youtube_metadata(source_id="short1", url="https://www.youtube.com/shorts/short1", duration=59))

    assert normal.kind == "video"
    assert live.kind == "livestream"
    assert short.kind == "short"


def test_import_youtube_chat_to_native_sqlite(tmp_path: Path) -> None:
    raw_path = tmp_path / "chat_raw.live_chat.json"
    raw_path.write_text(
        json.dumps(
            {
                "replayChatItemAction": {
                    "videoOffsetTimeMsec": "1000",
                    "actions": [
                        {
                            "addChatItemAction": {
                                "item": {
                                    "liveChatTextMessageRenderer": {
                                        "id": "msg-1",
                                        "timestampUsec": "1713758403000000",
                                        "authorName": {"simpleText": "viewer"},
                                        "authorExternalChannelId": "viewer-1",
                                        "authorBadges": [
                                            {"liveChatAuthorBadgeRenderer": {"icon": {"iconType": "MOD"}}}
                                        ],
                                        "message": {
                                            "runs": [
                                                {"text": "hello "},
                                                {"emoji": {"emojiId": "e1", "shortcuts": [":wave:"]}},
                                            ]
                                        },
                                    }
                                }
                            }
                        }
                    ],
                }
            }
        ),
        encoding="utf-8",
    )
    sqlite_path = tmp_path / "chat.sqlite"
    inserted = import_youtube_chat(raw_path, sqlite_path)
    assert inserted == 1

    connection = sqlite3.connect(sqlite_path)
    try:
        row = connection.execute(
            "SELECT occurred_at, body_text, body_runs_json, badges_json, emotes_json FROM messages"
        ).fetchone()
    finally:
        connection.close()

    assert row[0] == "2024-04-22T04:00:03Z"
    assert row[1] == "hello :wave:"
    assert ":wave:" in row[2]
    assert "MOD" in row[3]
    assert "e1" in row[4]


def test_ingest_youtube_item_video_livestream_and_short(tmp_path: Path, monkeypatch) -> None:
    _stub_media(monkeypatch)
    config = resolve_youtube_streamer_config("MichiMochievee", persons_root=tmp_path / "persons", create_if_missing=True)

    video_result = ingest_youtube_item(config, _youtube_metadata(source_id="video1"))
    live_result = ingest_youtube_item(config, _youtube_metadata(source_id="live1", live_status="was_live"))
    short_result = ingest_youtube_item(config, _youtube_metadata(source_id="short1", url="https://www.youtube.com/shorts/short1", duration=59))

    assert Path(video_result["folder"]).parts[-2] == "videos"
    assert Path(live_result["folder"]).parts[-2] == "livestreams"
    assert Path(short_result["folder"]).parts[-2] == "shorts"
    assert Path(video_result["manifest_path"]).is_file()
    assert Path(video_result["events_path"]).is_file()
    assert Path(video_result["master_playlist_path"]).is_file()
    assert Path(video_result["chat_path"]).is_file()

    connection = open_index(config.context.streamer_root)
    try:
        assert get_media_item(connection, "youtube:video:video1") is not None
        assert get_media_item(connection, "youtube:livestream:live1") is not None
        assert get_media_item(connection, "youtube:short:short1") is not None
        assert resolve_alias(connection, "legacy_vod_id", "yt-vvideo1")["media_key"] == "youtube:video:video1"
    finally:
        connection.close()


def test_ingest_youtube_item_is_restart_safe(tmp_path: Path, monkeypatch) -> None:
    _stub_media(monkeypatch)
    result1 = ingest_youtube_item_once("MichiMochievee", _youtube_metadata(source_id="video1"), persons_root=tmp_path / "persons")
    result2 = ingest_youtube_item_once("MichiMochievee", _youtube_metadata(source_id="video1"), persons_root=tmp_path / "persons")
    assert result1["folder"] == result2["folder"]
    assert Path(result1["manifest_path"]).is_file()


def test_ingest_youtube_item_reuses_existing_folder_when_title_changes(tmp_path: Path, monkeypatch) -> None:
    _stub_media(monkeypatch)

    result1 = ingest_youtube_item_once(
        "MichiMochievee",
        _youtube_metadata(source_id="video1"),
        persons_root=tmp_path / "persons",
    )
    result2 = ingest_youtube_item_once(
        "MichiMochievee",
        {**_youtube_metadata(source_id="video1"), "title": "Corrected YouTube Title"},
        persons_root=tmp_path / "persons",
    )

    assert result1["folder"] == result2["folder"]
    manifest = json.loads(Path(result2["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["content"]["title"] == "Corrected YouTube Title"
    assert manifest["naming"]["title_slug"] == "youtube-test-title"


def test_youtube_cli_discover_and_ingest(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setattr(
        "archiver_core.cli.youtube.discover_youtube_items",
        lambda machine, url, limit=20: [
            _youtube_metadata(source_id="video1"),
            _youtube_metadata(source_id="live1", live_status="was_live"),
        ],
    )
    monkeypatch.setattr(
        "archiver_core.cli.youtube.normalize_youtube_item",
        lambda metadata: normalize_youtube_item(metadata),
    )
    monkeypatch.setattr(
        "archiver_core.cli.youtube.ingest_youtube_discovery_batch",
        lambda streamer, url, persons_root=None, limit=20: [
            {"media_key": "youtube:video:video1", "folder": str(Path("folder1"))},
            {"media_key": "youtube:livestream:live1", "folder": str(Path("folder2"))},
        ],
    )
    monkeypatch.setattr(
        "archiver_core.cli.youtube.get_youtube_item_by_id",
        lambda machine, video_id: _youtube_metadata(source_id=video_id),
    )
    monkeypatch.setattr(
        "archiver_core.cli.youtube.ingest_youtube_item",
        lambda config, metadata: {"media_key": f"youtube:video:{metadata['id']}", "folder": "folder-single"},
    )

    from archiver_core.cli.main import main

    discover_code = main(["youtube", "discover", "--url", "https://www.youtube.com/@michi", "--limit", "2"])
    discover_output = capsys.readouterr().out
    assert discover_code == 0
    assert "video1" in discover_output
    assert "live1" in discover_output

    ingest_code = main(
        [
            "youtube",
            "ingest",
            "--streamer",
            "MichiMochievee",
            "--url",
            "https://www.youtube.com/@michi",
            "--persons-root",
            str(tmp_path / "persons"),
            "--limit",
            "2",
        ]
    )
    ingest_output = capsys.readouterr().out
    assert ingest_code == 0
    assert "youtube:video:video1" in ingest_output

    ingest_id_code = main(
        [
            "youtube",
            "ingest-id",
            "--streamer",
            "MichiMochievee",
            "--video-id",
            "video1",
            "--persons-root",
            str(tmp_path / "persons"),
        ]
    )
    ingest_id_output = capsys.readouterr().out
    assert ingest_id_code == 0
    assert "youtube:video:video1" in ingest_id_output
