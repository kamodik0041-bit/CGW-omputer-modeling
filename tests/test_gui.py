from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QApplication

from ionex_viewer.ionex import inspect_file
from ionex_viewer.main_window import MainWindow
from ionex_viewer.theme import apply_theme
from tests.helpers import make_ionex


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    apply_theme(application)
    yield application
    application.processEvents()


def _wait(app: QApplication, predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("Qt event loop condition was not reached in time")


def _window_with_entries(app: QApplication, tmp_path: Path, with_tec_only: bool = True) -> MainWindow:
    entries = [
        inspect_file(make_ionex(tmp_path / "day1.i", maps=13)),
        inspect_file(
            make_ionex(
                tmp_path / "day2.i",
                maps=2,
                start=datetime(2024, 1, 2),
            )
        ),
        inspect_file(make_ionex(tmp_path / "tec_only.gz", maps=2, with_rms=False)),
    ]
    if not with_tec_only:
        entries = entries[:2]
    window = MainWindow(token_file="", download_dir=str(tmp_path / "downloads"))
    window.resize(1320, 950)
    window._entries = entries
    window.files_section.set_title("Найденные файлы", len(entries))
    window._populate_table(entries)
    window._select_row(0)
    _wait(app, lambda: not window._refresh_pending)
    return window


def test_scan_and_plot_workflow_in_gui(app: QApplication, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    make_ionex(data_dir / "day1.i", maps=2)
    make_ionex(data_dir / "day2.i", maps=2, start=datetime(2024, 1, 2))
    (data_dir / "broken.Z").write_bytes(b"not an LZW archive")

    window = MainWindow(token_file="", download_dir=str(tmp_path / "downloads"))
    window.data_dir_edit.setText(str(data_dir))
    window._start_scan()
    _wait(app, lambda: window._scan_thread is None and window._active_row >= 0 and not window._refresh_pending)
    by_name = {entry.relative_path: entry for entry in window._entries}
    assert by_name["day1.i"].ok and by_name["day2.i"].ok
    assert not by_name["broken.Z"].ok
    assert window.table.rowCount() == 3
    assert window.table.item(0, 3).text() == "Повреждён"
    assert window.table.item(1, 1).text() == "2" and window.table.item(1, 2).text() == "2"
    assert window.files_section._count == 3
    assert window._plot_kind == "map"
    assert window.save_button.isEnabled()
    assert window.time_combo.count() == 2
    assert "TEC," in window.figure.axes[0].get_title()
    assert window.tec_button.isEnabled() and window.rms_button.isEnabled()
    window.close()


def test_quantity_map_series_band_and_rms_unavailable(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path)
    try:
        assert window._plot_kind == "map" and window._quantity == "tec"
        window.rms_button.click()
        _wait(app, lambda: not window._refresh_pending)
        assert window._quantity == "rms" and window._plot_kind == "map"
        assert window.figure.axes[0].get_title().startswith("RMS,")
        assert "RMS, TECU" in window.figure.axes[1].get_ylabel()

        window.series_button.click()
        _wait(app, lambda: not window._refresh_pending)
        assert window._mode == "series" and window._plot_kind == "series"
        assert len(window.figure.axes) == 2
        assert window.time_group.isHidden() and not window.series_caption.isHidden()
        assert not window.tec_button.isEnabled() and not window.rms_button.isEnabled()
        assert window.band_check.isEnabled()
        assert window.figure.axes[0].get_ylabel() == "TEC, TECU"
        assert window.figure.axes[1].get_ylabel() == "RMS, TECU"
        assert len(window.figure.axes[0].collections) == 0
        window.band_check.click()
        _wait(app, lambda: not window._refresh_pending)
        assert window.band_check.isChecked()
        assert len(window.figure.axes[0].collections) == 1
        assert window.figure.axes[0].collections[0].get_label() == "TEC ± RMS"

        # A TEC-only file remains readable; RMS controls are disabled for it.
        window._select_row(2)
        _wait(app, lambda: not window._refresh_pending)
        assert window._mode == "series"
        assert not window.band_check.isEnabled()
        assert len(window.figure.axes[1].lines) == 0
        window.map_button.click()
        _wait(app, lambda: not window._refresh_pending)
        assert window._plot_kind == "map"
        assert window.rms_button.isEnabled() is False
        assert window.tec_button.isChecked() and window._quantity == "tec"
        assert window.save_button.isEnabled()
    finally:
        window.close()


def test_multiselect_merges_epochs_for_series_and_shared_scale(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        window.series_button.click()
        _wait(app, lambda: not window._refresh_pending)
        model = window.table.model()
        selection = window.table.selectionModel()
        # Add the second row while preserving the current row 0.
        selection.select(model.index(1, 0), QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        _wait(app, lambda: not window._refresh_pending)
        datasets = window._selected_datasets()
        assert len(datasets) == 2
        # day1 contributes 00..24h (13 maps); day2 contributes 00,02h next day.
        # Midnight is shared and the 14 unique epochs are plotted once.
        assert len(window.figure.axes[0].lines[0].get_xdata()) == 14
        assert np.isfinite(window.figure.axes[0].lines[0].get_ydata()).all()

        window.map_button.click()
        _wait(app, lambda: not window._refresh_pending)
        assert window._plot_kind == "map"
        # The visible map belongs to the current row, while limits cover both selected files.
        image = window.figure.axes[0].images[0]
        # Synthetic TEC reaches 70.0 TECU (raw 700 with exponent -1).
        assert image.norm.vmax == pytest.approx(70.0)
        assert len(window._selected_datasets()) == 2
    finally:
        window.close()


def test_invalid_file_explains_error_and_disables_export(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path)
    try:
        (tmp_path / "broken.i").write_text("not IONEX", encoding="utf-8")
        bad = inspect_file(tmp_path / "broken.i", "broken.i")
        window._entries.append(bad)
        window._populate_table(window._entries)
        window._select_row(len(window._entries) - 1)
        _wait(app, lambda: not window._refresh_pending)
        assert window._plot_kind == "message"
        assert not window.save_button.isEnabled()
        texts = [text.get_text() for text in window.figure.axes[0].texts]
        assert "Файл не может быть открыт" in texts
        window.map_button.click()
        _wait(app, lambda: not window._refresh_pending)
        assert window._plot_kind == "message"
    finally:
        window.close()


def test_files_card_collapses_and_returns_space(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        card = window.files_section
        assert card.is_expanded() and not card.content.isHidden()
        assert card.maximumWidth() == 410
        card.header.click()
        app.processEvents()
        assert not card.is_expanded() and card.content.isHidden()
        assert card.maximumWidth() == 278
        assert "▸" in card.header.text()
        card.header.click()
        app.processEvents()
        assert card.is_expanded() and not card.content.isHidden()
        assert card.maximumWidth() == 410
        assert card.maximumHeight() > 1000
    finally:
        window.close()


def test_coordinate_change_uses_nearest_node_for_series(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        window.series_button.click()
        _wait(app, lambda: not window._refresh_pending)
        window.lat_spin.setValue(55.6)
        window.lon_spin.setValue(35.0)
        _wait(app, lambda: not window._refresh_pending)
        suptitle = window.figure._suptitle.get_text()
        # 55.6° is closest to the 55.0° grid row (not 57.5°).
        assert "55.00° с.ш." in suptitle and "35.00° в.д." in suptitle
        assert window._plot_kind == "series"
    finally:
        window.close()


def test_download_thread_keeps_qthread_start_method_available(tmp_path: Path) -> None:
    from datetime import date
    from ionex_viewer.workers import DownloadThread

    thread = DownloadThread("token.txt", tmp_path, date(2024, 1, 1), date(2024, 1, 1))
    # Regression: assigning ``self.start = <date>`` in __init__ used to shadow
    # QThread.start and made clicking "Скачать IGS Final" fail.
    assert callable(thread.start)
    assert thread.start_date == date(2024, 1, 1) and thread.end_date == date(2024, 1, 1)


def test_time_slider_and_epoch_combo_are_synchronised(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        # The first synthetic day contains 13 maps, 00:00..24:00 UTC every 2 h.
        assert window.time_combo.count() == 13
        assert window.time_slider.minimum() == 0 and window.time_slider.maximum() == 12
        assert window.time_slider.value() == 0 and window.time_slider.isEnabled()
        assert window.time_slider.pageStep() == 2

        window.time_slider.setValue(3)
        # valueChanged updates the list immediately; the redraw is throttled.
        assert window.time_combo.currentIndex() == 3
        assert "06:00 UTC" in window.time_combo.currentText()
        _wait(
            app,
            lambda: "TEC, 01.01.2024 06:00 UTC" in window.figure.axes[0].get_title()
            and not window._refresh_pending,
        )
        assert window._plot_kind == "map" and window.time_slider.value() == 3

        # Precise selection via the existing list moves the slider back.
        window.time_combo.setCurrentIndex(9)
        assert window.time_slider.value() == 9
        _wait(
            app,
            lambda: "TEC, 01.01.2024 18:00 UTC" in window.figure.axes[0].get_title()
            and not window._refresh_pending,
        )
        assert window._plot_kind == "map"

        # The time controls disappear for a series and return without losing epoch.
        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        assert window.time_group.isHidden()
        assert window.time_slider.value() == 9
        window.map_button.click()
        _wait(app, lambda: window._plot_kind == "map" and not window._refresh_pending)
        assert not window.time_group.isHidden()
        assert window.time_slider.isEnabled() and window.time_slider.value() == 9
        assert "18:00 UTC" in window.figure.axes[0].get_title()
    finally:
        window.close()


def test_file_with_single_epoch_disables_slider_but_shows_map(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        entry = inspect_file(make_ionex(tmp_path / "single.i", maps=1))
        window._entries.append(entry)
        window._populate_table(window._entries)
        window._select_row(len(window._entries) - 1)
        _wait(app, lambda: not window._refresh_pending)
        assert window._plot_kind == "map"
        assert window.time_combo.count() == 1
        assert window.time_slider.maximum() == 0
        assert not window.time_slider.isEnabled()
        assert window.save_button.isEnabled()
    finally:
        window.close()


def test_click_on_map_snaps_marker_and_fields_to_nearest_grid_node(app: QApplication, tmp_path: Path) -> None:
    from types import SimpleNamespace

    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        assert window._plot_kind == "map"
        axes = window.figure.axes[0]
        # (-108, 19) is nearest to grid node lon=-110, lat=20 on the 5°/2.5° mesh.
        window._on_map_click(SimpleNamespace(button=1, inaxes=axes, xdata=-108.0, ydata=19.0))
        _wait(
            app,
            lambda: window.lat_spin.value() == 20.0
            and window.lon_spin.value() == -110.0
            and not window._refresh_pending,
        )
        assert window._plot_kind == "map"
        redrawn = window.figure.axes[0]
        marker = redrawn.lines[0]
        assert float(marker.get_xdata()[0]) == -110.0
        assert float(marker.get_ydata()[0]) == 20.0
        assert "20.00° с.ш." in window.statusBar().currentMessage()
        assert window.canvas.cursor().shape() == Qt.CursorShape.CrossCursor

        # Clicking the colour bar, right-clicking, or clicking in series mode is ignored.
        before = (window.lat_spin.value(), window.lon_spin.value())
        window._on_map_click(SimpleNamespace(button=1, inaxes=window.figure.axes[1], xdata=100.0, ydata=-40.0))
        window._on_map_click(SimpleNamespace(button=3, inaxes=window.figure.axes[0], xdata=100.0, ydata=-40.0))
        app.processEvents()
        assert (window.lat_spin.value(), window.lon_spin.value()) == before

        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        window._on_map_click(SimpleNamespace(button=1, inaxes=window.figure.axes[0], xdata=100.0, ydata=-40.0))
        app.processEvents()
        assert (window.lat_spin.value(), window.lon_spin.value()) == before
        assert window.canvas.cursor().shape() == Qt.CursorShape.ArrowCursor
    finally:
        window.close()


def test_removed_title_and_dark_red_interface_theme(app: QApplication, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QLabel

    from ionex_viewer import theme

    window = MainWindow(token_file="", download_dir=str(tmp_path))
    try:
        labels = [label.text() for label in window.findChildren(QLabel)]
        assert "IONEX Viewer" not in labels
        assert not any("Карты полного электронного содержания" in text for text in labels)
        # The native window caption still identifies the program.
        assert window.windowTitle() == "IONEX Viewer"
        assert window.time_slider is not None
        for color in (theme.BG, theme.CARD, theme.CARD_BORDER, theme.FIELD, theme.ACCENT, theme.TEXT):
            red = int(color[1:3], 16)
            blue = int(color[5:7], 16)
            assert red > blue, color
        for dark in (theme.BG, theme.CARD, theme.FIELD):
            assert max(int(dark[1:3], 16), int(dark[3:5], 16), int(dark[5:7], 16)) < 80
        assert "QSlider::handle:horizontal" in theme.STYLESHEET
    finally:
        window.close()
