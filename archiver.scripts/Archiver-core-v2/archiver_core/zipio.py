from __future__ import annotations

import zipfile
from pathlib import Path, PurePosixPath


def safe_extract_zip(archive: zipfile.ZipFile, dest_dir: str | Path) -> None:
    root = Path(dest_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)

    for member in archive.infolist():
        name = member.filename
        if not name:
            continue
        if "\\" in name:
            raise ValueError(f"Unsafe zip member path (backslash): {name!r}")

        posix_path = PurePosixPath(name)
        if posix_path.is_absolute():
            raise ValueError(f"Unsafe zip member path (absolute): {name!r}")
        if any(part in {"", ".", ".."} for part in posix_path.parts):
            raise ValueError(f"Unsafe zip member path (dot segment): {name!r}")
        if posix_path.parts and ":" in posix_path.parts[0]:
            raise ValueError(f"Unsafe zip member path (drive prefix): {name!r}")

        target = (root / Path(*posix_path.parts)).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"Unsafe zip member path (traversal): {name!r}") from exc

        archive.extract(member, root)
