"""
Archiver Environment Setup
===========================
Creates a Python virtual environment and installs all dependencies.
Run this once after cloning the repository.
"""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = REPO_ROOT / ".venv"
CORE_PKG = REPO_ROOT / "archiver.scripts" / "Archiver-core-v2"
WEB_PKG = REPO_ROOT / "websites" / "Archiver-website-core-v2"
FFMPEG_EXE = REPO_ROOT / "archiver.scripts" / ".dependencies" / "ffmpeg" / "ffmpeg.exe"
FFPROBE_EXE = REPO_ROOT / "archiver.scripts" / ".dependencies" / "ffmpeg" / "ffprobe.exe"
YTDLP_EXE = REPO_ROOT / "archiver.scripts" / ".dependencies" / "yt-dlp" / "yt-dlp.exe"


def banner(text):
    print(f"\n{'=' * 60}")
    print(f"  {text}")
    print(f"{'=' * 60}\n")


def run(cmd, **kwargs):
    print(f"  > {' '.join(str(c) for c in cmd)}")
    result = subprocess.run(cmd, **kwargs)
    if result.returncode != 0:
        print(f"\n  ERROR: Command failed with exit code {result.returncode}")
        sys.exit(1)
    return result


def report_external_tools():
    banner("External Tools")
    print("  This setup script installs Python packages only.")
    print("  Media ingest also expects Windows binaries at these paths:\n")

    required_tools = {
        "ffmpeg.exe": FFMPEG_EXE,
        "ffprobe.exe": FFPROBE_EXE,
        "yt-dlp.exe": YTDLP_EXE,
    }
    missing = []
    for label, path in required_tools.items():
        status = "FOUND" if path.is_file() else "MISSING"
        print(f"  [{status}] {label}: {path}")
        if status == "MISSING":
            missing.append(label)

    if missing:
        print("\n  WARNING: Ingest and media-processing commands will not work until")
        print("  those binaries are installed in archiver.scripts/.dependencies/.\n")
    else:
        print("\n  External ingest tools are present.\n")


def main():
    banner("Archiver Environment Setup")

    # Step 1: Create venv
    if VENV_DIR.exists():
        print(f"  Virtual environment already exists at {VENV_DIR}")
        print(f"  Delete it and re-run this script to start fresh.\n")
    else:
        print(f"  Creating virtual environment at {VENV_DIR} ...")
        run([sys.executable, "-m", "venv", str(VENV_DIR)])
        print("  Done.\n")

    # Determine pip/python paths
    if os.name == "nt":
        pip = str(VENV_DIR / "Scripts" / "pip.exe")
        python = str(VENV_DIR / "Scripts" / "python.exe")
    else:
        pip = str(VENV_DIR / "bin" / "pip")
        python = str(VENV_DIR / "bin" / "python")

    # Step 2: Upgrade pip
    print("  Upgrading pip ...")
    run([python, "-m", "pip", "install", "-U", "pip", "--quiet"])

    # Step 3: Install backend core
    banner("Installing Backend (archiver-core)")
    if not CORE_PKG.exists():
        print(f"  WARNING: {CORE_PKG} not found. Skipping backend install.")
    else:
        run([pip, "install", "-e", f"{CORE_PKG}[dev]", "--quiet"])
        print("  Backend installed.\n")

    # Step 4: Install website core
    banner("Installing Website (archiver-website-core)")
    if not WEB_PKG.exists():
        print(f"  WARNING: {WEB_PKG} not found. Skipping website install.")
    else:
        run([pip, "install", "-e", f"{WEB_PKG}[dev]", "--quiet"])
        print("  Website core installed.\n")

    # Step 5: Verify
    banner("Verification")
    try:
        run([python, "-c", "import archiver_core; print('  archiver_core:', archiver_core.__file__)"])
        run([python, "-c", "import archiver_website_core; print('  archiver_website_core:', archiver_website_core.__file__)"])
    except SystemExit:
        print("  WARNING: Some packages failed to import. Check the output above.")
        return

    report_external_tools()

    banner("Setup Complete!")
    print("  Next steps:")
    print(f"    1. Run 'new-site' to create a new streamer website")
    print(f"    2. Or run 'start' to launch an existing site")
    print()


if __name__ == "__main__":
    main()
