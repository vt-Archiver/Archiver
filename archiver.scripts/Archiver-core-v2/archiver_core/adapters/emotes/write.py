from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import requests

from ...config import resolve_twitch_streamer_config
from .fetch import fetch_7tv_emotes, fetch_twitch_emotes


def _utc_now() -> str:
    return datetime.now(tz=UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _safe_name(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"_", "-", "."} else "_" for char in value)
    return cleaned.strip("_") or "emote"


def _emote_root(streamer_root: Path, source: str) -> Path:
    return streamer_root / "emotes" / source


def _download_to(path: Path, url: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    path.write_bytes(response.content)


def _write_metadata(root: Path, items: list[dict]) -> None:
    payload = []
    for item in items:
        payload.append(
            {
                "name": item["name"],
                "id": item["id"],
                "source": item["source"],
                "owner": item.get("owner"),
                "animated": bool(item.get("animated")),
                "tags": list(item.get("tags", [])),
                "relative_path": item["relative_path"],
                "downloaded_at": item["downloaded_at"],
            }
        )
    (root / "metadata.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_emote_set(streamer_root: Path, source: str, items: list[dict]) -> dict[str, int]:
    root = _emote_root(streamer_root, source)
    root.mkdir(parents=True, exist_ok=True)

    written = []
    added = 0
    unchanged = 0
    failed = 0
    for item in items:
        filename = f"{item['id']}_{_safe_name(item['name'])}.{item['extension']}"
        target = root / filename
        if target.exists():
            unchanged += 1
        else:
            try:
                _download_to(target, item["download_url"])
                added += 1
            except Exception:
                failed += 1
                continue
        written.append(
            {
                **item,
                "relative_path": f"emotes/{source}/{filename}",
                "downloaded_at": _utc_now(),
            }
        )

    _write_metadata(root, written)
    return {
        "added": added,
        "unchanged": unchanged,
        "failed": failed,
        "count": len(written),
    }


def refresh_emotes(
    streamer: str,
    *,
    source: str = "both",
    persons_root: str | Path | None = None,
    client_id: str | None = None,
    access_token: str | None = None,
) -> dict[str, dict[str, int]]:
    config = resolve_twitch_streamer_config(
        streamer,
        persons_root=persons_root,
        client_id=client_id,
        access_token=access_token,
        create_if_missing=True,
    )

    results: dict[str, dict[str, int]] = {}
    if source in {"7tv", "both"}:
        results["7tv"] = _write_emote_set(
            config.context.streamer_root,
            "7tv",
            fetch_7tv_emotes(config),
        )
    if source in {"official", "both"}:
        results["official"] = _write_emote_set(
            config.context.streamer_root,
            "official",
            fetch_twitch_emotes(config),
        )
    return results
