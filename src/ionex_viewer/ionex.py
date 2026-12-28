"""IONEX discovery and reading.

Actual map decoding is delegated to spinifex 2.1 (``read_ionex``).  This
module only supplies the small amount of header inspection that spinifex does
not expose, filters unsupported products and converts spinifex's arrays to the
layout used by the viewer.
"""

from __future__ import annotations

import gzip
import io
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np
from spinifex.ionospheric.ionex_parser import read_ionex
from spinifex.ionospheric.tec_data import IonexOptions
from unlzw_cython import unlzw

from .models import FileEntry, IonexDataset


_RAW_EXTENSIONS = {".i", ".inx", ".ionex"}
_ARCHIVE_EXTENSIONS = {".z", ".gz"}
_LEGACY_SUFFIX = re.compile(r"\.\d{2}i$", re.IGNORECASE)
_PRUNED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist"}
_SPINIFEX_OPTIONS = IonexOptions(prefix="", correct_uqrg_rms=False)


class IonexReadError(Exception):
    """A user-facing reason why a file cannot be shown."""


@dataclass(slots=True)
class HeaderInfo:
    version: str
    exponent: int
    dimension: int
    declared_maps: int
    tec_starts: int
    tec_ends: int
    rms_starts: int
    rms_ends: int


def is_ionex_candidate(path: Path) -> bool:
    """Return True for names that can plausibly be IONEX products."""

    name = path.name.lower()
    suffix = path.suffix.lower()
    if suffix in _ARCHIVE_EXTENSIONS or suffix in _RAW_EXTENSIONS:
        return True
    return bool(_LEGACY_SUFFIX.search(name))


def discover_files(root: Path) -> list[Path]:
    """Recursively list IONEX candidates without following directory links."""

    root = Path(root)
    if not root.is_dir():
        return []
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d.lower() not in _PRUNED_DIRS
        )
        for name in filenames:
            path = Path(dirpath) / name
            if path.is_file() and is_ionex_candidate(path):
                found.append(path)
    return sorted(found, key=lambda p: str(p.relative_to(root)).casefold())


def _open_text(path: Path) -> io.TextIOBase:
    suffix = path.suffix
    if suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    if suffix == ".Z":
        return io.StringIO(unlzw(path.read_bytes()).decode("utf-8", errors="replace"))
    return path.open("r", encoding="utf-8", errors="replace")


def _parse_int_field(record: str, label: str) -> int:
    parts = record.strip().split()
    if not parts:
        raise IonexReadError(f"Пустое поле {label} в заголовке IONEX.")
    try:
        return int(float(parts[0]))
    except ValueError as exc:
        raise IonexReadError(f"Некорректное поле {label} в заголовке IONEX.") from exc


def _inspect_header_and_counts(path: Path) -> HeaderInfo:
    version = ""
    exponent: int | None = None
    dimension: int | None = None
    declared_maps: int | None = None
    tec_starts = tec_ends = rms_starts = rms_ends = 0
    header_found = False
    try:
        with _open_text(path) as stream:
            for raw in stream:
                line = raw.rstrip("\r\n")
                label = line[60:80]
                if not header_found:
                    if "IONEX VERSION / TYPE" in label and not version:
                        version = line[:60].split()[0] if line[:60].split() else ""
                    elif "EXPONENT" in label:
                        exponent = _parse_int_field(line[:60], "EXPONENT")
                    elif "MAP DIMENSION" in label:
                        dimension = _parse_int_field(line[:60], "MAP DIMENSION")
                    elif "# OF MAPS IN FILE" in label:
                        declared_maps = _parse_int_field(line[:60], "# OF MAPS IN FILE")
                    if "END OF HEADER" in label:
                        header_found = True
                    continue
                if "START OF TEC MAP" in label:
                    tec_starts += 1
                elif "END OF TEC MAP" in label:
                    tec_ends += 1
                elif "START OF RMS MAP" in label:
                    rms_starts += 1
                elif "END OF RMS MAP" in label:
                    rms_ends += 1
    except IonexReadError:
        raise
    except Exception as exc:
        suffix = path.suffix
        if suffix == ".Z":
            raise IonexReadError("Не удалось распаковать архив .Z (повреждён или не является LZW-архивом).") from exc
        if suffix == ".gz":
            raise IonexReadError("Не удалось распаковать gzip-файл.") from exc
        raise IonexReadError("Не удалось прочитать файл как текст IONEX.") from exc
    if not header_found:
        raise IonexReadError("Не найден END OF HEADER: файл не является IONEX или повреждён.")
    if not version:
        raise IonexReadError("В заголовке отсутствует IONEX VERSION / TYPE.")
    if exponent is None or dimension is None or declared_maps is None:
        raise IonexReadError("В заголовке отсутствуют обязательные поля EXPONENT / MAP DIMENSION / # OF MAPS.")
    return HeaderInfo(version, exponent, dimension, declared_maps, tec_starts, tec_ends, rms_starts, rms_ends)


def inspect_file(path: Path, relative_path: str | None = None) -> FileEntry:
    """Read one candidate file and return either a dataset or a clear error."""

    path = Path(path)
    rel = relative_path or path.name
    try:
        dataset = _read_dataset(path, rel)
    except IonexReadError as exc:
        return FileEntry(path=path, relative_path=rel, error=str(exc))
    except Exception as exc:  # defensive: a malformed product must not stop a scan
        return FileEntry(path=path, relative_path=rel, error=f"Не удалось разобрать IONEX: {str(exc)[:180]}")
    return FileEntry(path=path, relative_path=rel, dataset=dataset)


def scan_directory(root: Path) -> list[FileEntry]:
    root = Path(root)
    return [inspect_file(p, str(p.relative_to(root))) for p in discover_files(root)]


def _read_dataset(path: Path, relative_path: str) -> IonexDataset:
    info = _inspect_header_and_counts(path)
    if info.dimension != 2:
        raise IonexReadError("Поддерживаются только двумерные карты (MAP DIMENSION = 2).")
    if info.tec_starts == 0:
        raise IonexReadError("В файле нет карт TEC.")
    if info.tec_starts != info.declared_maps or info.tec_ends != info.tec_starts:
        raise IonexReadError(
            f"Повреждённый файл: заявлено карт TEC {info.declared_maps}, найдено {info.tec_starts}, завершено {info.tec_ends}."
        )
    if info.rms_starts != info.rms_ends or info.rms_starts > info.tec_starts:
        raise IonexReadError("Повреждённый файл: блоки RMS неполны или их число не совпадает с числом карт TEC.")

    try:
        data = read_ionex(path, options=_SPINIFEX_OPTIONS)
    except Exception as exc:
        raise IonexReadError(f"spinifex не смог разобрать IONEX: {str(exc)[:180]}") from exc

    if int(data.dims) != 2:
        raise IonexReadError("Поддерживаются только двумерные карты (MAP DIMENSION = 2).")
    if len(data.times) != info.declared_maps:
        raise IonexReadError("Число эпох не совпадает с числом карт в заголовке.")
    if len(data.h) != 1:
        raise IonexReadError("Поддерживаются карты только для одного слоя высот.")
    if data.tec.ndim != 3 or data.tec.shape != data.rms.shape:
        raise IonexReadError("Неожиданная размерность массивов TEC/RMS.")
    # Public spinifex layout: (time, longitude, latitude).
    expected = (len(data.times), len(data.lons), len(data.lats))
    if data.tec.shape != expected:
        raise IonexReadError("Размерность массивов не соответствует сетке из заголовка.")

    lats = np.asarray(data.lats, dtype=np.float64)
    lons = np.asarray(data.lons, dtype=np.float64)
    if lats.size < 2 or lons.size < 2:
        raise IonexReadError("Сетка карты слишком мала.")
    if not _is_regular(lats) or not _is_regular(lons):
        raise IonexReadError("Неравномерная или некорректная координатная сетка.")
    # Keep only global 2-D maps: all longitudes and both hemispheres must be present.
    if lats.min() > -85.0 or lats.max() < 85.0 or lons.min() > -175.0 or lons.max() < 175.0:
        raise IonexReadError("Карта не является глобальной (нужны широты до ±85° и долготы до ±175°).")
    if lons.min() < -180.5 or lons.max() > 180.5:
        raise IonexReadError("Поддерживаются глобальные сетки в диапазоне долгот −180…180°.")

    lat_order = np.argsort(lats)
    lon_order = np.argsort(lons)
    lats = lats[lat_order]
    lons = lons[lon_order]

    # spinifex stores (time, lon, lat); the viewer uses (time, lat, lon).
    raw_tec = data.tec.transpose(0, 2, 1)
    raw_rms = data.rms.transpose(0, 2, 1)
    tec = np.array(raw_tec[:, lat_order, :][:, :, lon_order], dtype=np.float64, copy=True)
    rms = np.array(raw_rms[:, lat_order, :][:, :, lon_order], dtype=np.float64, copy=True)

    sentinel = 9999.0 * (10.0 ** info.exponent)
    tolerance = max(1e-9, abs(sentinel) * 1e-10)
    tec_missing_mask = np.isclose(tec, sentinel, rtol=0.0, atol=tolerance)
    rms_missing_mask = np.isclose(rms, sentinel, rtol=0.0, atol=tolerance)
    tec[tec_missing_mask] = np.nan
    rms[rms_missing_mask] = np.nan
    if np.isinf(tec).any() or np.isinf(rms).any():
        raise IonexReadError("В данных встречаются недопустимые значения бесконечности.")

    times = [t.datetime for t in data.times]
    if any(t is None for t in times):
        raise IonexReadError("Не удалось преобразовать эпохи IONEX.")
    if any(times[i] >= times[i + 1] for i in range(len(times) - 1)):
        # spinifex builds the time axis from header order; crossing a year is fine,
        # but duplicates or time going backwards indicate a malformed header.
        raise IonexReadError("Эпохи в файле не возрастают.")

    intervals = [(times[i + 1] - times[i]).total_seconds() for i in range(len(times) - 1)]
    interval_seconds = float(np.median(intervals)) if intervals else 0.0
    if intervals and any(abs(v - interval_seconds) > 1.0 for v in intervals):
        raise IonexReadError("Эпохи карт в файле имеют разный шаг.")

    return IonexDataset(
        path=path,
        relative_path=relative_path,
        times=times,
        lats=lats,
        lons=lons,
        tec=tec,
        rms=rms,
        tec_maps=info.tec_starts,
        rms_maps=info.rms_starts,
        height_km=float(np.asarray(data.h, dtype=float).ravel()[0]),
        exponent=info.exponent,
        interval_seconds=interval_seconds,
        tec_missing=int(np.isnan(tec).sum()),
        rms_missing=int(np.isnan(rms).sum()),
    )


def _is_regular(values: np.ndarray) -> bool:
    if not np.isfinite(values).all():
        return False
    diffs = np.diff(values)
    if diffs.size == 0 or not np.all(diffs != 0):
        return False
    return bool(np.allclose(diffs, diffs[0], rtol=1e-7, atol=1e-9))


def iter_valid_entries(entries: list[FileEntry]) -> Iterator[FileEntry]:
    for entry in entries:
        if entry.ok:
            yield entry
