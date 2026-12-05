"""The resolution of the color cap, shared by the classification and the color map."""

import numpy as np
from PIL import Image

from app.core.params import DEFAULT_SEED
from app.modules.conversion.helpers.cap_resolution import resolve_color_cap
from app.modules.conversion.helpers.classification_thresholds import (
    MAX_RESOLUTION_ITERATIONS,
)
from app.modules.conversion.services.classification_service import classify_image


def _pixels(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Return the RGB grid of the image and the mask of the pixels that hold a color."""
    array = np.asarray(image.convert("RGBA"))
    return np.ascontiguousarray(array[:, :, :3]), array[:, :, 3] > 0


def test_resolve_color_cap_returns_the_cap_the_class_of_a_flat_image_decides(
    flat_logo,
):
    pixels, opaque = _pixels(flat_logo)

    resolution = resolve_color_cap(pixels, opaque, None, DEFAULT_SEED, None)

    assert resolution.cap == 8
    assert resolution.kind == "flat"
    assert resolution.cap_source == "class"


def test_resolve_color_cap_returns_the_author_cap_when_the_author_set_one(flat_logo):
    pixels, opaque = _pixels(flat_logo)

    resolution = resolve_color_cap(pixels, opaque, 4, DEFAULT_SEED, None)

    assert resolution.cap == 4
    assert resolution.cap_source == "author"


def test_resolve_color_cap_resolves_the_author_cap_in_a_single_pass(flat_logo):
    pixels, opaque = _pixels(flat_logo)

    resolution = resolve_color_cap(pixels, opaque, 4, DEFAULT_SEED, None)

    assert len(resolution.trace) == 1


def test_resolve_color_cap_returns_the_segmentation_the_cap_was_resolved_on(flat_logo):
    pixels, opaque = _pixels(flat_logo)

    resolution = resolve_color_cap(pixels, opaque, None, DEFAULT_SEED, None)

    assert len(resolution.segmentation.centers) == resolution.cap


def test_resolve_color_cap_bounds_the_resolution_by_the_iteration_limit(flat_logo):
    pixels, opaque = _pixels(flat_logo)

    resolution = resolve_color_cap(pixels, opaque, None, DEFAULT_SEED, None)

    assert len(resolution.trace) <= MAX_RESOLUTION_ITERATIONS + 1


def test_resolve_color_cap_returns_the_forced_class(flat_logo):
    pixels, opaque = _pixels(flat_logo)

    resolution = resolve_color_cap(pixels, opaque, None, DEFAULT_SEED, "photo")

    assert resolution.resolved_cap == 15


async def test_resolve_color_cap_returns_the_cap_the_classification_publishes(
    flat_logo,
):
    pixels, opaque = _pixels(flat_logo)

    resolution = resolve_color_cap(pixels, opaque, None, DEFAULT_SEED, None)
    result = await classify_image(flat_logo)

    assert resolution.cap == result["max_colors"]
    assert resolution.kind == result["evidence"]["detected_class"]
    assert resolution.converged == result["evidence"]["converged"]
    assert resolution.trace == result["evidence"]["resolution_trace"]
