from __future__ import annotations

from pathlib import Path

from ..jsonio import write_json_atomic
from ..schema.manifest import ManifestV2


def write_manifest(folder_path: str | Path, manifest: ManifestV2 | dict) -> Path:
    target = Path(folder_path) / "manifest.json"
    model = manifest if isinstance(manifest, ManifestV2) else ManifestV2.model_validate(manifest)
    return write_json_atomic(target, model.model_dump(mode="json"))
