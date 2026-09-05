"""
PDF builder for Cover2Bricks — bilingual (EN/FR) LEGO build instructions.
Generates professional A4 multi-page PDFs covering all 5 axes:
  1. Per-plate grid pages for 64×64 (4 quadrants)
  2. Coordinate system (A..AF cols × 1..32 rows)
  3. Preparation checklist with checkboxes
  4. Header/footer/page numbers
  5. Building tips
"""

import io
from typing import List, Dict, Optional
from datetime import date

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib import colors as rl_colors

# ── Translations ────────────────────────────────────────────────────────

TEXTS = {
    "en": {
        "title": "Cover2Bricks — LEGO Mosaic Build Instructions",
        "size_label": "Size",
        "bricks_val": "{bricks}x{bricks} bricks  {cm}",
        "cm_32": "(~25×25 cm)",
        "cm_64": "(~50×50 cm)",
        "date_label": "Generated",
        "tips_heading": "Building Tips",
        "tip_1": "Work on a flat, stable surface.",
        "tip_2_32": "Start from the bottom-left corner and build row by row.",
        "tip_2_64": "Start with Plate A (top-left) and build each plate from bottom to top.",
        "tip_3_64": "Connect the 4 plates using the 1×2 bricks along the seams.",
        "tip_4": "Check off each colour in the preparation list as you go.",
        "tip_5": "Take your time — double-check each brick before placing it.",
        "prep_heading": "Preparation Checklist",
        "prep_sub": "Sort bricks by colour. Tick the box when ready.",
        "col_qty": "Qty",
        "col_code": "Code",
        "col_name": "Name",
        "col_check": "✓",
        "plate_title": "Plate {label} (rows 1–{n}, cols A–{letter})",
        "plate_a": "A (top-left)",
        "plate_b": "B (top-right)",
        "plate_c": "C (bottom-left)",
        "plate_d": "D (bottom-right)",
        "full_grid_title": "Build Grid — {n}×{n}",
        "header": "Cover2Bricks · LEGO Mosaic",
        "page_fmt": "Page {n}",
        "base_plate_name": "Base Plate 32×32",
    },
    "fr": {
        "title": "Cover2Bricks — Instructions de construction LEGO",
        "size_label": "Taille",
        "bricks_val": "{bricks}×{bricks} briques  {cm}",
        "cm_32": "(~25×25 cm)",
        "cm_64": "(~50×50 cm)",
        "date_label": "Généré le",
        "tips_heading": "Conseils de construction",
        "tip_1": "Travaillez sur une surface plane et stable.",
        "tip_2_32": "Commencez par le coin inférieur gauche et construisez rangée par rangée.",
        "tip_2_64": "Commencez par la plaque A (en haut à gauche) et construisez chaque plaque de bas en haut.",
        "tip_3_64": "Reliez les 4 plaques avec les briques 1×2 le long des jonctions.",
        "tip_4": "Cochez chaque couleur dans la liste de préparation au fur et à mesure.",
        "tip_5": "Prenez votre temps — vérifiez chaque brique avant de la placer.",
        "prep_heading": "Liste de préparation",
        "prep_sub": "Triez les briques par couleur. Cochez quand prêt.",
        "col_qty": "Qté",
        "col_code": "Code",
        "col_name": "Nom",
        "col_check": "✓",
        "plate_title": "Plaque {label} (lignes 1–{n}, colonnes A–{lettre})",
        "plate_a": "A (haut-gauche)",
        "plate_b": "B (haut-droite)",
        "plate_c": "C (bas-gauche)",
        "plate_d": "D (bas-droite)",
        "full_grid_title": "Grille de construction — {n}×{n}",
        "header": "Cover2Bricks · Mosaïque LEGO",
        "page_fmt": "Page {n}",
        "base_plate_name": "Plaque de base 32×32",
    },
}

# ── Helper ──────────────────────────────────────────────────────────────

def _col_letter(n: int) -> str:
    """0→A, 1→B, …, 25→Z, 26→AA, 27→AB, …"""
    result = ""
    while True:
        result = chr(ord("A") + n % 26) + result
        n = n // 26 - 1
        if n < 0:
            break
    return result


# ── Builder ────────────────────────────────────────────────────────────

class PDFBuilder:
    """Generate a bilingual multi-page LEGO build instruction PDF."""

    MARGIN = 20 * mm
    MARGIN_BOTTOM = 25 * mm
    HEADER_Y_OFFSET = 15 * mm
    FOOTER_Y_OFFSET = 10 * mm

    def __init__(
        self,
        mapped,
        counts: List[Dict],
        bricks: int,
        cell_size_mm: float = 7.0,
        lang: str = "en",
    ):
        """
        Args:
            mapped: numpy array (bricks x bricks x 3) of RGB values.
            counts: list of dicts with keys code, name, count, rgb.
            bricks: 32 or 64.
            cell_size_mm: desired cell size in mm (auto-scaled to fit page).
            lang: 'en' or 'fr'.
        """
        self.mapped = mapped
        self.counts = [c for c in counts if int(c.get("count", 0)) > 0]
        self.bricks = bricks
        self.cell_size_mm = cell_size_mm
        self.lang = lang

        self.t = TEXTS[lang]
        self.page_number = 0
        self.total_pages_estimate = 1 + 1 + (4 if bricks == 64 else 1)  # title+prep+grids
        self.buffer = io.BytesIO()
        self.c = canvas.Canvas(self.buffer, pagesize=A4)
        self.pw, self.ph = A4  # page width, page height
        self._draw_date = date.today().strftime(
            "%Y-%m-%d" if lang == "en" else "%d/%m/%Y"
        )

    # ═══════════════════════════════════════════════════════════════════
    # Public API
    # ═══════════════════════════════════════════════════════════════════

    def build(self) -> bytes:
        """Generate the full PDF and return bytes."""
        self._title_and_tips_page()
        self._preparation_page()
        self._grid_pages()
        self.c.save()
        self.buffer.seek(0)
        return self.buffer.getvalue()

    # ═══════════════════════════════════════════════════════════════════
    # Page helpers
    # ═══════════════════════════════════════════════════════════════════

    def _new_page(self):
        """End current page and start a new one, drawing header/footer."""
        self.c.showPage()
        self._begin_page()

    def _begin_page(self):
        """Set up header and footer for a new page."""
        self.page_number += 1
        self.c.setFont("Helvetica", 7)
        self.c.setFillColor(rl_colors.Color(0.5, 0.5, 0.5))

        # Header
        header_y = self.ph - self.HEADER_Y_OFFSET
        self.c.drawString(self.MARGIN, header_y, self.t["header"])
        self.c.drawRightString(
            self.pw - self.MARGIN, header_y, self._draw_date
        )
        # Header line
        self.c.setStrokeColor(rl_colors.Color(0.8, 0.8, 0.8))
        self.c.line(
            self.MARGIN, header_y - 2 * mm,
            self.pw - self.MARGIN, header_y - 2 * mm,
        )

        # Footer
        self.c.setFont("Helvetica", 7)
        self.c.setFillColor(rl_colors.Color(0.6, 0.6, 0.6))
        self.c.drawCentredString(
            self.pw / 2, self.FOOTER_Y_OFFSET,
            self.t["page_fmt"].format(n=self.page_number),
        )

    def _ensure_space(self, needed: float, y: float) -> float:
        """If ``y - needed < MARGIN_BOTTOM``, start a new page and return fresh y."""
        if y - needed < self.MARGIN_BOTTOM:
            self._new_page()
            return self.ph - self.MARGIN - self.HEADER_Y_OFFSET - 4 * mm
        return y

    # ═══════════════════════════════════════════════════════════════════
    # Page 1: Title + Tips
    # ═══════════════════════════════════════════════════════════════════

    def _title_and_tips_page(self):
        self._begin_page()
        c = self.c
        x = self.MARGIN
        y = self.ph - self.MARGIN - self.HEADER_Y_OFFSET - 6 * mm

        # ── Title ────────────────────────────────────────────────────
        c.setFont("Helvetica-Bold", 22)
        c.setFillColor(rl_colors.Color(0.9, 0.9, 0.9))
        c.drawString(x, y, self.t["title"])
        y -= 12 * mm

        # ── Info line ────────────────────────────────────────────────
        cm_txt = self.t["cm_64"] if self.bricks == 64 else self.t["cm_32"]
        size_str = self.t["bricks_val"].format(bricks=self.bricks, cm=cm_txt)
        c.setFont("Helvetica", 11)
        c.setFillColor(rl_colors.Color(0.7, 0.7, 0.7))
        c.drawString(x, y, f"{self.t['size_label']}: {size_str}")
        y -= 6 * mm
        c.drawString(x, y, f"{self.t['date_label']}: {self._draw_date}")
        y -= 10 * mm

        # ── Thumbnail ────────────────────────────────────────────────
        # Generate a small inline image from the mosaic
        from utils import expand_mosaic, pil_to_bytes
        from PIL import Image

        thumb_pil = expand_mosaic(self.mapped, cell_size=4)
        thumb_w, thumb_h = thumb_pil.size
        # Scale to fit ~60mm wide
        max_w = 60 * mm
        scale_f = min(1.0, max_w / thumb_w)
        disp_w = thumb_w * scale_f
        disp_h = thumb_h * scale_f
        thumb_x = self.pw - self.MARGIN - disp_w

        # Centre the thumbnail vertically next to the text area
        thumb_y = y - disp_h + 20 * mm
        thumb_y = max(thumb_y, self.MARGIN + 20 * mm)

        try:
            c.drawInlineImage(thumb_pil, thumb_x, thumb_y, disp_w, disp_h)
        except Exception:
            pass  # fallback: skip thumbnail on some backends

        # ── Tips ─────────────────────────────────────────────────────
        y = max(y - disp_h, y - 75 * mm) if self.bricks == 64 else y + 10 * mm
        y = self._ensure_space(60 * mm, y)

        c.setFont("Helvetica-Bold", 14)
        c.setFillColor(rl_colors.Color(0.9, 0.9, 0.9))
        c.drawString(x, y, self.t["tips_heading"])
        y -= 8 * mm

        tips = []
        tips.append(self.t["tip_1"])
        if self.bricks == 64:
            tips.append(self.t["tip_2_64"])
            tips.append(self.t["tip_3_64"])
        else:
            tips.append(self.t["tip_2_32"])
        tips.append(self.t["tip_4"])
        tips.append(self.t["tip_5"])

        c.setFont("Helvetica", 10)
        c.setFillColor(rl_colors.Color(0.8, 0.8, 0.8))
        for tip in tips:
            y = self._ensure_space(8 * mm, y)
            # Draw bullet point
            c.setFillColor(rl_colors.Color(0.227, 0.0, 0.043))  # LEGO red
            c.circle(x + 2 * mm, y + 1.5 * mm, 1.2 * mm, fill=1, stroke=0)
            c.setFillColor(rl_colors.Color(0.8, 0.8, 0.8))
            c.drawString(x + 6 * mm, y, f"  {tip}")
            y -= 7 * mm

    # ═══════════════════════════════════════════════════════════════════
    # Page 2+: Preparation Checklist
    # ═══════════════════════════════════════════════════════════════════

    def _preparation_page(self):
        self._new_page()
        c = self.c
        x = self.MARGIN
        y = self.ph - self.MARGIN - self.HEADER_Y_OFFSET - 6 * mm

        # ── Heading ───────────────────────────────────────────────────
        c.setFont("Helvetica-Bold", 16)
        c.setFillColor(rl_colors.Color(0.9, 0.9, 0.9))
        c.drawString(x, y, self.t["prep_heading"])
        y -= 7 * mm

        c.setFont("Helvetica", 10)
        c.setFillColor(rl_colors.Color(0.7, 0.7, 0.7))
        c.drawString(x, y, self.t["prep_sub"])
        y -= 10 * mm

        # ── Table columns ────────────────────────────────────────────
        col_x = {
            "check": x,
            "color": x + 8 * mm,
            "code": x + 16 * mm,
            "name": x + 36 * mm,
            "qty": x + 90 * mm,
        }
        col_w = {
            "check": 8 * mm,
            "color": 8 * mm,
            "code": 20 * mm,
            "name": 50 * mm,
            "qty": 20 * mm,
        }

        def draw_table_header(y_pos):
            c.setFont("Helvetica-Bold", 9)
            c.setFillColor(rl_colors.Color(0.6, 0.6, 0.6))
            c.drawString(col_x["check"], y_pos, self.t["col_check"])
            c.drawString(col_x["code"], y_pos, self.t["col_code"])
            c.drawString(col_x["name"], y_pos, self.t["col_name"])
            c.drawRightString(
                col_x["qty"] + col_w["qty"], y_pos, self.t["col_qty"]
            )
            # Underline
            c.setStrokeColor(rl_colors.Color(0.3, 0.3, 0.3))
            c.line(x, y_pos - 1 * mm, x + 110 * mm, y_pos - 1 * mm)
            return y_pos - 5 * mm

        y = draw_table_header(y)

        row_h = 5.5 * mm
        for entry in self.counts:
            y = self._ensure_space(row_h + 2 * mm, y)
            y -= row_h

            code = str(entry.get("code", ""))
            name = str(entry.get("name", ""))
            cnt = int(entry.get("count", 0))
            rgb = entry.get("rgb", (128, 128, 128))
            y_centre = y + row_h / 2 - 1 * mm

            # Checkbox (empty square)
            c.setStrokeColor(rl_colors.Color(0.5, 0.5, 0.5))
            c.setLineWidth(0.3)
            c.rect(
                col_x["check"] + 1 * mm, y_centre - 2 * mm,
                4 * mm, 4 * mm, fill=0, stroke=1,
            )

            # Color square
            try:
                rc = rl_colors.Color(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
                c.setFillColor(rc)
            except Exception:
                c.setFillColor(rl_colors.Color(0.3, 0.3, 0.3))
            c.rect(
                col_x["color"] + 1 * mm, y_centre - 2 * mm,
                4 * mm, 4 * mm, fill=1, stroke=0,
            )

            # Border around colour square
            c.setStrokeColor(rl_colors.Color(0.4, 0.4, 0.4))
            c.setLineWidth(0.2)
            c.rect(
                col_x["color"] + 1 * mm, y_centre - 2 * mm,
                4 * mm, 4 * mm, fill=0, stroke=1,
            )

            # Text
            c.setFont("Helvetica", 8)
            c.setFillColor(rl_colors.Color(0.85, 0.85, 0.85))
            c.drawString(col_x["code"], y_centre, code)
            c.drawString(col_x["name"], y_centre, name)
            c.drawRightString(
                col_x["qty"] + col_w["qty"], y_centre, str(cnt),
            )

    # ═══════════════════════════════════════════════════════════════════
    # Grid pages
    # ═══════════════════════════════════════════════════════════════════

    def _grid_pages(self):
        """Generate one grid page for 32×32, or 4 quadrant pages for 64×64."""
        if self.bricks == 64:
            quadrants = [
                ((0, 0, 32, 32), self.t["plate_a"], "A", "AF"),
                ((0, 32, 32, 64), self.t["plate_b"], "B", "AF"),
                ((32, 0, 64, 32), self.t["plate_c"], "C", "AF"),
                ((32, 32, 64, 64), self.t["plate_d"], "D", "AF"),
            ]
            for y_start, x_start, y_end, x_end in [
                (0, 0, 32, 32),
                (0, 32, 32, 64),
                (32, 0, 64, 32),
                (32, 32, 64, 64),
            ]:
                label = (quadrants[0][1] if y_start == 0 and x_start == 0 else
                         quadrants[1][1] if y_start == 0 and x_start == 32 else
                         quadrants[2][1] if y_start == 32 and x_start == 0 else
                         quadrants[3][1])
                letter_num = "AF"
                quadrant_label = label
                self._draw_one_grid(
                    self.mapped[y_start:y_end, x_start:x_end],
                    local_bricks=32,
                    global_y_offset=y_start,
                    global_x_offset=x_start,
                    title=self.t["plate_title"].format(
                        label=quadrant_label, n=32, letter=letter_num,
                    ),
                )
        else:
            last_col = _col_letter(self.bricks - 1)  # AF for 32
            self._draw_one_grid(
                self.mapped,
                local_bricks=self.bricks,
                global_y_offset=0,
                global_x_offset=0,
                title=self.t["full_grid_title"].format(n=self.bricks),
            )

    def _draw_one_grid(
        self,
        tile,
        local_bricks: int,
        global_y_offset: int,
        global_x_offset: int,
        title: str,
    ):
        """Draw a single grid (one quadrant or full 32×)."""
        self._new_page()
        c = self.c

        x = self.MARGIN + 6 * mm  # extra margin for row labels
        y = self.ph - self.MARGIN - self.HEADER_Y_OFFSET - 6 * mm

        # ── Title ────────────────────────────────────────────────────
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(rl_colors.Color(0.9, 0.9, 0.9))
        c.drawString(x, y, title)
        y -= 8 * mm

        # ── Compute cell size ─────────────────────────────────────────
        grid_w = self.pw - x - self.MARGIN
        grid_h = y - self.MARGIN_BOTTOM - 6 * mm
        cell_pt = self.cell_size_mm * mm

        if grid_w // cell_pt < local_bricks:
            cell_pt = grid_w / local_bricks
        if grid_h // cell_pt < local_bricks:
            cell_pt = grid_h / local_bricks

        start_x = x
        start_y = y

        # ── Draw cells ───────────────────────────────────────────────
        for ry in range(local_bricks):
            for rx in range(local_bricks):
                rgb = tuple(tile[ry, rx])
                cx = start_x + rx * cell_pt
                cy = start_y - ry * cell_pt
                try:
                    c.setFillColor(
                        rl_colors.Color(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
                    )
                except Exception:
                    c.setFillColor(rl_colors.Color(0, 0, 0))
                c.rect(cx, cy - cell_pt, cell_pt, cell_pt, fill=1, stroke=0)

                # Cell border
                c.setStrokeColor(rl_colors.Color(0.15, 0.15, 0.15))
                c.setLineWidth(0.3)
                c.rect(cx, cy - cell_pt, cell_pt, cell_pt, fill=0, stroke=1)

        # ── Thick lines every 8 bricks ───────────────────────────────
        c.setStrokeColor(rl_colors.Color(0.05, 0.05, 0.05))
        c.setLineWidth(0.8)
        for i in range(0, local_bricks + 1, 8):
            lx = start_x + i * cell_pt
            c.line(lx, start_y, lx, start_y - local_bricks * cell_pt)
            ly = start_y - i * cell_pt
            c.line(start_x, ly, start_x + local_bricks * cell_pt, ly)

        # ── Coordinate labels every 4 bricks ─────────────────────────
        c.setFont("Helvetica", 5)
        c.setFillColor(rl_colors.Color(0.55, 0.55, 0.55))
        label_span = 4

        # Bottom labels (columns: A, E, I, M, …)
        for i in range(0, local_bricks, label_span):
            col_idx = global_x_offset + i
            letter = _col_letter(col_idx)
            cx = start_x + i * cell_pt + (label_span * cell_pt) / 2
            cy = start_y - local_bricks * cell_pt - 3 * mm
            c.drawCentredString(cx, cy, letter)

        # Left labels (rows: 1, 5, 9, 13, …)
        for i in range(0, local_bricks, label_span):
            row_num = global_y_offset + i + 1
            ry = start_y - i * cell_pt - (label_span * cell_pt) / 2
            c.drawRightString(start_x - 3 * mm, ry - 1 * mm, str(row_num))