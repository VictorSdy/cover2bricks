# FastAPI app for converting images to LEGO mosaics
# 'python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000' to run

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
from PIL import Image
import io
import csv
import os
import zipfile
from pathlib import Path
from utils import image_to_brick_matrix, map_to_palette, expand_mosaic, pil_to_bytes, add_connecting_bricks
from palette import get_rgb_palette, get_palette_metadata
from pdf_builder import PDFBuilder

app = FastAPI(title="LEGO Vinyl Cover API")

# Square plate size in bricks
DEFAULT_BRICKS = 32

# CORS config for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Serve built frontend as static files ──────────────────────────────
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        # Pass through API routes normally
        if full_path.startswith("convert") or full_path.startswith("openapi") or full_path.startswith("docs") or full_path.startswith("redoc"):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        index = FRONTEND_DIST / "index.html"
        if index.exists():
            return Response(content=index.read_bytes(), media_type="text/html")
        return JSONResponse(status_code=404, content={"detail": "Not found"})
else:
    print("[INFO] Frontend dist/ not found — run `npm run build` in frontend/")
    print("[INFO] API available at http://localhost:8000 only")


@app.post("/convert")
async def convert(
    file: UploadFile = File(...),
    bricks: int = Form(DEFAULT_BRICKS),  # maintenant accepte 32 ou 64
    crop_left: Optional[int] = Form(None),
    crop_top: Optional[int] = Form(None),
    crop_right: Optional[int] = Form(None),
    crop_bottom: Optional[int] = Form(None),
    cell_size: int = Form(24)  # changé à 24 par défaut
):
    """
    Convert image to LEGO mosaic and return matrix info.
    """
    contents = await file.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")

    crop_box = None
    if None not in (crop_left, crop_top, crop_right, crop_bottom):
        crop_box = (crop_left, crop_top, crop_right, crop_bottom)

    # 1) create brick matrix (averaged colors per brick)
    matrix_rgb = image_to_brick_matrix(img, bricks=bricks, crop_box=crop_box)

    # 2) map to palette
    palette_rgb = get_rgb_palette()
    mapped, counts = map_to_palette(matrix_rgb, palette_rgb)

    # 3) expanded visualization image
    vis_img = expand_mosaic(mapped, cell_size=cell_size)
    png_bytes = pil_to_bytes(vis_img, fmt="PNG")

    # prepare JSON with counts and matrix codes
    # convert mapped matrix to palette index matrix
    # We will recompute indices by matching rgb to palette entries (simple)
    # Build mapping dict
    palette_map = {tuple(rgb): idx for idx, rgb in enumerate(palette_rgb)}
    h,w,_ = mapped.shape
    matrix_indices = [[int(palette_map[tuple(mapped[y,x])]) for x in range(w)] for y in range(h)]

    # Add base plate(s) and connecting bricks to counts
    base_plate = {
        "code": 6061048,
        "name": "Base Plate 32 x 32",
        "count": 4 if bricks == 64 else 1,
        "rgb": (128, 128, 128)
    }
    counts.append(base_plate)
    add_connecting_bricks(counts, bricks)

    metadata = get_palette_metadata()
    return JSONResponse(
        content={
            "image_png_base64": None,  # large; client should request /convert/png if needed
            "matrix": matrix_indices,
            "counts": counts,
            "palette": metadata,
            "info": {
                "bricks": bricks, "cell_size": cell_size
            }
        },
        headers={"X-Image-PNG": "use /convert/png or get via another endpoint if needed"},
        status_code=200
    )

@app.post("/convert/png")
async def convert_png(
    file: UploadFile = File(...),
    bricks: int = Form(DEFAULT_BRICKS),
    crop_left: Optional[int] = Form(None),
    crop_top: Optional[int] = Form(None),
    crop_right: Optional[int] = Form(None),
    crop_bottom: Optional[int] = Form(None),
    cell_size: int = Form(16)
):
    """Return mosaic preview as PNG."""
    contents = await file.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")

    crop_box = None
    if None not in (crop_left, crop_top, crop_right, crop_bottom):
        crop_box = (crop_left, crop_top, crop_right, crop_bottom)

    matrix_rgb = image_to_brick_matrix(img, bricks=bricks, crop_box=crop_box)
    palette_rgb = get_rgb_palette()
    mapped, counts = map_to_palette(matrix_rgb, palette_rgb)
    vis_img = expand_mosaic(mapped, cell_size=cell_size)
    png_bytes = pil_to_bytes(vis_img, fmt="PNG")
    return Response(content=png_bytes, media_type="image/png")

# PDF generation via PDFBuilder
@app.post("/convert/pdf")
async def convert_pdf(
    file: UploadFile = File(...),
    bricks: int = Form(DEFAULT_BRICKS),
    crop_left: Optional[int] = Form(None),
    crop_top: Optional[int] = Form(None),
    crop_right: Optional[int] = Form(None),
    crop_bottom: Optional[int] = Form(None),
    cell_size_mm: float = Form(7.0),
    include_csv: bool = Form(False),
    lang: str = Form("en"),
):
    """
    Generate PDF build instructions (EN or FR).
    If include_csv is True, return a ZIP with PDF + brick CSV.
    """
    contents = await file.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")

    crop_box = None
    if None not in (crop_left, crop_top, crop_right, crop_bottom):
        crop_box = (crop_left, crop_top, crop_right, crop_bottom)

    matrix_rgb = image_to_brick_matrix(img, bricks=bricks, crop_box=crop_box)
    palette_rgb = get_rgb_palette()
    mapped, counts = map_to_palette(matrix_rgb, palette_rgb)

    # Enrich counts with base plate(s) and connecting bricks
    base_plate = {
        "code": 6061048,
        "name": "Base Plate 32 x 32",
        "count": 4 if bricks == 64 else 1,
        "rgb": (128, 128, 128),
    }
    counts.append(base_plate)
    counts = add_connecting_bricks(counts, bricks)

    # Generate PDF via builder
    builder = PDFBuilder(
        mapped=mapped,
        counts=counts,
        bricks=bricks,
        cell_size_mm=cell_size_mm,
        lang=lang,
    )
    pdf_bytes = builder.build()

    if not include_csv:
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=build_plan.pdf"},
        )

    # ZIP with PDF + CSV
    csv_out = io.StringIO()
    writer = csv.writer(csv_out)
    writer.writerow(["elementId", "quantity"])
    for entry in counts:
        if int(entry.get("count", 0)) > 0:
            writer.writerow([entry.get("code"), int(entry.get("count", 0))])
    csv_bytes = csv_out.getvalue().encode("utf-8")

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("build_plan.pdf", pdf_bytes)
        zf.writestr("brick_list.csv", csv_bytes)
    zip_buf.seek(0)

    return Response(
        content=zip_buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=build_plan_and_brick_list.zip"},
    )

@app.post("/convert/bricks.csv")
async def export_brick_list_csv(
    file: UploadFile = File(...),
    bricks: int = Form(DEFAULT_BRICKS),
    crop_left: Optional[int] = Form(None),
    crop_top: Optional[int] = Form(None),
    crop_right: Optional[int] = Form(None),
    crop_bottom: Optional[int] = Form(None),
):
    """
    Export CSV with columns: elementId,quantity for non-zero brick counts.
    """
    contents = await file.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")

    crop_box = None
    if None not in (crop_left, crop_top, crop_right, crop_bottom):
        crop_box = (crop_left, crop_top, crop_right, crop_bottom)

    matrix_rgb = image_to_brick_matrix(img, bricks=bricks, crop_box=crop_box)
    palette_rgb = get_rgb_palette()
    _, counts = map_to_palette(matrix_rgb, palette_rgb)

    # Ajouter la/les base plate(s)
    base_plate = {
        "code": "6061048",
        "count": 4 if bricks == 64 else 1
    }
    
    # Filtrer les counts non-zero et ajouter la base plate
    counts_non_zero = [e for e in counts if int(e.get("count", 0)) > 0]
    counts_non_zero.append(base_plate)
    add_connecting_bricks(counts_non_zero, bricks)

    # Générer le CSV
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["elementId", "quantity"])
    for entry in counts_non_zero:
        writer.writerow([entry.get("code"), int(entry.get("count", 0))])

    csv_bytes = out.getvalue().encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=brick_list.csv"},
    )
