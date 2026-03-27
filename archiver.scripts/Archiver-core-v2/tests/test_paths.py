from __future__ import annotations

import json
from pathlib import Path

import pytest

from archiver_core.paths import (
    build_media_folder_name,
    choose_folder_timestamp,
    get_platform_kind_directory,
    slugify_title,
    to_streamer_relative_path,
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_phase0_selection() -> dict:
    selection_path = repo_root() / "testing" / "golden-data" / "phase0" / "selection.json"
    return json.loads(selection_path.read_text(encoding="utf-8"))


def test_slugify_title_matches_hard_spec_example() -> None:
    assert slugify_title("KARAOKE!!! / New Outfit Reveal?") == "karaoke-new-outfit-reveal"


def test_slugify_title_falls_back_to_untitled() -> None:
    assert slugify_title("   ???   ") == "untitled"


def test_choose_folder_timestamp_prefers_started_at() -> None:
    result = choose_folder_timestamp(
        started_at="2025-02-23T03:11:53Z",
        published_at="2025-02-23T05:11:53Z",
        archived_at="2026-03-18T14:22:31Z",
    )
    assert result == "2025-02-23T03-11-53Z"


def test_choose_folder_timestamp_falls_back_in_order() -> None:
    assert choose_folder_timestamp(None, "2025-02-23T03:11:53Z", None) == "2025-02-23T03-11-53Z"
    assert choose_folder_timestamp(None, None, "2026-03-18T14:22:31Z") == "2026-03-18T14-22-31Z"


def test_build_media_folder_name() -> None:
    assert (
        build_media_folder_name("2025-02-23T03-11-53Z", "2125456565", "some-title")
        == "2025-02-23T03-11-53Z_2125456565_some-title"
    )


def test_to_streamer_relative_path_uses_phase0_golden_input() -> None:
    selection = load_phase0_selection()
    streamer_root = repo_root() / "persons" / "MichiMochievee"
    absolute_path = repo_root() / selection["items"][3]["path_rel"]
    assert to_streamer_relative_path(absolute_path, streamer_root) == (
        "youtube/vods/2024-04-22T04-00-02Z_yt-vK6BCs9-f0Qc_"
        "🔴 WHAT SHALL WE CALL OURSELVES ♡ Figuring out names, tags and all that good stuff !!"
    )


def test_to_streamer_relative_path_rejects_parent_segments() -> None:
    with pytest.raises(ValueError):
        to_streamer_relative_path("../escape.txt", Path("persons") / "MichiMochievee")


def test_get_platform_kind_directory() -> None:
    assert get_platform_kind_directory("twitch", "vod") == "twitch/vods"
    assert get_platform_kind_directory("youtube", "livestream") == "youtube/livestreams"
