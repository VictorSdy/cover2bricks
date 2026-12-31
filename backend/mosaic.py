"""Image -> LEGO mosaic: colour mapping, seam connectors, parts list, preview.

Everything is made of 1x1 plates on 32x32 baseplates. A 64x64 mosaic uses four
baseplates; 1x2 plates laid across the seams hold them together. Each of those
replaces two neighbouring 1x1 plates of the same colour, so they are invisible.
"""

import csv
import io
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from color import ciede2000, rgb_to_lab
from palette import load_palette

PLATE = 32              # studs per baseplate side
CONNECTOR_SPACING = 4   # one connector per run of 4 studs along each seam
STUD_CM = 0.8

BASEPLATE_CODE = 6061048  # part 3811, 32x32
BASEPLATE_RGB = (150, 150, 150)

Cell = Tuple[int, int]  # (row, column), 0-based


@dataclass(frozen=True)
class Mosaic:
    indices: np.ndarray                  # (n, n) palette indices
    connectors: List[Tuple[Cell, Cell]]  # pairs of cells covered by a 1x2 plate

    @property
    def size(self) -> int:
        return self.indices.shape[0]

    @property
    def rgb(self) -> np.ndarray:
        colors = np.array([c.rgb for c in load_palette()], dtype=np.uint8)
        return colors[self.indices]


def image_to_brick_matrix(
    img: Image.Image, bricks: int = PLATE, crop_box: Optional[Tuple[int, int, int, int]] = None
) -> np.ndarray:
    """Crop to a square and shrink to one RGB pixel per stud."""
    img = ImageOps.exif_transpose(img)
    if crop_box:
        img = img.crop(crop_box)
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
        # Transparent areas become white rather than an arbitrary hidden colour
        rgba = img.convert("RGBA")
        img = Image.new("RGBA", rgba.size, "white")
        img.alpha_composite(rgba)
    side = min(img.size)
    left, top = (img.width - side) // 2, (img.height - side) // 2
    img = img.convert("RGB").crop((left, top, left + side, top + side))
    return np.asarray(img.resize((bricks, bricks), Image.LANCZOS))


def _reduce_colors(distances: np.ndarray, max_colors: int) -> np.ndarray:
    """Drop the least useful colour until max_colors remain; return those kept."""
    kept = np.unique(distances.argmin(axis=1))
    while len(kept) > max_colors:
        d = distances[:, kept]
        nearest = d.argmin(axis=1)
        two_best = np.partition(d, 1, axis=1)
        penalty = np.bincount(
            nearest, weights=two_best[:, 1] - two_best[:, 0], minlength=len(kept)
        )
        kept = np.delete(kept, penalty.argmin())
    return kept


def _dither(lab: np.ndarray, palette_lab: np.ndarray) -> np.ndarray:
    """Floyd-Steinberg error diffusion in L*a*b*, on alternating row directions."""
    h, w, _ = lab.shape
    work = lab.copy()
    out = np.empty((h, w), dtype=int)
    for y in range(h):
        step = 1 if y % 2 == 0 else -1
        for x in range(w)[::step]:
            best = ((palette_lab - work[y, x]) ** 2).sum(axis=1).argmin()
            out[y, x] = best
            error = work[y, x] - palette_lab[best]
            for dy, dx, weight in ((0, step, 7), (1, -step, 3), (1, 0, 5), (1, step, 1)):
                if y + dy < h and 0 <= x + dx < w:
                    work[y + dy, x + dx] += error * weight / 16
    return out


def map_to_palette(
    matrix_rgb: np.ndarray, max_colors: Optional[int] = None, dither: bool = False
) -> np.ndarray:
    """Return the (h, w) matrix of nearest palette indices."""
    h, w, _ = matrix_rgb.shape
    lab = rgb_to_lab(matrix_rgb)
    palette_lab = rgb_to_lab([c.rgb for c in load_palette()])
    distances = ciede2000(lab.reshape(-1, 1, 3), palette_lab[None])

    kept = np.arange(len(palette_lab))
    if max_colors:
        kept = _reduce_colors(distances, max_colors)
    if dither:
        return kept[_dither(lab, palette_lab[kept])]
    return kept[distances[:, kept].argmin(axis=1)].reshape(h, w)


def place_connectors(indices: np.ndarray) -> Tuple[np.ndarray, List[Tuple[Cell, Cell]]]:
    """Choose where 1x2 plates bridge the seams between baseplates.

    Each run of CONNECTOR_SPACING studs gets one connector, on a pair that already
    shares a colour if there is one. Otherwise the closest-looking pair is used and
    one of its studs takes the colour of the other.
    """
    n = indices.shape[0]
    indices = indices.copy()
    palette_lab = rgb_to_lab([c.rgb for c in load_palette()])
    difference = ciede2000(palette_lab[:, None], palette_lab[None])

    connectors: List[Tuple[Cell, Cell]] = []
    used = set()
    for seam in range(PLATE, n, PLATE):
        for vertical in (True, False):
            for start in range(0, n, CONNECTOR_SPACING):
                pairs = [
                    ((k, seam - 1), (k, seam)) if vertical else ((seam - 1, k), (seam, k))
                    for k in range(start, start + CONNECTOR_SPACING)
                ]
                # Seams cross in the middle: never cover a stud twice
                pairs = [p for p in pairs if not used & set(p)]
                a, b = min(pairs, key=lambda p: difference[indices[p[0]], indices[p[1]]])
                indices[b] = indices[a]
                connectors.append((a, b))
                used |= {a, b}
    return indices, connectors


def build_mosaic(
    img: Image.Image,
    bricks: int = PLATE,
    crop_box: Optional[Tuple[int, int, int, int]] = None,
    max_colors: Optional[int] = None,
    dither: bool = False,
) -> Mosaic:
    matrix = image_to_brick_matrix(img, bricks, crop_box)
    return Mosaic(*place_connectors(map_to_palette(matrix, max_colors, dither)))


def parts_list(mosaic: Mosaic) -> List[Dict]:
    """Every part to order: 1x1 plates (most used first), 1x2 plates, baseplates."""
    palette = load_palette()
    studs = np.bincount(mosaic.indices.ravel(), minlength=len(palette))
    doubles = np.zeros_like(studs)
    for a, _ in mosaic.connectors:
        doubles[mosaic.indices[a]] += 1

    def entries(kind, counts):
        return [
            {
                "kind": kind,
                "index": int(i),
                "code": getattr(palette[i], kind),
                "name": palette[i].name,
                "rgb": palette[i].rgb,
                "count": int(counts[i]),
            }
            for i in np.argsort(-counts, kind="stable") if counts[i] > 0
        ]

    baseplates = {
        "kind": "baseplate",
        "index": None,
        "code": BASEPLATE_CODE,
        "name": "Medium Stone Grey",
        "rgb": BASEPLATE_RGB,
        "count": (mosaic.size // PLATE) ** 2,
    }
    return entries("plate_1x1", studs - 2 * doubles) + entries("plate_1x2", doubles) + [baseplates]


def parts_csv(parts: List[Dict]) -> bytes:
    """CSV accepted by the LEGO Pick a Brick list upload."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["elementId", "quantity"])
    writer.writerows((p["code"], p["count"]) for p in parts)
    return out.getvalue().encode("utf-8")


def render_preview(mosaic: Mosaic, cell_size: int = 16) -> Image.Image:
    """Draw the mosaic with round studs lit from the top left."""
    axis = (np.arange(cell_size) + 0.5) / cell_size - 0.5
    x, y = np.meshgrid(axis, axis)
    radius = np.hypot(x, y)
    # Brightness offsets for one cell: lit/shaded stud rim, darker gap between plates
    rim = np.clip(1 - np.abs(radius - 0.31) * cell_size / 1.5, 0, 1)
    shade = rim * -(x + y) / np.maximum(radius, 1e-6) * 38
    edge = 0.5 - np.maximum(np.abs(x), np.abs(y)) < 1 / cell_size
    shade = np.where(edge, -14, shade)

    n = mosaic.size
    big = mosaic.rgb.repeat(cell_size, axis=0).repeat(cell_size, axis=1).astype(np.float64)
    big += np.tile(shade, (n, n))[..., None]
    return Image.fromarray(big.clip(0, 255).astype(np.uint8))


def png_bytes(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
