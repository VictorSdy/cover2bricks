"""Pytest fixtures for Cover2Bricks backend tests."""
from pathlib import Path
from io import BytesIO
from PIL import Image
import numpy as np
import pytest
from fastapi.testclient import TestClient
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from main import app
from palette import get_rgb_palette, get_palette_metadata


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def palette_rgb():
    return get_rgb_palette()


def _make_image(w: int, h: int, color=(255, 0, 0)) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :] = color
    return Image.fromarray(arr, "RGB")


def _make_checker(w: int, h: int, block=16) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(0, h, block):
        for x in range(0, w, block):
            if ((x // block) + (y // block)) % 2 == 0:
                arr[y:y+block, x:x+block] = [255, 0, 0]
            else:
                arr[y:y+block, x:x+block] = [0, 0, 255]
    return Image.fromarray(arr, "RGB")


@pytest.fixture
def test_image_rgb():
    return _make_image(256, 256, (255, 0, 0))


@pytest.fixture
def test_image_large():
    return _make_checker(512, 512, 32)


@pytest.fixture
def test_image_bytes(test_image_rgb) -> bytes:
    buf = BytesIO()
    test_image_rgb.save(buf, format="PNG")
    return buf.getvalue()