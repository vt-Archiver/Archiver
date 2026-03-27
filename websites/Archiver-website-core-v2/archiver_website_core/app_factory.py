from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, send_file, send_from_directory, url_for

from archiver_core.config import resolve_streamer_context

from .api import create_api_blueprint
from .operator_console import create_operator_blueprint
from .services.avatar_cache import StreamerAvatarCache
from .services.index_db import WebsiteRuntime, ensure_fts_index, ensure_stream_history_table
from .site_config import load_site_config


def _display_label(key: str) -> str:
    return " ".join(part.capitalize() for part in key.replace("-", "_").split("_") if part)


def _format_start_label(theme: dict[str, Any]) -> str | None:
    if isinstance(theme.get("start_time_cet"), str) and theme["start_time_cet"].strip():
        return f"Active from {theme['start_time_cet'].strip()} CET"
    if isinstance(theme.get("start_time"), int):
        dt = datetime.fromtimestamp(theme["start_time"], tz=UTC)
        return f"Active from {dt.strftime('%Y-%m-%d')} UTC"
    return None


def _theme_cards(site_config: dict[str, Any]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for theme in site_config.get("themes") or []:
        if not isinstance(theme, dict):
            continue

        swatch_rows: list[dict[str, Any]] = []
        for mode_name in ("dark", "light"):
            palette = theme.get(mode_name)
            if not isinstance(palette, dict):
                continue
            for palette_name in ("primary", "secondary", "highlight"):
                colors = palette.get(palette_name)
                if not isinstance(colors, list):
                    continue
                normalized = [str(color).strip() for color in colors if str(color).strip()]
                if normalized:
                    swatch_rows.append(
                        {
                            "label": f"{mode_name.capitalize()} {palette_name.capitalize()}",
                            "colors": normalized,
                        }
                    )

        cards.append(
            {
                "eyebrow": _format_start_label(theme),
                "title": str(theme.get("name") or "Theme"),
                "body": str(theme.get("note") or "A site appearance preset."),
                "swatch_rows": swatch_rows,
            }
        )
    return cards


def _social_cards(site_config: dict[str, Any]) -> list[dict[str, Any]]:
    socials = site_config.get("streamer", {}).get("socials") or {}
    cards: list[dict[str, Any]] = []

    def add_card(label: str, url: str | None) -> None:
        if not url:
            return
        cards.append(
            {
                "eyebrow": "Social",
                "title": label,
                "body": urlparse(url).netloc or url,
                "link_url": url,
                "link_label": "Open profile",
                "link_target": "_blank",
            }
        )

    if isinstance(socials, dict):
        add_card("Twitch", socials.get("twitch"))
        add_card("Twitter", socials.get("twitter"))
        add_card("Bluesky", socials.get("bluesky"))
        add_card("Mastodon", socials.get("mastodon"))
        youtube = socials.get("youtube")
        if isinstance(youtube, dict):
            add_card("YouTube", youtube.get("url_name") or youtube.get("url_id"))
        add_card("Discord", socials.get("discord"))
        add_card("TikTok", socials.get("tiktok"))

    return cards


def _resource_cards(site_config: dict[str, Any]) -> list[dict[str, Any]]:
    resources = site_config.get("resources") or {}
    cards: list[dict[str, Any]] = []

    if not isinstance(resources, dict):
        return cards

    for key, value in resources.items():
        entry = value if isinstance(value, dict) else {"url": value}
        url = entry.get("url")
        if not isinstance(url, str) or not url.strip():
            continue
        cards.append(
            {
                "eyebrow": "Resource",
                "title": str(entry.get("label") or _display_label(str(key))),
                "body": url,
                "link_url": url,
                "link_label": "Open resource",
                "link_target": str(entry.get("target") or "_blank"),
            }
        )

    return cards


def _about_tabs(site_config: dict[str, Any]) -> dict[str, Any]:
    streamer = site_config.get("streamer") or {}
    about = site_config.get("about") if isinstance(site_config.get("about"), dict) else {}
    streamer_name = str(streamer.get("name") or site_config.get("streamer_slug") or "the streamer")
    languages = streamer.get("language") if isinstance(streamer.get("language"), list) else []
    resources = _resource_cards(site_config)
    socials = _social_cards(site_config)

    archive_items = [
        f"Site title: {site_config.get('site_name') or 'Archive'}",
        "This site uses the shared v2 website core for browse, player, chat, and API pages.",
        "Use Browse to search the archive, or Resources for related links.",
    ]
    archive_items.extend(str(item) for item in about.get("page_notes", []) if str(item).strip())

    streamer_items = [
        f"Archive focus: {streamer_name}",
        f"Languages: {', '.join(str(lang) for lang in languages) if languages else 'Not specified'}",
        f"Linked socials: {len(socials)}",
    ]
    streamer_items.extend(str(item) for item in about.get("streamer_notes", []) if str(item).strip())

    permissions_items = [
        f"All archived content is shown here with permission from {streamer_name} as an independent creator.",
        "Third-party content remains the property of its respective owners.",
    ]
    if resources:
        permissions_items.append(f"Configured resources: {len(resources)}")
    permissions_items.extend(str(item) for item in about.get("permissions_notes", []) if str(item).strip())

    archive_links: list[dict[str, str]] = []
    for entry in about.get("archive_sources", []):
        if not isinstance(entry, dict):
            continue
        url = entry.get("url")
        if not isinstance(url, str) or not url.strip():
            continue
        archive_links.append(
            {
                "label": str(entry.get("label") or "Archive source"),
                "url": url.strip(),
                "note": str(entry.get("note") or "").strip(),
                "target": str(entry.get("target") or "_blank"),
            }
        )

    return {
        "page_intro": str(
            about.get("page_intro")
            or "Context around the archive, the streamer, permissions, and other places preserving material."
        ),
        "tabs": [
            {
                "id": "about-page",
                "label": "About this page",
                "eyebrow": "Archive",
                "title": "About this archive",
                "body": str(
                    about.get("archive_summary")
                    or "A shared v2 archive site focused on browseability, playback, and lightweight per-streamer customization."
                ),
                "items": archive_items,
            },
            {
                "id": "about-streamer",
                "label": "About the streamer",
                "eyebrow": "Streamer",
                "title": f"About {streamer_name}",
                "body": str(
                    about.get("streamer_summary")
                    or f"This page collects the public links and archive entry points for {streamer_name}."
                ),
                "items": streamer_items,
            },
            {
                "id": "about-permissions",
                "label": "Permissions",
                "eyebrow": "Permissions",
                "title": "Archive permissions",
                "body": str(
                    about.get("permissions_summary")
                    or "The footer and operator copy are mirrored here for a fuller reference."
                ),
                "items": permissions_items,
            },
            {
                "id": "about-archives",
                "label": "Other archives",
                "eyebrow": "Archive Network",
                "title": "Other archival sources",
                "body": str(
                    about.get("archive_sources_summary")
                    or "This archive is part of a wider community effort. These external sources may cover material, eras, or formats differently."
                ),
                "items": [],
                "links": archive_links,
            },
        ],
    }


def _favicon_assets(site_root: Path) -> dict[str, str | None]:
    def first_existing(filename: str) -> str | None:
        for root_name in ("assets", "theme"):
            candidate = site_root / root_name / filename
            if candidate.is_file():
                return f"/site-assets/{filename}"
        return None

    svg_url = first_existing("favicon.svg")
    png_url = first_existing("favicon.png")
    ico_url = first_existing("favicon.ico")
    apple_url = first_existing("apple-touch-icon.png") or png_url

    return {
        "favicon_svg_url": svg_url,
        "favicon_png_url": png_url,
        "favicon_ico_url": ico_url,
        "apple_touch_icon_url": apple_url,
    }


def create_app(site_root: str | Path, *, persons_root: str | Path | None = None) -> Flask:
    site_root_path = Path(site_root).resolve()
    package_root = Path(__file__).resolve().parent
    swagger_root = package_root / "static" / "swagger"
    site_config = load_site_config(site_root_path)
    public_site_config = site_config.to_public_dict()
    streamer_config = dict(public_site_config.get("streamer") or {})
    avatar_cache = StreamerAvatarCache(site_root_path, streamer_config)
    if avatar_cache.enabled:
        streamer_config["pfp_remote_url"] = streamer_config.get("pfp_url")
        streamer_config["pfp_url"] = avatar_cache.public_config_value()
        public_site_config["streamer"] = streamer_config
    streamer_context = resolve_streamer_context(site_config.streamer_slug, persons_root)
    runtime = WebsiteRuntime(
        site_root=site_root_path,
        site_config=public_site_config,
        streamer_context=streamer_context,
        package_root=package_root,
    )

    app = Flask(
        __name__,
        template_folder=str(package_root / "templates"),
        static_folder=str(package_root / "static"),
    )
    app.config["SITE_RUNTIME"] = runtime
    app.config["STREAMER_AVATAR_CACHE"] = avatar_cache if avatar_cache.enabled else None
    app.config["FTS_AVAILABLE"] = ensure_fts_index(runtime)
    ensure_stream_history_table(runtime)

    # Mount operator console if key is configured
    operator_key = os.getenv("ARCHIVER_OPERATOR_KEY")
    if operator_key:
        app.secret_key = operator_key  # needed for session cookies
        op_bp = create_operator_blueprint(runtime.streamer_context)
        app.register_blueprint(op_bp, url_prefix="/operator")
        app.config["OPERATOR_ENABLED"] = True
    else:
        app.config["OPERATOR_ENABLED"] = False

    app.register_blueprint(create_api_blueprint(), url_prefix="/api")

    @app.context_processor
    def inject_favicon_assets() -> dict[str, str | None]:
        assets = _favicon_assets(runtime.site_root)
        return {
            **assets,
            "favicon_shortcut_url": assets["favicon_ico_url"] or url_for("favicon"),
            "operator_enabled": app.config.get("OPERATOR_ENABLED", False),
        }

    @app.route("/")
    def index():
        return render_template("index.html", config=runtime.site_config)

    @app.route("/browse")
    def browse():
        return render_template("browse.html", config=runtime.site_config)

    @app.route("/coverage")
    def coverage_page():
        return render_template("coverage.html", config=runtime.site_config)

    @app.route("/themes")
    def themes_page():
        return render_template(
            "info_page.html",
            config=runtime.site_config,
            page_title="Themes",
            page_intro="See every configured site theme and its palette at a glance.",
            cards=_theme_cards(runtime.site_config),
            empty_message="No themes are configured yet.",
        )

    @app.route("/socials")
    def socials_page():
        return render_template(
            "info_page.html",
            config=runtime.site_config,
            page_title="Socials",
            page_intro="Jump directly to the streamer's public profiles and communities.",
            cards=_social_cards(runtime.site_config),
            empty_message="No social links are configured yet.",
        )

    @app.route("/about")
    def about_page():
        about_payload = _about_tabs(runtime.site_config)
        return render_template(
            "about_page.html",
            config=runtime.site_config,
            page_title="About",
            page_intro=about_payload["page_intro"],
            tabs=about_payload["tabs"],
        )

    @app.route("/resources")
    def resources_page():
        return render_template(
            "info_page.html",
            config=runtime.site_config,
            page_title="Resources",
            page_intro="Helpful project links, docs, and related archive references collected in one place.",
            cards=_resource_cards(runtime.site_config),
            empty_message="No resources are configured yet.",
        )

    @app.route("/mika-melatika")
    def mika_melatika_page():
        return render_template(
            "info_page.html",
            config=runtime.site_config,
            page_title="Mika Melatika Archive",
            page_intro="Reserved route for a future Mika Melatika archive branch.",
            cards=[
                {
                    "eyebrow": "Reserved",
                    "title": "Mika Melatika archive",
                    "body": "This route is linked from the Michi site styling, but the archive itself is not built yet.",
                    "items": [
                        "Planned destination for Mika Melatika-specific pages.",
                        "Currently only used as a link target from the Michi landing page.",
                    ],
                }
            ],
            empty_message="Mika Melatika archive is not available yet.",
        )

    @app.route("/player.html")
    def player_page():
        return render_template("player.html", config=runtime.site_config)

    @app.route("/config.json")
    def config_json():
        return jsonify(runtime.site_config)

    @app.route("/streamer-pfp")
    def streamer_avatar():
        cache: StreamerAvatarCache | None = app.config.get("STREAMER_AVATAR_CACHE")
        if cache is None:
            return {"error": "streamer avatar is not configured"}, 404

        cached_avatar = cache.load()
        if cached_avatar is None:
            return {"error": "streamer avatar is unavailable"}, 404

        response = send_file(cached_avatar.path, mimetype=cached_avatar.mimetype, conditional=True)
        response.headers["Cache-Control"] = "public, max-age=300"
        return response

    @app.route("/swagger")
    @app.route("/swagger/")
    def swagger_index():
        return send_from_directory(swagger_root, "index.html")

    @app.route("/swagger/<path:asset_path>")
    def swagger_assets(asset_path: str):
        return send_from_directory(swagger_root, asset_path)

    @app.route("/favicon.ico")
    def favicon():
        for root_name in ("assets", "theme"):
            for filename in ("favicon.ico", "favicon.png", "favicon.svg"):
                candidate = runtime.site_root / root_name / filename
                if candidate.is_file():
                    return send_from_directory(candidate.parent, candidate.name)
        fallback = package_root / "static" / "swagger" / "favicon-32x32.png"
        return send_from_directory(fallback.parent, fallback.name)

    @app.route("/partials/nav")
    def partial_nav():
        return render_template("nav/nav.html")

    @app.route("/partials/footer")
    def partial_footer():
        return render_template("footer/footer.html", config=runtime.site_config)

    @app.route("/partials/mediacard")
    def partial_mediacard():
        template_path = package_root / "templates" / "mediacard" / "mediacard.html"
        return template_path.read_text(encoding="utf-8"), 200, {"Content-Type": "text/html"}

    @app.route("/site-assets/<path:asset_path>")
    def site_assets(asset_path: str):
        for root_name in ("assets", "theme"):
            candidate_root = runtime.site_root / root_name
            candidate = candidate_root / asset_path
            if candidate.is_file():
                return send_from_directory(candidate_root, asset_path)
        return {"error": "site asset not found"}, 404

    return app


def main() -> None:
    site_root = os.getenv("ARCHIVER_SITE_ROOT")
    if not site_root:
        raise RuntimeError("Set ARCHIVER_SITE_ROOT to run the website core directly.")
    persons_root = os.getenv("PERSONS_ROOT")
    app = create_app(site_root, persons_root=persons_root)
    host = os.getenv("ARCHIVER_HOST", "127.0.0.1")
    port = int(os.getenv("ARCHIVER_PORT", "5000"))
    debug = os.getenv("ARCHIVER_DEBUG", "false").strip().lower() in {"1", "true", "yes", "on"}
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    main()
