from __future__ import annotations

import mimetypes
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from flask import Response, send_file

from archiver_core.schema.shared import validate_relative_posix_path

from .index_db import WebsiteRuntime, open_index, resolve_row_by_lookup
from .library import resolve_playback, resolve_thumbnail


def _encode_lookup(lookup: str) -> str:
    return quote(lookup, safe="")


def _rewrite_playlist(runtime: WebsiteRuntime, lookup: str, playlist_path: Path, text: str) -> str:
    base_relative = playlist_path.relative_to(runtime.streamer_context.streamer_root).parent.as_posix()
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            lines.append(line)
            continue
        target_path = f"{base_relative}/{stripped}".replace("//", "/")
        lines.append(f"/api/media/file/{_encode_lookup(lookup)}?path={quote(target_path, safe='')}")
    return "\n".join(lines) + "\n"


def build_download_url(lookup: str, item_type: str) -> str:
    return f"/api/media/{item_type}/{_encode_lookup(lookup)}?download=true"


def serve_media_asset(runtime: WebsiteRuntime, content_type: str, lookup: str, *, download: bool):
    if content_type == "thumbnail":
        path = resolve_thumbnail(runtime, lookup)
        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        return send_file(path, mimetype=mime), 200, {}

    resolved = resolve_playback(runtime, lookup, download=download)
    if resolved is None:
        return {"error": "media not found"}, 404, {}
    file_path, is_playlist = resolved

    if is_playlist and not download:
        text = _rewrite_playlist(runtime, lookup, file_path, file_path.read_text(encoding="utf-8"))
        return Response(text, mimetype="application/vnd.apple.mpegurl"), 200, {"Cache-Control": "no-cache"}

    headers = {}
    mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    return send_file(file_path, mimetype=mime, as_attachment=download, download_name=file_path.name if download else None), 200, headers


def serve_media_file(runtime: WebsiteRuntime, lookup: str, requested_relpath: str):
    with open_index(runtime) as connection:
        row = resolve_row_by_lookup(connection, lookup)
        if row is None:
            return {"error": "media not found"}, 404, {}
        try:
            safe_requested_relpath = validate_relative_posix_path(requested_relpath)
        except ValueError:
            return {"error": "forbidden path"}, 404, {}
        folder_prefix = f"{row['folder_relpath']}/"
        if not safe_requested_relpath.startswith(folder_prefix):
            return {"error": "forbidden path"}, 404, {}
        media_folder_path = (runtime.streamer_context.streamer_root / row["folder_relpath"]).resolve()
        requested_parts = PurePosixPath(safe_requested_relpath).parts
        file_path = (runtime.streamer_context.streamer_root / Path(*requested_parts)).resolve()
        try:
            file_path.relative_to(media_folder_path)
        except ValueError:
            return {"error": "forbidden path"}, 404, {}
        if not file_path.is_file():
            return {"error": "file not found"}, 404, {}
        if file_path.suffix.lower() == ".m3u8":
            text = _rewrite_playlist(runtime, lookup, file_path, file_path.read_text(encoding="utf-8"))
            return Response(text, mimetype="application/vnd.apple.mpegurl"), 200, {"Cache-Control": "no-cache"}
        mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        return send_file(file_path, mimetype=mime), 200, {}
