from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from ionex_viewer.models import IonexDataset
from ionex_viewer.series import (
    expanded_limits,
    format_step,
    nearest_grid_indices,
    point_series,
    selected_value_range,
)


def make_dataset(
    times: list[datetime],
    tec: list[list[float]] | np.ndarray,
    rms: list[list[float]] | np.ndarray | None = None,
    *,
    lats: list[float] | None = None,
    lons: list[float] | None = None,
    name: str = "test.i",
) -> IonexDataset:
    lats_array = np.asarray(lats if lats is not None else [0.0, 10.0], dtype=float)
    lons_array = np.asarray(lons if lons is not None else [0.0, 10.0], dtype=float)
    tec_array = np.asarray(tec, dtype=float).reshape(len(times), lats_array.size, lons_array.size)
    if rms is None:
        rms_array = np.full_like(tec_array, np.nan)
        rms_maps = 0
    else:
        rms_array = np.asarray(rms, dtype=float).reshape(tec_array.shape)
        rms_maps = len(times)
    return IonexDataset(
        path=Path(name),
        relative_path=name,
        times=times,
        lats=lats_array,
        lons=lons_array,
        tec=tec_array,
        rms=rms_array,
        tec_maps=len(times),
        rms_maps=rms_maps,
        height_km=450.0,
        exponent=-1,
        interval_seconds=7200.0,
        tec_missing=int(np.isnan(tec_array).sum()),
        rms_missing=int(np.isnan(rms_array).sum()),
    )


def test_nearest_node_is_used_without_interpolation() -> None:
    dataset = make_dataset(
        [datetime(2024, 1, 1)],
        [[[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0]]],
        [[[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]]],
        lats=[-10.0, 0.0, 10.0],
        lons=[0.0, 10.0, 20.0],
    )
    assert nearest_grid_indices(dataset, 4.9, 19.9) == (1, 2)
    series = point_series([dataset], 4.9, 19.9)
    # lon=19.9 selects lon=20, lat=4.9 selects lat=0 -> index 1*3+2 = 5.
    np.testing.assert_array_equal(series.tec, [6.0])
    np.testing.assert_array_equal(series.rms, [0.6])
    assert series.latitude == 4.9 and series.longitude == 19.9
    assert series.node_latitude == 0.0 and series.node_longitude == 20.0


def test_point_values_are_exact_grid_values() -> None:
    dataset = make_dataset(
        [datetime(2024, 1, 1, 0), datetime(2024, 1, 1, 2)],
        [[[10.0, 20.0], [30.0, 40.0]], [[11.0, 21.0], [31.0, 41.0]]],
        [[[1.0, 2.0], [3.0, 4.0]], [[1.1, 2.1], [3.1, 4.1]]],
    )
    series = point_series([dataset], 10.0, 0.0)
    np.testing.assert_array_equal(series.tec, [30.0, 31.0])
    np.testing.assert_array_equal(series.rms, [3.0, 3.1])
    assert series.contributing_files == 1


def test_adjacent_days_share_midnight_once_and_prefer_days_start() -> None:
    day1 = datetime(2024, 1, 1)
    day2 = datetime(2024, 1, 2)
    early = make_dataset(
        [day1, day1 + timedelta(hours=2), day2],
        [[1.0], [2.0], [40.0]],  # 40 is the trailing (next-day) boundary of day 1
        [[0.1], [0.2], [0.4]],
        lats=[0.0],
        lons=[0.0],
        name="day1.i",
    )
    late = make_dataset(
        [day2, day2 + timedelta(hours=2), day2 + timedelta(hours=4)],
        [[41.0], [5.0], [6.0]],  # 41 is day 2's own starting map
        [[0.41], [0.5], [0.6]],
        lats=[0.0],
        lons=[0.0],
        name="day2.i",
    )
    for datasets in ([early, late], [late, early]):
        series = point_series(datasets, 0.0, 0.0)
        assert series.times == [
            day1,
            day1 + timedelta(hours=2),
            day2,
            day2 + timedelta(hours=2),
            day2 + timedelta(hours=4),
        ]
        np.testing.assert_array_equal(series.tec, [1.0, 2.0, 41.0, 5.0, 6.0])
        np.testing.assert_array_equal(series.rms, [0.1, 0.2, 0.41, 0.5, 0.6])
        assert series.contributing_files == 2
        assert len(set(series.times)) == len(series.times)


def test_missing_values_remain_gaps() -> None:
    dataset = make_dataset(
        [datetime(2024, 1, 1, 0), datetime(2024, 1, 1, 2), datetime(2024, 1, 1, 4)],
        [[1.0], [np.nan], [3.0]],
        [[0.1], [0.2], [np.nan]],
        lats=[0.0],
        lons=[0.0],
    )
    series = point_series([dataset], 0.0, 0.0)
    assert np.isnan(series.tec[1]) and series.tec[0] == 1.0 and series.tec[2] == 3.0
    assert np.isnan(series.rms[2]) and series.rms[1] == 0.2


def test_shared_limits_cover_selected_datasets_and_exclude_missing() -> None:
    a = make_dataset(
        [datetime(2024, 1, 1)], [[[1.0, np.nan], [5.0, 10.0]]], [[[0.1, 0.2], [0.3, 0.4]]]
    )
    b = make_dataset(
        [datetime(2024, 1, 2)], [[[20.0, 30.0], [40.0, 50.0]]], [[[0.5, 0.6], [0.7, 0.8]]]
    )
    assert selected_value_range([a, b], "tec") == (1.0, 50.0)
    assert selected_value_range([a, b], "rms") == (0.1, 0.8)
    assert selected_value_range([b], "tec") == (20.0, 50.0)
    no_rms = make_dataset([datetime(2024, 1, 1)], [[[1.0, 2.0], [3.0, 4.0]]], None)
    assert selected_value_range([no_rms], "rms") is None
    with pytest.raises(ValueError):
        selected_value_range([a], "unknown")


def test_constant_or_empty_limits() -> None:
    assert expanded_limits((10.0, 10.0)) == (9.5, 10.5)
    assert expanded_limits((0.0, 0.0)) == (-0.5, 0.5)
    assert expanded_limits((2.0, 5.0)) == (2.0, 5.0)
    assert format_step(7200) == "2 ч"
    assert format_step(3600) == "1 ч"
    assert format_step(900) == "15 мин"
    assert format_step(0) == "—"
