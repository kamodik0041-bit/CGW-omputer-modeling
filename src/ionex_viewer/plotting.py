"""Matplotlib rendering of TEC/RMS maps and synchronised time-series panels."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from .models import IonexDataset
from .series import PointSeries, expanded_limits


COLORS = {
    "figure": "#13080C",
    "axes": "#180B10",
    "text": "#F4E6E8",
    "muted": "#C0A0A7",
    "grid": "#3D212B",
    "spines": "#5B2D3C",
    "missing": "#756B6D",
    "tec": "#FF6B61",
    "rms": "#E4B25C",
    "band": "#FF6B61",
}


def ionex_colormap() -> LinearSegmentedColormap:
    """Sequential dark-blue → red palette used for both TEC and RMS maps."""

    stops = [
        (0.00, "#06183D"),
        (0.16, "#123767"),
        (0.34, "#205E8E"),
        (0.48, "#5C95B0"),
        (0.60, "#B8CFCA"),
        (0.72, "#F0D69E"),
        (0.84, "#F19A68"),
        (0.93, "#E75A45"),
        (1.00, "#D7263D"),
    ]
    return LinearSegmentedColormap.from_list("ionex_blue_red", stops, N=256)


IONEX_CMAP = ionex_colormap()


class PlotDataError(Exception):
    """No drawable finite values are available."""


def format_utc(moment: datetime) -> str:
    return moment.strftime("%d.%m.%Y %H:%M UTC")


def format_point(latitude: float, longitude: float) -> str:
    ns = "с.ш." if latitude >= 0 else "ю.ш."
    ew = "в.д." if longitude >= 0 else "з.д."
    return f"{abs(latitude):.2f}° {ns}, {abs(longitude):.2f}° {ew}"


def prepare_figure(figure: Figure) -> None:
    figure.clear()
    figure.set_facecolor(COLORS["figure"])
    figure.set_layout_engine("constrained")


def render_message(figure: Figure, title: str, message: str) -> None:
    """Render a calm, readable empty state inside the plot card."""

    prepare_figure(figure)
    ax = figure.add_subplot(111)
    ax.set_facecolor(COLORS["figure"])
    ax.axis("off")
    ax.text(
        0.5,
        0.56,
        title,
        transform=ax.transAxes,
        color=COLORS["text"],
        fontsize=15,
        fontweight="bold",
        ha="center",
        va="center",
    )
    ax.text(
        0.5,
        0.45,
        message,
        transform=ax.transAxes,
        color=COLORS["muted"],
        fontsize=10.5,
        ha="center",
        va="center",
        wrap=True,
    )


def _style_axes(ax: plt.Axes) -> None:
    ax.set_facecolor(COLORS["axes"])
    ax.tick_params(colors=COLORS["muted"], labelsize=9.5, length=4, width=0.8)
    for spine in ax.spines.values():
        spine.set_color(COLORS["spines"])
        spine.set_linewidth(0.9)
    ax.xaxis.label.set_color(COLORS["muted"])
    ax.yaxis.label.set_color(COLORS["muted"])
    ax.title.set_color(COLORS["text"])


def _draw_global_map(
    ax: plt.Axes,
    dataset: IonexDataset,
    quantity: str,
    epoch_index: int,
    latitude: float,
    longitude: float,
    limits: tuple[float, float] | None,
) -> tuple[object, str]:
    """Draw a TEC or RMS heatmap into an existing axes."""

    if quantity not in {"tec", "rms"}:
        raise ValueError("quantity must be 'tec' or 'rms'")
    if limits is None:
        label = "TEC" if quantity == "tec" else "RMS"
        raise PlotDataError(f"{label} отсутствует или не содержит допустимых значений.")

    values = dataset.tec[epoch_index] if quantity == "tec" else dataset.rms[epoch_index]
    label = "TEC" if quantity == "tec" else "RMS"
    if not np.isfinite(values).any():
        raise PlotDataError(f"На выбранной карте {label} все значения отсутствуют.")

    _style_axes(ax)
    ax.set_facecolor(COLORS["missing"])

    cmap = IONEX_CMAP.copy()
    cmap.set_bad((0.0, 0.0, 0.0, 0.0))
    masked = np.ma.masked_invalid(values)
    vmin, vmax = expanded_limits(limits)
    half_lon = abs(dataset.lon_step) / 2.0
    half_lat = abs(dataset.lat_step) / 2.0
    extent = (
        float(dataset.lons[0]) - half_lon,
        float(dataset.lons[-1]) + half_lon,
        float(dataset.lats[0]) - half_lat,
        float(dataset.lats[-1]) + half_lat,
    )
    image = ax.imshow(
        masked,
        origin="lower",
        extent=extent,
        interpolation="bilinear",
        resample=True,
        cmap=cmap,
        norm=Normalize(vmin=vmin, vmax=vmax),
        aspect="auto",
    )
    ax.set_xlim(-180, 180)
    ax.set_ylim(-90, 90)
    ax.set_xticks([-180, -120, -60, 0, 60, 120, 180])
    ax.set_yticks([-75, -60, -45, -30, -15, 0, 15, 30, 45, 60, 75])
    ax.set_xlabel("Долгота, градусы", fontsize=10.5, labelpad=6)
    ax.set_ylabel("Широта, градусы", fontsize=10.5, labelpad=6)
    moment = format_utc(dataset.times[epoch_index])
    ax.set_title(f"{label}, {moment}", fontsize=13.5, fontweight="bold", pad=12)

    # White ring: the point whose nearest grid node is used by the time series.
    ax.plot(
        [longitude],
        [latitude],
        marker="o",
        markersize=7.5,
        markerfacecolor="none",
        markeredgecolor="#FFFFFF",
        markeredgewidth=1.5,
        linestyle="none",
        zorder=5,
    )

    return image, label


def _style_colorbar(colorbar: object, label: str) -> None:
    colorbar.set_label(f"{label}, TECU", color=COLORS["text"], fontsize=10.5, labelpad=9)
    colorbar.ax.tick_params(colors=COLORS["muted"], labelsize=9.5, length=3)
    colorbar.outline.set_edgecolor(COLORS["spines"])
    colorbar.outline.set_linewidth(0.8)


def render_map(
    figure: Figure,
    dataset: IonexDataset,
    quantity: str,
    epoch_index: int,
    latitude: float,
    longitude: float,
    limits: tuple[float, float] | None,
) -> None:
    """Draw one global TEC or RMS map (single-panel API kept for reuse/tests)."""

    prepare_figure(figure)
    ax = figure.add_subplot(111)
    image, label = _draw_global_map(
        ax, dataset, quantity, epoch_index, latitude, longitude, limits
    )
    _style_colorbar(figure.colorbar(image, ax=ax, fraction=0.036, pad=0.025, aspect=24), label)


def render_maps(
    figure: Figure,
    dataset: IonexDataset,
    epoch_index: int,
    latitude: float,
    longitude: float,
    tec_limits: tuple[float, float] | None,
    rms_limits: tuple[float, float] | None,
) -> None:
    """Draw TEC and RMS maps simultaneously, side by side.

    Each panel uses its own colour bar.  If the product has no RMS values, the
    left TEC map is still shown and the right panel explains why it is empty.
    """

    prepare_figure(figure)
    left, right = figure.subplots(1, 2, gridspec_kw={"wspace": 0.24})
    for ax, quantity, limits in (
        (left, "tec", tec_limits),
        (right, "rms", rms_limits),
    ):
        label = quantity.upper()
        try:
            image, label = _draw_global_map(
                ax, dataset, quantity, epoch_index, latitude, longitude, limits
            )
        except PlotDataError as exc:
            _style_axes(ax)
            ax.set_facecolor(COLORS["figure"])
            ax.set_xticks([])
            ax.set_yticks([])
            if quantity == "rms" and limits is None:
                message = "RMS отсутствует в активном файле"
            else:
                message = str(exc)
            ax.text(
                0.5,
                0.54,
                label,
                transform=ax.transAxes,
                color=COLORS["text"],
                fontsize=15,
                fontweight="bold",
                ha="center",
                va="center",
            )
            ax.text(
                0.5,
                0.45,
                message,
                transform=ax.transAxes,
                color=COLORS["muted"],
                fontsize=10,
                ha="center",
                va="center",
            )
            continue
        _style_colorbar(
            figure.colorbar(image, ax=ax, fraction=0.05, pad=0.035, aspect=22),
            label,
        )


def _plot_line(ax: plt.Axes, times: list[datetime], values: np.ndarray, color: str) -> None:
    finite = np.isfinite(values)
    if not finite.any():
        return
    # NaN values produce a gap, never an invented joining value.
    marker = "o" if finite.sum() <= 80 else None
    ax.plot(
        times,
        values,
        color=color,
        linewidth=1.8,
        marker=marker,
        markersize=3.4,
        markerfacecolor=color,
        markeredgewidth=0,
        zorder=3,
    )


def render_series(figure: Figure, series: PointSeries, show_band: bool) -> None:
    """Draw TEC and RMS simultaneously on two side-by-side synchronised panels."""

    if not series.times:
        raise PlotDataError("Нет эпох для построения временного ряда.")
    prepare_figure(figure)
    left, right = figure.subplots(
        1,
        2,
        sharex=True,
        gridspec_kw={"wspace": 0.2},
    )
    for ax in (left, right):
        _style_axes(ax)
        ax.grid(True, color=COLORS["grid"], linewidth=0.7, alpha=0.58)
        ax.set_axisbelow(True)
        ax.set_xmargin(0.025)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))

    _plot_line(left, series.times, series.tec, COLORS["tec"])
    band_drawn = False
    if show_band and np.isfinite(series.rms).any():
        valid = np.isfinite(series.tec) & np.isfinite(series.rms)
        lower = np.where(valid, series.tec - series.rms, np.nan)
        upper = np.where(valid, series.tec + series.rms, np.nan)
        left.fill_between(
            series.times,
            lower,
            upper,
            color=COLORS["band"],
            alpha=0.24,
            linewidth=0,
            label="TEC ± RMS",
            zorder=1,
        )
        band_drawn = bool(valid.any())
    _plot_line(right, series.times, series.rms, COLORS["rms"])

    left.set_ylabel("TEC, TECU", fontsize=10.5)
    right.set_ylabel("RMS, TECU", fontsize=10.5)
    left.set_xlabel("Время, UTC", fontsize=10.5, labelpad=6)
    right.set_xlabel("Время, UTC", fontsize=10.5, labelpad=6)

    if not np.isfinite(series.rms).any():
        right.text(
            0.5,
            0.53,
            "RMS отсутствует в выбранных файлах",
            transform=right.transAxes,
            color=COLORS["muted"],
            fontsize=10.5,
            ha="center",
            va="center",
        )
    if show_band and not band_drawn:
        # A disabled checkbox is the normal path; this only handles a missing
        # RMS slice while another slice exists.
        left.text(
            0.99,
            0.94,
            "полоса TEC ± RMS недоступна для выбранных эпох",
            transform=left.transAxes,
            color=COLORS["muted"],
            fontsize=8.5,
            ha="right",
            va="top",
        )

    figure.suptitle(
        f"Временной ряд · ближайший узел {format_point(series.node_latitude, series.node_longitude)}",
        color=COLORS["text"],
        fontsize=12.5,
        fontweight="bold",
    )
    locator = mdates.AutoDateLocator(minticks=4, maxticks=9, tz=timezone.utc)
    left.xaxis.set_major_locator(locator)
    left.xaxis.set_major_formatter(FuncFormatter(_date_formatter))
    for axis in (left, right):
        for label in axis.get_xticklabels():
            label.set_rotation(0)
            label.set_ha("center")
            label.set_color(COLORS["muted"])


def _date_formatter(value: float, _position: int) -> str:
    moment = mdates.num2date(value, tz=timezone.utc)
    return moment.strftime("%d.%m\n%H:%M")


def save_png(figure: Figure, path: str | Path) -> None:
    figure.savefig(
        path,
        dpi=200,
        facecolor=figure.get_facecolor(),
        edgecolor="none",
        bbox_inches="tight",
        pad_inches=0.12,
    )
