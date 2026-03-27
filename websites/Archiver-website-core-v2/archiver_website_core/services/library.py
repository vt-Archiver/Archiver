from __future__ import annotations

from pathlib import Path, PurePosixPath
from urllib.parse import quote

from archiver_core.schema.shared import validate_relative_posix_path

from .index_db import (
    SORT_CLAUSES,
    WebsiteRuntime,
    fts5_user_query,
    get_row_artifact_by_kind,
    get_tags_for_keys,
    has_fts_index,
    kinds_for_types,
    manifest_extra,
    open_index,
    preferred_display_id,
    published_sort_value,
    resolve_row_by_lookup,
    suggestion_sort_key,
    ui_type_for_row,
)


def _lookup_token(lookup: str) -> str:
    return quote(lookup, safe="")

def _safe_streamer_file(runtime: WebsiteRuntime, relpath: str) -> Path | None:
    try:
        safe_relpath = validate_relative_posix_path(relpath)
    except ValueError:
        return None

    root = runtime.streamer_context.streamer_root.resolve()
    parts = PurePosixPath(safe_relpath).parts
    candidate = (root / Path(*parts)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _thumbnail_relpath(connection, row: dict) -> str | None:
    if row.get("main_thumbnail_relpath"):
        return row["main_thumbnail_relpath"]
    artifact = get_row_artifact_by_kind(connection, row["media_key"], "thumbnail_main")
    if artifact is not None:
        return artifact["relpath"]
    artifact = get_row_artifact_by_kind(connection, row["media_key"], "thumbnail_aux")
    if artifact is not None:
        return artifact["relpath"]
    return None


def _playback_relpath(connection, row: dict) -> str | None:
    if row.get("primary_playback_relpath"):
        return row["primary_playback_relpath"]
    for artifact_kind in ("hls_playlist", "playback_video", "source_video"):
        artifact = get_row_artifact_by_kind(connection, row["media_key"], artifact_kind)
        if artifact is not None:
            return artifact["relpath"]
    return None


def resolve_item(runtime: WebsiteRuntime, lookup: str) -> dict | None:
    with open_index(runtime) as connection:
        row = resolve_row_by_lookup(connection, lookup)
        if row is None:
            return None
        display_id = preferred_display_id(connection, row["media_key"], row["source_id"])
        extra = manifest_extra(runtime, row)
        ui_type = ui_type_for_row(row)
        tags_map = get_tags_for_keys(connection, [row["media_key"]])
        return {
            "media_key": row["media_key"],
            "id": display_id,
            "lookup": lookup,
            "type": ui_type,
            "platform": row["platform"],
            "platform_label": row["platform"].title(),
            "kind": row["kind"],
            "title": row["title"],
            "description": row.get("description"),
            "date": published_sort_value(row)[:10],
            "duration": row.get("duration_seconds") or 0,
            "view_count": extra.get("view_count"),
            "thumbnail": f"/api/media/thumbnail/{_lookup_token(row['media_key'])}",
            "playback_url": f"/api/media/{ui_type}/{_lookup_token(row['media_key'])}",
            "download_url": f"/api/media/{ui_type}/{_lookup_token(row['media_key'])}?download=true",
            "has_chat": bool(row.get("chat_relpath")),
            "tags": tags_map.get(row["media_key"], []),
            "language": row.get("language") or "",
            "source_url": row.get("source_url"),
            "canonical_url": row.get("canonical_url"),
        }


def _build_where(
    kinds: set[str] | None = None,
    *,
    q: str = "",
    use_fts: bool = False,
    exclude_text: str = "",
    tags: list[str] | None = None,
    exclude_tags: list[str] | None = None,
    date_from: str = "",
    date_to: str = "",
    duration_min: int | None = None,
    duration_max: int | None = None,
    platform: list[str] | None = None,
    has_chat: bool | None = None,
    skip: frozenset[str] = frozenset(),
) -> tuple[str, list[object]]:
    """Build a composable WHERE clause.  *skip* omits named dimensions
    so the same filter bag can drive facet queries that exclude their
    own dimension."""
    parts: list[str] = []
    params: list[object] = []

    if "kinds" not in skip and kinds:
        parts.append(f"kind IN ({', '.join('?' for _ in kinds)})")
        params.extend(sorted(kinds))

    if "q" not in skip and q:
        fts_expr = fts5_user_query(q) if use_fts else None
        if fts_expr:
            parts.append(
                "media_key IN (SELECT media_key FROM media_fts WHERE media_fts MATCH ?)"
            )
            params.append(fts_expr)
        else:
            q_pat = f"%{q.lower()}%"
            parts.append(
                "(LOWER(title) LIKE ?"
                " OR media_key IN (SELECT media_key FROM media_tags WHERE LOWER(tag) LIKE ?))"
            )
            params.extend([q_pat, q_pat])

    if "exclude_text" not in skip and exclude_text:
        parts.append("LOWER(title) NOT LIKE ?")
        params.append(f"%{exclude_text.lower()}%")

    if "tags" not in skip and tags:
        parts.append(
            f"media_key IN (SELECT media_key FROM media_tags WHERE tag IN ({', '.join('?' for _ in tags)}))"
        )
        params.extend(tags)

    if "exclude_tags" not in skip and exclude_tags:
        parts.append(
            f"media_key NOT IN (SELECT media_key FROM media_tags WHERE tag IN ({', '.join('?' for _ in exclude_tags)}))"
        )
        params.extend(exclude_tags)

    if "date_from" not in skip and date_from:
        parts.append("COALESCE(published_at, archived_at) >= ?")
        params.append(date_from)

    if "date_to" not in skip and date_to:
        if "T" not in date_to and len(date_to) == 10:
            from datetime import date as _date, timedelta
            next_day = _date.fromisoformat(date_to) + timedelta(days=1)
            parts.append("COALESCE(published_at, archived_at) < ?")
            params.append(next_day.isoformat())
        else:
            parts.append("COALESCE(published_at, archived_at) <= ?")
            params.append(date_to)

    if "duration_min" not in skip and duration_min is not None:
        parts.append("COALESCE(duration_seconds, 0) >= ?")
        params.append(duration_min)

    if "duration_max" not in skip and duration_max is not None:
        parts.append("COALESCE(duration_seconds, 0) <= ?")
        params.append(duration_max)

    if "platform" not in skip and platform:
        parts.append(f"platform IN ({', '.join('?' for _ in platform)})")
        params.extend(platform)

    if "has_chat" not in skip and has_chat is not None:
        parts.append("has_chat = ?")
        params.append(1 if has_chat else 0)

    return (" AND ".join(parts) if parts else "1=1"), params


def _compute_facets(
    connection,
    full_where: str,
    full_params: list[object],
    no_kind_where: str,
    no_kind_params: list[object],
) -> dict:
    """Return type / tag / platform facet counts."""
    type_rows = connection.execute(
        f"SELECT kind, COUNT(*) AS c FROM media_items WHERE {no_kind_where} GROUP BY kind",
        no_kind_params,
    ).fetchall()

    tag_rows = connection.execute(
        f"""
        SELECT t.tag, COUNT(*) AS c
        FROM media_tags t
        WHERE t.media_key IN (SELECT media_key FROM media_items WHERE {full_where})
        GROUP BY t.tag
        ORDER BY c DESC
        LIMIT 20
        """,
        full_params,
    ).fetchall()

    platform_rows = connection.execute(
        f"SELECT platform, COUNT(*) AS c FROM media_items WHERE {full_where} GROUP BY platform",
        full_params,
    ).fetchall()

    return {
        "types": {row["kind"]: row["c"] for row in type_rows},
        "tags": [{"tag": row["tag"], "count": row["c"]} for row in tag_rows],
        "platforms": {row["platform"]: row["c"] for row in platform_rows},
    }


def list_browse_items(
    runtime: WebsiteRuntime,
    raw_types: list[str],
    *,
    limit: int,
    offset: int,
    q: str = "",
    exclude: str = "",
    tags: list[str] | None = None,
    exclude_tags: list[str] | None = None,
    sort: str = "newest",
    date_from: str = "",
    date_to: str = "",
    duration_min: int | None = None,
    duration_max: int | None = None,
    platform: list[str] | None = None,
    has_chat: bool | None = None,
) -> tuple[list[dict], int, dict]:
    kinds = kinds_for_types(raw_types) or None
    order_clause = SORT_CLAUSES.get(sort, SORT_CLAUSES["newest"])

    with open_index(runtime) as connection:
        use_fts = has_fts_index(connection) if q else False

    filter_kw: dict = dict(
        q=q,
        use_fts=use_fts,
        exclude_text=exclude,
        tags=tags,
        exclude_tags=exclude_tags,
        date_from=date_from,
        date_to=date_to,
        duration_min=duration_min,
        duration_max=duration_max,
        platform=platform,
        has_chat=has_chat,
    )

    full_where, full_params = _build_where(kinds, **filter_kw)
    no_kind_where, no_kind_params = _build_where(None, **filter_kw)

    with open_index(runtime) as connection:
        total = connection.execute(
            f"SELECT COUNT(*) AS c FROM media_items WHERE {full_where}",
            full_params,
        ).fetchone()["c"]

        rows = connection.execute(
            f"""
            SELECT * FROM media_items
            WHERE {full_where}
            ORDER BY {order_clause}
            LIMIT ? OFFSET ?
            """,
            (*full_params, limit, offset),
        ).fetchall()

        media_keys = [row["media_key"] for row in rows]
        tags_map = get_tags_for_keys(connection, media_keys)

        items: list[dict] = []
        for row in rows:
            rd = dict(row)
            display_id = preferred_display_id(connection, rd["media_key"], rd["source_id"])
            extra = manifest_extra(runtime, rd)
            items.append(
                {
                    "media_key": rd["media_key"],
                    "id": display_id,
                    "type": ui_type_for_row(rd),
                    "platform": rd["platform"],
                    "platform_label": rd["platform"].title(),
                    "kind": rd["kind"],
                    "title": rd["title"],
                    "description": rd.get("description") or "",
                    "date": published_sort_value(rd)[:10],
                    "duration": rd.get("duration_seconds") or 0,
                    "view_count": extra.get("view_count", 0),
                    "thumbnail": f"/api/media/thumbnail/{_lookup_token(rd['media_key'])}",
                    "has_chat": bool(rd.get("chat_relpath")),
                    "tags": tags_map.get(rd["media_key"], []),
                    "language": rd.get("language") or "",
                }
            )

        facets = _compute_facets(connection, full_where, full_params, no_kind_where, no_kind_params)
        return items, total, facets


def list_tags(
    runtime: WebsiteRuntime,
    *,
    q: str = "",
    limit: int = 50,
) -> list[dict]:
    """Return the most common tags, optionally filtered by substring."""
    with open_index(runtime) as connection:
        if q:
            rows = connection.execute(
                "SELECT tag, COUNT(*) AS c FROM media_tags WHERE LOWER(tag) LIKE ? GROUP BY tag ORDER BY c DESC LIMIT ?",
                (f"%{q.lower()}%", limit),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT tag, COUNT(*) AS c FROM media_tags GROUP BY tag ORDER BY c DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{"tag": row["tag"], "count": row["c"]} for row in rows]


def get_archive_stats(runtime: WebsiteRuntime) -> dict:
    """Return aggregate statistics for the entire archive."""
    with open_index(runtime) as connection:
        summary = connection.execute(
            """
            SELECT
                COUNT(*)                              AS total_items,
                COALESCE(SUM(duration_seconds), 0)    AS total_duration,
                MIN(COALESCE(published_at, archived_at)) AS earliest,
                MAX(COALESCE(published_at, archived_at)) AS latest
            FROM media_items
            """
        ).fetchone()

        type_rows = connection.execute(
            "SELECT kind, COUNT(*) AS c FROM media_items GROUP BY kind"
        ).fetchall()

        platform_rows = connection.execute(
            "SELECT platform, COUNT(*) AS c FROM media_items GROUP BY platform"
        ).fetchall()

        tag_count = connection.execute(
            "SELECT COUNT(DISTINCT tag) FROM media_tags"
        ).fetchone()[0]

        earliest = summary["earliest"]
        latest = summary["latest"]

        return {
            "total_items": summary["total_items"],
            "total_duration_seconds": summary["total_duration"],
            "total_tags": tag_count,
            "date_range": {
                "earliest": earliest[:10] if earliest else None,
                "latest": latest[:10] if latest else None,
            },
            "type_counts": {row["kind"]: row["c"] for row in type_rows},
            "platform_counts": {row["platform"]: row["c"] for row in platform_rows},
        }


def get_coverage_data(runtime: WebsiteRuntime) -> dict:
    """Return coverage analysis: monthly breakdown, gaps, and known-vs-archived comparison."""
    with open_index(runtime) as connection:
        # Monthly breakdown of archived items
        monthly_rows = connection.execute("""
            SELECT
                SUBSTR(COALESCE(published_at, started_at, archived_at), 1, 7) AS month,
                COUNT(*) AS count,
                SUM(COALESCE(duration_seconds, 0)) AS duration,
                GROUP_CONCAT(DISTINCT kind) AS kinds
            FROM media_items
            WHERE COALESCE(published_at, started_at, archived_at) IS NOT NULL
            GROUP BY month
            ORDER BY month
        """).fetchall()

        months = [
            {
                "month": row["month"],
                "count": row["count"],
                "duration": row["duration"],
                "kinds": row["kinds"].split(",") if row["kinds"] else [],
            }
            for row in monthly_rows
        ]

        # Check if stream_history table exists
        has_history = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='stream_history'"
        ).fetchone() is not None

        known_count = 0
        archived_ids = set()
        known_ids = set()
        missing = []

        if has_history:
            # Get all known streams
            known_rows = connection.execute(
                "SELECT source_id, platform, title, started_at, duration_seconds FROM stream_history ORDER BY started_at DESC"
            ).fetchall()
            known_count = len(known_rows)
            known_ids = {(row["platform"], row["source_id"]) for row in known_rows}

            # Get all archived source IDs
            archived_rows = connection.execute(
                "SELECT platform, source_id FROM media_items"
            ).fetchall()
            archived_ids = {(row["platform"], row["source_id"]) for row in archived_rows}

            # Missing = known but not archived
            for row in known_rows:
                key = (row["platform"], row["source_id"])
                if key not in archived_ids:
                    missing.append({
                        "source_id": row["source_id"],
                        "platform": row["platform"],
                        "title": row["title"],
                        "started_at": row["started_at"],
                        "duration_seconds": row["duration_seconds"],
                    })

        # Total archived
        total_archived = connection.execute("SELECT COUNT(*) FROM media_items").fetchone()[0]

        return {
            "months": months,
            "total_archived": total_archived,
            "total_known": known_count,
            "total_missing": len(missing),
            "coverage_pct": round(total_archived / known_count * 100, 1) if known_count > 0 else None,
            "has_history": has_history,
            "missing": missing[:50],  # limit to 50 for API response size
        }


def list_suggestions(runtime: WebsiteRuntime, lookup: str, *, limit: int = 10) -> list[dict]:
    with open_index(runtime) as connection:
        current = resolve_row_by_lookup(connection, lookup)
        if current is None:
            return []
        max_candidates = max(500, limit * 100)
        rows = connection.execute(
            """
            SELECT *
            FROM media_items
            WHERE media_key != ?
            ORDER BY
                CASE WHEN platform = ? THEN 0 ELSE 1 END,
                COALESCE(published_at, started_at, archived_at) DESC,
                media_key ASC
            LIMIT ?
            """,
            (current["media_key"], current["platform"], max_candidates),
        ).fetchall()
        sorted_rows = sorted(
            (dict(row) for row in rows),
            key=lambda row: suggestion_sort_key(current, row),
        )
        items: list[dict] = []
        for row in sorted_rows[:limit]:
            display_id = preferred_display_id(connection, row["media_key"], row["source_id"])
            extra = manifest_extra(runtime, row)
            items.append(
                {
                    "media_key": row["media_key"],
                    "id": display_id,
                    "type": ui_type_for_row(row),
                    "platform": row["platform"],
                    "platform_label": row["platform"].title(),
                    "kind": row["kind"],
                    "title": row["title"],
                    "description": row.get("description") or "",
                    "date": published_sort_value(row)[:10],
                    "duration": row.get("duration_seconds") or 0,
                    "view_count": extra.get("view_count", 0),
                    "thumbnail": f"/api/media/thumbnail/{_lookup_token(row['media_key'])}",
                    "has_chat": bool(row.get("chat_relpath")),
                }
            )
        return items


def resolve_thumbnail(runtime: WebsiteRuntime, lookup: str) -> Path:
    with open_index(runtime) as connection:
        row = resolve_row_by_lookup(connection, lookup)
        relpath = _thumbnail_relpath(connection, row) if row else None
    if relpath:
        safe_path = _safe_streamer_file(runtime, relpath)
        if safe_path is not None:
            return safe_path
    return runtime.package_root / "static" / "assets" / "placeholder.thumbnail.png"


def resolve_playback(runtime: WebsiteRuntime, lookup: str, *, download: bool = False) -> tuple[Path, bool] | None:
    with open_index(runtime) as connection:
        row = resolve_row_by_lookup(connection, lookup)
        if row is None:
            return None
        relpath = _playback_relpath(connection, row)
        if download:
            for artifact_kind in ("source_video", "playback_video"):
                artifact = get_row_artifact_by_kind(connection, row["media_key"], artifact_kind)
                if artifact is not None:
                    relpath = artifact["relpath"]
                    break
        if not relpath:
            return None
        safe_path = _safe_streamer_file(runtime, relpath)
        if safe_path is None:
            return None
        return safe_path, safe_path.suffix.lower() == ".m3u8"


def resolve_chat_source(runtime: WebsiteRuntime, lookup: str) -> Path | None:
    with open_index(runtime) as connection:
        row = resolve_row_by_lookup(connection, lookup)
        if row is None or not row.get("chat_relpath"):
            return None
        return _safe_streamer_file(runtime, row["chat_relpath"])
