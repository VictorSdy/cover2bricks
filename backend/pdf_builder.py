"""Bilingual (EN/FR) A4 build plan.

1. Cover: picture of the result, key figures, tips
2. Parts list with checkboxes; each colour gets the number used in the grids
3. One numbered grid per baseplate, with the colours it needs
4. 64x64 only: assembly page locating the 1x2 plates that join the baseplates
"""

import io
from collections import Counter
from datetime import date

from reportlab.lib.colors import Color, black, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from mosaic import PLATE, STUD_CM, Mosaic, parts_list, render_preview
from palette import load_palette

TEXTS = {
    "en": {
        "title": "LEGO mosaic build plan",
        "size": "Size: {n} x {n} studs, about {cm} x {cm} cm",
        "totals": "{pieces} pieces in {colors} colours, on {plates} baseplate(s)",
        "tips": "Building tips",
        "tip_sort": "Sort the pieces by colour and write each colour's number on its pile.",
        "tip_flat": "Work on a flat surface, with row 1 at the top.",
        "tip_rows": "Follow the grid row by row: the number in a cell is the colour to place.",
        "tip_64": "Build the 4 plates separately, leaving the red-framed cells empty.",
        "tip_join": "Then join the plates with the 1x2 plates, as shown on the last page.",
        "tip_back": "To hang the mosaic, fix it to a rigid backing board.",
        "parts": "Parts list",
        "parts_sub": "Tick each line once the pieces are sorted. No. is the number used in the grids.",
        "no": "No.", "code": "Element", "part": "Part", "color": "Colour", "qty": "Qty",
        "plate_1x1": "Plate 1x1", "plate_1x2": "Plate 1x2", "baseplate": "Baseplate 32x32",
        "grid": "Build grid", "plate": "Plate {p}",
        "positions": ["top left", "top right", "bottom left", "bottom right"],
        "range": "columns {c0} to {c1}, rows {r0} to {r1}",
        "legend": "1x1 plates for this grid",
        "empty": "Red frame: leave empty for now, a 1x2 plate goes here when joining the plates.",
        "assembly": "Joining the 4 plates",
        "assembly_sub": "Lay the plates edge to edge, then press a 1x2 plate across the seam at each red mark.",
        "page": "Page {i} / {n}",
        "date": "%Y-%m-%d",
        "decimal": ".",
    },
    "fr": {
        "title": "Plan de montage de la mosaïque LEGO",
        "size": "Taille : {n} x {n} tenons, environ {cm} x {cm} cm",
        "totals": "{pieces} pièces en {colors} couleurs, sur {plates} plaque(s) de base",
        "tips": "Conseils de montage",
        "tip_sort": "Triez les pièces par couleur et notez le numéro de chaque couleur sur son tas.",
        "tip_flat": "Travaillez sur une surface plane, la ligne 1 en haut.",
        "tip_rows": "Suivez la grille ligne par ligne : le numéro d'une case est la couleur à poser.",
        "tip_64": "Montez les 4 plaques séparément, en laissant vides les cases encadrées en rouge.",
        "tip_join": "Reliez ensuite les plaques avec les pièces 1x2, comme indiqué en dernière page.",
        "tip_back": "Pour accrocher la mosaïque, fixez-la sur un support rigide.",
        "parts": "Liste des pièces",
        "parts_sub": "Cochez chaque ligne une fois les pièces triées. Le n° est celui utilisé dans les grilles.",
        "no": "N°", "code": "Élément", "part": "Pièce", "color": "Couleur", "qty": "Qté",
        "plate_1x1": "Plaque 1x1", "plate_1x2": "Plaque 1x2", "baseplate": "Plaque de base 32x32",
        "grid": "Grille de montage", "plate": "Plaque {p}",
        "positions": ["en haut à gauche", "en haut à droite", "en bas à gauche", "en bas à droite"],
        "range": "colonnes {c0} à {c1}, lignes {r0} à {r1}",
        "legend": "Plaques 1x1 pour cette grille",
        "empty": "Cadre rouge : laissez vide pour l'instant, une pièce 1x2 s'y pose à l'assemblage.",
        "assembly": "Assemblage des 4 plaques",
        "assembly_sub": "Posez les plaques bord à bord, puis pressez une pièce 1x2 à cheval sur chaque repère rouge.",
        "page": "Page {i} / {n}",
        "date": "%d/%m/%Y",
        "decimal": ",",
    },
}

GREY = Color(0.45, 0.45, 0.45)
LINE = Color(0.75, 0.75, 0.75)
RED = Color(0.89, 0, 0.04)


def col_letter(n: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA (spreadsheet style)."""
    result = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        result = chr(ord("A") + r) + result
    return result


def cell_name(cell) -> str:
    row, col = cell
    return f"{col_letter(col)}{row + 1}"


class PDFBuilder:
    MARGIN = 16 * mm
    TOP = A4[1] - 24 * mm
    BOTTOM = 18 * mm

    def __init__(self, mosaic: Mosaic, lang: str = "en"):
        self.mosaic = mosaic
        self.t = TEXTS[lang]
        self.parts = parts_list(mosaic)
        self.palette = load_palette()
        # Number colours from 1, most used first
        usage = Counter(mosaic.indices.ravel().tolist())
        self.number = {i: k for k, (i, _) in enumerate(usage.most_common(), start=1)}
        self.bridged = {cell for pair in mosaic.connectors for cell in pair}
        self.w, self.h = A4

    def build(self) -> bytes:
        # The first pass only counts pages, for the "Page x / y" footer
        self.total_pages = 0
        self._render()
        self.total_pages = self.page
        return self._render()

    def _render(self) -> bytes:
        buf = io.BytesIO()
        self.c = canvas.Canvas(buf, pagesize=A4)
        self.c.setTitle(f"Cover2Bricks - {self.t['title']}")
        self.page = 0
        self._cover_page()
        self._parts_pages()
        self._grid_pages()
        if self.mosaic.connectors:
            self._assembly_page()
        self.c.save()
        return buf.getvalue()

    # ── Drawing helpers ──────────────────────────────────────────────

    def _text(self, x, y, text, size=10, bold=False, color=black, align="left"):
        c = self.c
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.setFillColor(color)
        draw = {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}
        draw[align](x, y, str(text))

    def _start_page(self, heading: str, size=16) -> float:
        """Begin a page and return the y position below its heading."""
        if self.page:
            self.c.showPage()
        self.page += 1
        right = self.w - self.MARGIN
        self._text(self.MARGIN, self.h - 13 * mm, "Cover2Bricks", 8, color=GREY)
        self._text(right, self.h - 13 * mm, date.today().strftime(self.t["date"]), 8,
                   color=GREY, align="right")
        self.c.setStrokeColor(LINE)
        self.c.setLineWidth(0.5)
        self.c.line(self.MARGIN, self.h - 15 * mm, right, self.h - 15 * mm)
        self._text(self.w / 2, 9 * mm, self.t["page"].format(i=self.page, n=self.total_pages), 8,
                   color=GREY, align="center")
        self._text(self.MARGIN, self.TOP, heading, size, bold=True)
        return self.TOP - 8 * mm

    def _color_cell(self, x, y, size, index, font):
        """Coloured square with its number; (x, y) is the bottom-left corner."""
        rgb = self.palette[index].rgb
        self.c.setFillColor(Color(*(v / 255 for v in rgb)))
        self.c.setStrokeColor(GREY)
        self.c.setLineWidth(0.25)
        self.c.rect(x, y, size, size, fill=1, stroke=1)
        luminance = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
        self._text(x + size / 2, y + size / 2 - font * 0.35, self.number[index], font,
                   color=black if luminance > 120 else white, align="center")

    # ── Pages ────────────────────────────────────────────────────────

    def _cover_page(self):
        t, n = self.t, self.mosaic.size
        y = self._start_page(t["title"], 20)
        plates = (n // PLATE) ** 2
        pieces = sum(p["count"] for p in self.parts) - plates
        cm = f"{n * STUD_CM:.1f}".replace(".", t["decimal"])
        self._text(self.MARGIN, y, t["size"].format(n=n, cm=cm), 11)
        y -= 6 * mm
        self._text(self.MARGIN, y,
                   t["totals"].format(pieces=pieces, colors=len(self.number), plates=plates), 11)
        y -= 8 * mm

        side = 135 * mm
        picture = ImageReader(render_preview(self.mosaic, 16))
        self.c.drawImage(picture, (self.w - side) / 2, y - side, side, side)
        y -= side + 13 * mm

        self._text(self.MARGIN, y, t["tips"], 13, bold=True)
        tips = ["tip_sort", "tip_flat", "tip_rows"]
        if self.mosaic.connectors:
            tips += ["tip_64", "tip_join"]
        for k, tip in enumerate(tips + ["tip_back"], start=1):
            y -= 7 * mm
            self._text(self.MARGIN, y, f"{k}.", 10, bold=True, color=RED)
            self._text(self.MARGIN + 6 * mm, y, t[tip], 10)

    def _parts_pages(self):
        t, x0, right = self.t, self.MARGIN, self.w - self.MARGIN
        cols = {"no": x0 + 9 * mm, "code": x0 + 22 * mm, "part": x0 + 45 * mm, "color": x0 + 88 * mm}

        def start():
            y = self._start_page(t["parts"])
            self._text(x0, y, t["parts_sub"], 9, color=GREY)
            y -= 9 * mm
            for key, x in cols.items():
                self._text(x, y, t[key], 9, bold=True)
            self._text(right, y, t["qty"], 9, bold=True, align="right")
            self.c.setStrokeColor(GREY)
            self.c.setLineWidth(0.5)
            self.c.line(x0, y - 1.5 * mm, right, y - 1.5 * mm)
            return y - 7 * mm

        y = start()
        box = 4.6 * mm
        for part in self.parts:
            if y < self.BOTTOM:
                y = start()
            self.c.setStrokeColor(GREY)
            self.c.setLineWidth(0.5)
            self.c.rect(x0, y - 1.2 * mm, box, box, fill=0, stroke=1)
            if part["index"] is not None:
                self._color_cell(cols["no"], y - 1.2 * mm, box, part["index"], 7)
            self._text(cols["code"], y, part["code"], 9)
            self._text(cols["part"], y, t[part["kind"]], 9)
            self._text(cols["color"], y, part["name"], 9)
            self._text(right, y, part["count"], 9, bold=True, align="right")
            y -= 6.2 * mm

    def _grid_pages(self):
        n = self.mosaic.size
        for r0 in range(0, n, PLATE):
            for c0 in range(0, n, PLATE):
                self._grid_page(r0, c0)

    def _grid_page(self, r0: int, c0: int):
        t = self.t
        area = t["range"].format(
            c0=col_letter(c0), c1=col_letter(c0 + PLATE - 1), r0=r0 + 1, r1=r0 + PLATE
        )
        if self.mosaic.connectors:
            k = 2 * (r0 // PLATE) + c0 // PLATE
            heading = f"{t['plate'].format(p='ABCD'[k])} ({t['positions'][k]})"
        else:
            heading = t["grid"]
        y = self._start_page(heading)
        self._text(self.MARGIN, y + 1.5 * mm, area, 9, color=GREY)

        x0 = self.MARGIN + 5 * mm
        y0 = y - 5 * mm
        cell = (self.w - 2 * self.MARGIN - 10 * mm) / PLATE
        side = PLATE * cell
        counts = Counter()
        framed = []
        for r in range(PLATE):
            for col in range(PLATE):
                pos = (r0 + r, c0 + col)
                x, cy = x0 + col * cell, y0 - (r + 1) * cell
                index = int(self.mosaic.indices[pos])
                self._color_cell(x, cy, cell, index, 6.5)
                if pos in self.bridged:
                    framed.append((x, cy))
                else:
                    counts[index] += 1

        # Heavier lines every 8 studs help keep one's place
        self.c.setStrokeColor(black)
        self.c.setLineWidth(1)
        for i in range(0, PLATE + 1, 8):
            self.c.line(x0 + i * cell, y0, x0 + i * cell, y0 - side)
            self.c.line(x0, y0 - i * cell, x0 + side, y0 - i * cell)

        # White under red keeps the frame visible on red pieces
        for color, width in ((white, 3.4), (RED, 1.6)):
            self.c.setStrokeColor(color)
            self.c.setLineWidth(width)
            for x, cy in framed:
                self.c.rect(x + 0.8, cy + 0.8, cell - 1.6, cell - 1.6, fill=0, stroke=1)

        for i in range(PLATE):
            cx = x0 + (i + 0.5) * cell
            for ly in (y0 + 1.2 * mm, y0 - side - 3 * mm):
                self._text(cx, ly, col_letter(c0 + i), 6, color=GREY, align="center")
            ly = y0 - (i + 0.5) * cell - 2
            self._text(x0 - 1.2 * mm, ly, r0 + i + 1, 6, color=GREY, align="right")
            self._text(x0 + side + 1.2 * mm, ly, r0 + i + 1, 6, color=GREY)

        y = y0 - side - 9 * mm
        if framed:
            self._text(self.MARGIN, y, t["empty"], 8, color=RED)
            y -= 5.5 * mm
        self._text(self.MARGIN, y, t["legend"], 10, bold=True)
        y -= 6 * mm
        # Three columns of 15 rows hold the whole 43-colour palette
        for k, (index, count) in enumerate(sorted(counts.items(), key=lambda e: self.number[e[0]])):
            lx = self.MARGIN + (k // 15) * 60 * mm
            ly = y - (k % 15) * 4.2 * mm
            self._color_cell(lx, ly - 1 * mm, 3.7 * mm, index, 6)
            self._text(lx + 5.5 * mm, ly, f"{count} x", 7.5, bold=True)
            self._text(lx + 14 * mm, ly, self.palette[index].name, 7.5)

    def _assembly_page(self):
        t, n = self.t, self.mosaic.size
        y = self._start_page(t["assembly"])
        self._text(self.MARGIN, y, t["assembly_sub"], 9, color=GREY)

        side = 130 * mm
        cell = side / n
        x0, y0 = (self.w - side) / 2, y - 7 * mm
        self.c.drawImage(ImageReader(render_preview(self.mosaic, 8)), x0, y0 - side, side, side)
        # Wash the picture out so that the marks stand out
        self.c.setFillColor(Color(1, 1, 1, alpha=0.55))
        self.c.rect(x0, y0 - side, side, side, fill=1, stroke=0)
        self.c.setStrokeColor(black)
        self.c.setLineWidth(0.8)
        for i in range(0, n + 1, PLATE):
            self.c.line(x0 + i * cell, y0, x0 + i * cell, y0 - side)
            self.c.line(x0, y0 - i * cell, x0 + side, y0 - i * cell)
        for k, letter in enumerate("ABCD"):
            self._text(x0 + (k % 2 + 0.5) * side / 2, y0 - (k // 2 + 0.5) * side / 2 - 10,
                       letter, 30, bold=True, align="center")
        self.c.setFillColor(RED)
        for (ra, ca), (rb, cb) in self.mosaic.connectors:
            self.c.rect(x0 + ca * cell, y0 - (rb + 1) * cell,
                        (cb - ca + 1) * cell, (rb - ra + 1) * cell, fill=1, stroke=0)

        y = y0 - side - 10 * mm
        for k, (a, b) in enumerate(self.mosaic.connectors):
            lx = self.MARGIN + (k // 8) * 45 * mm
            ly = y - (k % 8) * 6 * mm
            self._color_cell(lx, ly - 1.2 * mm, 4.2 * mm, int(self.mosaic.indices[a]), 6.5)
            self._text(lx + 6.5 * mm, ly, f"{cell_name(a)} - {cell_name(b)}", 9)
