from __future__ import annotations


def test_website_emote_resolution_prefers_v2_root(website_fixture) -> None:
    streamer_root = website_fixture["streamer_root"]
    legacy_path = streamer_root / "twitch" / "emotes" / "official" / "25_Kappa.webp"
    v2_path = streamer_root / "emotes" / "official" / "25_Kappa.png"
    v2_path.parent.mkdir(parents=True, exist_ok=True)
    v2_path.write_bytes(b"new-root")

    client = website_fixture["client"]
    response = client.get("/api/media/emotes/Kappa")
    assert response.status_code == 200
    assert response.data == b"new-root"
