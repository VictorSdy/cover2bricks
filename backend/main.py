"""Cover2Bricks API: turns an image into a LEGO mosaic, its plan and parts list.

Dev server: python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
"""

import base64
import io
import os
import threading
import zipfile
from pathlib import Path
from typing import Annotated, Literal, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from starlette.exceptions import HTTPException as BaseHTTPException

from mosaic import STUD_CM, Mosaic, build_mosaic, parts_csv, parts_list, png_bytes, render_preview
from palette import load_palette
from pdf_builder import PDFBuilder
from protection import Protection

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 25_000_000

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

app = FastAPI(title="Cover2Bricks API")
app.add_middleware(
    Protection,
    max_body=MAX_UPLOAD_BYTES + 64 * 1024,  # leaves room for the other form fields
    per_minute=int(os.environ.get("RATE_LIMIT_PER_MINUTE", "0")),
)

# Each conversion may hold a large decoded image: bound how many run at once
MAX_CONCURRENT = 4
QUEUE_SECONDS = 10
_slots = threading.BoundedSemaphore(MAX_CONCURRENT)


def _open_image(file: UploadFile) -> Image.Image:
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image file is too large (25 MB maximum)")
    try:
        img = Image.open(io.BytesIO(data))
        # The header gives the size: refuse huge images before decoding them
        if img.width * img.height > MAX_PIXELS:
            raise HTTPException(413, "Image has too many pixels (25 megapixels maximum)")
        img.load()
    except HTTPException:
        raise
    except Image.DecompressionBombError:
        raise HTTPException(413, "Image has too many pixels (25 megapixels maximum)")
    except Exception:  # Pillow raises many different types on corrupt files
        raise HTTPException(400, "This file is not a readable image")
    return img


# Plain `def` (not async) so FastAPI runs the image processing in worker threads
def mosaic_from_form(
    file: Annotated[UploadFile, File()],
    bricks: Annotated[Literal["32", "64"], Form()] = "32",
    max_colors: Annotated[Optional[int], Form(ge=2, le=len(load_palette()))] = None,
    dither: Annotated[bool, Form()] = False,
    crop_left: Annotated[Optional[int], Form(ge=0)] = None,
    crop_top: Annotated[Optional[int], Form(ge=0)] = None,
    crop_right: Annotated[Optional[int], Form(ge=0)] = None,
    crop_bottom: Annotated[Optional[int], Form(ge=0)] = None,
) -> Mosaic:
    crop_box = (crop_left, crop_top, crop_right, crop_bottom)
    if all(v is None for v in crop_box):
        crop_box = None
    elif None in crop_box or crop_left >= crop_right or crop_top >= crop_bottom:
        raise HTTPException(422, "Crop needs left < right and top < bottom, all four given")
    if not _slots.acquire(timeout=QUEUE_SECONDS):
        raise HTTPException(503, "Server busy, try again shortly", {"Retry-After": "10"})
    try:
        return build_mosaic(_open_image(file), int(bricks), crop_box, max_colors, dither)
    finally:
        _slots.release()


MosaicForm = Annotated[Mosaic, Depends(mosaic_from_form)]
CellSize = Annotated[int, Form(ge=4, le=48)]


def _download(content: bytes, media_type: str, filename: str) -> Response:
    return Response(
        content, media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# async: must answer even when every worker thread is busy converting
@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/convert")
def convert(mosaic: MosaicForm, cell_size: CellSize = 16):
    """Everything the UI needs in one call: preview, matrix and parts list."""
    preview = png_bytes(render_preview(mosaic, cell_size))
    return {
        "image_png_base64": base64.b64encode(preview).decode("ascii"),
        "matrix": mosaic.indices.tolist(),
        "palette": [c.rgb for c in load_palette()],
        "connectors": mosaic.connectors,
        "parts": parts_list(mosaic),
        "info": {
            "bricks": mosaic.size,
            "size_cm": round(mosaic.size * STUD_CM, 1),
            "colors": len(set(mosaic.indices.ravel().tolist())),
        },
    }


@app.post("/convert/png")
def convert_png(mosaic: MosaicForm, cell_size: CellSize = 16):
    return Response(png_bytes(render_preview(mosaic, cell_size)), media_type="image/png")


@app.post("/convert/pdf")
def convert_pdf(
    mosaic: MosaicForm,
    include_csv: Annotated[bool, Form()] = False,
    lang: Annotated[Literal["en", "fr"], Form()] = "en",
):
    """PDF build plan, or a ZIP with the plan and the CSV parts list."""
    pdf = PDFBuilder(mosaic, lang).build()
    if not include_csv:
        return _download(pdf, "application/pdf", "build_plan.pdf")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("build_plan.pdf", pdf)
        zf.writestr("brick_list.csv", parts_csv(parts_list(mosaic)))
    return _download(buf.getvalue(), "application/zip", "build_plan_and_brick_list.zip")


@app.post("/convert/bricks.csv")
def convert_csv(mosaic: MosaicForm):
    return _download(parts_csv(parts_list(mosaic)), "text/csv", "brick_list.csv")


# Answer to a page loaded before an update, asking for a script that no longer exists: it
# fetches the new page. At most once a minute, so that a real fault cannot loop.
RELOAD_JS = """\
const last = Number(sessionStorage.getItem('reloaded') ?? 0)
if (Date.now() - last > 60000) {
  sessionStorage.setItem('reloaded', Date.now())
  location.reload()
  await new Promise(() => {})
}
throw new Error('This page is outdated')
"""


class FrontendFiles(StaticFiles):
    """Browsers must check for a new page each time, or they would keep an old one asking
    for scripts that an update has removed. Scripts carry a hash in their name: keep them."""

    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        hashed = scope["path"].startswith("/assets/")
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if hashed else "no-cache"
        )
        return response

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except BaseHTTPException as e:
            if e.status_code == 404 and path.startswith("assets/") and path.endswith(".js"):
                return Response(RELOAD_JS, media_type="text/javascript",
                                headers={"Cache-Control": "no-store"})
            raise


# Mounted last so it never hides an API route
if FRONTEND_DIST.is_dir():
    app.mount("/", FrontendFiles(directory=FRONTEND_DIST, html=True), name="frontend")
