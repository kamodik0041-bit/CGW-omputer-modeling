from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg", force=True)

import numpy as np
import pytest
from matplotlib.colors import to_hex, to_rgba
from matplotlib.figure import Figure
from PIL import Image

from ionex_viewer.plotting import (
    COLORS,
    IONEX_CMAP,
    PlotDataError,
    render_map,
    render_message,
    render_series,
    save_png,
)
from ionex_viewer.series import point_series
from tests.test_series import make_dataset


def test_colormap_is_dark_blue_at_low_and_red_at_high() -> None:
    low = IONEX_CMAP(0.0)
    high = IONEX_CMAP(1.0)
    mid = IONEX_CMAP(0.5)
    assert low[2] > low[1] > low[0]  # low: blue dominates red, very dark
    assert high[0] > high[2] and high[0] > high[1]  # high: red dominates
    assert sum(mid[:3]) / 3 > sum(low[:3]) / 3
    assert sum(high[:3]) / 3 > sum(low[:3]) / 3
    assert COLORS["missing"] == "#756B6D"
    # The interface/chart theme is warm red; RMS no longer uses a blue line.
    for key in ("figure", "axes", "grid", "tec", "rms"):
        red, green, blue = to_rgba(COLORS[key])[:3]
        assert red > blue, key


def test_render_map_uses_given_shared_limits_and_marks_missing_samples() -> None:
    dataset = make_dataset(
        [datetime(2024, 1, 1)],
        [[[1.0, np.nan, 3.0], [4.0, 5.0, 6.0]]],
        [[[0.1, 0.2, 0.3], [0.4, np.nan, 0.6]]],
        lats=[-10.0, 10.0],
        lons=[-20.0, 0.0, 20.0],
    )
    figure = Figure()
    render_map(figure, dataset, "tec", 0, 5.0, -10.0, (0.0, 50.0))
    assert len(figure.axes) == 2
    ax = figure.axes[0]
    assert len(ax.images) == 1
    image = ax.images[0]
    assert image.norm.vmin == 0.0 and image.norm.vmax == 50.0
    assert image.get_array().mask.tolist() == [[False, True, False], [False, False, False]]
    # Transparency for missing values reveals the neutral-gray axes background.
    bad = image.cmap.get_bad()
    assert bad[3] == 0.0
    assert to_hex(ax.get_facecolor()[:3]).upper() == COLORS["missing"]
    assert "TEC," in ax.get_title() and "UTC" in ax.get_title()
    assert "TECU" in figure.axes[1].get_ylabel()
    marker = ax.lines[0]
    assert marker.get_xdata()[0] == -10.0 and marker.get_ydata()[0] == 5.0
    assert marker.get_markerfacecolor() in {"none", "None"} or to_rgba(marker.get_markerfacecolor())[3] == 0.0


def test_render_rms_map_label_and_constant_limits_are_expanded() -> None:
    dataset = make_dataset(
        [datetime(2024, 1, 1)],
        [[[10.0, 10.0], [10.0, 10.0]]],
        [[[2.0, 2.0], [2.0, 2.0]]],
    )
    figure = Figure()
    render_map(figure, dataset, "rms", 0, 0.0, 0.0, (2.0, 2.0))
    ax = figure.axes[0]
    assert ax.get_title().startswith("RMS,")
    assert ax.images[0].norm.vmin < 2.0 < ax.images[0].norm.vmax
    assert "RMS, TECU" in figure.axes[1].get_ylabel()


def test_render_map_without_any_values_raises_clear_error() -> None:
    dataset = make_dataset(
        [datetime(2024, 1, 1)],
        [[[np.nan, np.nan], [np.nan, np.nan]]],
        None,
    )
    figure = Figure()
    with pytest.raises(PlotDataError, match="RMS отсутствует"):
        render_map(figure, dataset, "rms", 0, 0.0, 0.0, None)
    with pytest.raises(PlotDataError, match="все значения отсутствуют"):
        render_map(figure, dataset, "tec", 0, 0.0, 0.0, (0.0, 1.0))


def test_series_has_two_synchronised_panels_and_optional_band() -> None:
    times = [datetime(2024, 1, 1, 0), datetime(2024, 1, 1, 2), datetime(2024, 1, 1, 4)]
    dataset = make_dataset(
        times,
        [[[1.0, 2.0], [3.0, 4.0]], [[2.0, 3.0], [4.0, 5.0]], [[np.nan, 4.0], [5.0, 6.0]]],
        [[[0.1, 0.2], [0.3, 0.4]], [[0.2, 0.3], [0.4, 0.5]], [[0.3, 0.4], [0.5, 0.6]]],
    )
    series = point_series([dataset], 0.0, 10.0)
    figure = Figure()
    render_series(figure, series, show_band=False)
    assert len(figure.axes) == 2
    top, bottom = figure.axes
    assert top.get_shared_x_axes().joined(top, bottom)
    np.testing.assert_allclose(top.lines[0].get_ydata(), [2.0, 3.0, 4.0])
    np.testing.assert_allclose(bottom.lines[0].get_ydata(), [0.2, 0.3, 0.4])
    assert top.get_ylabel() == "TEC, TECU"
    assert bottom.get_ylabel() == "RMS, TECU"
    assert len(top.collections) == 0
    assert "55" not in top.get_title()  # series title belongs to the figure, not the panel
    assert "TEC ± RMS" not in [artist.get_label() for artist in top.collections]

    render_series(figure, series, show_band=True)
    top, bottom = figure.axes
    assert len(top.collections) == 1
    assert top.collections[0].get_label() == "TEC ± RMS"
    # Lower edge = TEC - RMS, upper edge = TEC + RMS. Matplotlib's polygon
    # vertex order is an implementation detail; test the set of envelope values.
    vertices = top.collections[0].get_paths()[0].vertices
    envelope = np.round(vertices[:, 1], 8)
    for expected in [2.2, 3.3, 4.4, 1.8, 2.7, 3.6]:
        assert expected in envelope


def test_series_preserves_missing_tec_as_gap_and_handles_absent_rms() -> None:
    times = [datetime(2024, 1, 1, 0), datetime(2024, 1, 1, 2), datetime(2024, 1, 1, 4)]
    tec = [[[1.0, 1.0], [1.0, 1.0]], [[np.nan, np.nan], [np.nan, np.nan]], [[3.0, 3.0], [3.0, 3.0]]]
    dataset = make_dataset(times, tec, None)
    series = point_series([dataset], 0.0, 0.0)
    figure = Figure()
    render_series(figure, series, show_band=True)
    top, bottom = figure.axes
    np.testing.assert_array_equal(top.lines[0].get_ydata(), [1.0, np.nan, 3.0])
    assert len(bottom.lines) == 0
    assert len(top.collections) == 0
    assert any("RMS отсутствует" in text.get_text() for text in bottom.texts)


def test_series_with_no_epochs_raises() -> None:
    empty = make_dataset([], []).__class__(
        path=Path("none.i"),
        relative_path="none.i",
        times=[],
        lats=np.array([0.0, 10.0]),
        lons=np.array([0.0, 10.0]),
        tec=np.empty((0, 2, 2)),
        rms=np.empty((0, 2, 2)),
        tec_maps=0,
        rms_maps=0,
        height_km=450.0,
        exponent=-1,
        interval_seconds=7200.0,
        tec_missing=0,
        rms_missing=0,
    )
    series = point_series([empty], 0.0, 0.0)
    with pytest.raises(PlotDataError, match="Нет эпох"):
        render_series(Figure(), series, False)


def test_png_export_produces_dark_nonempty_image(tmp_path: Path) -> None:
    dataset = make_dataset(
        [datetime(2024, 1, 1)],
        [[[1.0, 2.0], [3.0, 4.0]]],
        [[[0.1, 0.2], [0.3, 0.4]]],
    )
    figure = Figure()
    render_map(figure, dataset, "tec", 0, 0.0, 0.0, (1.0, 4.0))
    target = tmp_path / "map.png"
    save_png(figure, target)
    assert target.is_file() and target.stat().st_size > 5000
    with Image.open(target) as image:
        assert image.format == "PNG"
        assert image.width > 500 and image.height > 300
        rgb = image.convert("RGB")
        # Corners are the dark figure/card background, not a white page.
        corner = rgb.getpixel((2, 2))
        assert max(corner) < 40


def test_empty_state_renders_a_message() -> None:
    figure = Figure()
    render_message(figure, "Заголовок", "Пояснение")
    ax = figure.axes[0]
    texts = [text.get_text() for text in ax.texts]
    assert texts == ["Заголовок", "Пояснение"]
