"""QApplication bootstrap and command-line options."""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from . import __version__
from .main_window import MainWindow
from .theme import apply_theme, asset_path


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CGW.IONEXViewer.1.0")
        except Exception:
            pass


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ionex-viewer",
        description="IONEX Viewer — карты TEC/RMS и временные ряды IONEX (UTC).",
    )
    parser.add_argument("--version", action="version", version=f"IONEX Viewer {__version__}")
    parser.add_argument("--data-dir", default=None, help="Каталог с IONEX-файлами для сканирования при запуске")
    parser.add_argument("--token-file", default=None, help="Путь к текстовому файлу с токеном Earthdata")
    parser.add_argument("--download-dir", default=None, help="Папка для сохранения IGS Final")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv if argv is not None else sys.argv[1:])
    _set_windows_app_id()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("IONEX Viewer")
    app.setApplicationDisplayName("IONEX Viewer")
    app.setOrganizationName("CGW")
    app.setApplicationVersion(__version__)
    icon = asset_path("ionex.ico")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    apply_theme(app)

    def report_exception(exc_type: type[BaseException], exc: BaseException, tb: object) -> None:
        details = "".join(traceback.format_exception(exc_type, exc, tb))  # type: ignore[arg-type]
        try:
            log_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "IONEXViewer"
            log_dir.mkdir(parents=True, exist_ok=True)
            with (log_dir / "error.log").open("a", encoding="utf-8") as handle:
                handle.write(f"\n[{datetime.now().isoformat(timespec='seconds')}]\n{details}\n")
        except OSError:
            pass
        QMessageBox.critical(
            None,
            "Непредвиденная ошибка IONEX Viewer",
            f"{exc_type.__name__}: {exc}\n\nПодробности записаны в error.log.",
        )

    sys.excepthook = report_exception
    window = MainWindow(
        data_dir=args.data_dir,
        token_file=args.token_file,
        download_dir=args.download_dir,
    )
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
