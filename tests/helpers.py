"""Small self-contained IONEX 1.0 files for deterministic unit tests."""

from __future__ import annotations

import gzip
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np


def _line(value: str, label: str) -> str:
    return f"{value:<60}{label:<20}\n"


def _map_record(index: int, label: str) -> str:
    return _line(f"{index:6d}", label)


def _epoch(moment: datetime) -> str:
    return (
        f"{moment.year:6d}{moment.month:6d}{moment.day:6d}"
        f"{moment.hour:6d}{moment.minute:6d}{moment.second:6d}"
    )


def make_ionex(
    path: str | Path,
    *,
    with_rms: bool = True,
    maps: int = 2,
    interval_seconds: int = 7200,
    start: datetime = datetime(2024, 1, 1, 0, 0, 0),
    corrupted: str | None = None,
) -> Path:
    """Write a globally gridded, 2-D IONEX 1.0 product.

    Missing samples use the standard raw value 9999.  Values are deliberately
    small integers so tests can assert exact TECU values after spinifex scaling.
    """

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lats_desc = np.round(np.arange(87.5, -87.5 - 0.01, -2.5), 1)
    lons = np.round(np.arange(-180.0, 180.0 + 0.01, 5.0), 1)
    nlat, nlon = lats_desc.size, lons.size
    tec_raw = np.full((maps, nlat, nlon), 100, dtype=int)
    tec_raw[0, 0, 0] = 9999
    tec_raw[0, 0, 5] = 600
    for t in range(maps):
        tec_raw[t] += t * 50
    # RMS of 5.0/8.0 TECU also guards against spinifex's optional UQ(R)G RMS
    # correction: the viewer must display values read from the file unchanged.
    rms_raw = np.full((maps, nlat, nlon), 50, dtype=int)
    rms_raw[0, 1, 2] = 9999
    rms_raw[0, 2, 3] = 0
    if maps > 1:
        rms_raw[1] = 80

    pieces: list[str] = []
    pieces.append(_line("     1.0            IONOSPHERE MAPS     MIX", "IONEX VERSION / TYPE"))
    pieces.append(_line("IONEXViewer tests   test                01-jan-24 00:00", "PGM / RUN BY / DATE"))
    pieces.append(_line("test product", "DESCRIPTION"))
    pieces.append(_line(_epoch(start), "EPOCH OF FIRST MAP"))
    pieces.append(_line(_epoch(start + timedelta(seconds=interval_seconds * (maps - 1))), "EPOCH OF LAST MAP"))
    pieces.append(_line(f"{interval_seconds:6d}", "INTERVAL"))
    pieces.append(_line(f"{maps:6d}", "# OF MAPS IN FILE"))
    pieces.append(_line("  COSZ", "MAPPING FUNCTION"))
    pieces.append(_line("     0.0", "ELEVATION CUTOFF"))
    pieces.append(_line("   6371.0", "BASE RADIUS"))
    pieces.append(_line("     2", "MAP DIMENSION"))
    pieces.append(_line("   450.0 450.0   0.0", "HGT1 / HGT2 / DHGT"))
    pieces.append(_line("    87.5 -87.5  -2.5", "LAT1 / LAT2 / DLAT"))
    pieces.append(_line("  -180.0 180.0   5.0", "LON1 / LON2 / DLON"))
    pieces.append(_line("    -1", "EXPONENT"))
    pieces.append(_line("TEC values in 0.1 TECU; 9999 if no value available", "COMMENT"))
    pieces.append(_line("", "END OF HEADER"))

    for label, raw in (("TEC", tec_raw), ("RMS", rms_raw if with_rms else None)):
        if raw is None:
            continue
        for t in range(maps):
            moment = start + timedelta(seconds=interval_seconds * t)
            pieces.append(_map_record(t + 1, f"START OF {label} MAP"))
            pieces.append(_line(_epoch(moment), "EPOCH OF CURRENT MAP"))
            for i, lat in enumerate(lats_desc):
                # spinifex reads six-character fields starting at column 3
                # (offset 2), exactly as in official IGS products.
                geo = "  " + f"{lat:6.1f}{lons[0]:6.1f}{lons[-1]:6.1f}{5.0:6.1f}{450.0:6.1f}"
                pieces.append(_line(geo, "LAT/LON1/LON2/DLON/H"))
                flat = raw[t, i]
                for start_index in range(0, nlon, 16):
                    row = flat[start_index : start_index + 16]
                    pieces.append("".join(f"{int(value):5d}" for value in row) + "\n")
            pieces.append(_map_record(t + 1, f"END OF {label} MAP"))

    text = "".join(pieces)
    if corrupted == "no_header_end":
        text = text.replace("END OF HEADER", "BROKEN HEADER  ")
    elif corrupted == "truncate":
        text = text[: len(text) * 2 // 3]
    elif corrupted == "wrong_dimension":
        text = text.replace("     2" + " " * 54 + "MAP DIMENSION", "     3" + " " * 54 + "MAP DIMENSION")
    elif corrupted == "declared_maps":
        text = text.replace("     2" + " " * 54 + "# OF MAPS IN FILE", "     4" + " " * 54 + "# OF MAPS IN FILE")

    if path.suffix.lower() == ".gz":
        with gzip.open(path, "wt", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    else:
        path.write_text(text, encoding="utf-8", newline="\n")
    return path
