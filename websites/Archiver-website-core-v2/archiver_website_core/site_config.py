from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True, frozen=True)
class SiteConfig:
    site_name: str
    streamer_slug: str
    api_base_url: str = "/api"
    streamer: dict[str, Any] = field(default_factory=dict)
    resources: dict[str, Any] = field(default_factory=dict)
    themes: list[dict[str, Any]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "site_name": self.site_name,
            "streamer_slug": self.streamer_slug,
            "api_base_url": self.api_base_url,
            "streamer": self.streamer,
            "resources": self.resources,
            "themes": self.themes,
            **self.extra,
        }


def load_site_config(site_root: str | Path) -> SiteConfig:
    root = Path(site_root)
    payload = json.loads((root / "site.json").read_text(encoding="utf-8"))
    return SiteConfig(
        site_name=payload.pop("site_name", "Archiver Website"),
        streamer_slug=payload.pop("streamer_slug"),
        api_base_url=payload.pop("api_base_url", "/api"),
        streamer=payload.pop("streamer", {}),
        resources=payload.pop("resources", {}),
        themes=payload.pop("themes", []),
        extra=payload,
    )
