from __future__ import annotations

import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "websites" / "Archiver-website-core-v2"))
sys.path.insert(0, str(ROOT / "archiver.scripts" / "Archiver-core-v2"))

from archiver_website_core import create_app


persons_root = os.getenv("PERSONS_ROOT")
app = create_app(Path(__file__).resolve().parent, persons_root=persons_root)


if __name__ == "__main__":
    host = os.getenv("ARCHIVER_HOST", "127.0.0.1")
    port = int(os.getenv("ARCHIVER_PORT", "5000"))
    debug = os.getenv("ARCHIVER_DEBUG", "false").strip().lower() in {"1", "true", "yes", "on"}
    app.run(host=host, port=port, debug=debug)
