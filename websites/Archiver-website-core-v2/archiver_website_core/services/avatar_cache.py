from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


AVATAR_CACHE_TTL_SECONDS = 60 * 60
AVATAR_FETCH_TIMEOUT_SECONDS = 20
AVATAR_PUBLIC_PATH = "/streamer-pfp"
AVATAR_USER_AGENT = "ArchiverWebsiteCore/0.1"


@dataclass(slots=True, frozen=True)
class CachedAvatar:
    path: Path
    mimetype: str


@dataclass(slots=True, frozen=True)
class RemoteAvatarResponse:
    status_code: int
    source_url: str
    content_type: str | None = None
    payload: bytes | None = None
    etag: str | None = None
    last_modified: str | None = None


class StreamerAvatarCache:
    def __init__(self, site_root: str | Path, streamer_config: dict[str, Any] | None) -> None:
        self._site_root = Path(site_root)
        self._streamer_config = dict(streamer_config or {})
        self._cache_root = self._site_root / ".cache"
        self._metadata_path = self._cache_root / "streamer-avatar.json"
        self._payload_path = self._cache_root / "streamer-avatar.bin"

    @property
    def enabled(self) -> bool:
        return bool(self._seed_sources())

    @property
    def public_path(self) -> str:
        return AVATAR_PUBLIC_PATH

    def public_config_value(self) -> str | None:
        if not self.enabled:
            return self._normalize_remote_url(self._streamer_config.get("pfp_url"))
        return self.public_path

    def load(self) -> CachedAvatar | None:
        metadata = self._load_metadata()
        preferred_source = self._preferred_source()
        if (
            self._payload_path.is_file()
            and metadata
            and preferred_source
            and metadata.get("source_url") != preferred_source
        ):
            refreshed = self._refresh(metadata)
            if refreshed and self._payload_path.is_file():
                return CachedAvatar(self._payload_path, refreshed.get("content_type") or "image/jpeg")

        if self._payload_path.is_file() and metadata and not self._needs_refresh(metadata):
            return CachedAvatar(self._payload_path, metadata.get("content_type") or "image/jpeg")

        refreshed = self._refresh(metadata)
        if refreshed and self._payload_path.is_file():
            return CachedAvatar(self._payload_path, refreshed.get("content_type") or "image/jpeg")

        if self._payload_path.is_file() and metadata:
            # Keep serving the last known-good avatar if the upstream is unavailable.
            return CachedAvatar(self._payload_path, metadata.get("content_type") or "image/jpeg")

        return None

    def _refresh(self, metadata: dict[str, Any] | None) -> dict[str, Any] | None:
        now = int(time.time())
        current_source = metadata.get("source_url") if metadata else None
        unchanged_metadata: dict[str, Any] | None = None

        for source_url in self._refresh_sources(metadata):
            use_conditional = source_url == current_source and bool(metadata)
            try:
                response = self._fetch_remote_avatar(
                    source_url,
                    etag=metadata.get("etag") if use_conditional and metadata else None,
                    last_modified=metadata.get("last_modified") if use_conditional and metadata else None,
                )
            except (HTTPError, URLError, TimeoutError, OSError):
                continue

            if response.status_code == 304 and metadata:
                unchanged_metadata = {
                    **metadata,
                    "checked_at": now,
                    "source_url": source_url,
                }
                continue

            if response.status_code != 200 or not response.payload:
                continue

            content_type = response.content_type or (metadata.get("content_type") if metadata else None)
            if not content_type or not content_type.startswith("image/"):
                continue

            self._write_payload(response.payload)
            refreshed = {
                "checked_at": now,
                "content_type": content_type,
                "etag": response.etag,
                "last_modified": response.last_modified,
                "source_url": source_url,
            }
            self._save_metadata(refreshed)
            return refreshed

        if unchanged_metadata:
            self._save_metadata(unchanged_metadata)
            return unchanged_metadata

        if metadata and self._payload_path.is_file():
            stale = {**metadata, "checked_at": now}
            self._save_metadata(stale)
            return stale

        return None

    def _fetch_remote_avatar(
        self,
        source_url: str,
        *,
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> RemoteAvatarResponse:
        headers = {
            "Accept": "image/*,*/*;q=0.8",
            "User-Agent": AVATAR_USER_AGENT,
        }
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified

        request = Request(source_url, headers=headers)
        try:
            with urlopen(request, timeout=AVATAR_FETCH_TIMEOUT_SECONDS) as response:
                return RemoteAvatarResponse(
                    status_code=getattr(response, "status", response.getcode()),
                    source_url=source_url,
                    content_type=response.headers.get_content_type(),
                    payload=response.read(),
                    etag=response.headers.get("ETag"),
                    last_modified=response.headers.get("Last-Modified"),
                )
        except HTTPError as exc:
            if exc.code == 304:
                return RemoteAvatarResponse(status_code=304, source_url=source_url, etag=etag, last_modified=last_modified)
            raise

    def _seed_sources(self) -> list[str]:
        return self._unique(
            [
                self._normalize_remote_url(self._streamer_config.get("pfp_source_url")),
                self._normalize_remote_url(self._streamer_config.get("pfp_url")),
                self._derive_social_avatar_source(),
            ]
        )

    def _refresh_sources(self, metadata: dict[str, Any] | None) -> list[str]:
        return self._unique(
            [
                self._preferred_source(),
                metadata.get("source_url") if metadata else None,
                self._normalize_remote_url(self._streamer_config.get("pfp_url")),
                self._normalize_remote_url(self._streamer_config.get("pfp_source_url")),
                self._derive_social_avatar_source(),
            ]
        )

    def _preferred_source(self) -> str | None:
        return (
            self._normalize_remote_url(self._streamer_config.get("pfp_source_url"))
            or self._normalize_remote_url(self._streamer_config.get("pfp_url"))
            or self._derive_social_avatar_source()
        )

    def _derive_social_avatar_source(self) -> str | None:
        socials = self._streamer_config.get("socials")
        if not isinstance(socials, dict):
            return None

        for key in ("twitter", "x"):
            handle = self._extract_x_handle(socials.get(key))
            if handle:
                return f"https://unavatar.io/x/{handle}"
        return None

    def _extract_x_handle(self, value: Any) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None

        parsed = urlparse(value)
        if parsed.scheme and parsed.netloc:
            host = parsed.netloc.lower()
            if host not in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}:
                return None
            candidate = parsed.path.strip("/").split("/", 1)[0]
        else:
            candidate = value.strip().lstrip("@").split("/", 1)[0]

        if not candidate or candidate.lower() == "home":
            return None
        return candidate

    def _normalize_remote_url(self, value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        candidate = value.strip()
        if not candidate:
            return None
        parsed = urlparse(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return None
        return candidate

    def _needs_refresh(self, metadata: dict[str, Any]) -> bool:
        checked_at = metadata.get("checked_at")
        if not isinstance(checked_at, int):
            return True
        return int(time.time()) - checked_at >= AVATAR_CACHE_TTL_SECONDS

    def _load_metadata(self) -> dict[str, Any] | None:
        if not self._metadata_path.is_file():
            return None
        try:
            payload = json.loads(self._metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return payload if isinstance(payload, dict) else None

    def _save_metadata(self, metadata: dict[str, Any]) -> None:
        self._cache_root.mkdir(parents=True, exist_ok=True)
        temp_path = self._metadata_path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8")
        temp_path.replace(self._metadata_path)

    def _write_payload(self, payload: bytes) -> None:
        self._cache_root.mkdir(parents=True, exist_ok=True)
        temp_path = self._payload_path.with_suffix(".tmp")
        temp_path.write_bytes(payload)
        temp_path.replace(self._payload_path)

    def _unique(self, values: list[str | None]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for value in values:
            if not value or value in seen:
                continue
            seen.add(value)
            result.append(value)
        return result
