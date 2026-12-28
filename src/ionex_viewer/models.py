"""Data structures shared by the reader, plotting code and the GUI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np


@dataclass(slots=True)
class IonexDataset:
    """Normalised, read-only IONEX data.

    The arrays are TECU values returned by spinifex.  Missing samples are NaN.
    Spatial axes are sorted in ascending order and arrays use (time, lat, lon).
    """

    path: Path
    relative_path: str
    times: list[datetime]
    lats: np.ndarray
    lons: np.ndarray
    tec: np.ndarray
    rms: np.ndarray
    tec_maps: int
    rms_maps: int
    height_km: float
    exponent: int
    interval_seconds: float
    tec_missing: int
    rms_missing: int

    @property
    def has_rms(self) -> bool:
        return self.rms_maps > 0 and bool(np.isfinite(self.rms).any())

    @property
    def epoch_count(self) -> int:
        return len(self.times)

    @property
    def lat_count(self) -> int:
        return int(self.lats.size)

    @property
    def lon_count(self) -> int:
        return int(self.lons.size)

    @property
    def lat_step(self) -> float:
        return float(np.diff(self.lats).mean())

    @property
    def lon_step(self) -> float:
        return float(np.diff(self.lons).mean())

    @property
    def tec_range(self) -> tuple[float, float] | None:
        return _finite_range(self.tec)

    @property
    def rms_range(self) -> tuple[float, float] | None:
        return _finite_range(self.rms)


@dataclass(slots=True)
class FileEntry:
    """A candidate file in the scanned directory tree."""

    path: Path
    relative_path: str
    dataset: IonexDataset | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.dataset is not None

    @property
    def status(self) -> str:
        if self.dataset is not None:
            return "OK" if self.dataset.has_rms else "OK · без RMS"
        error = self.error or "Ошибка чтения"
        if "только двумерные" in error.lower():
            return "Только 2D"
        if "global" in error.lower() or "глобальной" in error.lower() or "долгот" in error.lower():
            return "Не глобальная"
        if "нет карт tec" in error.lower():
            return "Нет карт TEC"
        if "end of header" in error.lower() or "ionex version" in error.lower() or "заголовк" in error.lower():
            return "Не IONEX"
        if "поврежд" in error.lower() or "распаковать" in error.lower() or "разобрать" in error.lower():
            return "Повреждён"
        return "Ошибка"


def _finite_range(array: np.ndarray) -> tuple[float, float] | None:
    finite = array[np.isfinite(array)]
    if finite.size == 0:
        return None
    return float(finite.min()), float(finite.max())
