from __future__ import annotations

import mimetypes

from flask import Blueprint, Response, current_app, jsonify, request, send_file

from ..services import (
    get_archive_stats,
    get_coverage_data,
    list_browse_items,
    list_emotes,
    list_suggestions,
    list_tags,
    query_chat,
    resolve_emote,
    resolve_item,
    serve_media_asset,
    serve_media_file,
)


_NORMALISE = {
    "streams": "stream",
    "vods": "vod",
    "videos": "vod",
    "clips": "clip",
    "highlights": "clip",
}


def create_api_blueprint() -> Blueprint:
    api_bp = Blueprint("api_bp", __name__)

    @api_bp.route("/browse")
    def browse():
        runtime = current_app.config["SITE_RUNTIME"]
        raw_types = [t for t in request.args.get("type", "").split(",") if t]
        limit = min(request.args.get("limit", default=30, type=int), 100)
        offset = request.args.get("offset", default=0, type=int)

        # Search: prefer q, fall back to include for backwards compat
        q = request.args.get("q", default="", type=str)
        include = request.args.get("include", default="", type=str)
        exclude = request.args.get("exclude", default="", type=str)

        sort = request.args.get("sort", default="newest", type=str)
        tags_raw = request.args.get("tags", default="", type=str)
        tags = [t.strip() for t in tags_raw.split(",") if t.strip()] or None
        exclude_tags_raw = request.args.get("exclude_tags", default="", type=str)
        exclude_tags = [t.strip() for t in exclude_tags_raw.split(",") if t.strip()] or None
        date_from = request.args.get("date_from", default="", type=str)
        date_to = request.args.get("date_to", default="", type=str)
        duration_min = request.args.get("duration_min", default=None, type=int)
        duration_max = request.args.get("duration_max", default=None, type=int)
        platform_raw = request.args.get("platform", default="", type=str)
        platform = [p.strip() for p in platform_raw.split(",") if p.strip()] or None
        has_chat_raw = request.args.get("has_chat", default=None, type=str)
        has_chat = None
        if has_chat_raw is not None:
            has_chat = has_chat_raw in ("1", "true", "yes")

        items, total, facets = list_browse_items(
            runtime,
            raw_types,
            limit=limit,
            offset=offset,
            q=q or include,
            exclude=exclude,
            sort=sort,
            tags=tags,
            exclude_tags=exclude_tags,
            date_from=date_from,
            date_to=date_to,
            duration_min=duration_min,
            duration_max=duration_max,
            platform=platform,
            has_chat=has_chat,
        )
        return jsonify(results=items, total=total, limit=limit, offset=offset, facets=facets)

    @api_bp.route("/tags")
    def tags():
        runtime = current_app.config["SITE_RUNTIME"]
        q = request.args.get("q", default="", type=str)
        limit = min(request.args.get("limit", default=50, type=int), 200)
        return jsonify(tags=list_tags(runtime, q=q, limit=limit))

    @api_bp.route("/stats")
    def stats():
        runtime = current_app.config["SITE_RUNTIME"]
        return jsonify(get_archive_stats(runtime))

    @api_bp.route("/coverage")
    def coverage():
        runtime = current_app.config["SITE_RUNTIME"]
        return jsonify(get_coverage_data(runtime))

    @api_bp.route("/item/<path:lookup>")
    def item(lookup: str):
        runtime = current_app.config["SITE_RUNTIME"]
        item_payload = resolve_item(runtime, lookup)
        if item_payload is None:
            return jsonify(error="item not found"), 404
        return jsonify(item_payload)

    @api_bp.route("/suggestions/<path:lookup>")
    def suggestions(lookup: str):
        runtime = current_app.config["SITE_RUNTIME"]
        limit = min(request.args.get("limit", default=10, type=int), 20)
        return jsonify(results=list_suggestions(runtime, lookup, limit=limit))

    @api_bp.route("/chat/<path:lookup>")
    def chat(lookup: str):
        runtime = current_app.config["SITE_RUNTIME"]
        after = request.args.get("after", type=float)
        before = request.args.get("before", type=float)
        limit = request.args.get("limit", type=int, default=300)
        direction = request.args.get("direction", default="asc").lower()
        if direction not in ("asc", "desc"):
            return jsonify(error="direction must be 'asc' or 'desc'"), 400
        return jsonify(query_chat(runtime, lookup, after, before, limit, direction))

    @api_bp.route("/media/<content_type>/<path:lookup>")
    def media_endpoint(content_type: str, lookup: str):
        runtime = current_app.config["SITE_RUNTIME"]
        normalized_type = _NORMALISE.get(content_type, content_type)
        download = request.args.get("download", "false").lower() == "true"
        payload, status, headers = serve_media_asset(runtime, normalized_type, lookup, download=download)
        if status != 200:
            return jsonify(payload), status
        if isinstance(payload, Response):
            return payload
        return payload, status, headers

    @api_bp.route("/media/file/<path:lookup>")
    def media_file_endpoint(lookup: str):
        runtime = current_app.config["SITE_RUNTIME"]
        requested_path = request.args.get("path", "")
        payload, status, headers = serve_media_file(runtime, lookup, requested_path)
        if status != 200:
            return jsonify(payload), status
        if isinstance(payload, Response):
            return payload
        return payload, status, headers

    @api_bp.route("/media/emotes/<identifier>")
    def emote_media(identifier: str):
        runtime = current_app.config["SITE_RUNTIME"]
        path = resolve_emote(runtime, identifier)
        if path is None:
            return jsonify(error="emote not found"), 404
        mime = mimetypes.guess_type(path.name)[0] or "image/webp"
        headers = {"Cache-Control": "public, max-age=31536000, immutable"}
        return send_file(path, mimetype=mime), 200, headers

    @api_bp.route("/emotes")
    def emote_list():
        runtime = current_app.config["SITE_RUNTIME"]
        return jsonify(list_emotes(runtime))

    @api_bp.route("/ping")
    def ping():
        return jsonify(status="ok")

    return api_bp
