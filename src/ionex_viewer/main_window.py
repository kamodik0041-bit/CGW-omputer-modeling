"""Main window of the IONEX Viewer desktop application.

The main surface intentionally contains only the two charts (TEC and RMS).
All auxiliary functions live in popover panels attached to the top bar.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import QDate, QEvent, QPoint, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .config import default_download_dir, find_token_file
from .downloader import DownloadSummary
from .models import FileEntry, IonexDataset
from .plotting import (
    COLORS,
    PlotDataError,
    format_point,
    format_utc,
    render_maps,
    render_message,
    render_series,
    save_png,
)
from .series import (
    format_step,
    nearest_grid_indices,
    point_series,
    selected_value_range,
)
from .theme import asset_path, enable_dark_title_bar
from .widgets import OverlayPanel
from .workers import DownloadThread, ScanThread


_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_TOOLBAR_OVERLAYS = ("files", "download", "coordinates", "time", "view", "slider")


class MainWindow(QMainWindow):
    def __init__(
        self,
        data_dir: str | None = None,
        token_file: str | None = None,
        download_dir: str | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("IONEX Viewer")
        icon_file = asset_path("ionex.ico")
        if icon_file.exists():
            self.setWindowIcon(QIcon(str(icon_file)))
        self.setMinimumSize(1100, 620)
        self.resize(1320, 760)

        self._entries: list[FileEntry] = []
        self._active_row = -1
        self._mode = "map"
        self._updating = False
        self._refresh_pending = False
        self._plot_kind = "message"
        self._scan_thread: ScanThread | None = None
        self._download_thread: DownloadThread | None = None
        self._pending_scan = False
        self._dark_caption_applied = False
        self._overlays: dict[str, OverlayPanel] = {}
        self._overlay_buttons: dict[str, QPushButton] = {}
        self._active_overlay: str | None = None

        self._build_ui()
        self._slider_render_timer = QTimer(self)
        self._slider_render_timer.setSingleShot(True)
        self._slider_render_timer.setInterval(35)
        self._slider_render_timer.timeout.connect(self._schedule_refresh)
        self._set_defaults(data_dir, token_file, download_dir)
        self._render_initial_state()
        QTimer.singleShot(0, self._initial_actions)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self._root_widget = QWidget(self)
        self._root_widget.setObjectName("Root")
        self.setCentralWidget(self._root_widget)
        layout = QVBoxLayout(self._root_widget)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        layout.addWidget(self._build_toolbar())
        layout.addWidget(self._build_plot_surface(), 1)
        self._build_overlays()

        # Application feedback remains available programmatically but no
        # persistent status strip distracts from the charts on the main screen.
        self._status = self.statusBar()
        self._status.hide()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _toolbar_button(
        self,
        parent: QWidget,
        text: str,
        tooltip: str,
        overlay: str | None = None,
        *,
        accent: bool = False,
    ) -> QPushButton:
        button = QPushButton(text, parent)
        button.setObjectName("ToolbarAccent" if accent else "ToolbarButton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        if overlay is not None:
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, name=overlay: self._toggle_overlay(name))
            self._overlay_buttons[overlay] = button
        return button

    def _build_toolbar(self) -> QFrame:
        self.toolbar = QFrame()
        self.toolbar.setObjectName("TopBar")
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(8, 6, 8, 6)
        bar.setSpacing(2)

        self.files_button = self._toolbar_button(
            self.toolbar, "Файлы", "Просмотр найденных файлов IONEX", "files"
        )
        self.download_button_top = self._toolbar_button(
            self.toolbar, "Загрузка", "Загрузка IGS Final с NASA CDDIS", "download"
        )
        bar.addWidget(self.files_button)
        bar.addWidget(self.download_button_top)
        bar.addStretch(1)

        self.coordinates_button = self._toolbar_button(
            self.toolbar, "Координаты", "Широта и долгота выбранной точки", "coordinates"
        )
        self.time_button = self._toolbar_button(
            self.toolbar, "Время", "Точный выбор эпохи UTC из списка", "time"
        )
        self.view_button = self._toolbar_button(
            self.toolbar, "Вид: карта", "Выбор между картой и временным рядом", "view"
        )
        self.slider_button = self._toolbar_button(
            self.toolbar, "Ползунок", "Ползунок выбора эпохи UTC", "slider"
        )
        self.save_button = self._toolbar_button(
            self.toolbar,
            "PNG",
            "Сохранить текущие графики TEC и RMS в PNG",
            accent=True,
        )
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self._save_png)
        for button in (
            self.coordinates_button,
            self.time_button,
            self.view_button,
            self.slider_button,
            self.save_button,
        ):
            bar.addWidget(button)
        return self.toolbar

    def _build_plot_surface(self) -> QFrame:
        card = QFrame()
        card.setObjectName("PlotCard")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(0)
        self.figure = Figure(figsize=(9, 4.5), dpi=100, facecolor=COLORS["figure"])
        self.figure.set_layout_engine("constrained")
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.canvas.setStyleSheet("background: transparent;")
        self.canvas.setToolTip("Левый клик по карте выбирает ближайший узел сетки")
        self.canvas.mpl_connect("button_press_event", self._on_map_click)
        outer.addWidget(self.canvas, 1)
        return card

    def _build_overlays(self) -> None:
        self._build_files_panel()
        self._build_download_panel()
        self._build_coordinates_panel()
        self._build_time_panel()
        self._build_slider_panel()
        self._build_view_panel()

    def _register_overlay(self, name: str, panel: OverlayPanel) -> None:
        self._overlays[name] = panel
        panel.closed.connect(self._close_overlay)

    def _build_files_panel(self) -> None:
        panel = OverlayPanel("Просмотр найденных файлов", 570, self._root_widget)
        self._register_overlay("files", panel)
        self.files_panel = panel
        content = panel.content_layout

        self.data_dir_edit = QLineEdit()
        self.data_dir_edit.setPlaceholderText("Выберите папку с файлами IONEX")
        self.data_dir_edit.setClearButtonEnabled(True)
        self.data_dir_edit.returnPressed.connect(self._start_scan)
        content.addWidget(self.data_dir_edit)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.browse_dir_button = QPushButton("Обзор…")
        self.browse_dir_button.clicked.connect(self._browse_data_dir)
        self.scan_button = QPushButton("Сканировать")
        self.scan_button.setObjectName("PrimaryButton")
        self.scan_button.clicked.connect(self._start_scan)
        row.addWidget(self.browse_dir_button)
        row.addWidget(self.scan_button)
        content.addLayout(row)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Файл", "TEC", "RMS", "Статус"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(29)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.table.setFixedHeight(184)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.currentCellChanged.connect(self._on_current_changed)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self._close_overlay())
        content.addWidget(self.table)

        self.summary_label = QLabel("Выберите каталог с файлами IONEX и нажмите «Сканировать».")
        self.summary_label.setObjectName("FileSummary")
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.summary_label)

        hint = QLabel("Ctrl / Shift + клик — несколько файлов для общего временного ряда. Двойной клик по строке закроет панель.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        content.addWidget(hint)

    def _build_download_panel(self) -> None:
        panel = OverlayPanel("Загрузка IGS Final · NASA CDDIS", 700, self._root_widget)
        self._register_overlay("download", panel)
        self.download_panel = panel
        content = panel.content_layout

        token_row = QHBoxLayout()
        token_row.setSpacing(8)
        token_label = QLabel("Токен Earthdata")
        token_label.setObjectName("FieldLabel")
        token_label.setFixedWidth(124)
        self.token_edit = QLineEdit()
        self.token_edit.setPlaceholderText("Путь к файлу с токеном (не содержимое токена)")
        self.token_edit.setToolTip("Приложение читает токен из указанного файла; токен не записывается в настройки и журналы.")
        self.token_browse_button = QPushButton("Выбрать…")
        self.token_browse_button.clicked.connect(self._browse_token_file)
        token_row.addWidget(token_label)
        token_row.addWidget(self.token_edit, 1)
        token_row.addWidget(self.token_browse_button)
        content.addLayout(token_row)

        out_row = QHBoxLayout()
        out_row.setSpacing(8)
        out_label = QLabel("Папка загрузки")
        out_label.setObjectName("FieldLabel")
        out_label.setFixedWidth(124)
        self.download_dir_edit = QLineEdit()
        self.download_dir_edit.setPlaceholderText("Куда сохранять файлы IGS Final")
        self.download_browse_button = QPushButton("Выбрать…")
        self.download_browse_button.clicked.connect(self._browse_download_dir)
        out_row.addWidget(out_label)
        out_row.addWidget(self.download_dir_edit, 1)
        out_row.addWidget(self.download_browse_button)
        content.addLayout(out_row)

        date_row = QHBoxLayout()
        date_row.setSpacing(8)
        date_label = QLabel("Даты UTC")
        date_label.setObjectName("FieldLabel")
        date_label.setFixedWidth(124)
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("dd.MM.yyyy")
        self.start_date_edit.setFixedWidth(126)
        self.start_date_edit.setToolTip("Начальная дата диапазона (включительно), UTC")
        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("dd.MM.yyyy")
        self.end_date_edit.setFixedWidth(126)
        self.end_date_edit.setToolTip("Конечная дата диапазона (включительно), UTC")
        self.download_button = QPushButton("Скачать IGS Final")
        self.download_button.setObjectName("PrimaryButton")
        self.download_button.clicked.connect(self._start_download)
        date_row.addWidget(date_label)
        date_row.addWidget(self.start_date_edit)
        date_row.addWidget(QLabel("—"))
        date_row.addWidget(self.end_date_edit)
        date_row.addSpacing(8)
        date_row.addWidget(self.download_button)
        date_row.addStretch(1)
        content.addLayout(date_row)

        self.download_progress = QProgressBar()
        self.download_progress.setTextVisible(False)
        self.download_progress.hide()
        content.addWidget(self.download_progress)
        self.download_status = QLabel("")
        self.download_status.setObjectName("DownloadStatus")
        self.download_status.setWordWrap(True)
        self.download_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.download_status)
        self._set_download_status(
            "IGS Final · шаг 2 часа · один файл на сутки UTC · вход по личному токену Earthdata", "normal"
        )

    def _build_coordinates_panel(self) -> None:
        panel = OverlayPanel("Координаты точки", 390, self._root_widget)
        self._register_overlay("coordinates", panel)
        self.coordinates_panel = panel
        content = panel.content_layout
        intro = QLabel("Значения TEC и RMS берутся в ближайшем узле сетки IONEX.")
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        content.addWidget(intro)

        row = QHBoxLayout()
        row.setSpacing(7)
        lat_label = QLabel("Широта")
        lat_label.setObjectName("FieldLabel")
        row.addWidget(lat_label)
        self.lat_spin = QDoubleSpinBox()
        self.lat_spin.setRange(-90.0, 90.0)
        self.lat_spin.setDecimals(2)
        self.lat_spin.setSingleStep(1.0)
        self.lat_spin.setSuffix("°")
        self.lat_spin.setValue(55.0)
        self.lat_spin.setKeyboardTracking(False)
        self.lat_spin.setFixedWidth(108)
        self.lat_spin.setToolTip("Широта точки; берётся ближайший узел сетки IONEX")
        self.lat_spin.valueChanged.connect(self._schedule_refresh)
        row.addWidget(self.lat_spin)
        lon_label = QLabel("Долгота")
        lon_label.setObjectName("FieldLabel")
        row.addWidget(lon_label)
        self.lon_spin = QDoubleSpinBox()
        self.lon_spin.setRange(-180.0, 180.0)
        self.lon_spin.setDecimals(2)
        self.lon_spin.setSingleStep(1.0)
        self.lon_spin.setSuffix("°")
        self.lon_spin.setValue(35.0)
        self.lon_spin.setKeyboardTracking(False)
        self.lon_spin.setFixedWidth(116)
        self.lon_spin.setToolTip("Долгота точки; берётся ближайший узел сетки IONEX")
        self.lon_spin.valueChanged.connect(self._schedule_refresh)
        row.addWidget(self.lon_spin)
        row.addStretch(1)
        content.addLayout(row)

        self.click_hint = QLabel("Левый клик по карте также выбирает ближайший узел и обновляет поля.")
        self.click_hint.setObjectName("Muted")
        self.click_hint.setWordWrap(True)
        content.addWidget(self.click_hint)

    def _build_time_panel(self) -> None:
        panel = OverlayPanel("Точный выбор времени UTC", 440, self._root_widget)
        self._register_overlay("time", panel)
        self.time_panel = panel
        content = panel.content_layout
        intro = QLabel("Эпохи активного файла. Время указано в UTC без интерполяции.")
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        content.addWidget(intro)
        self.time_combo = QComboBox()
        self.time_combo.setMinimumWidth(320)
        self.time_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.time_combo.setToolTip("Точный выбор эпохи из имеющихся в файле (UTC)")
        self.time_combo.currentIndexChanged.connect(self._on_epoch_combo_changed)
        content.addWidget(self.time_combo)

    def _build_slider_panel(self) -> None:
        panel = OverlayPanel("Ползунок выбора времени", 620, self._root_widget)
        self._register_overlay("slider", panel)
        self.slider_panel = panel
        content = panel.content_layout
        intro = QLabel("Перетаскивайте по реально присутствующим в файле эпохам UTC.")
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        content.addWidget(intro)
        self.time_slider = QSlider(Qt.Orientation.Horizontal)
        self.time_slider.setRange(0, 0)
        self.time_slider.setSingleStep(1)
        self.time_slider.setPageStep(1)
        self.time_slider.setEnabled(False)
        self.time_slider.setMinimumHeight(28)
        self.time_slider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.time_slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.time_slider.setToolTip("Перетащите ползунок, чтобы выбрать другую эпоху UTC")
        self.time_slider.setAccessibleName("Ползунок времени UTC")
        self.time_slider.valueChanged.connect(self._on_time_slider_changed)
        content.addWidget(self.time_slider)
        self.slider_epoch_label = QLabel("Нет доступных эпох")
        self.slider_epoch_label.setObjectName("OverlayValue")
        self.slider_epoch_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(self.slider_epoch_label)

    def _build_view_panel(self) -> None:
        panel = OverlayPanel("Выбор вида графика", 460, self._root_widget)
        self._register_overlay("view", panel)
        self.view_panel = panel
        content = panel.content_layout

        self.map_button = QPushButton("Карта")
        self.series_button = QPushButton("Временной ряд")
        for button in (self.map_button, self.series_button):
            button.setObjectName("ModeButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(34)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_group.addButton(self.map_button, 0)
        self.mode_group.addButton(self.series_button, 1)
        self.map_button.setChecked(True)
        self.map_button.clicked.connect(lambda: self._set_mode("map"))
        self.series_button.clicked.connect(lambda: self._set_mode("series"))
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.map_button, 1)
        buttons.addWidget(self.series_button, 1)
        content.addLayout(buttons)

        map_text = QLabel("Карта — одновременные снимки TEC и RMS на выбранную эпоху UTC.")
        map_text.setObjectName("Muted")
        map_text.setWordWrap(True)
        content.addWidget(map_text)
        series_text = QLabel("Временной ряд — одновременные графики TEC и RMS в выбранной точке.")
        series_text.setObjectName("Muted")
        series_text.setWordWrap(True)
        content.addWidget(series_text)
        self.band_check = QCheckBox("Показывать полосу TEC ± RMS")
        self.band_check.setToolTip("Дополнительно показать на графике TEC полосу TEC ± RMS")
        self.band_check.setEnabled(False)
        self.band_check.toggled.connect(self._schedule_refresh)
        content.addWidget(self.band_check)

    def _set_defaults(
        self, data_dir: str | None, token_file: str | None, download_dir: str | None
    ) -> None:
        self.data_dir_edit.setText(data_dir or "")
        self.token_edit.setText(token_file if token_file is not None else find_token_file())
        self.download_dir_edit.setText(download_dir or default_download_dir())
        yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
        for edit in (self.start_date_edit, self.end_date_edit):
            edit.setDate(QDate(yesterday.year, yesterday.month, yesterday.day))
            edit.setMinimumDate(QDate(1998, 1, 1))
            edit.setMaximumDate(QDate.currentDate().addYears(1))

    def _render_initial_state(self) -> None:
        render_message(
            self.figure,
            "Нет открытых данных",
            "Откройте «Файлы» в верхней строке, выберите каталог с IONEX и нажмите «Сканировать».\n"
            "На главном экране одновременно отображаются TEC и RMS.",
        )
        self.canvas.draw_idle()
        self._plot_kind = "message"
        self.save_button.setEnabled(False)
        self.time_combo.setEnabled(False)
        self.time_slider.setEnabled(False)
        self.canvas.setCursor(Qt.CursorShape.ArrowCursor)

    def _initial_actions(self) -> None:
        if not self._dark_caption_applied:
            enable_dark_title_bar(self)
            self._dark_caption_applied = True
        if self.data_dir_edit.text().strip():
            self._start_scan()

    def showEvent(self, event: object) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)  # type: ignore[arg-type]
        if not self._dark_caption_applied:
            enable_dark_title_bar(self)
            self._dark_caption_applied = True

    # ------------------------------------------------------------- overlays
    def _toggle_overlay(self, name: str) -> None:
        if self._active_overlay == name:
            self._close_overlay()
        else:
            self._open_overlay(name)

    def _open_overlay(self, name: str) -> None:
        if name not in self._overlays:
            return
        if self._active_overlay is not None:
            self._overlays[self._active_overlay].hide()
            old_button = self._overlay_buttons.get(self._active_overlay)
            if old_button is not None:
                old_button.setChecked(False)
        panel = self._overlays[name]
        self._active_overlay = name
        button = self._overlay_buttons.get(name)
        if button is not None:
            button.setChecked(True)
        panel.adjustSize()
        panel.show()
        panel.raise_()
        self._position_active_overlay()

    def _position_active_overlay(self) -> None:
        if self._active_overlay is None:
            return
        panel = self._overlays[self._active_overlay]
        button = self._overlay_buttons.get(self._active_overlay)
        if button is None:
            return
        anchor = button.mapTo(self._root_widget, QPoint(0, 0))
        margin = 10
        max_x = max(margin, self._root_widget.width() - panel.width() - margin)
        x = max(margin, min(anchor.x(), max_x))
        y = anchor.y() + button.height() + 8
        max_y = max(margin, self._root_widget.height() - panel.height() - margin)
        y = max(margin, min(y, max_y))
        panel.move(x, y)

    def _close_overlay(self) -> None:
        if self._active_overlay is None:
            return
        name = self._active_overlay
        self._active_overlay = None
        self._overlays[name].hide()
        button = self._overlay_buttons.get(name)
        if button is not None:
            button.setChecked(False)

    def eventFilter(self, watched: object, event: QEvent) -> bool:  # noqa: N802 - Qt naming
        if self._active_overlay is not None:
            if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self._close_overlay()
                return True
            if event.type() == QEvent.Type.MouseButtonPress:
                widget = QApplication.widgetAt(event.globalPosition().toPoint())
                if widget is not None:
                    panel = self._overlays[self._active_overlay]
                    inside_panel = panel.isAncestorOf(widget) or widget is panel
                    inside_toolbar = self.toolbar.isAncestorOf(widget) or widget is self.toolbar
                    if inside_panel or inside_toolbar:
                        return False
                self._close_overlay()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event: object) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)  # type: ignore[arg-type]
        if self._active_overlay is not None:
            QTimer.singleShot(0, self._position_active_overlay)

    # ------------------------------------------------------------- scanning
    def _browse_data_dir(self) -> None:
        current = self.data_dir_edit.text().strip()
        start = current if current and Path(current).is_dir() else str(Path.home())
        directory = QFileDialog.getExistingDirectory(self, "Каталог с файлами IONEX", start)
        if directory:
            self.data_dir_edit.setText(directory)
            self._start_scan()

    def _start_scan(self) -> None:
        if self._scan_thread is not None and self._scan_thread.isRunning():
            self._pending_scan = True
            return
        raw = self.data_dir_edit.text().strip().strip('"')
        if not raw:
            QMessageBox.information(self, "Каталог не выбран", "Укажите каталог с файлами IONEX.")
            return
        root = Path(raw).expanduser()
        if not root.is_dir():
            QMessageBox.warning(self, "Каталог недоступен", f"Каталог не найден:\n{root}")
            return
        self.data_dir_edit.setText(str(root))
        self._entries = []
        self._active_row = -1
        self._populate_table([])
        self.files_panel.set_title("Просмотр найденных файлов")
        self.summary_label.setText(f"Сканирование каталога…\n{root}")
        self.scan_button.setEnabled(False)
        self.browse_dir_button.setEnabled(False)
        self.statusBar().showMessage("Поиск файлов IONEX…")
        thread = ScanThread(root, self)
        thread.scan_progress.connect(self._on_scan_progress)
        thread.scan_done.connect(self._on_scan_done)
        thread.scan_failed.connect(self._on_scan_failed)
        thread.finished.connect(self._on_scan_thread_finished)
        self._scan_thread = thread
        thread.start()

    def _on_scan_progress(self, done: int, total: int, relative: str) -> None:
        if total:
            self.statusBar().showMessage(f"Проверка IONEX: {done + 1} из {total}  ·  {relative}")
        else:
            self.statusBar().showMessage("В каталоге не найдено файлов-кандидатов IONEX.")

    def _on_scan_done(self, root: Path, entries: list[FileEntry]) -> None:
        self._scan_thread = None
        self.scan_button.setEnabled(True)
        self.browse_dir_button.setEnabled(True)
        self._entries = entries
        self.files_panel.set_title(f"Просмотр найденных файлов · {len(entries)}")
        self._populate_table(entries)
        valid = sum(entry.ok for entry in entries)
        errors = len(entries) - valid
        if entries:
            self.statusBar().showMessage(
                f"Проверено файлов: {len(entries)}  ·  пригодных: {valid}  ·  с ошибками: {errors}"
            )
        else:
            self.statusBar().showMessage("Файлы IONEX в выбранном каталоге не найдены.")

        if entries:
            row = next((i for i, entry in enumerate(entries) if entry.ok), 0)
            self._select_row(row)
        else:
            self._active_row = -1
            self._populate_epochs()
            self.summary_label.setText(
                "Файлы IONEX не найдены.\n"
                "Поддерживаются распакованные IONEX, .Z и .gz с именами IGS/UPC/COD и другими именами IONEX-файлов."
            )
            render_message(
                self.figure,
                "Файлы IONEX не найдены",
                "Выберите каталог, в котором есть распакованные файлы IONEX или архивы .Z / .gz.",
            )
            self.canvas.draw_idle()
            self._plot_kind = "message"
            self.save_button.setEnabled(False)
            self.canvas.setCursor(Qt.CursorShape.ArrowCursor)

    def _on_scan_failed(self, message: str) -> None:
        self._scan_thread = None
        self.scan_button.setEnabled(True)
        self.browse_dir_button.setEnabled(True)
        self.summary_label.setText(message)
        self.statusBar().showMessage("Ошибка сканирования каталога")
        QMessageBox.warning(self, "Ошибка сканирования", message)

    def _on_scan_thread_finished(self) -> None:
        sender = self.sender()
        if self._scan_thread is sender:
            self._scan_thread = None
            self.scan_button.setEnabled(True)
            self.browse_dir_button.setEnabled(True)
        if self._pending_scan:
            self._pending_scan = False
            QTimer.singleShot(0, self._start_scan)

    def _populate_table(self, entries: list[FileEntry]) -> None:
        self._updating = True
        try:
            self.table.clearSelection()
            self.table.setRowCount(len(entries))
            muted = QBrush(QColor("#9D7D83"))
            bad_status = QBrush(QColor("#FF9A90"))
            good_status = QBrush(QColor("#E8BC79"))
            for row, entry in enumerate(entries):
                dataset = entry.dataset
                file_item = QTableWidgetItem(entry.relative_path)
                file_item.setToolTip(str(entry.path))
                self.table.setItem(row, 0, file_item)
                tec_item = QTableWidgetItem(str(dataset.tec_maps) if dataset else "—")
                rms_item = QTableWidgetItem(str(dataset.rms_maps) if dataset else "—")
                for item in (tec_item, rms_item):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 1, tec_item)
                self.table.setItem(row, 2, rms_item)
                status_item = QTableWidgetItem(entry.status)
                status_item.setToolTip(entry.error or self._file_summary(dataset))
                if entry.ok:
                    status_item.setForeground(good_status)
                else:
                    status_item.setForeground(bad_status)
                    file_item.setForeground(muted)
                    tec_item.setForeground(muted)
                    rms_item.setForeground(muted)
                    status_item.setToolTip(entry.error or entry.status)
                self.table.setItem(row, 3, status_item)
        finally:
            self._updating = False

    def _select_row(self, row: int) -> None:
        self._updating = True
        try:
            self.table.setCurrentCell(row, 0)
            self.table.selectRow(row)
            self.table.scrollToItem(self.table.item(row, 0))
        finally:
            self._updating = False
        self._active_row = row
        self._populate_epochs()
        self._update_summary()
        self._schedule_refresh()

    def _populate_epochs(self) -> None:
        entry = self._active_entry()
        self.time_combo.blockSignals(True)
        self.time_slider.blockSignals(True)
        try:
            self.time_combo.clear()
            self.time_slider.setRange(0, 0)
            self.time_slider.setValue(0)
            if entry is not None and entry.ok and entry.dataset is not None:
                for moment in entry.dataset.times:
                    self.time_combo.addItem(format_utc(moment))
                count = len(entry.dataset.times)
                self.time_slider.setRange(0, max(0, count - 1))
                self.time_slider.setPageStep(max(1, count // 5))
                self.time_slider.setValue(0)
                self.time_combo.setCurrentIndex(0)
                self.time_combo.setEnabled(self._mode == "map" and count > 0)
                self.time_slider.setEnabled(self._mode == "map" and count > 1)
            else:
                self.time_combo.setEnabled(False)
                self.time_slider.setEnabled(False)
            self.slider_epoch_label.setText(self.time_combo.currentText() or "Нет доступных эпох")
        finally:
            self.time_combo.blockSignals(False)
            self.time_slider.blockSignals(False)

    def _on_epoch_combo_changed(self, index: int) -> None:
        if index < 0:
            return
        if self.time_slider.value() != index:
            self.time_slider.blockSignals(True)
            self.time_slider.setValue(index)
            self.time_slider.blockSignals(False)
        self.slider_epoch_label.setText(self.time_combo.currentText())
        self._schedule_refresh()

    def _on_time_slider_changed(self, index: int) -> None:
        if index != self.time_combo.currentIndex():
            self.time_combo.blockSignals(True)
            self.time_combo.setCurrentIndex(index)
            self.time_combo.blockSignals(False)
        self.slider_epoch_label.setText(self.time_combo.currentText())
        self._slider_render_timer.start()

    def _active_entry(self) -> FileEntry | None:
        if 0 <= self._active_row < len(self._entries):
            return self._entries[self._active_row]
        return None

    # --------------------------------------------------------- row selection
    def _on_current_changed(
        self, current_row: int, _current_col: int, _previous_row: int, _previous_col: int
    ) -> None:
        if self._updating:
            return
        if current_row != self._active_row:
            self._active_row = current_row
            self._populate_epochs()
            self._update_summary()
        self._schedule_refresh()

    def _on_selection_changed(self) -> None:
        if not self._updating:
            self._schedule_refresh()

    def _selected_rows(self) -> list[int]:
        model = self.table.selectionModel()
        if model is None:
            return []
        return sorted({index.row() for index in model.selectedRows(0)})

    def _selected_datasets(self) -> list[IonexDataset]:
        datasets: list[IonexDataset] = []
        for row in self._selected_rows():
            if 0 <= row < len(self._entries) and self._entries[row].ok:
                dataset = self._entries[row].dataset
                if dataset is not None:
                    datasets.append(dataset)
        return datasets

    def _update_summary(self) -> None:
        entry = self._active_entry()
        if entry is None:
            self.summary_label.setText("Файл не выбран.")
        elif not entry.ok or entry.dataset is None:
            self.summary_label.setText(f"{entry.relative_path}\n{entry.error or 'Файл не может быть открыт.'}")
        else:
            self.summary_label.setText(self._file_summary(entry.dataset))

    def _file_summary(self, dataset: IonexDataset | None) -> str:
        if dataset is None:
            return ""
        lines = [
            dataset.relative_path,
            f"Период: {dataset.times[0]:%d.%m.%Y %H:%M} — {dataset.times[-1]:%d.%m.%Y %H:%M} UTC",
            f"Карт: {dataset.epoch_count}  ·  шаг: {format_step(dataset.interval_seconds)}  ·  сетка: {dataset.lat_count}×{dataset.lon_count}  ·  h: {dataset.height_km:g} км  ·  10{str(dataset.exponent).translate(_SUPERSCRIPT)}",
        ]
        tec = dataset.tec_range
        if tec is not None:
            lines.append(f"TEC: {tec[0]:.2f}…{tec[1]:.2f} TECU  ·  пропусков: {dataset.tec_missing}")
        if dataset.has_rms and dataset.rms_range is not None:
            rms = dataset.rms_range
            lines.append(f"RMS: {rms[0]:.2f}…{rms[1]:.2f} TECU  ·  пропусков: {dataset.rms_missing}")
        else:
            lines.append("RMS: отсутствует в файле")
        return "\n".join(lines)

    # --------------------------------------------------------------- plotting
    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self.map_button.setChecked(mode == "map")
        self.series_button.setChecked(mode == "series")
        self.view_button.setText("Вид: карта" if mode == "map" else "Вид: ряд")
        count = self.time_combo.count()
        self.time_combo.setEnabled(mode == "map" and count > 0)
        self.time_slider.setEnabled(mode == "map" and count > 1)
        self._schedule_refresh()

    def _on_map_click(self, event: object) -> None:
        """Choose the grid node nearest to a left click on either global map."""

        if self._mode != "map" or self._plot_kind != "map":
            return
        if getattr(event, "button", None) != 1:
            return
        # Both heatmaps are valid targets. Colour-bar axes are not.
        if getattr(event, "inaxes", None) not in list(self.figure.axes):
            return
        in_map_axis = any(getattr(axis, "images", []) for axis in self.figure.axes if axis is event.inaxes)
        if not in_map_axis:
            return
        lon = getattr(event, "xdata", None)
        lat = getattr(event, "ydata", None)
        if lon is None or lat is None or not np.isfinite(lon) or not np.isfinite(lat):
            return
        entry = self._active_entry()
        if entry is None or not entry.ok or entry.dataset is None:
            return
        dataset = entry.dataset
        ilat, ilon = nearest_grid_indices(dataset, float(lat), float(lon))
        node_lat = float(dataset.lats[ilat])
        node_lon = float(dataset.lons[ilon])
        self.lat_spin.blockSignals(True)
        self.lon_spin.blockSignals(True)
        try:
            self.lat_spin.setValue(node_lat)
            self.lon_spin.setValue(node_lon)
        finally:
            self.lat_spin.blockSignals(False)
            self.lon_spin.blockSignals(False)
        message = f"Точка: {format_point(node_lat, node_lon)}  ·  выбран ближайший узел сетки"
        self.statusBar().showMessage(message, 7000)
        self._schedule_refresh()

    def _schedule_refresh(self) -> None:
        if self._refresh_pending:
            return
        self._refresh_pending = True
        QTimer.singleShot(0, self._run_scheduled_refresh)

    def _run_scheduled_refresh(self) -> None:
        self._refresh_pending = False
        self._refresh_plot()

    def _refresh_plot(self) -> None:
        entry = self._active_entry()
        datasets = self._selected_datasets()
        self.save_button.setEnabled(False)
        self.band_check.setEnabled(False)

        if self._mode == "map":
            if entry is None:
                render_message(self.figure, "Нет выбранного файла", "Откройте «Файлы» и выберите строку в списке.")
                self._plot_kind = "message"
            elif not entry.ok or entry.dataset is None:
                render_message(self.figure, "Файл не может быть открыт", entry.error or entry.status)
                self._plot_kind = "message"
            elif not datasets:
                render_message(self.figure, "Файл не выбран", "Выделите пригодный файл в панели «Файлы».")
                self._plot_kind = "message"
            else:
                epoch_index = self.time_combo.currentIndex()
                if epoch_index < 0:
                    render_message(self.figure, "Нет данных для отображения", "В файле нет доступных эпох.")
                    self._plot_kind = "message"
                else:
                    render_maps(
                        self.figure,
                        entry.dataset,
                        epoch_index,
                        self.lat_spin.value(),
                        self.lon_spin.value(),
                        selected_value_range(datasets, "tec"),
                        selected_value_range(datasets, "rms"),
                    )
                    self._plot_kind = "map"
                    self.save_button.setEnabled(True)
        else:
            if not datasets:
                render_message(
                    self.figure,
                    "Нет выбранных файлов",
                    "Выделите один или несколько пригодных файлов в панели «Файлы» (Ctrl / Shift + клик).",
                )
                self._plot_kind = "message"
            else:
                series = point_series(datasets, self.lat_spin.value(), self.lon_spin.value())
                has_rms = bool(np.isfinite(series.rms).any())
                self.band_check.setEnabled(has_rms)
                if not has_rms and self.band_check.isChecked():
                    self.band_check.blockSignals(True)
                    self.band_check.setChecked(False)
                    self.band_check.blockSignals(False)
                try:
                    render_series(self.figure, series, self.band_check.isChecked())
                    self._plot_kind = "series"
                    self.save_button.setEnabled(True)
                except PlotDataError as exc:
                    render_message(self.figure, "Нет данных для временного ряда", str(exc))
                    self._plot_kind = "message"
        self.canvas.setCursor(
            Qt.CursorShape.CrossCursor if self._plot_kind == "map" else Qt.CursorShape.ArrowCursor
        )
        self.canvas.draw_idle()

    def _save_png(self) -> None:
        if self._plot_kind == "message":
            return
        entry = self._active_entry()
        if self._plot_kind == "map" and entry is not None and entry.dataset is not None:
            moment = entry.dataset.times[max(0, self.time_combo.currentIndex())]
            default_name = f"TEC_RMS_{moment:%Y-%m-%d_%H%M}_UTC.png"
        else:
            default_name = (
                f"SERIES_TEC_RMS_{self.lat_spin.value():+.2f}_{self.lon_spin.value():+.2f}.png".replace(",", "_")
            )
        start_dir = str(Path.home() / "Pictures")
        if not Path(start_dir).is_dir():
            start_dir = str(Path.home())
        filename, _ = QFileDialog.getSaveFileName(
            self, "Сохранить графики в PNG", str(Path(start_dir) / default_name), "PNG (*.png)"
        )
        if not filename:
            return
        if not filename.lower().endswith(".png"):
            filename += ".png"
        try:
            save_png(self.figure, filename)
        except Exception as exc:
            QMessageBox.warning(self, "Не удалось сохранить PNG", str(exc))
            return
        self.statusBar().showMessage(f"PNG сохранён: {filename}", 10000)

    # -------------------------------------------------------------- download
    def _browse_token_file(self) -> None:
        current = self.token_edit.text().strip()
        start = str(Path(current).parent) if current else str(Path.cwd())
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Файл с токеном Earthdata",
            start,
            "Текст с токеном (*.txt);;Все файлы (*.*)",
        )
        if filename:
            self.token_edit.setText(filename)

    def _browse_download_dir(self) -> None:
        current = self.download_dir_edit.text().strip()
        start = current if current and Path(current).is_dir() else str(Path.home())
        directory = QFileDialog.getExistingDirectory(self, "Папка для загрузки IGS Final", start)
        if directory:
            self.download_dir_edit.setText(directory)

    def _set_download_status(self, text: str, level: str = "normal") -> None:
        self.download_status.setText(text)
        self.download_status.setToolTip(text)
        self.download_status.setProperty("level", level)
        self.download_status.style().unpolish(self.download_status)
        self.download_status.style().polish(self.download_status)

    def _start_download(self) -> None:
        if self._download_thread is not None and self._download_thread.isRunning():
            return
        token_path = self.token_edit.text().strip().strip('"')
        if not token_path:
            QMessageBox.information(
                self,
                "Не выбран файл токена",
                "Укажите текстовый файл, в котором сохранён личный токен Earthdata.",
            )
            return
        if not Path(token_path).expanduser().is_file():
            QMessageBox.warning(self, "Файл токена не найден", f"Файл не найден:\n{token_path}")
            return
        token_path = str(Path(token_path).expanduser())
        output_text = self.download_dir_edit.text().strip().strip('"')
        if not output_text:
            QMessageBox.information(self, "Не выбрана папка", "Укажите папку для сохранения файлов IGS Final.")
            return
        output_dir = Path(output_text).expanduser()
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self, "Папка недоступна", f"Не удалось создать папку загрузки:\n{output_dir}\n\n{exc}"
            )
            return
        sd = self.start_date_edit.date()
        ed = self.end_date_edit.date()
        start = date(sd.year(), sd.month(), sd.day())
        end = date(ed.year(), ed.month(), ed.day())
        if end < start:
            QMessageBox.warning(self, "Неверный диапазон дат", "Дата окончания раньше даты начала.")
            return
        total_days = (end - start).days + 1
        self.download_button.setEnabled(False)
        self.download_progress.setRange(0, max(1, total_days))
        self.download_progress.setValue(0)
        self.download_progress.show()
        self._set_download_status("Подготовка к загрузке IGS Final…", "normal")
        self.download_dir_edit.setText(str(output_dir))
        thread = DownloadThread(token_path, output_dir, start, end, self)
        thread.download_progress.connect(self._on_download_progress)
        thread.download_done.connect(self._on_download_done)
        thread.token_failed.connect(self._on_token_failed)
        thread.download_failed.connect(self._on_download_failed)
        thread.finished.connect(self._on_download_thread_finished)
        self._download_thread = thread
        thread.start()

    def _on_download_progress(self, done: int, total: int, message: str) -> None:
        self.download_progress.setRange(0, max(1, total))
        self.download_progress.setValue(done)
        if message:
            self._set_download_status(message, "normal")

    def _on_download_done(self, summary: DownloadSummary) -> None:
        self.download_progress.hide()
        parts = [
            f"загружено: {summary.downloaded}",
            f"уже было: {summary.existing}",
            f"не найдено: {summary.missing}",
            f"ошибок: {summary.errors}",
        ]
        text = "Готово — " + ", ".join(parts) + "."
        notes = []
        for result in summary.results:
            if result.status == "missing":
                notes.append(f"{result.day:%d.%m.%Y}: IGS Final не найден.")
            elif result.status == "error":
                notes.append(f"{result.day:%d.%m.%Y}: {result.message}")
        if notes:
            text += " " + " ".join(notes)
        level = "error" if summary.errors else "ok"
        self._set_download_status(text, level)
        tooltip_lines = []
        for result in summary.results:
            name = result.filename or "—"
            tooltip_lines.append(f"{result.day:%d.%m.%Y} · {result.status} · {name} · {result.message}")
        self.download_status.setToolTip("\n".join(tooltip_lines))
        if summary.downloaded + summary.existing > 0:
            new_dir = str(self.download_dir_edit.text().strip() or self.download_dir_edit.placeholderText())
            if self.data_dir_edit.text().strip() != new_dir:
                self.data_dir_edit.setText(new_dir)
            self._pending_scan = True

    def _on_token_failed(self, message: str) -> None:
        self.download_progress.hide()
        self._set_download_status(f"Вход не выполнен: {message}", "error")
        QMessageBox.warning(self, "Токен Earthdata", message)

    def _on_download_failed(self, message: str) -> None:
        self.download_progress.hide()
        self._set_download_status(message, "error")
        QMessageBox.warning(self, "Ошибка загрузки", message)

    def _on_download_thread_finished(self) -> None:
        sender = self.sender()
        if self._download_thread is sender:
            self._download_thread = None
            self.download_button.setEnabled(True)
        if self._pending_scan:
            self._pending_scan = False
            QTimer.singleShot(0, self._start_scan)

    # --------------------------------------------------------------- closing
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        if self._download_thread is not None and self._download_thread.isRunning():
            QMessageBox.information(
                self,
                "Идёт загрузка",
                "Дождитесь завершения текущей загрузки файлов IGS Final.",
            )
            event.ignore()
            return
        if self._scan_thread is not None and self._scan_thread.isRunning():
            self._scan_thread.requestInterruption()
            if not self._scan_thread.wait(4000):
                QMessageBox.information(self, "Идёт сканирование", "Дождитесь завершения сканирования каталога.")
                event.ignore()
                return
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        event.accept()
