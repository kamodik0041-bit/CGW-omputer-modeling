from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel, QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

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
        inspect_file(make_ionex(tmp_path / "day2.i", maps=2, start=datetime(2024, 1, 2))),
        inspect_file(make_ionex(tmp_path / "tec_only.gz", maps=2, with_rms=False)),
    ]
    if not with_tec_only:
        entries = entries[:2]
    window = MainWindow(token_file="", download_dir=str(tmp_path / "downloads"))
    window.resize(1320, 760)
    window._entries = entries
    window.files_panel.set_title(f"Просмотр найденных файлов · {len(entries)}")
    window._populate_table(entries)
    window._select_row(0)
    window.show()
    _wait(app, lambda: not window._refresh_pending)
    app.processEvents()
    return window


def _image_axes(window: MainWindow) -> list:
    return [axis for axis in window.figure.axes if axis.images]


def test_scan_builds_dashboard_with_both_maps_and_only_topbar(app: QApplication, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    make_ionex(data_dir / "day1.i", maps=2)
    make_ionex(data_dir / "day2.i", maps=2, start=datetime(2024, 1, 2))
    (data_dir / "broken.Z").write_bytes(b"not an LZW archive")

    window = MainWindow(token_file="", download_dir=str(tmp_path / "downloads"))
    window.data_dir_edit.setText(str(data_dir))
    window._start_scan()
    _wait(app, lambda: window._scan_thread is None and window._active_row >= 0 and not window._refresh_pending)
    app.processEvents()
    try:
        by_name = {entry.relative_path: entry for entry in window._entries}
        assert by_name["day1.i"].ok and by_name["day2.i"].ok
        assert not by_name["broken.Z"].ok
        assert window.table.rowCount() == 3
        assert window.table.item(0, 3).text() == "Повреждён"
        assert window.table.item(1, 1).text() == "2" and window.table.item(1, 2).text() == "2"
        assert "· 3" in window.files_panel.title_label.text()

        # Main surface: exactly two map panels, each with its own colour bar.
        assert window._plot_kind == "map"
        assert len(window.figure.axes) == 4
        assert [_image_axes(window)[0].get_title().split(",")[0]] == ["TEC"]
        assert [_image_axes(window)[1].get_title().split(",")[0]] == ["RMS"]
        assert [axis.get_ylabel() for axis in _image_axes(window)] == [
            "Широта, градусы",
            "Широта, градусы",
        ]
        assert window.save_button.isEnabled()
        assert window.time_combo.count() == 2
        assert window.time_slider.isEnabled()

        # No TEC/RMS quantity switch anymore: both scientific quantities are always shown.
        assert not hasattr(window, "tec_button") and not hasattr(window, "rms_button")
        assert not hasattr(window, "_quantity")
        assert window._status.isHidden()
        assert all(panel.isHidden() for panel in window._overlays.values())
    finally:
        window.close()


def test_topbar_has_seven_functions_and_overlays_are_exclusive(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        assert [
            window.files_button.text(),
            window.download_button_top.text(),
            window.coordinates_button.text(),
            window.time_button.text(),
            window.view_button.text(),
            window.slider_button.text(),
            window.save_button.text(),
        ] == ["Файлы", "Загрузка", "Координаты", "Время", "Вид: карта", "Ползунок", "PNG"]
        assert all(button.isVisible() for button in window.toolbar.findChildren(type(window.files_button)))
        assert window._active_overlay is None
        for name in ("files", "download", "coordinates", "time", "slider", "view"):
            button = window._overlay_buttons[name]
            panel = window._overlays[name]
            button.click()
            app.processEvents()
            assert window._active_overlay == name
            assert not panel.isHidden() and button.isChecked()
            assert sum(not other.isHidden() for other in window._overlays.values()) == 1
            # Floating panel is a direct child of the window surface, below the toolbar.
            assert panel.parent() is window._root_widget
            assert panel.y() >= window.toolbar.y() + window.toolbar.height()
        # Opening another panel closes the previous one.
        window.files_button.click()
        app.processEvents()
        window.time_button.click()
        app.processEvents()
        assert window._active_overlay == "time"
        assert window.files_panel.isHidden() and not window.files_button.isChecked()
        assert window.time_button.isChecked() and not window.time_panel.isHidden()
        window.time_button.click()
        app.processEvents()
        assert window._active_overlay is None and window.time_panel.isHidden()
        assert not window.time_button.isChecked()

        window.files_button.click()
        app.processEvents()
        window.files_panel.close_button.click()
        app.processEvents()
        assert window._active_overlay is None and window.files_panel.isHidden()
        assert not window.files_button.isChecked()
    finally:
        window.close()


def test_escape_and_click_outside_close_overlay(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        window.time_button.click()
        app.processEvents()
        assert window._active_overlay == "time"
        QTest.keyClick(window._root_widget, Qt.Key.Key_Escape)
        app.processEvents()
        assert window._active_overlay is None and window.time_panel.isHidden()

        window.coordinates_button.click()
        app.processEvents()
        assert window._active_overlay == "coordinates"
        # Bottom-right of the visible canvas is outside the small coordinates panel.
        QTest.mouseClick(
            window.canvas,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(window.canvas.width() - 12, window.canvas.height() - 12),
        )
        app.processEvents()
        assert window._active_overlay is None and window.coordinates_panel.isHidden()
    finally:
        window.close()


def test_view_popover_switches_between_two_modes_with_band(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path)
    try:
        window.view_button.click()
        app.processEvents()
        assert window._active_overlay == "view" and not window.view_panel.isHidden()
        assert window.map_button.isChecked() and not window.series_button.isChecked()
        assert not window.band_check.isEnabled()

        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        assert window._mode == "series" and window.view_button.text() == "Вид: ряд"
        assert window._plot_kind == "series" and window.save_button.isEnabled()
        # TEC and RMS are simultaneous side-by-side panels; x axes are shared.
        assert len(window.figure.axes) == 2
        left, right = window.figure.axes
        assert left.get_ylabel() == "TEC, TECU" and right.get_ylabel() == "RMS, TECU"
        assert len(left.lines) == 1 and len(right.lines) == 1
        assert left.get_position().x0 < right.get_position().x0
        assert abs(left.get_position().y0 - right.get_position().y0) < 1e-9
        assert left.get_shared_x_axes().joined(left, right)
        assert window.band_check.isEnabled() and not window.band_check.isChecked()
        assert len(left.collections) == 0
        assert not window.time_combo.isEnabled() and not window.time_slider.isEnabled()

        window.band_check.click()
        _wait(app, lambda: not window._refresh_pending)
        assert window._active_overlay == "view" and window.band_check.isChecked()
        left = window.figure.axes[0]
        assert len(left.collections) == 1
        assert left.collections[0].get_label() == "TEC ± RMS"

        window.map_button.click()
        _wait(app, lambda: window._plot_kind == "map" and not window._refresh_pending)
        assert window._mode == "map" and window.view_button.text() == "Вид: карта"
        assert len(_image_axes(window)) == 2
        assert window.time_combo.isEnabled() and window.time_slider.isEnabled()
        assert not window.band_check.isEnabled()
        # Choosing a mode does not dismiss the panel; it remains an overlay above the graphs.
        assert window._active_overlay == "view" and not window.view_panel.isHidden()
    finally:
        window.close()


def test_tec_only_product_shows_tec_and_explains_missing_rms(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path)
    try:
        window._select_row(2)
        _wait(app, lambda: not window._refresh_pending)
        assert window._plot_kind == "map" and window.save_button.isEnabled()
        image_axes = _image_axes(window)
        assert len(image_axes) == 1 and image_axes[0].get_title().startswith("TEC,")
        # The RMS panel exists but displays an explanation instead of inventing values.
        all_axes = window.figure.axes
        rms_axis = next(axis for axis in all_axes if not axis.images and axis.get_ylabel() == "")
        texts = [text.get_text() for text in rms_axis.texts]
        assert "RMS" in texts and "RMS отсутствует в активном файле" in texts
        # In time-series mode TEC is drawn while the RMS column says it is unavailable.
        window._open_overlay("view")
        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        left, right = window.figure.axes
        assert len(left.lines) == 1 and len(right.lines) == 0
        assert any("RMS отсутствует" in text.get_text() for text in right.texts)
        assert not window.band_check.isEnabled()
        assert not window.band_check.isChecked()
    finally:
        window.close()


def test_multiselect_merges_epochs_and_uses_shared_limits(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        model = window.table.model()
        selection = window.table.selectionModel()
        selection.select(
            model.index(1, 0),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
        )
        app.processEvents()
        assert len(window._selected_datasets()) == 2
        # Map mode: TEC and RMS each have their own shared range across selected files.
        tec_axes = _image_axes(window)
        assert len(tec_axes) == 2
        assert tec_axes[0].images[0].norm.vmax == pytest.approx(70.0)
        assert tec_axes[1].images[0].norm.vmax == pytest.approx(8.0)

        window._open_overlay("view")
        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        left, right = window.figure.axes
        # day1 contributes 00..24h (13 maps); day2 adds 00,02h next day.
        # Shared midnight is shown once: 14 unique epochs on both side-by-side plots.
        assert len(left.lines[0].get_xdata()) == 14
        assert len(right.lines[0].get_xdata()) == 14
        assert np.isfinite(left.lines[0].get_ydata()).all()
        assert np.isfinite(right.lines[0].get_ydata()).all()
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
    finally:
        window.close()


def test_coordinate_popover_changes_point_for_series(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        window.coordinates_button.click()
        app.processEvents()
        assert window._active_overlay == "coordinates" and not window.coordinates_panel.isHidden()
        window._open_overlay("view")
        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        window.lat_spin.setValue(55.6)
        window.lon_spin.setValue(35.0)
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        suptitle = window.figure._suptitle.get_text()
        # 55.6° is closest to the 55.0° grid row (not 57.5°); both columns use this node.
        assert "55.00° с.ш." in suptitle and "35.00° в.д." in suptitle
        assert window._mode == "series"
    finally:
        window.close()


def test_click_on_either_map_snaps_marker_in_both_panels(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        assert window._plot_kind == "map"
        # First click on TEC map: (-108, 19) -> grid node lon=-110, lat=20.
        window._on_map_click(SimpleNamespace(button=1, inaxes=_image_axes(window)[0], xdata=-108.0, ydata=19.0))
        _wait(
            app,
            lambda: window.lat_spin.value() == 20.0
            and window.lon_spin.value() == -110.0
            and not window._refresh_pending,
        )
        for axis in _image_axes(window):
            marker = axis.lines[0]
            assert float(marker.get_xdata()[0]) == -110.0
            assert float(marker.get_ydata()[0]) == 20.0
        assert "20.00° с.ш." in window.statusBar().currentMessage()
        assert window.canvas.cursor().shape() == Qt.CursorShape.CrossCursor

        # Second click on the RMS map: (100, 20.6) -> lon=100, lat=20.
        window._on_map_click(SimpleNamespace(button=1, inaxes=_image_axes(window)[1], xdata=100.0, ydata=20.6))
        _wait(
            app,
            lambda: window.lat_spin.value() == 20.0
            and window.lon_spin.value() == 100.0
            and not window._refresh_pending,
        )
        for axis in _image_axes(window):
            assert float(axis.lines[0].get_xdata()[0]) == 100.0
            assert float(axis.lines[0].get_ydata()[0]) == 20.0

        # Clicking a colour bar, right-clicking, or clicking in series mode is ignored.
        before = (window.lat_spin.value(), window.lon_spin.value())
        colour_axis = next(axis for axis in window.figure.axes if not axis.images)
        window._on_map_click(SimpleNamespace(button=1, inaxes=colour_axis, xdata=100.0, ydata=-40.0))
        window._on_map_click(SimpleNamespace(button=3, inaxes=_image_axes(window)[0], xdata=-100.0, ydata=-40.0))
        app.processEvents()
        assert (window.lat_spin.value(), window.lon_spin.value()) == before

        window._open_overlay("view")
        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        window._on_map_click(SimpleNamespace(button=1, inaxes=window.figure.axes[0], xdata=-100.0, ydata=-40.0))
        app.processEvents()
        assert (window.lat_spin.value(), window.lon_spin.value()) == before
        assert window.canvas.cursor().shape() == Qt.CursorShape.ArrowCursor
    finally:
        window.close()


def test_time_slider_and_epoch_combo_are_synchronised_in_popovers(app: QApplication, tmp_path: Path) -> None:
    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        assert window.time_combo.count() == 13
        assert window.time_slider.minimum() == 0 and window.time_slider.maximum() == 12
        assert window.time_slider.value() == 0 and window.time_slider.isEnabled()
        assert window.time_slider.pageStep() == 2

        window.slider_button.click()
        app.processEvents()
        assert window._active_overlay == "slider" and not window.slider_panel.isHidden()
        window.time_slider.setValue(3)
        assert window.time_combo.currentIndex() == 3
        assert window.slider_epoch_label.text() == "01.01.2024 06:00 UTC"
        _wait(
            app,
            lambda: "TEC, 01.01.2024 06:00 UTC" in window.figure.axes[0].get_title()
            and "RMS, 01.01.2024 06:00 UTC" in window.figure.axes[1].get_title()
            and not window._refresh_pending,
        )
        assert len(_image_axes(window)) == 2 and window.time_slider.value() == 3

        # Precise selection via the popover list moves the hidden slider back.
        window._open_overlay("time")
        assert window._active_overlay == "time" and not window.time_panel.isHidden()
        window.time_combo.setCurrentIndex(9)
        assert window.time_slider.value() == 9
        assert window.slider_epoch_label.text() == "01.01.2024 18:00 UTC"
        _wait(
            app,
            lambda: "TEC, 01.01.2024 18:00 UTC" in window.figure.axes[0].get_title()
            and "RMS, 01.01.2024 18:00 UTC" in window.figure.axes[1].get_title()
            and not window._refresh_pending,
        )
        assert window._plot_kind == "map"

        # Time selection is disabled in series mode, but the chosen epoch is preserved.
        window._open_overlay("view")
        window.series_button.click()
        _wait(app, lambda: window._plot_kind == "series" and not window._refresh_pending)
        assert not window.time_combo.isEnabled() and not window.time_slider.isEnabled()
        assert window.time_slider.value() == 9
        window.map_button.click()
        _wait(app, lambda: window._plot_kind == "map" and not window._refresh_pending)
        assert window.time_slider.isEnabled() and window.time_slider.value() == 9
        assert "18:00 UTC" in window.figure.axes[0].get_title()
    finally:
        window.close()


def test_file_with_single_epoch_disables_slider_but_shows_both_maps(app: QApplication, tmp_path: Path) -> None:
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
        assert len(_image_axes(window)) == 2
        assert window.save_button.isEnabled()
    finally:
        window.close()


def test_png_toolbar_button_exports_both_current_graphs(app: QApplication, tmp_path: Path, monkeypatch) -> None:
    from PySide6.QtWidgets import QFileDialog

    window = _window_with_entries(app, tmp_path, with_tec_only=False)
    try:
        target = tmp_path / "export.png"
        monkeypatch.setattr(
            QFileDialog,
            "getSaveFileName",
            staticmethod(lambda *_args, **_kwargs: (str(target), "PNG (*.png)")),
        )
        assert window.save_button.isEnabled()
        window.save_button.click()
        app.processEvents()
        assert target.is_file() and target.stat().st_size > 10_000
        image = QImage(str(target))
        assert not image.isNull() and image.width() > 800

        # In map mode the exported image is wider than tall (two side-by-side maps).
        assert image.width() > image.height()
    finally:
        window.close()


def test_removed_title_theme_and_no_extra_main_controls(app: QApplication, tmp_path: Path) -> None:
    from ionex_viewer import theme

    window = MainWindow(token_file="", download_dir=str(tmp_path))
    try:
        labels = [label.text() for label in window.findChildren(QLabel)]
        assert "IONEX Viewer" not in labels
        assert not any("Карты полного электронного содержания" in text for text in labels)
        assert window.windowTitle() == "IONEX Viewer"
        for color in (theme.BG, theme.CARD, theme.CARD_BORDER, theme.FIELD, theme.ACCENT, theme.TEXT):
            assert int(color[1:3], 16) > int(color[5:7], 16), color
        for dark in (theme.BG, theme.CARD, theme.FIELD):
            assert max(int(dark[1:3], 16), int(dark[3:5], 16), int(dark[5:7], 16)) < 80
        assert "QSlider::handle:horizontal" in theme.STYLESHEET
        assert "QFrame#OverlayPanel" in theme.STYLESHEET
        # Auxiliary widgets are inside hidden overlays, not laid out on the main screen.
        for widget in (window.table, window.time_slider, window.lat_spin, window.map_button):
            parent = widget
            while parent is not None and parent not in window._overlays.values():
                parent = parent.parentWidget()
            assert parent is not None, "control is not hosted in an overlay"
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
