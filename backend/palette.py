"""LEGO colour palette, loaded from colorspalette.csv.

Columns: value (element id of the 1x1 plate), children (LEGO colour name),
rgb (#RRGGBB), plate_1x2 (element id of the 1x2 plate in the same colour).
"""

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Tuple

CSV_PATH = Path(__file__).parent / "colorspalette.csv"

RGB = Tuple[int, int, int]


@dataclass(frozen=True)
class LegoColor:
    name: str
    rgb: RGB
    plate_1x1: int
    plate_1x2: int


@lru_cache(maxsize=1)
def load_palette() -> Tuple[LegoColor, ...]:
    # utf-8-sig: tolerate the BOM that spreadsheet editors add
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        return tuple(
            LegoColor(
                name=row["children"].strip(),
                rgb=tuple(bytes.fromhex(row["rgb"].strip().lstrip("#"))),
                plate_1x1=int(row["value"]),
                plate_1x2=int(row["plate_1x2"]),
            )
            for row in csv.DictReader(f)
        )
