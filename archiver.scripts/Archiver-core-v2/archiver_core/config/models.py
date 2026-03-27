from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True, frozen=True)
class DependencyPaths:
    archiver_scripts_root: Path
    ffmpeg_dir: Path
    yt_dlp_path: Path


@dataclass(slots=True, frozen=True)
class StreamerContext:
    persons_root: Path
    streamer_slug: str
    streamer_dir_name: str
    streamer_root: Path
    person_dir: Path
    index_db_path: Path
    dependencies: DependencyPaths


def repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _default_persons_root() -> Path:
    env_root = os.getenv("PERSONS_ROOT")
    if env_root:
        return Path(env_root)
    return repo_root() / "persons"


def _dependency_paths() -> DependencyPaths:
    archiver_scripts_root = repo_root() / "archiver.scripts"
    return DependencyPaths(
        archiver_scripts_root=archiver_scripts_root,
        ffmpeg_dir=archiver_scripts_root / ".dependencies" / "ffmpeg",
        yt_dlp_path=archiver_scripts_root / ".dependencies" / "yt-dlp" / "yt-dlp.exe",
    )


def _resolve_streamer_dir(persons_root: Path, streamer_slug: str) -> Path:
    direct = persons_root / streamer_slug
    if direct.exists():
        return direct

    requested = streamer_slug.casefold()
    for child in persons_root.iterdir():
        if child.is_dir() and child.name.casefold() == requested:
            return child
    raise FileNotFoundError(f"Streamer root not found for {streamer_slug!r} under {persons_root}")


def resolve_streamer_context(
    streamer_slug: str,
    persons_root: str | Path | None = None,
    *,
    create_if_missing: bool = False,
) -> StreamerContext:
    root = Path(persons_root) if persons_root is not None else _default_persons_root()
    root = root.resolve()
    if create_if_missing:
        root.mkdir(parents=True, exist_ok=True)
        streamer_root = root / streamer_slug
        streamer_root.mkdir(parents=True, exist_ok=True)
    else:
        streamer_root = _resolve_streamer_dir(root, streamer_slug)
    canonical_slug = streamer_root.name.casefold()
    person_dir = streamer_root / "person"
    return StreamerContext(
        persons_root=root,
        streamer_slug=canonical_slug,
        streamer_dir_name=streamer_root.name,
        streamer_root=streamer_root,
        person_dir=person_dir,
        index_db_path=person_dir / "index.sqlite",
        dependencies=_dependency_paths(),
    )
