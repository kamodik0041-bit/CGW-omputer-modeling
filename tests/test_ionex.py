from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from ionex_viewer.ionex import (
    discover_files,
    inspect_file,
    is_ionex_candidate,
    scan_directory,
)
from tests.helpers import make_ionex


WORKSPACE = Path(__file__).resolve().parents[2]


def test_synthetic_tec_rms_units_and_missing_values(tmp_path: Path) -> None:
    path = make_ionex(tmp_path / "igsg0010.24i")
    entry = inspect_file(path)
    assert entry.ok and entry.error is None
    dataset = entry.dataset
    assert dataset is not None
    assert dataset.times == [datetime(2024, 1, 1, 0), datetime(2024, 1, 1, 2)]
    assert dataset.tec.shape == dataset.rms.shape == (2, 71, 73)
    assert dataset.lats[0] == -87.5 and dataset.lats[-1] == 87.5
    assert dataset.lons[0] == -180 and dataset.lons[-1] == 180
    assert dataset.tec_maps == dataset.rms_maps == 2
    assert dataset.height_km == 450.0
    assert dataset.exponent == -1
    assert dataset.interval_seconds == 7200.0
    assert dataset.tec_maps == dataset.epoch_count

    # Sentinel 9999 was scaled by spinifex (999.9 TECU) and then masked to NaN.
    assert np.isnan(dataset.tec[0, -1, 0])
    assert np.isnan(dataset.rms[0, -2, 2])
    assert dataset.tec_missing == dataset.rms_missing == 1
    # Raw 100 with exponent -1 means 10.0 TECU; raw 600 means 60.0 TECU.
    assert dataset.tec[0, 0, 57] == 10.0
    assert dataset.tec[0, -1, 5] == 60.0
    # RMS is taken from the file verbatim: raw 50/80 -> 5.0/8.0 TECU.
    # The spinifex UQ(R)G "minus 6 TECU" adjustment must not be applied.
    assert dataset.rms[0, -3, 3] == 0.0
    assert dataset.rms[1, 0, 0] == 8.0
    finite_rms = np.unique(dataset.rms[np.isfinite(dataset.rms)])
    assert finite_rms.tolist() == [0.0, 5.0, 8.0]


def test_gzip_is_read_transparently(tmp_path: Path) -> None:
    path = make_ionex(tmp_path / "IGS0OPSFIN_20240010000_01D_02H_GIM.INX.gz")
    entry = inspect_file(path)
    assert entry.ok and entry.status == "OK"
    assert entry.dataset is not None and entry.dataset.tec_maps == 2


def test_tec_only_file_is_valid_but_has_no_rms(tmp_path: Path) -> None:
    path = make_ionex(tmp_path / "tec_only.i", with_rms=False)
    entry = inspect_file(path)
    assert entry.ok and entry.status == "OK · без RMS"
    dataset = entry.dataset
    assert dataset is not None
    assert dataset.tec_maps == 2 and dataset.rms_maps == 0
    assert not dataset.has_rms
    assert np.isnan(dataset.rms).all()
    assert dataset.tec_range is not None and dataset.rms_range is None


@pytest.mark.parametrize(
    ("corruption", "expected_status"),
    [
        ("no_header_end", "Не IONEX"),
        ("truncate", "Повреждён"),
        ("wrong_dimension", "Только 2D"),
        ("declared_maps", "Повреждён"),
    ],
)
def test_bad_files_become_explanatory_entries(tmp_path: Path, corruption: str, expected_status: str) -> None:
    path = make_ionex(tmp_path / f"bad_{corruption}.i", corrupted=corruption)
    entry = inspect_file(path)
    assert not entry.ok
    assert entry.status == expected_status
    assert entry.error


def test_plain_text_with_ionex_suffix_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "notes.i"
    path.write_text("this is not an IONEX file", encoding="utf-8")
    entry = inspect_file(path)
    assert not entry.ok and entry.status == "Не IONEX"


def test_discovery_is_recursive_filtered_and_ignores_build_dirs(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    (tmp_path / "igsg0010.24i.Z").write_bytes(b"placeholder")
    (nested / "IGS0OPSFIN_20240010000_01D_02H_GIM.INX.gz").write_bytes(b"placeholder")
    (nested / "uprg0010.24i").write_text("placeholder", encoding="utf-8")
    (tmp_path / "readme.txt").write_text("not a candidate", encoding="utf-8")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "ignored.i").write_text("ignored", encoding="utf-8")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "ignored.i").write_text("ignored", encoding="utf-8")
    names = [path.relative_to(tmp_path).as_posix() for path in discover_files(tmp_path)]
    assert names == [
        "a/b/IGS0OPSFIN_20240010000_01D_02H_GIM.INX.gz",
        "a/b/uprg0010.24i",
        "igsg0010.24i.Z",
    ]
    assert is_ionex_candidate(Path("igsg0010.24i.Z"))
    assert is_ionex_candidate(Path("uplr0010.24i"))
    assert not is_ionex_candidate(Path("notes.txt"))


def test_scan_keeps_bad_candidates_and_valid_ones(tmp_path: Path) -> None:
    make_ionex(tmp_path / "good.i")
    (tmp_path / "broken.Z").write_bytes(b"not LZW data")
    entries = scan_directory(tmp_path)
    by_name = {entry.relative_path: entry for entry in entries}
    assert set(by_name) == {"good.i", "broken.Z"}
    assert by_name["good.i"].ok
    assert not by_name["broken.Z"].ok
    assert by_name["broken.Z"].status == "Повреждён"
    assert "распаковать" in (by_name["broken.Z"].error or "").lower()


@pytest.mark.parametrize(
    ("relative", "tec_maps", "rms_maps", "first", "last", "interval"),
    [
        (
            "Za/igsg2300.22i/igsg2300.22i",
            13,
            13,
            datetime(2022, 8, 18, 0),
            datetime(2022, 8, 19, 0),
            7200.0,
        ),
        (
            "Za/igsg2300.22i.Z",
            13,
            13,
            datetime(2022, 8, 18, 0),
            datetime(2022, 8, 19, 0),
            7200.0,
        ),
        (
            "Za/UPC0OPSRAP_20253650000_01D_01H_GIM.INX/UPC0OPSRAP_20253650000_01D_01H_GIM.INX",
            25,
            25,
            datetime(2025, 12, 31, 0),
            datetime(2026, 1, 1, 0),
            3600.0,
        ),
    ],
)
def test_supplied_nasa_products(
    relative: str,
    tec_maps: int,
    rms_maps: int,
    first: datetime,
    last: datetime,
    interval: float,
) -> None:
    path = WORKSPACE / relative
    if not path.exists():
        pytest.skip("Исходные NASA-примеры не входят в репозиторий")
    entry = inspect_file(path)
    assert entry.ok, entry.error
    dataset = entry.dataset
    assert dataset is not None
    assert dataset.tec_maps == tec_maps and dataset.rms_maps == rms_maps
    assert dataset.epoch_count == tec_maps
    assert dataset.times[0] == first and dataset.times[-1] == last
    assert dataset.interval_seconds == interval
    assert dataset.tec.shape == dataset.rms.shape == (tec_maps, 71, 73)
    assert dataset.tec_missing == 0 and dataset.rms_missing == 0
    assert dataset.height_km == 450.0
    assert dataset.lats.min() == -87.5 and dataset.lats.max() == 87.5
    assert dataset.lons.min() == -180.0 and dataset.lons.max() == 180.0
    assert dataset.tec_range == pytest.approx((0.8, 71.9)) if tec_maps == 13 else dataset.tec_range is not None
    assert dataset.rms_range is not None
    assert all(np.isfinite(values).any() for values in dataset.tec)
    assert all(np.isfinite(values).any() for values in dataset.rms)


def test_compressed_and_uncompressed_sample_are_identical() -> None:
    plain = WORKSPACE / "Za/igsg2300.22i/igsg2300.22i"
    compressed = WORKSPACE / "Za/igsg2300.22i.Z"
    if not plain.exists() or not compressed.exists():
        pytest.skip("Исходные NASA-примеры не входят в репозиторий")
    a = inspect_file(plain).dataset
    b = inspect_file(compressed).dataset
    assert a is not None and b is not None
    np.testing.assert_array_equal(a.tec, b.tec)
    np.testing.assert_array_equal(a.rms, b.rms)
    assert a.times == b.times
