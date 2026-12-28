"""Small reusable widgets for the minimal dark interface."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QPushButton, QSizePolicy, QVBoxLayout, QWidget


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
