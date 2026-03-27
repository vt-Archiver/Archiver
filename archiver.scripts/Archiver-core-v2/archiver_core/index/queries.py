from __future__ import annotations

from typing import Any

from ..models import AliasRecord


def _row_to_dict(row) -> dict[str, Any]:
    return dict(row) if row is not None else {}


def get_media_item(connection, media_key: str) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM media_items WHERE media_key = ?",
        (media_key,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def get_artifacts(connection, media_key: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT * FROM artifacts WHERE media_key = ? ORDER BY sort_order, artifact_kind, relpath",
        (media_key,),
    ).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_chat_stats(connection, media_key: str) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM chat_stats WHERE media_key = ?",
        (media_key,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def get_aliases(connection, media_key: str) -> list[AliasRecord]:
    rows = connection.execute(
        "SELECT alias_kind, alias_value FROM legacy_aliases WHERE media_key = ? ORDER BY alias_kind, alias_value",
        (media_key,),
    ).fetchall()
    return [AliasRecord(row["alias_kind"], row["alias_value"]) for row in rows]


def resolve_alias(connection, alias_kind: str, alias_value: str) -> dict[str, Any] | None:
    rows = connection.execute(
        """
        SELECT m.*
        FROM legacy_aliases a
        JOIN media_items m ON m.media_key = a.media_key
        WHERE a.alias_kind = ? AND a.alias_value = ?
        ORDER BY m.media_key
        LIMIT 2
        """,
        (alias_kind, alias_value),
    ).fetchall()
    if not rows:
        return None
    if len(rows) > 1:
        return None
    return _row_to_dict(rows[0])


def list_media_items(
    connection,
    *,
    platform: str | None = None,
    kind: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    where_parts: list[str] = []
    params: list[Any] = []
    if platform is not None:
        where_parts.append("platform = ?")
        params.append(platform)
    if kind is not None:
        where_parts.append("kind = ?")
        params.append(kind)

    where_clause = ""
    if where_parts:
        where_clause = "WHERE " + " AND ".join(where_parts)

    rows = connection.execute(
        f"""
        SELECT *
        FROM media_items
        {where_clause}
        ORDER BY COALESCE(published_at, archived_at) DESC, media_key ASC
        LIMIT ? OFFSET ?
        """,
        (*params, limit, offset),
    ).fetchall()
    return [_row_to_dict(row) for row in rows]
