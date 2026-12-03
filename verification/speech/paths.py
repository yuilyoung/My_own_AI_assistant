"""Resolve the published project and source-media directories for the speech check."""

import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("CAST_QA_WORK", HERE.parent.parent)).resolve()


def repository():
    candidate = os.environ.get("CAST_QA_REPO")
    if candidate:
        root = Path(candidate).resolve()
        if (root / "scripts/verify_cast_films.py").is_file():
            return root
        raise FileNotFoundError(f"Invalid CAST_QA_REPO: {root}")
    for path in [Path.cwd(), *Path.cwd().parents]:
        if (path / "scripts/verify_cast_films.py").is_file():
            return path
    raise FileNotFoundError("Run from the application checkout or set CAST_QA_REPO.")
