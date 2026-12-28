"""Locations used for friendly defaults; secrets are never stored here."""

from __future__ import annotations

import os
import sys
from pathlib import Path


TOKEN_FILENAMES = ("токен Earthdata.txt", "earthdata_token.txt", ".earthdata_token")


def _search_dirs() -> list[Path]:
    dirs: list[Path] = []
    executable = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        dirs.extend([executable.parent, *list(executable.parent.parents)[:3]])
    else:
        here = Path(__file__).resolve().parent
        dirs.extend([*list(here.parents)[:3]])
    cwd = Path.cwd().resolve()
    dirs.append(cwd)
    dirs.extend(list(cwd.parents)[:2] if not getattr(sys, "frozen", False) else [])
    seen: set[Path] = set()
    unique: list[Path] = []
    for directory in dirs:
        if directory not in seen:
            seen.add(directory)
            unique.append(directory)
    return unique


def find_token_file() -> str:
    """Find a user-placed token file without ever reading the secret itself."""

    explicit = os.environ.get("IONEX_EARTHDATA_TOKEN_FILE")
    if explicit and Path(explicit).is_file():
        return str(Path(explicit))
    for directory in _search_dirs():
        for name in TOKEN_FILENAMES:
            candidate = directory / name
            if candidate.is_file():
                return str(candidate.resolve())
    return ""


def default_download_dir() -> str:
    return str(Path.home() / "Downloads" / "IONEX")
