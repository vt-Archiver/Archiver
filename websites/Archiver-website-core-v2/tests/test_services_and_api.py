from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote
from urllib.error import URLError

from archiver_website_core.services.avatar_cache import RemoteAvatarResponse
from archiver_website_core.services.index_db import WebsiteRuntime
from archiver_website_core.services.library import list_browse_items, list_suggestions, list_tags, resolve_item, resolve_playback, resolve_thumbnail


def _runtime(website_fixture) -> WebsiteRuntime:
    return website_fixture["app"].config["SITE_RUNTIME"]


def test_resolve_item_by_media_key(website_fixture) -> None:
    item = resolve_item(_runtime(website_fixture), "twitch:vod:2125456565")
    assert item is not None
    assert item["media_key"] == "twitch:vod:2125456565"
    assert item["type"] == "vod"


def test_resolve_item_by_legacy_alias(website_fixture) -> None:
    item = resolve_item(_runtime(website_fixture), "v1111111111")
    assert item is not None
    assert item["media_key"] == "twitch:vod:1111111111"


def test_resolve_item_does_not_fallback_to_bare_source_id(website_fixture) -> None:
    item = resolve_item(_runtime(website_fixture), "2125456565")
    assert item is None


def test_browse_filters_and_suggestions(website_fixture) -> None:
    items, total, facets = list_browse_items(_runtime(website_fixture), ["vods"], limit=10, offset=0, q="vod")
    assert total >= 2
    assert any(item["media_key"] == "twitch:vod:2125456565" for item in items)
    assert "types" in facets
    assert "tags" in facets
    assert "platforms" in facets

    suggestions = list_suggestions(_runtime(website_fixture), "twitch:vod:2125456565", limit=5)
    assert suggestions
    assert all(item["media_key"] != "twitch:vod:2125456565" for item in suggestions)


def test_resolve_playback_and_thumbnail(website_fixture) -> None:
    playback = resolve_playback(_runtime(website_fixture), "twitch:vod:2125456565")
    assert playback is not None
    playback_path, is_playlist = playback
    assert is_playlist is True
    assert playback_path.name == "master.m3u8"

    thumbnail = resolve_thumbnail(_runtime(website_fixture), "twitch:vod:2125456565")
    assert thumbnail.name == "main.jpg"


def test_api_browse_and_item(website_fixture) -> None:
    client = website_fixture["client"]
    browse_response = client.get("/api/browse?type=streams,vods,clips&limit=20")
    assert browse_response.status_code == 200
    payload = browse_response.get_json()
    assert any(item["media_key"] == "twitch:vod:2125456565" for item in payload["results"])
    assert "facets" in payload
    assert "types" in payload["facets"]
    assert "tags" in payload["facets"]
    assert "platforms" in payload["facets"]

    item_response = client.get(f"/api/item/{quote('twitch:vod:2125456565', safe='')}")
    assert item_response.status_code == 200
    item = item_response.get_json()
    assert item["media_key"] == "twitch:vod:2125456565"


def test_api_browse_sort_and_filters(website_fixture) -> None:
    client = website_fixture["client"]

    # Sort by oldest
    oldest = client.get("/api/browse?sort=oldest&limit=1")
    assert oldest.status_code == 200
    assert oldest.get_json()["results"][0]["media_key"] == "twitch:vod:1111111111"

    # Sort by longest
    longest = client.get("/api/browse?sort=longest&limit=1")
    assert longest.status_code == 200
    assert longest.get_json()["results"][0]["media_key"] == "twitch:vod:2125456565"

    # Filter by platform
    platform = client.get("/api/browse?platform=twitch")
    assert platform.status_code == 200
    assert platform.get_json()["total"] == 3

    # Filter by date range
    date_range = client.get("/api/browse?date_from=2025-02-20&date_to=2025-02-25")
    assert date_range.status_code == 200
    assert date_range.get_json()["total"] == 2  # native + suggestion

    # Filter by duration
    long_only = client.get("/api/browse?duration_min=3000")
    assert long_only.status_code == 200
    assert long_only.get_json()["total"] == 1  # only the 3723s vod

    # Filter by has_chat
    with_chat = client.get("/api/browse?has_chat=1")
    assert with_chat.status_code == 200
    assert with_chat.get_json()["total"] == 1  # only legacy vod

    # Backwards compat: include param still works
    include_compat = client.get("/api/browse?include=native")
    assert include_compat.status_code == 200
    assert any(i["media_key"] == "twitch:vod:2125456565" for i in include_compat.get_json()["results"])

    # New q param searches titles
    q_search = client.get("/api/browse?q=suggestion")
    assert q_search.status_code == 200
    assert q_search.get_json()["total"] == 1

    # Result items include tags and language fields
    browse = client.get("/api/browse?limit=1")
    item = browse.get_json()["results"][0]
    assert "tags" in item
    assert "language" in item


def test_api_tags_endpoint(website_fixture) -> None:
    client = website_fixture["client"]
    response = client.get("/api/tags")
    assert response.status_code == 200
    payload = response.get_json()
    assert "tags" in payload
    assert isinstance(payload["tags"], list)


def test_api_stats_endpoint(website_fixture) -> None:
    client = website_fixture["client"]
    response = client.get("/api/stats")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["total_items"] == 3
    assert payload["total_duration_seconds"] > 0
    assert "date_range" in payload
    assert payload["date_range"]["earliest"] is not None
    assert "type_counts" in payload
    assert "platform_counts" in payload
    assert payload["platform_counts"]["twitch"] == 3


def test_fts5_search_matches_title(website_fixture) -> None:
    client = website_fixture["client"]
    app = website_fixture["app"]

    # FTS5 should be available (built at startup)
    assert app.config.get("FTS_AVAILABLE") is True

    # Search for "native" should match "Native Test VOD"
    response = client.get("/api/browse?q=native")
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert any(i["media_key"] == "twitch:vod:2125456565" for i in results)

    # Prefix search: "sug" should match "Suggestion VOD"
    response = client.get("/api/browse?q=sug")
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert any(i["media_key"] == "twitch:vod:3333333333" for i in results)

    # Search with no matches
    response = client.get("/api/browse?q=xyznonexistent")
    assert response.status_code == 200
    assert response.get_json()["total"] == 0


def test_api_browse_exclude_tags(website_fixture) -> None:
    """exclude_tags param removes items that carry the excluded tag."""
    client = website_fixture["client"]
    # Without exclusion — all 3 items
    base = client.get("/api/browse")
    assert base.get_json()["total"] == 3

    # Exclude a tag that no item has — still 3
    resp = client.get("/api/browse?exclude_tags=nonexistent")
    assert resp.get_json()["total"] == 3


def test_api_media_and_chat_and_emotes(website_fixture) -> None:
    client = website_fixture["client"]

    thumb_response = client.get(f"/api/media/thumbnail/{quote('twitch:vod:2125456565', safe='')}")
    assert thumb_response.status_code == 200

    playback_response = client.get(f"/api/media/vod/{quote('twitch:vod:2125456565', safe='')}")
    assert playback_response.status_code == 200
    assert b"/api/media/file/" in playback_response.data

    chat_response = client.get("/api/chat/v1111111111?limit=10")
    assert chat_response.status_code == 200
    chat_payload = chat_response.get_json()
    assert len(chat_payload["messages"]) == 2

    emote_list = client.get("/api/emotes")
    assert emote_list.status_code == 200
    assert any(item["name"] == "Kappa" for item in emote_list.get_json())

    emote_media = client.get("/api/media/emotes/Kappa")
    assert emote_media.status_code == 200


def test_api_media_file_rejects_traversal(website_fixture) -> None:
    client = website_fixture["client"]
    path = quote(
        "twitch/vods/2025-02-23T03-11-53Z_2125456565_test-vod/../../person/index.sqlite",
        safe="",
    )
    response = client.get(
        f"/api/media/file/{quote('twitch:vod:2125456565', safe='')}?path={path}"
    )
    assert response.status_code == 404


def test_templates_render(website_fixture) -> None:
    client = website_fixture["client"]
    index_response = client.get("/")
    browse_response = client.get("/browse")
    player_response = client.get("/player.html?id=twitch%3Avod%3A2125456565&type=vod")

    assert index_response.status_code == 200
    assert browse_response.status_code == 200
    assert player_response.status_code == 200
    assert b"hero-motion-stage" in index_response.data
    assert b"hero-nail" in index_response.data
    assert b"landing-scene.js" in index_response.data
    assert b"page-transitions.js" in index_response.data
    assert b'rel="shortcut icon"' in index_response.data
    assert b"streams-row" not in index_response.data
    assert b"page-transitions.js" in browse_response.data
    assert b"Browse Archive" in browse_response.data
    assert b"player-script-main.js" in player_response.data


def test_swagger_docs_are_served(website_fixture) -> None:
    client = website_fixture["client"]

    docs_response = client.get("/swagger/index.html")
    spec_response = client.get("/swagger/openapi.yaml")

    assert docs_response.status_code == 200
    assert b"SwaggerUIBundle" in docs_response.data
    assert spec_response.status_code == 200
    assert b"openapi: 3.0.3" in spec_response.data


def test_info_pages_and_nav_links(website_fixture) -> None:
    client = website_fixture["client"]

    nav_response = client.get("/partials/nav")
    themes_response = client.get("/themes")
    socials_response = client.get("/socials")
    about_response = client.get("/about")
    resources_response = client.get("/resources")
    mika_response = client.get("/mika-melatika")

    assert nav_response.status_code == 200
    assert b'href="/themes"' in nav_response.data
    assert b'href="/socials"' in nav_response.data
    assert b'href="/about"' in nav_response.data
    assert b'href="/resources"' in nav_response.data

    assert themes_response.status_code == 200
    assert socials_response.status_code == 200
    assert about_response.status_code == 200
    assert resources_response.status_code == 200
    assert mika_response.status_code == 200
    assert b'role="tablist"' in about_response.data
    assert b'id="about-page"' in about_response.data
    assert b'id="about-streamer"' in about_response.data
    assert b'About this page' in about_response.data
    assert b'Mika Melatika archive' in mika_response.data


def test_streamer_avatar_is_cached_locally(website_fixture, monkeypatch) -> None:
    app = website_fixture["app"]
    client = website_fixture["client"]
    cache = app.config["STREAMER_AVATAR_CACHE"]

    assert cache is not None

    fetch_calls: list[tuple[str, str | None, str | None]] = []

    def fake_fetch(source_url: str, *, etag: str | None = None, last_modified: str | None = None) -> RemoteAvatarResponse:
        fetch_calls.append((source_url, etag, last_modified))
        return RemoteAvatarResponse(
            status_code=200,
            source_url=source_url,
            content_type="image/jpeg",
            payload=b"avatar-first",
            etag='"avatar-v1"',
        )

    monkeypatch.setattr(cache, "_fetch_remote_avatar", fake_fetch)

    config_response = client.get("/config.json")
    config_payload = config_response.get_json()
    avatar_response = client.get("/streamer-pfp")

    assert config_response.status_code == 200
    assert config_payload["streamer"]["pfp_url"] == "/streamer-pfp"
    assert config_payload["streamer"]["pfp_remote_url"] == "https://example.com/pfp.png"
    assert avatar_response.status_code == 200
    assert avatar_response.data == b"avatar-first"
    assert avatar_response.headers["Content-Type"].startswith("image/jpeg")
    assert fetch_calls


def test_streamer_avatar_refreshes_and_keeps_stale_copy_on_failure(website_fixture, monkeypatch) -> None:
    app = website_fixture["app"]
    client = website_fixture["client"]
    cache = app.config["STREAMER_AVATAR_CACHE"]
    site_root = website_fixture["site_root"]

    assert cache is not None

    cache_root = site_root / ".cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    (cache_root / "streamer-avatar.bin").write_bytes(b"avatar-stale")
    (cache_root / "streamer-avatar.json").write_text(
        json.dumps(
            {
                "checked_at": 0,
                "content_type": "image/jpeg",
                "etag": '"avatar-v1"',
                "last_modified": "Mon, 01 Jan 2024 00:00:00 GMT",
                "source_url": "https://example.com/pfp.png",
            }
        ),
        encoding="utf-8",
    )

    state = {"mode": "refresh"}
    fetch_calls: list[tuple[str, str | None, str | None]] = []

    def fake_fetch(source_url: str, *, etag: str | None = None, last_modified: str | None = None) -> RemoteAvatarResponse:
        fetch_calls.append((source_url, etag, last_modified))
        if state["mode"] == "refresh":
            return RemoteAvatarResponse(
                status_code=200,
                source_url=source_url,
                content_type="image/jpeg",
                payload=b"avatar-fresh",
                etag='"avatar-v2"',
            )
        raise URLError("upstream unavailable")

    monkeypatch.setattr(cache, "_fetch_remote_avatar", fake_fetch)

    refresh_response = client.get("/streamer-pfp")
    saved_metadata = json.loads((cache_root / "streamer-avatar.json").read_text(encoding="utf-8"))

    assert refresh_response.status_code == 200
    assert refresh_response.data == b"avatar-fresh"
    assert saved_metadata["etag"] == '"avatar-v2"'
    assert fetch_calls[0][1] == '"avatar-v1"'
    assert fetch_calls[0][2] == "Mon, 01 Jan 2024 00:00:00 GMT"

    state["mode"] = "fail"
    (cache_root / "streamer-avatar.json").write_text(
        json.dumps({**saved_metadata, "checked_at": 0}),
        encoding="utf-8",
    )

    stale_response = client.get("/streamer-pfp")

    assert stale_response.status_code == 200
    assert stale_response.data == b"avatar-fresh"


def test_streamer_avatar_refreshes_when_configured_source_changes(website_fixture, monkeypatch) -> None:
    app = website_fixture["app"]
    client = website_fixture["client"]
    cache = app.config["STREAMER_AVATAR_CACHE"]
    site_root = website_fixture["site_root"]

    assert cache is not None

    cache_root = site_root / ".cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    (cache_root / "streamer-avatar.bin").write_bytes(b"avatar-old")
    (cache_root / "streamer-avatar.json").write_text(
        json.dumps(
            {
                "checked_at": 9999999999,
                "content_type": "image/jpeg",
                "etag": '"avatar-v1"',
                "source_url": "https://example.com/pfp.png",
            }
        ),
        encoding="utf-8",
    )
    cache._streamer_config["pfp_source_url"] = "https://example.com/pfp-new.png"

    fetch_calls: list[str] = []

    def fake_fetch(source_url: str, *, etag: str | None = None, last_modified: str | None = None) -> RemoteAvatarResponse:
        fetch_calls.append(source_url)
        return RemoteAvatarResponse(
            status_code=200,
            source_url=source_url,
            content_type="image/jpeg",
            payload=b"avatar-new",
            etag='"avatar-v2"',
        )

    monkeypatch.setattr(cache, "_fetch_remote_avatar", fake_fetch)

    response = client.get("/streamer-pfp")
    metadata = json.loads((cache_root / "streamer-avatar.json").read_text(encoding="utf-8"))

    assert response.status_code == 200
    assert response.data == b"avatar-new"
    assert fetch_calls == ["https://example.com/pfp-new.png"]
    assert metadata["source_url"] == "https://example.com/pfp-new.png"
