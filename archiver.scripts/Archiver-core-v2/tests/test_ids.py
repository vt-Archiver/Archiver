from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from archiver_core.ids import build_media_key, normalize_legacy_source_id, split_media_key


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_phase0_selection() -> dict:
    selection_path = repo_root() / "testing" / "golden-data" / "phase0" / "selection.json"
    return json.loads(selection_path.read_text(encoding="utf-8"))


def test_build_and_split_media_key_round_trip() -> None:
    media_key = build_media_key("twitch", "vod", "2125456565")
    assert media_key == "twitch:vod:2125456565"
    assert split_media_key(media_key) == ("twitch", "vod", "2125456565")


def test_normalize_legacy_source_id_for_twitch() -> None:
    assert normalize_legacy_source_id("twitch", "v2125456565") == "2125456565"
    assert normalize_legacy_source_id("twitch", "2125456565") == "2125456565"


def test_normalize_legacy_source_id_for_youtube() -> None:
    assert normalize_legacy_source_id("youtube", "yt-vK6BCs9-f0Qc") == "K6BCs9-f0Qc"
    assert normalize_legacy_source_id("youtube", "vK6BCs9-f0Qc") == "K6BCs9-f0Qc"


def test_normalize_legacy_source_id_uses_phase0_selection_inputs() -> None:
    selection = load_phase0_selection()
    twitch_path = selection["items"][0]["path_rel"]
    youtube_path = selection["items"][3]["path_rel"]

    twitch_match = re.search(r"_v(?P<source_id>\d+)_", twitch_path)
    youtube_match = re.search(r"_yt-v(?P<source_id>[^_/]+)_", youtube_path)

    assert twitch_match is not None
    assert youtube_match is not None
    assert normalize_legacy_source_id("twitch", twitch_match.group("source_id")) == "2125456565"
    assert normalize_legacy_source_id("youtube", f"yt-v{youtube_match.group('source_id')}") == "K6BCs9-f0Qc"


def test_split_media_key_rejects_invalid_shape() -> None:
    with pytest.raises(ValueError):
        split_media_key("twitch:vod")
