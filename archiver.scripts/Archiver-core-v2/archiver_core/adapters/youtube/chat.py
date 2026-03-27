from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ...timeutil import normalize_timestamp
from ...writers.chat_writer import init_chat_db, insert_messages


RENDERER_KEYS = (
    "liveChatTextMessageRenderer",
    "liveChatPaidMessageRenderer",
    "liveChatPaidStickerRenderer",
    "liveChatStickerRenderer",
    "liveChatViewerEngagementMessageRenderer",
)


def _iter_top_level_objects(path: Path):
    text = path.read_text(encoding="utf-8")
    try:
        parsed = json.loads(text.lstrip())
        if isinstance(parsed, list):
            yield from parsed
        else:
            yield parsed
        return
    except json.JSONDecodeError:
        pass

    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            yield json.loads(stripped)


def _extract_renderer(action: dict[str, Any]):
    if "addChatItemAction" in action:
        item = action["addChatItemAction"]["item"]
        key = next((candidate for candidate in item if candidate in RENDERER_KEYS), None)
        if key:
            return item[key], key, False
    if "addBannerToLiveChatCommand" in action:
        banner = action["addBannerToLiveChatCommand"]["bannerRenderer"]["liveChatBannerRenderer"]
        contents = banner["contents"]
        key = next((candidate for candidate in contents if candidate in RENDERER_KEYS), None)
        if key:
            return contents[key], key, True
    return None, "", False


def _badge_names(badges) -> list[str]:
    values = []
    for badge in badges:
        renderer = badge.get("liveChatAuthorBadgeRenderer", {})
        icon = renderer.get("icon", {})
        icon_type = icon.get("iconType")
        if icon_type:
            values.append(str(icon_type).upper())
    return values


def _render_runs(runs):
    body_text_parts: list[str] = []
    body_runs: list[dict[str, Any]] = []
    emotes: list[dict[str, Any]] = []

    for run in runs:
        if "text" in run:
            text = run["text"]
            body_text_parts.append(text)
            body_runs.append({"kind": "text", "text": text})
        elif "emoji" in run:
            emoji = run["emoji"]
            text = (emoji.get("shortcuts") or [emoji.get("emojiId", "")])[0]
            emote_id = emoji.get("emojiId")
            body_text_parts.append(text)
            body_runs.append({"kind": "emote", "text": text, "emote_id": emote_id})
            emotes.append({"text": text, "emote_id": emote_id})

    return "".join(body_text_parts), body_runs, emotes


def _iso_from_timestamp_usec(value: str | int | None) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1_000_000, tz=UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError):
        return None


def import_youtube_chat(raw_chat_path: str | Path, sqlite_path: str | Path) -> int:
    raw_path = Path(raw_chat_path)
    if not raw_path.is_file():
        return 0

    messages = []
    sequence = 1
    for top_level in _iter_top_level_objects(raw_path):
        replay = top_level.get("replayChatItemAction")
        if not replay:
            continue
        offset_seconds = int(replay.get("videoOffsetTimeMsec", "0")) / 1000.0
        for action in replay.get("actions", []):
            renderer, renderer_key, is_pinned = _extract_renderer(action)
            if renderer is None:
                continue

            runs = renderer.get("message", {}).get("runs", [])
            body_text, body_runs, emotes = _render_runs(runs)
            if not body_text and "accessibility" in renderer:
                body_text = renderer["accessibility"]["accessibilityData"]["label"]
                body_runs = [{"kind": "text", "text": body_text}]

            messages.append(
                {
                    "sequence": sequence,
                    "message_id": renderer.get("id"),
                    "occurred_at": _iso_from_timestamp_usec(renderer.get("timestampUsec")) or normalize_timestamp(renderer.get("timestampText", {}).get("simpleText")) or "1970-01-01T00:00:00Z",
                    "offset_seconds": offset_seconds,
                    "author_id": renderer.get("authorExternalChannelId"),
                    "author_login": None,
                    "author_display_name": renderer.get("authorName", {}).get("simpleText"),
                    "body_text": body_text or "",
                    "body_runs_json": json.dumps(body_runs, ensure_ascii=False),
                    "badges_json": json.dumps(_badge_names(renderer.get("authorBadges", [])), ensure_ascii=False),
                    "emotes_json": json.dumps(emotes, ensure_ascii=False),
                    "reply_to_message_id": None,
                    "is_deleted": 0,
                    "extra_json": json.dumps(
                        {
                            "renderer_type": renderer_key,
                            "is_pinned": is_pinned,
                            "donation": renderer.get("purchaseAmountText", {}).get("simpleText"),
                        },
                        ensure_ascii=False,
                    ),
                }
            )
            sequence += 1

    if not messages:
        return 0

    init_chat_db(sqlite_path)
    insert_messages(sqlite_path, messages)
    return len(messages)
