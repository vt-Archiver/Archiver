from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from ..adapters.emotes.write import refresh_emotes
from ..adapters.twitch.ingest_live import reconcile_live_sessions
from ..config import resolve_streamer_context
from ..importers.archive_org import import_archive_org_twitch_zip
from ..importers.legacy_import import import_legacy_archive, migrate_legacy_folder
from ..timeutil import utc_now_z
from ..workflows import ingest_twitch_vod_once, ingest_youtube_item_once, ingest_youtube_discovery_batch
from .state import append_error_record, append_run_record, set_queue_item_status


def _run_payload_base(context, job: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": uuid.uuid4().hex,
        "streamer_slug": context.streamer_slug,
        "job_id": job["job_id"],
        "job_type": job["job_type"],
        "started_at": utc_now_z(),
        "status": "running",
    }


def _dispatch(context, job: dict[str, Any]) -> Any:
    payload = job["payload"]
    job_type = job["job_type"]
    if job_type == "twitch_vod_ingest":
        return ingest_twitch_vod_once(
            context.streamer_dir_name,
            payload["vod_id"],
            channel_login=payload.get("channel_login"),
            persons_root=context.persons_root,
        )
    if job_type == "youtube_ingest":
        return ingest_youtube_item_once(
            context.streamer_dir_name,
            payload["item_or_url_or_id"],
            persons_root=context.persons_root,
        )
    if job_type == "youtube_batch_ingest":
        return ingest_youtube_discovery_batch(
            context.streamer_dir_name,
            payload["url"],
            persons_root=context.persons_root,
            limit=payload.get("limit"),
        )
    if job_type == "twitch_live_reconcile":
        return reconcile_live_sessions(
            context.streamer_dir_name,
            payload["channels"],
            persons_root=context.persons_root,
        )
    if job_type == "emote_refresh":
        return refresh_emotes(
            context.streamer_dir_name,
            source=payload.get("source", "both"),
            persons_root=context.persons_root,
        )
    if job_type == "archive_org_twitch_import":
        return import_archive_org_twitch_zip(
            context.streamer_dir_name,
            payload["zip_path"],
            persons_root=context.persons_root,
        )
    if job_type == "legacy_archive_import":
        return import_legacy_archive(
            context.streamer_dir_name,
            payload["archive_path"],
            metadata=payload.get("metadata"),
            persons_root=context.persons_root,
        )
    if job_type == "legacy_folder_migrate":
        return migrate_legacy_folder(
            context.streamer_dir_name,
            payload["folder_path"],
            metadata=payload.get("metadata"),
            persons_root=context.persons_root,
        )
    raise ValueError(f"Unsupported job type: {job_type}")


def dispatch_queue_job(context, job: dict[str, Any]) -> dict[str, Any]:
    run = _run_payload_base(context, job)
    set_queue_item_status(context, job["job_id"], "running")
    append_run_record(context, run)
    try:
        result = _dispatch(context, job)
        run["finished_at"] = utc_now_z()
        run["status"] = "complete"
        run["result"] = result
        append_run_record(context, run)
        set_queue_item_status(context, job["job_id"], "complete")
        return run
    except Exception as exc:
        run["finished_at"] = utc_now_z()
        run["status"] = "failed"
        run["error"] = str(exc)
        append_run_record(context, run)
        append_error_record(
            context,
            {
                "run_id": run["run_id"],
                "job_id": job["job_id"],
                "job_type": job["job_type"],
                "at": utc_now_z(),
                "error": str(exc),
            },
        )
        set_queue_item_status(context, job["job_id"], "failed")
        raise


def retry_run(streamer: str, job: dict[str, Any], *, persons_root: str | Path | None = None) -> dict[str, Any]:
    context = resolve_streamer_context(streamer, persons_root)
    return dispatch_queue_job(context, job)
