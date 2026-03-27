from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from ..config import StreamerContext
from ..jsonio import read_json, write_json_atomic
from ..timeutil import utc_now_z


def archival_progress_dir(context: StreamerContext) -> Path:
    path = context.streamer_root / "archival_progress"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_paths(context: StreamerContext) -> dict[str, Path]:
    progress_dir = archival_progress_dir(context)
    ui_cache_dir = progress_dir / "ui_cache"
    ui_cache_dir.mkdir(parents=True, exist_ok=True)
    return {
        "progress_dir": progress_dir,
        "queue_path": progress_dir / "queue.json",
        "runs_path": progress_dir / "ingest_runs.jsonl",
        "errors_path": progress_dir / "ingest_errors.jsonl",
        "ui_cache_dir": ui_cache_dir,
        "live_sessions_path": ui_cache_dir / "live_sessions.json",
        "live_monitor_path": ui_cache_dir / "live_monitor.json",
    }


def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                rows.append(json.loads(stripped))
    return rows


def load_queue(context: StreamerContext) -> list[dict[str, Any]]:
    return read_json(get_paths(context)["queue_path"], default=[]) or []


def save_queue(context: StreamerContext, queue_items: list[dict[str, Any]]) -> Path:
    return write_json_atomic(get_paths(context)["queue_path"], queue_items)


def enqueue_job(context: StreamerContext, job_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    queue = load_queue(context)
    item = {
        "job_id": uuid.uuid4().hex,
        "job_type": job_type,
        "payload": payload,
        "status": "queued",
        "created_at": utc_now_z(),
        "updated_at": utc_now_z(),
    }
    queue.append(item)
    save_queue(context, queue)
    return item


def remove_queue_item(context: StreamerContext, job_id: str) -> bool:
    queue = load_queue(context)
    new_queue = [item for item in queue if item["job_id"] != job_id]
    changed = len(new_queue) != len(queue)
    if changed:
        save_queue(context, new_queue)
    return changed


def move_queue_item(context: StreamerContext, job_id: str, new_index: int) -> list[dict[str, Any]]:
    queue = load_queue(context)
    index = next((i for i, item in enumerate(queue) if item["job_id"] == job_id), None)
    if index is None:
        return queue
    item = queue.pop(index)
    bounded_index = max(0, min(new_index, len(queue)))
    queue.insert(bounded_index, item)
    save_queue(context, queue)
    return queue


def set_queue_item_status(context: StreamerContext, job_id: str, status: str) -> dict[str, Any] | None:
    queue = load_queue(context)
    updated_item = None
    for item in queue:
        if item["job_id"] == job_id:
            item["status"] = status
            item["updated_at"] = utc_now_z()
            updated_item = item
            break
    if updated_item is not None:
        save_queue(context, queue)
    return updated_item


def append_run_record(context: StreamerContext, payload: dict[str, Any]) -> None:
    _append_jsonl(get_paths(context)["runs_path"], payload)


def append_error_record(context: StreamerContext, payload: dict[str, Any]) -> None:
    _append_jsonl(get_paths(context)["errors_path"], payload)


def list_run_records(context: StreamerContext) -> list[dict[str, Any]]:
    return list(reversed(_read_jsonl(get_paths(context)["runs_path"])))


def list_error_records(context: StreamerContext) -> list[dict[str, Any]]:
    return list(reversed(_read_jsonl(get_paths(context)["errors_path"])))


def get_live_sessions(context: StreamerContext) -> dict[str, dict[str, Any]]:
    return read_json(get_paths(context)["live_sessions_path"], default={}) or {}


def save_live_session(context: StreamerContext, stream_id: str, payload: dict[str, Any]) -> None:
    sessions = get_live_sessions(context)
    sessions[stream_id] = payload
    write_json_atomic(get_paths(context)["live_sessions_path"], sessions)


def clear_live_session(context: StreamerContext, stream_id: str) -> None:
    sessions = get_live_sessions(context)
    if stream_id in sessions:
        sessions.pop(stream_id, None)
        write_json_atomic(get_paths(context)["live_sessions_path"], sessions)


def get_live_monitor_state(context: StreamerContext) -> dict[str, Any]:
    return read_json(
        get_paths(context)["live_monitor_path"],
        default={"enabled": False, "channels": [], "updated_at": None},
    ) or {"enabled": False, "channels": [], "updated_at": None}


def enable_live_monitor(context: StreamerContext, *, enabled: bool, channels: list[str]) -> dict[str, Any]:
    state = {
        "enabled": bool(enabled),
        "channels": channels,
        "updated_at": utc_now_z(),
    }
    write_json_atomic(get_paths(context)["live_monitor_path"], state)
    return state
