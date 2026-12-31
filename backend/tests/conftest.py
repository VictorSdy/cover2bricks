"""Pytest fixtures for the Cover2Bricks backend."""
import io
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from main import app


def png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def gradient() -> Image.Image:
    """Colourful image: every seam pair may differ, many palette colours are used."""
    y, x = np.mgrid[0:512, 0:512]
    return Image.fromarray(np.dstack([x // 2, y // 2, (x + y) // 4]).astype(np.uint8))


@pytest.fixture(scope="session")
def noise() -> Image.Image:
    """Worst case: random colours, so nearly all 43 are used on each plate."""
    rng = np.random.default_rng(1)
    return Image.fromarray(rng.integers(0, 256, (64, 64, 3), dtype=np.uint8))


@pytest.fixture(scope="session")
def gradient_png(gradient) -> bytes:
    return png(gradient)
