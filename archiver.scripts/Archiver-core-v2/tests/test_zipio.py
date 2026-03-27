from __future__ import annotations

import zipfile

import pytest

from archiver_core.zipio import safe_extract_zip


def test_safe_extract_zip_rejects_traversal(tmp_path) -> None:
    zip_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("../evil.txt", "x")

    with zipfile.ZipFile(zip_path, "r") as archive:
        with pytest.raises(ValueError):
            safe_extract_zip(archive, tmp_path / "out")


def test_safe_extract_zip_extracts_safe_paths(tmp_path) -> None:
    zip_path = tmp_path / "safe.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("nested/file.txt", "hello")

    out = tmp_path / "out"
    with zipfile.ZipFile(zip_path, "r") as archive:
        safe_extract_zip(archive, out)

    assert (out / "nested" / "file.txt").read_text(encoding="utf-8") == "hello"
