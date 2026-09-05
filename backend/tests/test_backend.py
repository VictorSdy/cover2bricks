"""Tests unitaires backend Cover2Bricks — T-01 à T-15.
Run:  pytest tests/ -v  (depuis backend/)
"""
import io
import csv
import numpy as np
from PIL import Image


class TestImageToBrickMatrix:
    def test_32_bricks(self, test_image_rgb):
        """T-01: 256×256 → matrice 32×32"""
        from utils import image_to_brick_matrix
        mat = image_to_brick_matrix(test_image_rgb, bricks=32)
        assert mat.shape == (32, 32, 3)

    def test_64_bricks(self, test_image_large):
        """T-02: 512×512 → matrice 64×64"""
        from utils import image_to_brick_matrix
        mat = image_to_brick_matrix(test_image_large, bricks=64)
        assert mat.shape == (64, 64, 3)

    def test_with_crop(self, test_image_rgb):
        """T-03: crop_box → matrice recadrée"""
        from utils import image_to_brick_matrix
        crop = (32, 32, 160, 160)
        mat = image_to_brick_matrix(test_image_rgb, bricks=16, crop_box=crop)
        assert mat.shape == (16, 16, 3)

    def test_auto_square_crop(self):
        """Image non-carrée → crop centré"""
        from utils import image_to_brick_matrix
        rect = Image.new("RGB", (400, 200), (255, 0, 0))
        mat = image_to_brick_matrix(rect, bricks=32)
        assert mat.shape == (32, 32, 3)

    def test_red_uniform_color(self, test_image_rgb, palette_rgb):
        """T-04: rouge unifié → couleur rouge dominante dans la palette"""
        from utils import image_to_brick_matrix, map_to_palette
        mat = image_to_brick_matrix(test_image_rgb, bricks=8)
        mapped, counts = map_to_palette(mat, palette_rgb)
        top = sorted(counts, key=lambda c: c["count"], reverse=True)[0]
        r, g, b = top["rgb"]
        assert r > g + 20, f"Rouge attendu, rgb={top['rgb']}"


class TestMapToPalette:
    def test_uniform_image_counts(self, test_image_rgb, palette_rgb):
        """T-05: image unie 8×8 → total = 64 briques"""
        from utils import image_to_brick_matrix, map_to_palette
        mat = image_to_brick_matrix(test_image_rgb, bricks=8)
        mapped, counts = map_to_palette(mat, palette_rgb)
        total = sum(c["count"] for c in counts)
        assert total == 64

    def test_counts_have_keys(self, test_image_large, palette_rgb):
        from utils import image_to_brick_matrix, map_to_palette
        mat = image_to_brick_matrix(test_image_large, bricks=16)
        mapped, counts = map_to_palette(mat, palette_rgb)
        for entry in counts:
            assert all(k in entry for k in ("code", "name", "rgb", "count"))


class TestExpandMosaic:
    def test_expand_dimensions(self):
        """T-06: 32×32 × cell 16 → image 512×512"""
        from utils import expand_mosaic
        mat = np.zeros((32, 32, 3), dtype=np.uint8)
        mat[:, :] = [227, 0, 11]
        img = expand_mosaic(mat, cell_size=16)
        assert img.size == (512, 512)

    def test_expand_pil_image(self):
        from utils import expand_mosaic
        mat = np.zeros((16, 16, 3), dtype=np.uint8)
        img = expand_mosaic(mat, cell_size=8)
        assert isinstance(img, Image.Image)


class TestPalette:
    def test_palette_non_empty(self):
        """T-07: palette non vide"""
        from palette import get_rgb_palette
        p = get_rgb_palette()
        assert len(p) > 0
        assert len(p[0]) == 3

    def test_palette_metadata_fields(self):
        """T-08: metadata a code/name/rgb"""
        from palette import get_palette_metadata
        for entry in get_palette_metadata():
            assert "code" in entry
            assert "name" in entry
            assert "rgb" in entry
            assert all(0 <= v <= 255 for v in entry["rgb"])


class TestPDFGeneration:
    def test_pdf_non_empty(self, test_image_rgb):
        """T-09: PDF commence par %PDF-"""
        from utils import image_to_brick_matrix, map_to_palette
        from palette import get_rgb_palette
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas as pdf_canvas

        mat = image_to_brick_matrix(test_image_rgb, bricks=8)
        mapped, counts = map_to_palette(mat, get_rgb_palette())

        buf = io.BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=A4)
        c.drawString(50, 800, "LEGO Build Plan")
        c.save()
        buf.seek(0)
        data = buf.read()
        assert len(data) > 1000
        assert data.startswith(b"%PDF-")

    def test_csv_format(self, test_image_rgb):
        """T-10: CSV avec elementId, quantity"""
        from utils import image_to_brick_matrix, map_to_palette
        from palette import get_rgb_palette
        mat = image_to_brick_matrix(test_image_rgb, bricks=8)
        mapped, counts = map_to_palette(mat, get_rgb_palette())

        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["elementId", "quantity"])
        for e in counts:
            if e["count"] > 0:
                w.writerow([e["code"], e["count"]])
        text = out.getvalue()
        assert "elementId" in text
        assert "quantity" in text
        assert len(text.strip().split("\n")) >= 2


class TestAPIEndpoints:
    def test_convert_png_endpoint(self, client, test_image_bytes):
        """T-11: POST /convert/png → 200 image/png"""
        resp = client.post(
            "/convert/png",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32", "cell_size": "16"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("image/png")

    def test_convert_pdf_endpoint(self, client, test_image_bytes):
        """T-12: POST /convert/pdf → 200 application/pdf"""
        resp = client.post(
            "/convert/pdf",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32", "cell_size_mm": "7.0"},
        )
        assert resp.status_code == 200
        assert "application/pdf" in resp.headers["content-type"]

    def test_convert_pdf_zip_endpoint(self, client, test_image_bytes):
        """T-13: POST /convert/pdf include_csv=true → ZIP"""
        resp = client.post(
            "/convert/pdf",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32", "cell_size_mm": "7.0", "include_csv": "true"},
        )
        assert resp.status_code == 200
        assert "zip" in resp.headers["content-type"].lower()

    def test_static_files_served(self, client):
        """T-14: GET / → pas de crash (200 ou 404 si pas de dist/)"""
        resp = client.get("/")
        assert resp.status_code in (200, 404)


class TestCropAccuracy:
    def test_crop_region_accuracy(self):
        """T-15: crop moitié droite → rouge dominant"""
        from utils import image_to_brick_matrix, map_to_palette
        from palette import get_rgb_palette

        arr = np.zeros((200, 400, 3), dtype=np.uint8)
        arr[:, :200] = [0, 0, 255]
        arr[:, 200:] = [255, 0, 0]
        img = Image.fromarray(arr, "RGB")

        mat = image_to_brick_matrix(img, bricks=8, crop_box=(200, 0, 400, 200))
        mapped, counts = map_to_palette(mat, get_rgb_palette())

        red = sum(c["count"] for c in counts if c["rgb"][0] > 120 and c["rgb"][1] < 50 and c["rgb"][2] < 50)
        blue = sum(c["count"] for c in counts if c["rgb"][2] > 120 and c["rgb"][0] < 60 and c["rgb"][1] < 110)
        assert red > blue, f"Rouge={red} Bleu={blue}"


class TestConnectingBricks:
    def test_32_no_connectors(self):
        """T-16: 32×32 → pas de briques de connexion"""
        from utils import compute_connecting_bricks
        assert compute_connecting_bricks(32) == []

    def test_64_returns_64_bricks(self):
        """T-17: 64×64 → 64 briques 1×2"""
        from utils import compute_connecting_bricks
        result = compute_connecting_bricks(64)
        assert len(result) == 1
        entry = result[0]
        assert entry["code"] == 3004
        assert entry["count"] == 64
        assert "1 x 2" in entry["name"]

    def test_other_sizes_empty(self):
        """T-18: autres tailles → pas de briques de connexion"""
        from utils import compute_connecting_bricks
        assert compute_connecting_bricks(16) == []
        assert compute_connecting_bricks(48) == []
        assert compute_connecting_bricks(128) == []

    def test_add_connectors_to_counts(self):
        """T-19: add_connecting_bricks ajoute l'entrée pour 64×64"""
        from utils import add_connecting_bricks
        counts = [{"code": "9999", "name": "Test", "count": 5, "rgb": (255, 0, 0)}]
        result = add_connecting_bricks(counts, 64)
        assert len(result) == 2
        assert result[1]["code"] == 3004
        assert result[1]["count"] == 64

    def test_add_connectors_skipped_for_32(self):
        """T-20: add_connecting_bricks ne touche pas pour 32×32"""
        from utils import add_connecting_bricks
        counts = [{"code": "9999", "name": "Test", "count": 5, "rgb": (255, 0, 0)}]
        result = add_connecting_bricks(counts, 32)
        assert len(result) == 1  # unchanged

    def test_csv_64_includes_connectors(self, client, test_image_bytes):
        """T-21: CSV 64×64 contient les briques 1×2"""
        resp = client.post(
            "/convert/bricks.csv",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "64"},
        )
        assert resp.status_code == 200
        body = resp.text
        assert "3004" in body, f"1×2 brick missing from CSV: {body}"
        assert "64" in body, f"Count 64 missing from CSV: {body}"

    def test_csv_32_no_connectors(self, client, test_image_bytes):
        """T-22: CSV 32×32 ne contient pas les briques 1×2"""
        resp = client.post(
            "/convert/bricks.csv",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32"},
        )
        assert resp.status_code == 200
        body = resp.text
        assert "3004" not in body, f"1×2 brick should NOT appear in 32×32 CSV: {body}"

    def test_convert_json_64_includes_connectors(self, client, test_image_bytes):
        """T-23: POST /convert (JSON) pour 64×64 inclut 1×2 + base plate"""
        resp = client.post(
            "/convert",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "64", "cell_size": "16"},
        )
        assert resp.status_code == 200
        data = resp.json()
        codes = [c["code"] for c in data["counts"]]
        assert 3004 in codes, f"1×2 connector missing from /convert counts: {codes}"
        assert 6061048 in codes, f"Base plate missing from /convert counts: {codes}"
        # Find the connector entry
        connector = next(c for c in data["counts"] if c["code"] == 3004)
        assert connector["count"] == 64

    def test_convert_json_32_no_connectors(self, client, test_image_bytes):
        """T-24: POST /convert (JSON) pour 32×32 n'inclut PAS 1×2"""
        resp = client.post(
            "/convert",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32", "cell_size": "16"},
        )
        assert resp.status_code == 200
        data = resp.json()
        codes = [c["code"] for c in data["counts"]]
        assert 3004 not in codes, f"1×2 should NOT appear in 32×32 /convert: {codes}"
        assert 6061048 in codes, f"Base plate should appear in 32×32 /convert: {codes}"

    def test_pdf_lang_en_default(self, client, test_image_bytes):
        """T-25: PDF avec lang=en (défaut) → application/pdf"""
        resp = client.post(
            "/convert/pdf",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32", "cell_size_mm": "7.0"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/pdf")
        assert resp.content.startswith(b"%PDF-")

    def test_pdf_lang_fr(self, client, test_image_bytes):
        """T-26: PDF avec lang=fr → application/pdf, même nb de pages que EN"""
        resp_en = client.post(
            "/convert/pdf",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32", "cell_size_mm": "7.0"},
        )
        resp = client.post(
            "/convert/pdf",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "32", "cell_size_mm": "7.0", "lang": "fr"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/pdf")
        assert resp.content.startswith(b"%PDF-")
        # Same number of pages as EN version
        pages_en = resp_en.content.decode("latin-1", errors="replace").count("/Type /Page") - 1
        pages_fr = resp.content.decode("latin-1", errors="replace").count("/Type /Page") - 1
        assert pages_en == pages_fr, f"FR pages ({pages_fr}) ≠ EN pages ({pages_en})"

    def test_pdf_64x64_multi_page(self, client, test_image_bytes):
        """T-27: PDF 64×64 fait plus de 3 pages (titre + prep + 4 quadrants)"""
        resp = client.post(
            "/convert/pdf",
            files={"file": ("test.png", test_image_bytes, "image/png")},
            data={"bricks": "64", "cell_size_mm": "7.0", "lang": "en"},
        )
        assert resp.status_code == 200
        assert resp.content.startswith(b"%PDF-")
        # Count pages: PDF has %%EOF marker per section, but simpler —
        # just check total size > 2× the 32× version (rough page count signal)
        # Or count "Page " occurrences as a heuristic
        body = resp.content.decode("latin-1", errors="replace")
        pages = body.count("/Type /Page") - body.count("/Type /Pages")
        assert pages >= 5, f"Expected 5+ pages for 64×64 PDF, got {pages}"