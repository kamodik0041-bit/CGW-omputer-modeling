"""Generate the application icon (committed as a build asset)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "ionex_viewer" / "assets" / "ionex.ico"


def lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def palette(t: float) -> tuple[int, int, int]:
    stops = [
        (0.0, (39, 8, 17)),
        (0.35, (104, 23, 40)),
        (0.58, (181, 46, 61)),
        (0.78, (231, 86, 78)),
        (0.93, (255, 146, 104)),
        (1.0, (255, 204, 147)),
    ]
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if p0 <= t <= p1:
            return lerp(c0, c1, (t - p0) / (p1 - p0))
    return stops[-1][1]


def main() -> None:
    size = 1024
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((72, 92, 952, 972), 205, fill=(0, 0, 0, 140))
    shadow = shadow.filter(ImageFilter.GaussianBlur(24))
    image.alpha_composite(shadow)

    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((64, 62, 960, 958), 205, fill=(25, 12, 17, 255))
    draw.rounded_rectangle((64, 62, 960, 958), 205, outline=(90, 40, 54, 255), width=12)

    # A rounded map-like "field" with bilinear colour cells.
    x0, y0, x1, y1 = 184, 188, 840, 690
    cells_x, cells_y = 16, 10
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((x0, y0, x1, y1), 62, fill=255)
    field = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    fd = ImageDraw.Draw(field)
    cw = (x1 - x0) / cells_x
    ch = (y1 - y0) / cells_y
    for j in range(cells_y):
        for i in range(cells_x):
            # Two soft maxima resembling a TEC distribution.
            cx1, cy1 = 0.27, 0.40
            cx2, cy2 = 0.79, 0.62
            dx1 = (i + 0.5) / cells_x - cx1
            dy1 = (j + 0.5) / cells_y - cy1
            dx2 = (i + 0.5) / cells_x - cx2
            dy2 = (j + 0.5) / cells_y - cy2
            v = 0.75 * math.exp(-(dx1 * dx1 / 0.06 + dy1 * dy1 / 0.055))
            v += 0.42 * math.exp(-(dx2 * dx2 / 0.045 + dy2 * dy2 / 0.065))
            v = min(1.0, max(0.0, v))
            color = palette(v)
            fd.rectangle(
                (round(x0 + i * cw) - 2, round(y0 + j * ch) - 2, round(x0 + (i + 1) * cw) + 2, round(y0 + (j + 1) * ch) + 2),
                fill=color + (255,),
            )
    field = field.filter(ImageFilter.GaussianBlur(10))
    field.putalpha(mask)
    image.alpha_composite(field)

    # White observation-point ring.
    draw = ImageDraw.Draw(image)
    draw.ellipse((550, 384, 612, 446), outline=(255, 255, 255, 255), width=15)

    # Time-series motif below the heatmap.
    pts = [(204, 822), (291, 790), (373, 812), (455, 748), (540, 770), (622, 712), (708, 738), (818, 694)]
    draw.line(pts, fill=(255, 122, 112, 255), width=25, joint="curve")
    rp = [(204, 866), (291, 850), (373, 858), (455, 826), (540, 842), (622, 810), (708, 824), (818, 800)]
    draw.line(rp, fill=(228, 178, 92, 255), width=16, joint="curve")
    for x, y in pts:
        draw.ellipse((x - 16, y - 16, x + 16, y + 16), fill=(255, 122, 112, 255))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.resize((256, 256), Image.Resampling.LANCZOS).save(
        OUT,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    preview = ROOT / "docs" / "icon-preview.png"
    preview.parent.mkdir(parents=True, exist_ok=True)
    image.resize((256, 256), Image.Resampling.LANCZOS).save(preview)
    # Small white check mark for the dark QCheckBox indicator.
    check = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(check).line(
        [(12, 31), (25, 43), (48, 16)],
        fill=(255, 255, 255, 255),
        width=9,
        joint="curve",
    )
    check.resize((15, 15), Image.Resampling.LANCZOS).save(OUT.parent / "check.png")
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
