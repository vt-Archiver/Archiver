from __future__ import annotations

import hashlib
import os
from pathlib import Path

from flask import (
    Blueprint,
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

_DEFAULT_KEYS = {"admin123", "password", "operator", "admin", "test", "12345678"}
_MIN_KEY_LENGTH = 8


def _hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _custom_key_path(context) -> Path:
    return context.streamer_root / ".cache" / "operator_key.hash"


def _load_custom_key(context) -> str | None:
    p = _custom_key_path(context)
    if p.is_file():
        return p.read_text(encoding="utf-8").strip()
    return None


def _save_custom_key(context, key: str) -> None:
    p = _custom_key_path(context)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(_hash_key(key), encoding="utf-8")


def _verify_key(context, key: str) -> bool:
    """Check key against custom hash (if set) or env var."""
    custom_hash = _load_custom_key(context)
    if custom_hash:
        return _hash_key(key) == custom_hash
    return key == os.getenv("ARCHIVER_OPERATOR_KEY", "")


def _must_change_password(context) -> bool:
    """True if no custom key is set and the env var is a default/weak value."""
    if _load_custom_key(context):
        return False
    env_key = os.getenv("ARCHIVER_OPERATOR_KEY", "")
    return env_key in _DEFAULT_KEYS

from archiver_core.adapters.twitch.discover import list_channel_vods, get_channel_by_login
from archiver_core.config import resolve_streamer_context
from archiver_core.index import list_media_items
from archiver_core.operations import (
    dispatch_queue_job,
    enable_live_monitor,
    enqueue_job,
    get_live_monitor_state,
    get_live_sessions,
    list_error_records,
    list_run_records,
    load_queue,
    move_queue_item,
    remove_queue_item,
)
from archiver_core.adapters.twitch.ingest_live import reconcile_live_sessions


def _parse_twitch_duration(s: str) -> int | None:
    """Parse Twitch duration string like '1h23m45s' to seconds."""
    if not s:
        return None
    import re
    total = 0
    for val, unit in re.findall(r"(\d+)([hms])", s):
        if unit == "h": total += int(val) * 3600
        elif unit == "m": total += int(val) * 60
        elif unit == "s": total += int(val)
    return total or None


def _dashboard_state(context):
    connection = None
    media_items = []
    try:
        from archiver_core.index import open_index

        connection = open_index(context.streamer_root)
        media_items = list_media_items(connection, limit=50, offset=0)
    finally:
        if connection is not None:
            connection.close()

    return {
        "queue": load_queue(context),
        "runs": list_run_records(context),
        "errors": list_error_records(context),
        "live_monitor": get_live_monitor_state(context),
        "live_sessions": get_live_sessions(context),
        "media_items": media_items,
        "streamer_slug": context.streamer_slug,
    }


def create_operator_blueprint(context):
    """Create the operator console as a Flask Blueprint.

    Parameters
    ----------
    context:
        A streamer context object (as returned by ``resolve_streamer_context``).

    Returns
    -------
    Blueprint
        A blueprint named ``operator_bp`` with ``url_prefix="/operator"``.
    """
    bp = Blueprint("operator_bp", __name__, url_prefix="/operator")

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    @bp.before_request
    def _check_auth():
        operator_key = os.getenv("ARCHIVER_OPERATOR_KEY")
        if not operator_key:
            abort(404)
        if session.get("operator_localhost_only") and request.remote_addr not in ("127.0.0.1", "::1"):
            abort(403)
        # Allow login and change-password without full auth
        if request.endpoint in ("operator_bp.login", "operator_bp.change_password"):
            return
        if not session.get("operator_authenticated"):
            return redirect(url_for("operator_bp.login"))
        # Force password change if using a default key
        if _must_change_password(context) and request.endpoint != "operator_bp.change_password":
            return redirect(url_for("operator_bp.change_password"))

    @bp.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            key = request.form.get("key", "")
            if _verify_key(context, key):
                session["operator_authenticated"] = True
                if _must_change_password(context):
                    return redirect(url_for("operator_bp.change_password"))
                return redirect(url_for("operator_bp.dashboard"))
            return render_template("operator/login.html", error="Invalid key"), 401
        return render_template("operator/login.html", error=None)

    @bp.route("/change-password", methods=["GET", "POST"])
    def change_password():
        if not session.get("operator_authenticated"):
            return redirect(url_for("operator_bp.login"))
        forced = _must_change_password(context)
        if request.method == "POST":
            new_key = request.form.get("new_key", "")
            confirm = request.form.get("confirm_key", "")
            if len(new_key) < _MIN_KEY_LENGTH:
                return render_template("operator/change_password.html",
                    error=f"Password must be at least {_MIN_KEY_LENGTH} characters.", forced=forced)
            if new_key in _DEFAULT_KEYS:
                return render_template("operator/change_password.html",
                    error="That password is too common. Choose something stronger.", forced=forced)
            if new_key != confirm:
                return render_template("operator/change_password.html",
                    error="Passwords do not match.", forced=forced)
            _save_custom_key(context, new_key)
            return redirect(url_for("operator_bp.dashboard"))
        return render_template("operator/change_password.html", error=None, forced=forced)

    @bp.route("/logout")
    def logout():
        session.pop("operator_authenticated", None)
        return redirect(url_for("index"))

    # ------------------------------------------------------------------
    # Dashboard & API routes
    # ------------------------------------------------------------------

    @bp.route("/")
    def dashboard():
        return render_template("operator/dashboard.html", streamer=context.streamer_dir_name)

    @bp.route("/api/state")
    def state():
        return jsonify(_dashboard_state(context))

    @bp.route("/api/queue", methods=["GET", "POST"])
    def queue():
        if request.method == "GET":
            return jsonify(load_queue(context))
        payload = request.get_json(force=True)
        item = enqueue_job(context, payload["job_type"], payload.get("payload", {}))
        return jsonify(item), 201

    @bp.route("/api/queue/<job_id>", methods=["DELETE"])
    def queue_delete(job_id: str):
        return jsonify(removed=remove_queue_item(context, job_id))

    @bp.route("/api/queue/<job_id>/move", methods=["POST"])
    def queue_move(job_id: str):
        payload = request.get_json(force=True)
        return jsonify(queue=move_queue_item(context, job_id, int(payload["index"])))

    @bp.route("/api/queue/<job_id>/run", methods=["POST"])
    def queue_run(job_id: str):
        item = next((entry for entry in load_queue(context) if entry["job_id"] == job_id), None)
        if item is None:
            return jsonify(error="job not found"), 404
        result = dispatch_queue_job(context, item)
        return jsonify(result)

    @bp.route("/api/queue/<job_id>/retry", methods=["POST"])
    def queue_retry(job_id: str):
        item = next((entry for entry in load_queue(context) if entry["job_id"] == job_id), None)
        if item is None:
            return jsonify(error="job not found"), 404
        item["status"] = "queued"
        result = dispatch_queue_job(context, item)
        return jsonify(result)

    @bp.route("/api/live-monitor/start", methods=["POST"])
    def live_monitor_start():
        payload = request.get_json(force=True)
        state = enable_live_monitor(context, enabled=True, channels=payload.get("channels", []))
        return jsonify(state)

    @bp.route("/api/live-monitor/stop", methods=["POST"])
    def live_monitor_stop():
        return jsonify(enable_live_monitor(context, enabled=False, channels=[]))

    @bp.route("/api/live-monitor/reconcile", methods=["POST"])
    def live_monitor_reconcile():
        payload = request.get_json(force=True)
        channels = payload.get("channels") or get_live_monitor_state(context).get("channels", [])
        summary = reconcile_live_sessions(
            context.streamer_dir_name,
            channels,
            persons_root=context.persons_root,
            client_id=payload.get("client_id"),
            access_token=payload.get("access_token"),
        )
        return jsonify(summary)

    @bp.route("/api/discover", methods=["POST"])
    def discover():
        payload = request.get_json(force=True)
        platform = payload.get("platform", "twitch")
        client_id = os.getenv("TWITCH_CLIENT_ID") or os.getenv("CLIENT_ID")
        access_token = os.getenv("TWITCH_ACCESS_TOKEN") or os.getenv("ACCESS_TOKEN")

        if not client_id or not access_token:
            return jsonify(error="Twitch API credentials not configured. Set TWITCH_CLIENT_ID and TWITCH_ACCESS_TOKEN environment variables."), 400

        if platform == "twitch":
            channel = payload.get("channel", "")
            limit = min(int(payload.get("limit", 20)), 100)
            if not channel:
                return jsonify(error="Channel login is required"), 400

            try:
                channel_info = get_channel_by_login(channel, client_id=client_id, access_token=access_token)
                if not channel_info:
                    return jsonify(error=f"Channel '{channel}' not found"), 404

                vods = list_channel_vods(
                    channel_info["id"],
                    client_id=client_id,
                    access_token=access_token,
                    limit=limit,
                )

                # Check which VODs are already archived
                from archiver_core.index import open_index
                archived_ids = set()
                try:
                    conn = open_index(context.streamer_root)
                    rows = conn.execute("SELECT source_id FROM media_items WHERE platform = 'twitch'").fetchall()
                    archived_ids = {row["source_id"] for row in rows}
                    conn.close()
                except Exception:
                    pass

                results = []
                for vod in vods:
                    vod_id = str(vod.get("id", ""))
                    results.append({
                        "id": vod_id,
                        "title": vod.get("title", ""),
                        "created_at": vod.get("created_at", ""),
                        "duration": vod.get("duration", ""),
                        "view_count": vod.get("view_count", 0),
                        "thumbnail_url": (vod.get("thumbnail_url", "") or "").replace("%{width}", "320").replace("%{height}", "180"),
                        "url": vod.get("url", ""),
                        "archived": vod_id in archived_ids,
                    })

                return jsonify(channel=channel_info, results=results)
            except Exception as exc:
                return jsonify(error=str(exc)), 500
        else:
            return jsonify(error=f"Platform '{platform}' discovery not yet supported"), 400

    @bp.route("/api/sync-coverage", methods=["POST"])
    def sync_coverage():
        """Sync stream history from Twitch API."""
        client_id = os.getenv("TWITCH_CLIENT_ID") or os.getenv("CLIENT_ID")
        access_token = os.getenv("TWITCH_ACCESS_TOKEN") or os.getenv("ACCESS_TOKEN")

        if not client_id or not access_token:
            return jsonify(error="Twitch API credentials not configured"), 400

        payload = request.get_json(force=True) if request.is_json else {}
        channel = payload.get("channel", "")
        if not channel:
            return jsonify(error="Channel login is required"), 400

        try:
            channel_info = get_channel_by_login(channel, client_id=client_id, access_token=access_token)
            if not channel_info:
                return jsonify(error=f"Channel '{channel}' not found"), 404

            vods = list_channel_vods(
                channel_info["id"],
                client_id=client_id,
                access_token=access_token,
                limit=500,
            )

            from archiver_core.index import open_index
            added = 0
            connection = open_index(context.streamer_root)
            try:
                for vod in vods:
                    # Parse duration string like "1h23m45s" to seconds
                    dur_str = vod.get("duration", "")
                    dur_secs = _parse_twitch_duration(dur_str)

                    connection.execute(
                        """
                        INSERT OR IGNORE INTO stream_history (source_id, platform, title, started_at, duration_seconds, source)
                        VALUES (?, 'twitch', ?, ?, ?, 'twitch_api')
                        """,
                        (str(vod.get("id", "")), vod.get("title"), vod.get("created_at"), dur_secs),
                    )
                added = connection.total_changes
                connection.commit()
            finally:
                connection.close()

            return jsonify(added=added, total=len(vods))
        except Exception as exc:
            return jsonify(error=str(exc)), 500

    @bp.route("/api/import-coverage", methods=["POST"])
    def import_coverage():
        """Import stream history from JSON array."""
        entries = request.get_json(force=True)
        if not isinstance(entries, list):
            return jsonify(error="Expected a JSON array of stream entries"), 400

        from archiver_core.index import open_index
        added = 0
        connection = open_index(context.streamer_root)
        try:
            for entry in entries:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO stream_history (source_id, platform, title, started_at, duration_seconds, source)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(entry.get("source_id", "")),
                        entry.get("platform", "twitch"),
                        entry.get("title"),
                        entry.get("started_at"),
                        entry.get("duration_seconds"),
                        entry.get("source", "manual"),
                    ),
                )
            added = connection.total_changes
            connection.commit()
        finally:
            connection.close()

        return jsonify(added=added, total=len(entries))

    @bp.route("/api/logs")
    def logs():
        """Return recent ingest run records and error records as a combined log."""
        runs = list_run_records(context)
        errors = list_error_records(context)
        # Combine and sort by timestamp (newest first)
        combined = []
        for r in runs:
            combined.append({
                "type": "run",
                "at": r.get("started_at") or r.get("finished_at") or "",
                "job_type": r.get("job_type", ""),
                "status": r.get("status", ""),
                "job_id": r.get("job_id") or r.get("run_id", ""),
                "message": r.get("message", ""),
                "detail": r,
            })
        for e in errors:
            combined.append({
                "type": "error",
                "at": e.get("at", ""),
                "job_type": e.get("job_type", ""),
                "status": "error",
                "job_id": e.get("run_id", ""),
                "message": e.get("error", ""),
                "detail": e,
            })
        combined.sort(key=lambda x: x["at"], reverse=True)
        return jsonify(logs=combined[:100])

    @bp.route("/api/settings", methods=["GET", "POST"])
    def settings():
        """Read or update operator settings."""
        settings_path = context.streamer_root / ".cache" / "operator_settings.json"

        if request.method == "GET":
            import json
            defaults = {
                "localhost_only": False,
                "auto_refresh_interval": 10,
                "twitch_client_id_set": bool(os.getenv("TWITCH_CLIENT_ID") or os.getenv("CLIENT_ID")),
                "twitch_token_set": bool(os.getenv("TWITCH_ACCESS_TOKEN") or os.getenv("ACCESS_TOKEN")),
                "streamer_slug": context.streamer_slug,
                "streamer_root": str(context.streamer_root),
                "persons_root": str(context.persons_root) if context.persons_root else None,
            }
            if settings_path.is_file():
                try:
                    saved = json.loads(settings_path.read_text(encoding="utf-8"))
                    defaults.update(saved)
                except Exception:
                    pass
            return jsonify(defaults)

        # POST: save settings
        import json
        payload = request.get_json(force=True)
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        # Only persist safe keys
        allowed = {"localhost_only", "auto_refresh_interval"}
        current = {}
        if settings_path.is_file():
            try:
                current = json.loads(settings_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        for key in allowed:
            if key in payload:
                current[key] = payload[key]
        settings_path.write_text(json.dumps(current, indent=2), encoding="utf-8")

        # Apply localhost_only to session
        if "localhost_only" in payload:
            session["operator_localhost_only"] = bool(payload["localhost_only"])

        return jsonify(current)

    @bp.route("/api/index/rebuild", methods=["POST"])
    def index_rebuild():
        """Trigger an index rebuild."""
        try:
            from archiver_core.index import rebuild_streamer_index

            result = rebuild_streamer_index(context.streamer_root)
            return jsonify(status="ok", result=str(result))
        except Exception as exc:
            return jsonify(error=str(exc)), 500

    @bp.route("/api/index/validate", methods=["POST"])
    def index_validate():
        """Validate the index."""
        try:
            from archiver_core.index import validate_streamer_index

            result = validate_streamer_index(context.streamer_root)
            return jsonify(status="ok", result=str(result))
        except Exception as exc:
            return jsonify(error=str(exc)), 500

    # ------------------------------------------------------------------
    # Additional tracker-control endpoints
    # ------------------------------------------------------------------

    @bp.route("/api/live-session/<stream_id>/stop", methods=["POST"])
    def live_session_stop(stream_id: str):
        """Finalize a specific live recording session."""
        try:
            from archiver_core.adapters.twitch.ingest_live import finalize_twitch_live_session
            from archiver_core.config import resolve_twitch_streamer_config

            sessions = get_live_sessions(context)
            session_data = sessions.get(stream_id)
            if session_data is None:
                return jsonify(error=f"No active live session for stream_id {stream_id}"), 404

            client_id = os.getenv("TWITCH_CLIENT_ID") or os.getenv("CLIENT_ID")
            access_token = os.getenv("TWITCH_ACCESS_TOKEN") or os.getenv("ACCESS_TOKEN")
            config = resolve_twitch_streamer_config(
                context.streamer_dir_name,
                persons_root=context.persons_root,
                client_id=client_id,
                access_token=access_token,
                create_if_missing=True,
            )
            result = finalize_twitch_live_session(config, session_data)
            return jsonify(status="finalized", result=result)
        except Exception as exc:
            return jsonify(error=str(exc)), 500

    @bp.route("/api/live-status", methods=["POST"])
    def live_status():
        """Poll Twitch for current live streams without starting/stopping recordings."""
        payload = request.get_json(force=True)
        channels = payload.get("channels", [])
        if not channels:
            return jsonify(error="No channels specified"), 400
        client_id = os.getenv("TWITCH_CLIENT_ID") or os.getenv("CLIENT_ID")
        access_token = os.getenv("TWITCH_ACCESS_TOKEN") or os.getenv("ACCESS_TOKEN")
        if not client_id or not access_token:
            return jsonify(error="Twitch API credentials not configured"), 400
        try:
            from archiver_core.adapters.twitch.ingest_live import poll_twitch_live_status
            from archiver_core.config import TwitchAuthConfig
            auth = TwitchAuthConfig(client_id=client_id, access_token=access_token)
            streams = poll_twitch_live_status(auth, channels)
            return jsonify(streams=streams)
        except Exception as exc:
            return jsonify(error=str(exc)), 500

    @bp.route("/api/emotes/refresh", methods=["POST"])
    def emotes_refresh():
        """Refresh emotes from Twitch and/or 7TV."""
        payload = request.get_json(force=True) if request.is_json else {}
        source = payload.get("source", "both")
        job = enqueue_job(context, "emote_refresh", {"source": source})
        result = dispatch_queue_job(context, job)
        return jsonify(result)

    @bp.route("/api/quick-job", methods=["POST"])
    def quick_job():
        """Enqueue a job with a friendly interface."""
        payload = request.get_json(force=True)
        job_type = payload.get("job_type")

        valid_types = {
            "twitch_vod_ingest",
            "youtube_ingest",
            "youtube_batch_ingest",
            "twitch_live_reconcile",
            "emote_refresh",
        }
        if job_type not in valid_types:
            return jsonify(error=f"Unknown job type: {job_type}"), 400

        job_payload = {}
        if job_type == "twitch_vod_ingest":
            vod_id = payload.get("vod_id")
            if not vod_id:
                return jsonify(error="vod_id is required"), 400
            job_payload = {"vod_id": str(vod_id), "channel_login": payload.get("channel_login")}
        elif job_type == "youtube_ingest":
            url = payload.get("url")
            if not url:
                return jsonify(error="url is required"), 400
            job_payload = {"item_or_url_or_id": url}
        elif job_type == "youtube_batch_ingest":
            url = payload.get("url")
            if not url:
                return jsonify(error="url is required"), 400
            job_payload = {"url": url, "limit": int(payload.get("limit", 20))}
        elif job_type == "twitch_live_reconcile":
            channels = payload.get("channels", [])
            if not channels:
                return jsonify(error="channels list is required"), 400
            job_payload = {"channels": channels}
        elif job_type == "emote_refresh":
            job_payload = {"source": payload.get("source", "both")}

        item = enqueue_job(context, job_type, job_payload)
        return jsonify(item), 201

    @bp.route("/api/discover/youtube", methods=["POST"])
    def discover_youtube():
        """Discover YouTube videos from a URL."""
        payload = request.get_json(force=True)
        url = payload.get("url", "")
        limit = min(int(payload.get("limit", 20)), 100)
        if not url:
            return jsonify(error="URL is required"), 400
        try:
            from archiver_core.adapters.youtube.discover import discover_youtube_items
            from archiver_core.config import resolve_machine_config
            machine_config = resolve_machine_config()
            items = discover_youtube_items(machine_config, url, limit=limit)

            # Check which are already archived
            from archiver_core.index import open_index
            archived_ids = set()
            try:
                conn = open_index(context.streamer_root)
                rows = conn.execute("SELECT source_id FROM media_items WHERE platform = 'youtube'").fetchall()
                archived_ids = {row["source_id"] for row in rows}
                conn.close()
            except Exception:
                pass

            results = []
            for item in items:
                vid_id = str(item.get("id", "") or item.get("video_id", ""))
                results.append({
                    "id": vid_id,
                    "title": item.get("title", ""),
                    "published_at": item.get("upload_date") or item.get("published_at", ""),
                    "duration": item.get("duration_string") or item.get("duration", ""),
                    "url": item.get("webpage_url") or item.get("url", ""),
                    "thumbnail_url": item.get("thumbnail", ""),
                    "archived": vid_id in archived_ids,
                })
            return jsonify(results=results)
        except Exception as exc:
            return jsonify(error=str(exc)), 500

    return bp


def create_operator_app(streamer: str, *, persons_root: str | Path | None = None) -> Flask:
    package_root = Path(__file__).resolve().parent
    context = resolve_streamer_context(streamer, persons_root, create_if_missing=True)

    app = Flask(
        __name__,
        template_folder=str(package_root / "templates"),
        static_folder=str(package_root / "static"),
    )
    app.config["STREAMER_CONTEXT"] = context
    app.secret_key = os.getenv("ARCHIVER_OPERATOR_KEY", "dev-key")

    bp = create_operator_blueprint(context)
    bp.url_prefix = ""  # override for standalone mode
    app.register_blueprint(bp)

    return app


def main() -> None:
    streamer = os.getenv("ARCHIVER_OPERATOR_STREAMER")
    if not streamer:
        raise RuntimeError("Set ARCHIVER_OPERATOR_STREAMER to run the operator console.")
    persons_root = os.getenv("PERSONS_ROOT")
    app = create_operator_app(streamer, persons_root=persons_root)
    host = os.getenv("ARCHIVER_HOST", "127.0.0.1")
    port = int(os.getenv("ARCHIVER_OPERATOR_PORT", "5090"))
    debug = os.getenv("ARCHIVER_DEBUG", "false").strip().lower() in {"1", "true", "yes", "on"}
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    main()
