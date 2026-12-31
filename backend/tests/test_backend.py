"""Backend tests. Run from backend/: python -m pytest"""
import csv
import io
import zipfile

import numpy as np
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from PIL import Image

from color import ciede2000, rgb_to_lab
from .conftest import png
from main import FrontendFiles
from mosaic import (
    CONNECTOR_SPACING, build_mosaic, image_to_brick_matrix, map_to_palette, parts_list,
    render_preview,
)
from palette import load_palette
from pdf_builder import PDFBuilder, cell_name, col_letter
from protection import Protection


class TestColor:
    def test_lab_reference_values(self):
        np.testing.assert_allclose(rgb_to_lab([255, 255, 255]), [100, 0, 0], atol=0.02)
        np.testing.assert_allclose(rgb_to_lab([255, 0, 0]), [53.24, 80.09, 67.20], atol=0.02)

    # Reference pairs published by Sharma, Wu & Dalal (2005)
    @pytest.mark.parametrize("a, b, expected", [
        ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
        ((50, 0, 0), (50, -1, 2), 2.3669),
        ((50, 2.49, -0.001), (50, -2.49, 0.0009), 7.1792),
        ((50, 2.5, 0), (73, 25, -18), 27.1492),
        ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
        ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
    ])
    def test_ciede2000(self, a, b, expected):
        assert ciede2000(a, b) == pytest.approx(expected, abs=1e-4)
        assert ciede2000(b, a) == pytest.approx(expected, abs=1e-4)


class TestPalette:
    def test_element_ids_are_unique(self):
        ids = [i for c in load_palette() for i in (c.plate_1x1, c.plate_1x2)]
        assert len(load_palette()) == 43
        assert len(ids) == len(set(ids))

    def test_every_palette_color_maps_to_itself(self):
        rgb = np.array([[c.rgb for c in load_palette()]], dtype=np.uint8)
        assert map_to_palette(rgb).ravel().tolist() == list(range(43))


class TestImage:
    @pytest.mark.parametrize("bricks", [32, 64])
    def test_shape(self, gradient, bricks):
        assert image_to_brick_matrix(gradient, bricks).shape == (bricks, bricks, 3)

    def test_non_square_is_center_cropped(self):
        img = Image.new("RGB", (300, 100), "blue")
        img.paste("red", (100, 0, 200, 100))
        assert (image_to_brick_matrix(img) == [255, 0, 0]).all()

    def test_crop(self):
        img = Image.new("RGB", (200, 200), "blue")
        img.paste("red", (0, 0, 100, 100))
        assert (image_to_brick_matrix(img, 32, (0, 0, 100, 100)) == [255, 0, 0]).all()

    def test_transparent_becomes_white(self):
        assert (image_to_brick_matrix(Image.new("RGBA", (64, 64), (0, 0, 0, 0))) == 255).all()

    def test_exif_orientation(self):
        img = Image.new("RGB", (64, 64), "blue")
        img.paste("red", (0, 0, 64, 32))  # red on top
        exif = Image.Exif()
        exif[0x0112] = 3  # rotated by 180 degrees
        buf = io.BytesIO()
        img.save(buf, "PNG", exif=exif)
        matrix = image_to_brick_matrix(Image.open(buf))
        assert matrix[0, 0].tolist() == [0, 0, 255]


class TestMapping:
    @pytest.mark.parametrize("dither", [False, True])
    @pytest.mark.parametrize("limit", [2, 8])
    def test_max_colors(self, gradient, limit, dither):
        m = build_mosaic(gradient, 64, max_colors=limit, dither=dither)
        assert len(np.unique(m.indices)) <= limit

    def test_dither_keeps_average_tone(self):
        grey = np.full((32, 32, 3), 125, dtype=np.uint8)
        palette = np.array([c.rgb for c in load_palette()])
        assert len(np.unique(map_to_palette(grey))) == 1
        mean = palette[map_to_palette(grey, dither=True)].mean()
        assert mean == pytest.approx(125, abs=6)


class TestConnectors:
    def test_none_on_a_single_plate(self, gradient):
        assert build_mosaic(gradient, 32).connectors == []

    @pytest.mark.parametrize("image", ["gradient", "noise"])
    def test_bridge_seams_without_changing_the_picture(self, request, image):
        img = request.getfixturevalue(image)
        m = build_mosaic(img, 64)
        assert len(m.connectors) == 2 * 64 // CONNECTOR_SPACING
        cells = [c for pair in m.connectors for c in pair]
        assert len(cells) == len(set(cells))
        for (ra, ca), (rb, cb) in m.connectors:
            assert (rb - ra, cb - ca) in ((0, 1), (1, 0))
            assert (ra // 32, ca // 32) != (rb // 32, cb // 32)
            assert m.indices[ra, ca] == m.indices[rb, cb]
        plain = map_to_palette(image_to_brick_matrix(img, 64))
        assert (plain != m.indices).sum() <= len(m.connectors)


class TestParts:
    @pytest.mark.parametrize("bricks, plates", [(32, 1), (64, 4)])
    def test_parts_cover_every_stud(self, noise, bricks, plates):
        parts = parts_list(build_mosaic(noise, bricks))
        total = {"plate_1x1": 0, "plate_1x2": 0, "baseplate": 0}
        for p in parts:
            assert p["count"] > 0
            total[p["kind"]] += p["count"]
        assert total["plate_1x1"] + 2 * total["plate_1x2"] == bricks ** 2
        assert total["baseplate"] == plates


class TestPDF:
    def test_column_names(self):
        assert [col_letter(i) for i in (0, 25, 26, 31, 32, 63)] == ["A", "Z", "AA", "AF", "AG", "BL"]
        assert cell_name((11, 31)) == "AF12"

    @pytest.mark.parametrize("lang", ["en", "fr"])
    @pytest.mark.parametrize("bricks, grids", [(32, 1), (64, 4)])
    def test_builds(self, noise, lang, bricks, grids):
        builder = PDFBuilder(build_mosaic(noise, bricks), lang)
        assert builder.build().startswith(b"%PDF-")
        assert builder.page == builder.total_pages >= 2 + grids


class TestAPI:
    def post(self, client, path, data=None, body=None, **form):
        return client.post(path, files={"file": ("a.png", body or data, "image/png")}, data=form)

    def test_convert(self, client, gradient_png):
        r = self.post(client, "/convert", gradient_png, bricks="64", max_colors="12")
        assert r.status_code == 200
        body = r.json()
        assert body["info"]["bricks"] == 64 and body["info"]["colors"] <= 12
        assert len(body["matrix"]) == 64
        assert body["image_png_base64"]
        assert len(body["palette"]) == 43 and len(body["connectors"]) == 32

    def test_png(self, client, gradient_png):
        r = self.post(client, "/convert/png", gradient_png, cell_size="8")
        assert Image.open(io.BytesIO(r.content)).size == (256, 256)

    @pytest.mark.parametrize("bricks", ["32", "64"])
    @pytest.mark.parametrize("lang", ["en", "fr"])
    def test_pdf(self, client, gradient_png, bricks, lang):
        r = self.post(client, "/convert/pdf", gradient_png, bricks=bricks, lang=lang)
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/pdf"

    def test_zip_csv_matches_csv_endpoint(self, client, gradient_png):
        form = {"bricks": "64", "include_csv": "true"}
        archive = zipfile.ZipFile(io.BytesIO(
            self.post(client, "/convert/pdf", gradient_png, **form).content))
        assert set(archive.namelist()) == {"build_plan.pdf", "brick_list.csv"}
        alone = self.post(client, "/convert/bricks.csv", gradient_png, bricks="64").content
        assert archive.read("brick_list.csv") == alone
        rows = list(csv.DictReader(io.StringIO(alone.decode())))
        assert list(rows[0]) == ["elementId", "quantity"]
        known = {c.plate_1x1 for c in load_palette()} | {c.plate_1x2 for c in load_palette()}
        assert {int(r["elementId"]) for r in rows} <= known | {6061048}

    @pytest.mark.parametrize("form", [
        {"bricks": "0"}, {"bricks": "100000"}, {"cell_size": "5000"}, {"max_colors": "1"},
        {"crop_left": "9", "crop_right": "5", "crop_top": "0", "crop_bottom": "9"},
        {"crop_left": "9"},
    ])
    def test_bad_parameters(self, client, gradient_png, form):
        assert self.post(client, "/convert", gradient_png, **form).status_code == 422

    def test_bad_language(self, client, gradient_png):
        assert self.post(client, "/convert/pdf", gradient_png, lang="xx").status_code == 422

    def test_not_an_image(self, client, gradient_png):
        assert self.post(client, "/convert", b"not an image").status_code == 400
        assert self.post(client, "/convert", gradient_png[:200]).status_code == 400

    def test_too_many_pixels(self, client):
        big = png(Image.new("1", (10000, 7000)))
        assert self.post(client, "/convert", big).status_code == 413

    def test_health(self, client):
        assert client.get("/health").json() == {"status": "ok"}


def test_preview_keeps_colors(gradient):
    m = build_mosaic(gradient, 32)
    img = np.asarray(render_preview(m, 16))
    assert (img[8::16, 8::16] == m.rgb).all()


def test_page_is_never_cached_but_scripts_are(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<p>page</p>")
    (tmp_path / "assets" / "app-abc123.js").write_text("1")
    c = TestClient(FrontendFiles(directory=tmp_path, html=True))
    page = c.get("/")
    assert page.headers["cache-control"] == "no-cache"
    again = c.get("/", headers={"If-None-Match": page.headers["etag"]})
    assert again.status_code == 304 and again.headers["cache-control"] == "no-cache"
    assert "immutable" in c.get("/assets/app-abc123.js").headers["cache-control"]


def test_script_removed_by_an_update_reloads_the_page(tmp_path):
    app = FastAPI()
    app.mount("/", FrontendFiles(directory=tmp_path, html=True))
    c = TestClient(app)
    old = c.get("/assets/Mosaic3D-old.js")
    assert old.status_code == 200 and "location.reload()" in old.text
    assert old.headers["content-type"].startswith("text/javascript")
    assert old.headers["cache-control"] == "no-store"
    assert c.get("/assets/missing.css").status_code == 404
    assert c.get("/missing.js").status_code == 404


class TestProtection:
    def client(self, **options):
        app = FastAPI()
        app.add_middleware(Protection, **options)

        @app.post("/convert")
        async def convert(request: Request):
            return len(await request.body())

        @app.get("/")
        def home():
            return "ok"

        return TestClient(app)

    def test_body_limit(self):
        c = self.client(max_body=100)
        assert c.post("/convert", content=b"x" * 100).json() == 100
        assert c.post("/convert", content=b"x" * 101).status_code == 413
        # Chunked upload: no Content-Length to rely on
        assert c.post("/convert", content=iter([b"x" * 60, b"x" * 60])).status_code == 413

    def test_rate_limit_applies_to_conversions_only(self):
        c = self.client(max_body=100, per_minute=2)
        assert [c.post("/convert").status_code for _ in range(3)] == [200, 200, 429]
        assert c.get("/").status_code == 200

    def test_security_headers(self, client):
        headers = client.get("/health").headers
        assert "default-src 'self'" in headers["content-security-policy"]
        assert headers["x-content-type-options"] == "nosniff"
