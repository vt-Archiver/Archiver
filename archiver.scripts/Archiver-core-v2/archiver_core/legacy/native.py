from __future__ import annotations

from pathlib import Path

from ..aliases import build_default_aliases
from ..config import StreamerContext
from ..jsonio import read_json
from ..models import ArtifactRecord, MediaBundle
from ..paths import to_streamer_relative_path
from ..schema.manifest import ManifestV2


def _resolve_primary_artifact_relpaths(
    folder_relpath: str,
    artifacts: list[ArtifactRecord],
) -> tuple[str | None, str | None, str | None]:
    main_thumbnail = None
    primary_playback = None
    chat_relpath = None

    for artifact in artifacts:
        full_relpath = f"{folder_relpath}/{artifact.relative_path}"
        if artifact.artifact_kind == "thumbnail_main" and main_thumbnail is None:
            main_thumbnail = full_relpath
        if artifact.artifact_kind == "chat_sqlite" and chat_relpath is None:
            chat_relpath = full_relpath

    for preferred_kind in ("hls_playlist", "playback_video", "source_video"):
        for artifact in artifacts:
            if artifact.artifact_kind == preferred_kind and artifact.sort_order == 0:
                primary_playback = f"{folder_relpath}/{artifact.relative_path}"
                break
        if primary_playback is not None:
            break

    return main_thumbnail, primary_playback, chat_relpath


def read_native_v2_folder(context: StreamerContext, folder: Path) -> MediaBundle:
    manifest = ManifestV2.model_validate(read_json(folder / "manifest.json"))
    folder_relpath = to_streamer_relative_path(folder, context.streamer_root)
    manifest_relpath = f"{folder_relpath}/manifest.json"

    artifacts = [
        ArtifactRecord(
            artifact_key=artifact.artifact_key,
            artifact_kind=artifact.artifact_kind.value,
            relative_path=artifact.relative_path,
            basename=Path(artifact.relative_path).name,
            mime_type=artifact.mime_type,
            byte_size=artifact.byte_size,
            sha256=artifact.sha256,
            width=artifact.width,
            height=artifact.height,
            duration_seconds=artifact.duration_seconds,
            sort_order=artifact.sort_order,
            created_at=artifact.created_at,
            role=artifact.role,
        )
        for artifact in manifest.artifacts
    ]

    main_thumbnail_relpath, primary_playback_relpath, chat_relpath = _resolve_primary_artifact_relpaths(
        folder_relpath,
        artifacts,
    )
    events_relpath = None
    for artifact in artifacts:
        if artifact.artifact_kind == "events_json":
            events_relpath = f"{folder_relpath}/{artifact.relative_path}"
            break

    aliases = build_default_aliases(
        platform=manifest.source.platform.value,
        kind=manifest.source.kind.value,
        source_id=manifest.source.source_id,
        folder_name=folder.name,
    )

    legacy_contract = manifest.legacy.legacy_contract if manifest.legacy is not None else None

    return MediaBundle(
        media_key=manifest.media_key,
        streamer_slug=manifest.streamer.slug,
        streamer_display_name=manifest.streamer.display_name,
        platform=manifest.source.platform.value,
        kind=manifest.source.kind.value,
        source_id=manifest.source.source_id,
        source_url=manifest.source.source_url,
        canonical_url=manifest.source.canonical_url,
        folder_relpath=folder_relpath,
        folder_name=folder.name,
        manifest_relpath=manifest_relpath,
        title=manifest.content.title,
        title_slug=manifest.naming.title_slug,
        description=manifest.content.description,
        language=manifest.content.language,
        published_at=manifest.timing.published_at,
        started_at=manifest.timing.started_at,
        ended_at=manifest.timing.ended_at,
        archived_at=manifest.timing.archived_at,
        folder_timestamp=manifest.naming.folder_timestamp,
        duration_seconds=manifest.timing.duration_seconds,
        visibility=manifest.status.visibility.value,
        ingest_status=manifest.status.ingest_status.value,
        has_chat=manifest.status.has_chat,
        has_hls=manifest.status.has_hls,
        main_thumbnail_relpath=main_thumbnail_relpath,
        primary_playback_relpath=primary_playback_relpath,
        chat_relpath=chat_relpath,
        events_relpath=events_relpath,
        record_origin=manifest.record_origin,
        is_legacy=manifest.record_origin != "native_v2",
        legacy_contract=legacy_contract,
        created_at=manifest.timing.archived_at,
        updated_at=manifest.timing.archived_at,
        tags=list(manifest.content.tags),
        artifacts=artifacts,
        aliases=aliases,
        chat_stats=None,
    )
