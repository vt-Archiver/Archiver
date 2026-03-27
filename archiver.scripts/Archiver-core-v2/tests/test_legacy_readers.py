from __future__ import annotations

from pathlib import Path

import pytest

from archiver_core.config import resolve_streamer_context
from archiver_core.legacy.twitch import (
    read_twitch_live_session,
    read_twitch_old_chat_vod,
    read_twitch_rich_vod,
)
from archiver_core.legacy.youtube import read_youtube_vod

from .conftest import local_phase2_samples_available, repo_root, sample_path


pytestmark = pytest.mark.integration

requires_local_phase2_samples = pytest.mark.skipif(
    not local_phase2_samples_available(),
    reason="requires local sample archive data under persons/ and testing/",
)


def _real_context():
    return resolve_streamer_context("MichiMochievee", repo_root() / "persons")


@requires_local_phase2_samples
def test_read_twitch_rich_vod_from_actual_sample() -> None:
    folder = sample_path("twitch_vod_rich")
    bundle = read_twitch_rich_vod(_real_context(), folder)
    assert bundle.media_key == "twitch:vod:2125456565"
    assert bundle.chat_relpath is not None
    assert bundle.events_relpath is not None
    assert any(alias.alias_value == "v2125456565" for alias in bundle.aliases)


@requires_local_phase2_samples
def test_read_twitch_live_session_maps_events() -> None:
    folder = sample_path("twitch_livestream_capture")
    bundle = read_twitch_live_session(_real_context(), folder)
    assert bundle.kind == "livestream"
    assert bundle.events
    assert any(event["event_type"] == "viewer_count_sample" for event in bundle.events)


@requires_local_phase2_samples
def test_read_twitch_old_chat_vod_marks_log_chat() -> None:
    folder = sample_path("twitch_vod_old_chat")
    bundle = read_twitch_old_chat_vod(_real_context(), folder)
    assert bundle.kind == "vod"
    assert bundle.has_chat is True
    assert bundle.chat_relpath is None


@requires_local_phase2_samples
def test_read_youtube_vod_from_actual_sample() -> None:
    folder = sample_path("youtube_vod")
    bundle = read_youtube_vod(_real_context(), folder)
    assert bundle.media_key == "youtube:video:K6BCs9-f0Qc"
    assert bundle.description is not None
    assert any(alias.alias_value == "vK6BCs9-f0Qc" for alias in bundle.aliases)
