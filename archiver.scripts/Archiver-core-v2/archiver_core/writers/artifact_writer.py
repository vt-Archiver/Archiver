from __future__ import annotations

import hashlib
import mimetypes
from datetime import UTC, datetime
from pathlib import Path

from ..models import ArtifactInput, ArtifactRecord
from ..schema.shared import validate_relative_posix_path


def _sha256_for_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc_z_from_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def register_artifact(folder_path: str | Path, artifact_input: ArtifactInput) -> ArtifactRecord:
    validate_relative_posix_path(artifact_input.relative_path)
    base_folder = Path(folder_path)
    target = base_folder / Path(artifact_input.relative_path)

    byte_size = target.stat().st_size if target.exists() else None
    created_at = artifact_input.created_at
    if created_at is None and target.exists():
        created_at = _utc_z_from_timestamp(target.stat().st_mtime)

    sha256 = artifact_input.sha256
    if sha256 is None and artifact_input.compute_sha256 and target.is_file():
        sha256 = _sha256_for_file(target)

    mime_type = artifact_input.mime_type
    if mime_type is None and target.exists():
        mime_type = mimetypes.guess_type(target.name)[0]

    return ArtifactRecord(
        artifact_key=artifact_input.artifact_key,
        artifact_kind=artifact_input.artifact_kind,
        relative_path=artifact_input.relative_path,
        basename=target.name,
        mime_type=mime_type,
        byte_size=byte_size,
        sha256=sha256,
        width=artifact_input.width,
        height=artifact_input.height,
        duration_seconds=artifact_input.duration_seconds,
        sort_order=artifact_input.sort_order,
        created_at=created_at,
        role=artifact_input.role,
    )
