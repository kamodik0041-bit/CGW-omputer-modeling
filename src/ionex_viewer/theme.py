"""Dark red visual theme shared by the desktop widgets."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


_ASSETS = Path(__file__).resolve().parent / "assets"
BG = "#0E0709"
CARD = "#190C11"
CARD_BORDER = "#3A1D28"
TEXT = "#F4E8E9"
MUTED = "#BE9FA6"
ACCENT = "#C73043"
ACCENT_HOVER = "#DE4355"
FIELD = "#13090D"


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
    background: #170B10;
}}
QFrame#Card {{
    background: {CARD};
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
}}
QFrame#PlotCard {{
    background: {CARD};
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
}}
QFrame#TopBar {{
    background: #160A0F;
    border: 1px solid #321923;
    border-radius: 12px;
}}
QPushButton#ToolbarButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    color: #D4B5BC;
    font-size: 9.5pt;
    font-weight: 600;
    padding: 7px 13px;
}}
QPushButton#ToolbarButton:hover {{
    background: #2B141C;
    border-color: #522737;
    color: #FFF1F1;
}}
QPushButton#ToolbarButton:pressed {{
    background: #201017;
}}
QPushButton#ToolbarButton:checked {{
    background: #57202F;
    border-color: #C34A5B;
    color: #FFFFFF;
}}
QPushButton#ToolbarButton:disabled {{
    background: transparent;
    border-color: transparent;
    color: #6F555D;
}}
QPushButton#ToolbarAccent {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    border-radius: 7px;
    color: #FFFFFF;
    font-size: 9.5pt;
    font-weight: 700;
    padding: 7px 16px;
}}
QPushButton#ToolbarAccent:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#ToolbarAccent:pressed {{
    background: #A92739;
}}
QPushButton#ToolbarAccent:disabled {{
    background: #48202A;
    border-color: #48202A;
    color: #AE868E;
}}
QFrame#OverlayPanel {{
    background: #200F17;
    border: 1px solid #763447;
    border-radius: 12px;
}}
QLabel#OverlayTitle {{
    color: #FFF1F1;
    font-size: 11pt;
    font-weight: 700;
}}
QLabel#OverlayValue {{
    color: #FFE9E9;
    background: #170B11;
    border: 1px solid #452130;
    border-radius: 7px;
    padding: 8px 10px;
    font-size: 10.5pt;
    font-weight: 700;
}}
QPushButton#OverlayClose {{
    background: transparent;
    border: none;
    border-radius: 7px;
    color: #D4B5BC;
    font-size: 15pt;
    font-weight: 500;
    padding: 0;
}}
QPushButton#OverlayClose:hover {{
    background: #552032;
    border: none;
    color: #FFFFFF;
}}
QPushButton#SectionHeader {{
    background: transparent;
    border: none;
    color: #D9B7BE;
    font-size: 9pt;
    font-weight: 700;
    letter-spacing: 0.7px;
    padding: 2px 2px;
    text-align: left;
}}
QPushButton#SectionHeader:hover {{
    color: #FFF3F3;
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
    color: #A9878F;
    font-size: 9pt;
}}
QLabel#FileSummary {{
    color: #DDBFC5;
    background: #12090D;
    border: 1px solid #351923;
    border-radius: 8px;
    padding: 9px 11px;
    font-size: 9pt;
}}
QLabel#DownloadStatus {{
    color: #D4B4BB;
    font-size: 9pt;
}}
QLabel#DownloadStatus[level="ok"] {{
    color: #E8BC79;
}}
QLabel#DownloadStatus[level="error"] {{
    color: #FF9A90;
}}
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox {{
    background: {FIELD};
    color: #F5E9EA;
    border: 1px solid #4A2531;
    border-radius: 7px;
    padding: 6px 9px;
    min-height: 20px;
    selection-background-color: #8E2637;
    selection-color: #FFF7F7;
}}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover, QDoubleSpinBox:hover {{
    border-color: #7C3647;
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QDoubleSpinBox:focus {{
    border-color: #E05866;
}}
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QDoubleSpinBox:disabled {{
    color: #765B62;
    background: #1A0E12;
    border-color: #38202A;
}}
QComboBox::drop-down, QDateEdit::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 24px;
    border: none;
    background: transparent;
}}
QComboBox QAbstractItemView {{
    background: #200F16;
    color: {TEXT};
    border: 1px solid #682F40;
    selection-background-color: #6C2031;
    selection-color: #FFF7F7;
    outline: 0;
    padding: 3px;
}}
QPushButton {{
    background: #2B151C;
    color: #F0DADD;
    border: 1px solid #522735;
    border-radius: 7px;
    padding: 7px 13px;
    font-weight: 500;
}}
QPushButton:hover {{
    background: #3B1C26;
    border-color: #7A3748;
}}
QPushButton:pressed {{
    background: #241017;
}}
QPushButton:disabled {{
    color: #765C63;
    background: #241319;
    border-color: #39202A;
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
    background: #A92739;
}}
QPushButton#PrimaryButton:disabled {{
    background: #4B202A;
    border-color: #4B202A;
    color: #B48A92;
}}
QPushButton#ModeButton {{
    background: #170B10;
    border: 1px solid #4A2431;
    color: #CFAAB2;
    border-radius: 7px;
    padding: 6px 14px;
    min-width: 48px;
}}
QPushButton#ModeButton:hover {{
    border-color: #7C3849;
    color: #FFEFF0;
}}
QPushButton#ModeButton:checked {{
    background: #61202E;
    border: 1px solid #F07A82;
    color: #FFFFFF;
    font-weight: 700;
}}
QPushButton#ModeButton:disabled {{
    background: #1A0D11;
    border-color: #351E27;
    color: #705860;
}}
QCheckBox {{
    color: #E1C3C9;
    spacing: 7px;
    font-size: 9.5pt;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #7B3949;
    background: #180B0F;
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    image: url("{_ASSETS.as_posix()}/check.png");
}}
QCheckBox:disabled {{
    color: #765B62;
}}
QTableWidget {{
    background: #13090D;
    alternate-background-color: #1B0D13;
    color: #EED9DC;
    border: 1px solid #3A1B27;
    border-radius: 8px;
    gridline-color: #3C1C28;
    outline: 0;
    selection-background-color: #672031;
    selection-color: #FFF7F7;
}}
QTableWidget::item {{
    padding: 5px 7px;
    border: none;
}}
QTableWidget::item:hover:!selected {{
    background: #2A131B;
}}
QHeaderView::section {{
    background: #25121A;
    color: #D2B0B7;
    border: none;
    border-bottom: 1px solid #4B2230;
    padding: 7px 7px;
    font-size: 9pt;
    font-weight: 700;
}}
QTableCornerButton::section {{
    background: #25121A;
    border: none;
}}
QProgressBar {{
    background: #180B10;
    border: 1px solid #451F2C;
    border-radius: 4px;
    min-height: 6px;
    max-height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 4px;
}}
QSlider:horizontal {{
    height: 24px;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: #361923;
    border-radius: 2px;
    margin: 0 2px;
}}
QSlider::sub-page:horizontal {{
    background: #B72D40;
    border-radius: 2px;
}}
QSlider::add-page:horizontal {{
    background: #361923;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
    background: #F15A67;
    border: 1px solid #FFC0BC;
}}
QSlider::handle:horizontal:hover {{
    background: #FF7B84;
    border-color: #FFE0DD;
}}
QSlider::handle:horizontal:pressed {{
    background: #D43B4C;
}}
QSlider::sub-page:horizontal:disabled {{
    background: #4C2530;
}}
QSlider::add-page:horizontal:disabled {{
    background: #28151C;
}}
QSlider::handle:horizontal:disabled {{
    background: #63313D;
    border-color: #7C4953;
}}
QScrollBar:vertical {{
    border: none;
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #5B2B39;
    min-height: 28px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical:hover {{
    background: #844253;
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
    background: #5B2B39;
    min-width: 28px;
    border-radius: 3px;
}}
QScrollBar::handle:horizontal:hover {{
    background: #844253;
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
    background: #13090D;
    color: {MUTED};
    border-top: 1px solid #321923;
    font-size: 9pt;
    padding-left: 10px;
}}
QStatusBar::item {{
    border: none;
}}
QToolTip {{
    background: #2B131C;
    color: #FFF0F0;
    border: 1px solid #7B3849;
    padding: 5px;
}}
QCalendarWidget QWidget {{
    background: #1B0D13;
    color: {TEXT};
    alternate-background-color: #1B0D13;
}}
QCalendarWidget QToolButton {{
    color: {TEXT};
    background: #331722;
    border: 1px solid #642D3E;
    padding: 4px 9px;
    border-radius: 5px;
}}
QCalendarWidget QSpinBox {{
    background: {FIELD};
    color: {TEXT};
    border: 1px solid #642D3E;
}}
QCalendarWidget QAbstractItemView {{
    background: #1B0D13;
    color: #F0DEE0;
    selection-background-color: #A6293C;
    selection-color: #FFFFFF;
    outline: 0;
}}
QMenu {{
    background: #210F17;
    color: {TEXT};
    border: 1px solid #682F40;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 22px 6px 10px;
    border-radius: 4px;
}}
QMenu::item:selected {{
    background: #5B2231;
}}
"""


def make_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(FIELD))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(CARD))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor("#2B151C"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#6B2032"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#2B131C"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#FFF0F0"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#94737B"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#765C63"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#765C63"))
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
    return _ASSETS / name
