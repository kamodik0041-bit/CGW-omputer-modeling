"""Background workers keeping the GUI responsive during I/O."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from .downloader import (
    DownloadError,
    TokenError,
    download_date_range,
    make_session,
    read_token,
)
from .ionex import discover_files, inspect_file


class ScanThread(QThread):
    scan_progress = Signal(int, int, str)
    scan_done = Signal(object, object)
    scan_failed = Signal(str)

    def __init__(self, root: Path, parent: object | None = None) -> None:
        super().__init__(parent)
        self.root = Path(root)

    def run(self) -> None:
        try:
            paths = discover_files(self.root)
        except Exception as exc:
            self.scan_failed.emit(f"Не удалось просмотреть каталог: {exc}")
            return
        entries = []
        total = len(paths)
        for index, path in enumerate(paths):
            if self.isInterruptionRequested():
                return
            relative = str(path.relative_to(self.root))
            self.scan_progress.emit(index, total, relative)
            entries.append(inspect_file(path, relative))
        if not self.isInterruptionRequested():
            self.scan_done.emit(self.root, entries)


class DownloadThread(QThread):
    download_progress = Signal(int, int, str)
    download_done = Signal(object)
    token_failed = Signal(str)
    download_failed = Signal(str)

    def __init__(
        self,
        token_path: str,
        target_dir: Path,
        start: date,
        end: date,
        parent: object | None = None,
    ) -> None:
        super().__init__(parent)
        self.token_path = token_path
        self.target_dir = Path(target_dir)
        self.start_date = start
        self.end_date = end

    def run(self) -> None:
        session = None
        try:
            token = read_token(self.token_path)
            session = make_session(token)
            summary = download_date_range(
                self.start_date,
                self.end_date,
                self.target_dir,
                token,
                progress=lambda done, total, message: self.download_progress.emit(done, total, message),
                session=session,
            )
            self.download_done.emit(summary)
        except TokenError as exc:
            self.token_failed.emit(str(exc))
        except DownloadError as exc:
            self.download_failed.emit(str(exc))
        except Exception as exc:
            self.download_failed.emit(f"Непредвиденная ошибка загрузки: {type(exc).__name__}: {str(exc)[:220]}")
        finally:
            if session is not None:
                session.close()
