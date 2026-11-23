"""The synthetic images the classification reads."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.core.params import DEFAULT_SEED


@pytest.fixture
def flat_logo() -> Image.Image:
    """A white canvas with a black square: two colors and nothing else."""
    image = Image.new("RGB", (64, 64), (255, 255, 255))
    ImageDraw.Draw(image).rectangle((16, 16, 47, 47), fill=(0, 0, 0))
    return image


@pytest.fixture
def line_drawing() -> Image.Image:
    """A white canvas with twenty diagonal strokes that never meet the border."""
    image = Image.new("RGB", (64, 64), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    for index in range(20):
        x = 3 + (index % 4) * 15
        y = 3 + (index // 4) * 15
        draw.line((x, y, x + 16, y + 16), fill=(0, 0, 0), width=2)
    return image


@pytest.fixture
def gradient_image() -> Image.Image:
    """A canvas whose red channel varies on one axis and its green on the other."""
    axis = np.arange(64, dtype=np.uint8) * 4
    pixels = np.zeros((64, 64, 3), dtype=np.uint8)
    pixels[:, :, 0] = np.tile(axis, (64, 1))
    pixels[:, :, 1] = axis[:, None]
    pixels[:, :, 2] = 128
    return Image.fromarray(pixels)


@pytest.fixture
def photo_image() -> Image.Image:
    """A canvas of uniform noise, drawn from a seeded generator."""
    generator = np.random.default_rng(DEFAULT_SEED)
    pixels = generator.integers(0, 256, (48, 48, 3), dtype=np.uint8)
    return Image.fromarray(pixels)


@pytest.fixture
def mixed_image() -> Image.Image:
    """A canvas with a filled square and a thin stroke."""
    image = Image.new("RGB", (64, 64), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.rectangle((6, 6, 27, 27), fill=(0, 0, 0))
    draw.line((34, 4, 60, 58), fill=(0, 0, 0), width=2)
    return image


@pytest.fixture
def photo_with_gradient_patch() -> Image.Image:
    """A noisy canvas with a smooth gradient patch in its middle."""
    generator = np.random.default_rng(DEFAULT_SEED)
    canvas = generator.integers(0, 256, (64, 64, 3), dtype=np.uint8)
    axis = np.arange(24, dtype=np.uint8) * 9
    patch = np.zeros((24, 24, 3), dtype=np.uint8)
    patch[:, :, 0] = np.tile(axis, (24, 1))
    patch[:, :, 1] = axis[:, None]
    patch[:, :, 2] = 128
    canvas[20:44, 20:44] = patch
    return Image.fromarray(canvas)
