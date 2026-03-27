from __future__ import annotations

from types import SimpleNamespace

import pytest

from archiver_core.adapters.twitch.discover import get_channel_by_login, get_vod_by_id, list_channel_vods
from archiver_core.adapters.twitch.normalize import normalize_twitch_vod, parse_twitch_duration
from archiver_core.config.streamer import TwitchAuthConfig


class DummyResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


@pytest.fixture
def auth() -> TwitchAuthConfig:
    return TwitchAuthConfig(client_id="client", access_token="token")


def test_get_channel_by_login(auth, monkeypatch) -> None:
    def fake_get(url, headers, params, timeout):
        assert params["login"] == "michimochievee"
        return DummyResponse({"data": [{"id": "123", "login": "michimochievee", "display_name": "MichiMochievee"}]})

    monkeypatch.setattr("archiver_core.adapters.twitch.discover.requests.get", fake_get)
    channel = get_channel_by_login(auth, "michimochievee")
    assert channel is not None
    assert channel["id"] == "123"


def test_list_channel_vods(auth, monkeypatch) -> None:
    def fake_get(url, headers, params, timeout):
        assert params["user_id"] == "123"
        assert params["first"] == 5
        assert params["after"] == "cursor-1"
        return DummyResponse({"data": [{"id": "vod-1"}], "pagination": {"cursor": "cursor-2"}})

    monkeypatch.setattr("archiver_core.adapters.twitch.discover.requests.get", fake_get)
    payload = list_channel_vods(auth, "123", limit=5, after_cursor="cursor-1")
    assert payload["data"][0]["id"] == "vod-1"
    assert payload["pagination"]["cursor"] == "cursor-2"


def test_get_vod_by_id(auth, monkeypatch) -> None:
    def fake_get(url, headers, params, timeout):
        assert params["id"] == "2125456565"
        return DummyResponse({"data": [{"id": "2125456565", "created_at": "2025-02-23T03:11:53Z"}]})

    monkeypatch.setattr("archiver_core.adapters.twitch.discover.requests.get", fake_get)
    vod = get_vod_by_id(auth, "2125456565")
    assert vod["id"] == "2125456565"


def test_get_vod_by_id_raises_on_empty(auth, monkeypatch) -> None:
    monkeypatch.setattr(
        "archiver_core.adapters.twitch.discover.requests.get",
        lambda *args, **kwargs: DummyResponse({"data": []}),
    )
    with pytest.raises(ValueError):
        get_vod_by_id(auth, "missing")


def test_parse_twitch_duration() -> None:
    assert parse_twitch_duration("1h2m3s") == 3723
    assert parse_twitch_duration("59s") == 59
    assert parse_twitch_duration("2h") == 7200


def test_normalize_twitch_vod() -> None:
    normalized = normalize_twitch_vod(
        {
            "id": "2125456565",
            "user_id": "123",
            "user_login": "michimochievee",
            "user_name": "MichiMochievee",
            "title": "Some Title",
            "description": "Desc",
            "created_at": "2025-02-23T03:11:53Z",
            "published_at": "2025-02-23T03:11:53Z",
            "url": "https://www.twitch.tv/videos/2125456565",
            "thumbnail_url": "https://example/thumb.jpg",
            "language": "en",
            "viewable": "public",
            "duration": "1h2m3s",
        }
    )
    assert normalized.source_id == "2125456565"
    assert normalized.channel_login == "michimochievee"
    assert normalized.duration_seconds == 3723
