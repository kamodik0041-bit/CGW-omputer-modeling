"""Sampling and merging of selected IONEX datasets (no interpolation)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from .models import IonexDataset


@dataclass(slots=True)
class PointSeries:
    """Values at the nearest grid node of every selected dataset."""

    times: list[datetime]
    tec: np.ndarray
    rms: np.ndarray
    latitude: float
    longitude: float
    node_latitude: float
    node_longitude: float
    contributing_files: int


def nearest_grid_indices(dataset: IonexDataset, latitude: float, longitude: float) -> tuple[int, int]:
    """Return (lat_index, lon_index) of the nearest node; no interpolation."""

    ilat = int(np.abs(dataset.lats - float(latitude)).argmin())
    ilon = int(np.abs(dataset.lons - float(longitude)).argmin())
    return ilat, ilon


def point_series(datasets: list[IonexDataset], latitude: float, longitude: float) -> PointSeries:
    """Merge epochs of the selected files and sample each at the nearest node.

    IGS daily maps contain both 00:00 of their own day and 00:00 of the next
    day.  When adjacent days are selected, the shared boundary epoch is shown
    once; preference is given to the file that starts at that epoch.
    """

    best: dict[datetime, tuple[tuple[int, int], float, float]] = {}
    node_lat = float(latitude)
    node_lon = float(longitude)
    for file_order, dataset in enumerate(datasets):
        ilat, ilon = nearest_grid_indices(dataset, latitude, longitude)
        if file_order == 0:
            node_lat = float(dataset.lats[ilat])
            node_lon = float(dataset.lons[ilon])
        tec_here = dataset.tec[:, ilat, ilon]
        rms_here = dataset.rms[:, ilat, ilon]
        for epoch_index, epoch in enumerate(dataset.times):
            # Lower rank wins: an epoch that opens a daily file is canonical.
            rank = (0 if epoch_index == 0 else 1, file_order)
            value = (rank, float(tec_here[epoch_index]), float(rms_here[epoch_index]))
            previous = best.get(epoch)
            if previous is None or value[0] < previous[0]:
                best[epoch] = value
    ordered = sorted(best.items(), key=lambda item: item[0])
    times = [item[0] for item in ordered]
    tec = np.asarray([item[1][1] for item in ordered], dtype=np.float64)
    rms = np.asarray([item[1][2] for item in ordered], dtype=np.float64)
    return PointSeries(
        times=times,
        tec=tec,
        rms=rms,
        latitude=float(latitude),
        longitude=float(longitude),
        node_latitude=node_lat,
        node_longitude=node_lon,
        contributing_files=len(datasets),
    )


def selected_value_range(datasets: list[IonexDataset], quantity: str) -> tuple[float, float] | None:
    """Colour limits shared by all maps of a selected dataset group.

    ``quantity`` is ``"tec"`` or ``"rms"``.  Missing values (NaN) and absent
    RMS maps are excluded.  No percentile clipping or derived values are used.
    """

    if quantity not in {"tec", "rms"}:
        raise ValueError("quantity must be 'tec' or 'rms'")
    minima: list[float] = []
    maxima: list[float] = []
    for dataset in datasets:
        array = dataset.tec if quantity == "tec" else dataset.rms
        finite = array[np.isfinite(array)]
        if finite.size:
            minima.append(float(finite.min()))
            maxima.append(float(finite.max()))
    if not minima:
        return None
    return min(minima), max(maxima)


def expanded_limits(limits: tuple[float, float]) -> tuple[float, float]:
    """Return a drawable interval if every valid sample has the same value."""

    low, high = limits
    if high > low:
        return low, high
    pad = max(abs(low) * 0.02, 0.5)
    return low - pad, high + pad


def format_step(seconds: float) -> str:
    """Human-readable cadence of a daily IONEX file."""

    if seconds <= 0:
        return "—"
    if seconds < 60:
        return f"{seconds:g} с"
    if seconds < 3600:
        return f"{seconds / 60:g} мин"
    hours = seconds / 3600
    return f"{hours:g} ч"


def format_interval(start: datetime, end: datetime) -> str:
    if start.date() == end.date():
        return f"{start:%d.%m.%Y} · {start:%H:%M}–{end:%H:%M} UTC"
    return f"{start:%d.%m.%Y %H:%M} — {end:%d.%m.%Y %H:%M} UTC"
