"""Frozen-executable entry point; development entry is ``python -m ionex_viewer``."""

from __future__ import annotations

import multiprocessing

from ionex_viewer.app import main


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
