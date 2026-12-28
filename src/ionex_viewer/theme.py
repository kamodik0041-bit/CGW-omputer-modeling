"""Dark visual theme shared by the desktop widgets."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


_ASSETS = Path(__file__).resolve().parent / "assets"
BG = "#0A0F17"
CARD = "#111824"
CARD_BORDER = "#202C3F"
TEXT = "#E8EDF5"
MUTED = "#8796AA"
ACCENT = "#E15B50"
ACCENT_HOVER = "#F06A5E"
FIELD = "#0C141F"


STYLESHEET = f"""
* {{
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 10pt;
    color: {TEXT};
}}
QMainWindow, QWidget#Root {{
    background: {BG};
}}
QDialog, QMessageBox, QFileDialog {{
    background: #0F1622;
}}
QLabel#AppTitle {{
    font-size: 22pt;
    font-weight: 700;
    color: #F5F7FA;
}}
QLabel#AppSubtitle {{
    color: {MUTED};
    font-size: 9.5pt;
}}
QLabel#VersionBadge {{
    color: #9FB0C6;
    background: #111B2A;
    border: 1px solid #25344B;
    border-radius: 11px;
    padding: 4px 11px;
    font-size: 8.5pt;
}}
QFrame#Card {{
    background: {CARD};
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
}}
QPushButton#SectionHeader {{
    background: transparent;
    border: none;
    color: #B8C6D9;
    font-size: 9pt;
    font-weight: 700;
    letter-spacing: 0.7px;
    padding: 2px 2px;
    text-align: left;
}}
QPushButton#SectionHeader:hover {{
    color: #FFFFFF;
    background: transparent;
    border: none;
}}
QPushButton#SectionHeader:pressed {{
    background: transparent;
    border: none;
}}
QLabel#FieldLabel {{
    color: {MUTED};
    font-size: 9.5pt;
}}
QLabel#Muted {{
    color: {MUTED};
    font-size: 9pt;
}}
QLabel#FileSummary {{
    color: #B8C5D6;
    background: #0C131E;
    border: 1px solid #1B283A;
    border-radius: 8px;
    padding: 9px 11px;
    font-size: 9pt;
}}
QLabel#DownloadStatus {{
    color: #AAB9CD;
    font-size: 9pt;
}}
QLabel#DownloadStatus[level="ok"] {{
    color: #8FD3A9;
}}
QLabel#DownloadStatus[level="error"] {{
    color: #FF9389;
}}
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox {{
    background: {FIELD};
    color: {TEXT};
    border: 1px solid #28374D;
    border-radius: 7px;
    padding: 6px 9px;
    min-height: 20px;
    selection-background-color: #B93A45;
    selection-color: #FFFFFF;
}}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover, QDoubleSpinBox:hover {{
    border-color: #38506C;
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QDoubleSpinBox:focus {{
    border-color: #D66B60;
}}
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QDoubleSpinBox:disabled {{
    color: #5E6D81;
    background: #101823;
    border-color: #1D2A3C;
}}
QComboBox::drop-down, QDateEdit::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 24px;
    border: none;
    background: transparent;
}}
QComboBox QAbstractItemView {{
    background: #101B29;
    color: {TEXT};
    border: 1px solid #2D4059;
    selection-background-color: #243E5C;
    selection-color: #FFFFFF;
    outline: 0;
    padding: 3px;
}}
QPushButton {{
    background: #172334;
    color: #DCE6F2;
    border: 1px solid #293B53;
    border-radius: 7px;
    padding: 7px 13px;
    font-weight: 500;
}}
QPushButton:hover {{
    background: #203149;
    border-color: #3B526F;
}}
QPushButton:pressed {{
    background: #142030;
}}
QPushButton:disabled {{
    color: #58687C;
    background: #111A27;
    border-color: #1C2839;
}}
QPushButton#PrimaryButton {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: #FFFFFF;
    font-weight: 700;
    padding: 8px 17px;
}}
QPushButton#PrimaryButton:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#PrimaryButton:pressed {{
    background: #C74840;
}}
QPushButton#PrimaryButton:disabled {{
    background: #4A2C31;
    border-color: #4A2C31;
    color: #A58A8E;
}}
QPushButton#ModeButton {{
    background: #0D1521;
    border: 1px solid #253449;
    color: #9BACBF;
    border-radius: 7px;
    padding: 6px 14px;
    min-width: 48px;
}}
QPushButton#ModeButton:hover {{
    border-color: #3B536F;
    color: #E5EDF6;
}}
QPushButton#ModeButton:checked {{
    background: #263C57;
    border: 1px solid #E1796F;
    color: #FFFFFF;
    font-weight: 700;
}}
QPushButton#ModeButton:disabled {{
    background: #101823;
    border-color: #1B293B;
    color: #4F6075;
}}
QCheckBox {{
    color: #C3D0E0;
    spacing: 7px;
    font-size: 9.5pt;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #38506C;
    background: #0D1521;
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    image: url("{_ASSETS.as_posix()}/check.png");
}}
QCheckBox:disabled {{
    color: #53637A;
}}
QTableWidget {{
    background: #0C131E;
    alternate-background-color: #0E1723;
    color: #D9E3EF;
    border: 1px solid #1D2C40;
    border-radius: 8px;
    gridline-color: #1B293C;
    outline: 0;
    selection-background-color: #213D59;
    selection-color: #FFFFFF;
}}
QTableWidget::item {{
    padding: 5px 7px;
    border: none;
}}
QTableWidget::item:hover:!selected {{
    background: #132033;
}}
QHeaderView::section {{
    background: #121D2C;
    color: #91A4BC;
    border: none;
    border-bottom: 1px solid #24354B;
    padding: 7px 7px;
    font-size: 9pt;
    font-weight: 700;
}}
QTableCornerButton::section {{
    background: #121D2C;
    border: none;
}}
QProgressBar {{
    background: #0A111B;
    border: 1px solid #1E2D42;
    border-radius: 4px;
    min-height: 6px;
    max-height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 4px;
}}
QScrollBar:vertical {{
    border: none;
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #31435D;
    min-height: 28px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical:hover {{
    background: #455C7A;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    border: none;
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #31435D;
    min-width: 28px;
    border-radius: 3px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    width: 16px;
    background: transparent;
    border: none;
}}
QStatusBar {{
    background: #0B111B;
    color: {MUTED};
    border-top: 1px solid #192537;
    font-size: 9pt;
    padding-left: 10px;
}}
QStatusBar::item {{
    border: none;
}}
QToolTip {{
    background: #182538;
    color: #EAF1F9;
    border: 1px solid #3A506B;
    padding: 5px;
}}
QCalendarWidget QWidget {{
    background: #101A28;
    color: {TEXT};
    alternate-background-color: #101A28;
}}
QCalendarWidget QToolButton {{
    color: {TEXT};
    background: #152235;
    border: 1px solid #2B3E58;
    padding: 4px 9px;
    border-radius: 5px;
}}
QCalendarWidget QSpinBox {{
    background: #0C141F;
    color: {TEXT};
    border: 1px solid #2B3E58;
}}
QCalendarWidget QAbstractItemView {{
    background: #0E1723;
    color: #DCE6F2;
    selection-background-color: #C94B45;
    selection-color: #FFFFFF;
    outline: 0;
}}
QMenu {{
    background: #111B29;
    color: {TEXT};
    border: 1px solid #2E425C;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 22px 6px 10px;
    border-radius: 4px;
}}
QMenu::item:selected {{
    background: #243A54;
}}
"""


def make_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(FIELD))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(CARD))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor("#172334"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2A4A6C"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#182538"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#EAF1F9"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#5F7189"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#617187"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#617187"))
    return palette


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setPalette(make_palette())
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLESHEET)


def enable_dark_title_bar(window: object) -> None:
    """Ask DWM to use the dark caption on Windows 10 2004+/Windows 11."""

    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())  # type: ignore[attr-defined]
        enabled = ctypes.c_int(1)
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE, older builds
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
            )
            if result == 0:
                break
    except Exception:
        # The theme still works without the dark native caption.
        pass


def asset_path(name: str) -> Path:
    return Path(__file__).resolve().parent / "assets" / name
