"""Small reusable widgets for the minimal dark interface."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class CollapsibleCard(QFrame):
    """A rounded card whose header toggles the visibility of its content."""

    toggled = Signal(bool)

    def __init__(self, title: str, parent: QWidget | None = None, expanded: bool = True) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._title = title
        self._count: int | None = None
        self._expanded = expanded

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 11, 16, 14)
        outer.setSpacing(6)

        self.header = QPushButton(self)
        self.header.setObjectName("SectionHeader")
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header.setAccessibleName(title)
        self.header.toggled.connect(self._on_toggled)
        outer.addWidget(self.header)

        self.content = QWidget(self)
        self.content.setObjectName("SectionBody")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 2, 0, 0)
        self.content_layout.setSpacing(9)
        outer.addWidget(self.content)

        self.content.setVisible(expanded)
        self._update_text()

    def _on_toggled(self, checked: bool) -> None:
        self._expanded = checked
        self.content.setVisible(checked)
        self._update_text()
        self.toggled.emit(checked)

    def _update_text(self) -> None:
        arrow = "▾" if self._expanded else "▸"
        count = "" if self._count is None else f"  ·  {self._count}"
        self.header.setText(f"{arrow}   {self._title.upper()}{count}")

    def set_title(self, title: str, count: int | None = None) -> None:
        self._title = title
        self._count = count
        self._update_text()

    def set_expanded(self, expanded: bool) -> None:
        self.header.setChecked(expanded)

    def is_expanded(self) -> bool:
        return self._expanded


class OverlayPanel(QFrame):
    """Floating panel shown over the graphs, anchored to a top-bar item."""

    closed = Signal()

    def __init__(self, title: str, width: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("OverlayPanel")
        self.setFixedWidth(width)
        self._title = title

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 16)
        outer.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("OverlayTitle")
        self.close_button = QPushButton("×")
        self.close_button.setObjectName("OverlayClose")
        self.close_button.setFixedSize(28, 28)
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setToolTip("Закрыть (Esc)")
        self.close_button.clicked.connect(self.closed.emit)
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.close_button)
        outer.addLayout(header)

        self.content = QWidget(self)
        self.content.setObjectName("OverlayContent")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(9)
        outer.addWidget(self.content)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        self.setGraphicsEffect(shadow)
        self.hide()

    def set_title(self, title: str) -> None:
        self._title = title
        self.title_label.setText(title)
