"""The measurements the classification heuristics read."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.core.params import DEFAULT_SEED
from app.modules.conversion.helpers.classification_thresholds import DEFAULT_THRESHOLDS
from app.modules.conversion.helpers.image_features import (
    compute_image_features,
    measure_image_scope,
    measure_region_scope,
)
from app.modules.conversion.helpers.segmentation import segment_image


def _opaque(shape: tuple[int, int]) -> np.ndarray:
    """Return the mask of the pixels that carry a color."""
    return np.ones(shape, dtype=bool)


def _two_colors() -> tuple[np.ndarray, np.ndarray]:
    """Return a canvas with a white background and a black square."""
    pixels = np.full((64, 64, 3), 255, dtype=np.uint8)
    pixels[16:48, 16:48] = 0
    return pixels, _opaque(pixels.shape[:2])


def _gradient() -> tuple[np.ndarray, np.ndarray]:
    """Return a canvas whose red and green channels vary on two axes."""
    axis = np.arange(64, dtype=np.uint8) * 4
    pixels = np.zeros((64, 64, 3), dtype=np.uint8)
    pixels[:, :, 0] = np.tile(axis, (64, 1))
    pixels[:, :, 1] = axis[:, None]
    pixels[:, :, 2] = 128
    return pixels, _opaque(pixels.shape[:2])


def _noise() -> tuple[np.ndarray, np.ndarray]:
    """Return a canvas of uniform random noise."""
    generator = np.random.default_rng(DEFAULT_SEED)
    pixels = generator.integers(0, 256, (96, 96, 3), dtype=np.uint8)
    return pixels, _opaque(pixels.shape[:2])


def _stroke() -> tuple[np.ndarray, np.ndarray]:
    """Return a canvas with a two-pixel diagonal stroke over a white field."""
    image = Image.new("RGB", (64, 64), (255, 255, 255))
    ImageDraw.Draw(image).line((4, 4, 60, 60), fill=(0, 0, 0), width=2)
    pixels = np.asarray(image)
    return pixels, _opaque(pixels.shape[:2])


def _artwork_with_transparent_strips(
    strip: tuple[int, int, int],
) -> tuple[np.ndarray, np.ndarray]:
    """Return a canvas with a black square and two transparent background strips.

    The strips carry the given colour under the alpha: the bytes stored there
    are bytes the author cannot see.
    """
    pixels = np.full((64, 64, 3), 255, dtype=np.uint8)
    pixels[16:48, 16:48] = 0
    pixels[0:8, :] = strip
    pixels[56:64, :] = strip
    opaque = _opaque(pixels.shape[:2])
    opaque[0:8, :] = False
    opaque[56:64, :] = False
    return pixels, opaque


def _measure(pixels: np.ndarray, opaque: np.ndarray):
    """Return the measurements of the image and of each of its regions."""
    segmentation = segment_image(pixels, opaque, 8, DEFAULT_SEED)
    features = compute_image_features(pixels, opaque, segmentation)
    image_measurements = measure_image_scope(features, segmentation)
    regions = [
        measure_region_scope(features, segmentation, region)
        for region in segmentation.regions
    ]
    return image_measurements, regions


def test_a_two_color_image_measures_two_dominant_colors():
    pixels, opaque = _two_colors()

    measurements, _ = _measure(pixels, opaque)

    assert measurements.dominant_colors == 2


def test_a_two_color_image_measures_no_intermediate_pixels():
    pixels, opaque = _two_colors()

    measurements, _ = _measure(pixels, opaque)

    assert measurements.intermediate_ratio == 0.0


def test_a_smooth_gradient_measures_many_intermediate_pixels():
    pixels, opaque = _gradient()

    measurements, _ = _measure(pixels, opaque)

    assert measurements.intermediate_ratio > 0.5


def test_uniform_noise_measures_a_high_color_occupancy():
    pixels, opaque = _noise()

    measurements, _ = _measure(pixels, opaque)

    assert measurements.color_occupancy > 0.5


def test_uniform_noise_measures_a_high_local_variance():
    pixels, opaque = _noise()

    measurements, _ = _measure(pixels, opaque)

    assert measurements.local_variance > DEFAULT_THRESHOLDS.photo_min_local_variance


def test_a_filled_square_fills_its_bounding_box():
    pixels, opaque = _two_colors()

    _, regions = _measure(pixels, opaque)

    fill_ratios = sorted(region.fill_ratio for region in regions)
    assert fill_ratios[-1] == pytest.approx(1.0)


def test_a_thin_stroke_fills_little_of_its_bounding_box():
    pixels, opaque = _stroke()

    _, regions = _measure(pixels, opaque)

    fill_ratios = [region.fill_ratio for region in regions]
    assert min(fill_ratios) < 0.2


def test_the_transparent_pixels_are_excluded_from_the_counts():
    pixels = np.full((64, 64, 3), 255, dtype=np.uint8)
    pixels[0, :, :] = 0
    opaque = _opaque(pixels.shape[:2])
    opaque[0, :] = False

    measurements, _ = _measure(pixels, opaque)

    assert measurements.dominant_colors == 1


def test_the_excluded_pixels_are_reported():
    pixels, opaque = _two_colors()
    opaque[0, :] = False

    measurements, _ = _measure(pixels, opaque)

    assert measurements.excluded_pixels == 64


def test_a_fully_transparent_image_reports_every_pixel_as_excluded():
    pixels = np.full((16, 16, 3), 255, dtype=np.uint8)
    opaque = np.zeros((16, 16), dtype=bool)

    measurements, _ = _measure(pixels, opaque)

    assert measurements.excluded_pixels == 256


def test_the_readings_do_not_depend_on_the_bytes_stored_under_the_transparency():
    dark_pixels, opaque = _artwork_with_transparent_strips((0, 0, 0))
    light_pixels, _ = _artwork_with_transparent_strips((255, 255, 255))

    dark_measurements, _ = _measure(dark_pixels, opaque)
    light_measurements, _ = _measure(light_pixels, opaque)

    assert dark_measurements.edge_density == light_measurements.edge_density
    assert dark_measurements.local_variance == light_measurements.local_variance
