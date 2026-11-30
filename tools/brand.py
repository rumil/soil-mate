"""Draw the integration's brand images (icon, icon@2x, dark variants) with Pillow.

    uv run python -m tools.brand

A terracotta pot, a two-leaf sprout and a water drop, on a transparent background. Drawn at 4x
and scaled down for smooth edges.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "custom_components" / "soil_mate" / "brand"
POT = (196, 102, 62, 255)
RIM = (168, 84, 50, 255)
LEAF = (76, 175, 80, 255)
LEAF_DARK_MODE = (129, 199, 132, 255)
STEM = (56, 142, 60, 255)
DROP = (33, 150, 243, 255)
DROP_DARK_MODE = (100, 181, 246, 255)


def draw(size: int, dark: bool = False) -> Image.Image:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def box(x0: float, y0: float, x1: float, y1: float) -> list[float]:
        return [x0 * s, y0 * s, x1 * s, y1 * s]

    leaf = LEAF_DARK_MODE if dark else LEAF
    drop = DROP_DARK_MODE if dark else DROP
    # Pot: trapezoid body and a rim.
    d.polygon(
        [(0.24 * s, 0.60 * s), (0.76 * s, 0.60 * s), (0.68 * s, 0.94 * s), (0.32 * s, 0.94 * s)],
        fill=POT,
    )
    d.rounded_rectangle(box(0.20, 0.54, 0.80, 0.63), radius=0.02 * s, fill=RIM)
    # Stem and two leaves.
    d.rectangle(box(0.485, 0.30, 0.515, 0.55), fill=STEM)
    d.ellipse(box(0.24, 0.28, 0.50, 0.42), fill=leaf)
    d.ellipse(box(0.50, 0.20, 0.78, 0.35), fill=leaf)
    # Water drop, top left: a circle with a pointed top.
    d.ellipse(box(0.10, 0.14, 0.26, 0.30), fill=drop)
    d.polygon([(0.11 * s, 0.205 * s), (0.18 * s, 0.04 * s), (0.25 * s, 0.205 * s)], fill=drop)
    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for dark in (False, True):
        prefix = "dark_" if dark else ""
        draw(256, dark).save(OUT / f"{prefix}icon.png", optimize=True)
        draw(512, dark).save(OUT / f"{prefix}icon@2x.png", optimize=True)
    print(f"wrote {sorted(p.name for p in OUT.glob('*.png'))}")


if __name__ == "__main__":
    main()
