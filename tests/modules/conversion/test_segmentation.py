"""The deterministic segmentation the classification and the area map share."""

import tracemalloc

import numpy as np

from app.core.params import DEFAULT_SEED
from app.modules.conversion.helpers import segmentation
from app.modules.conversion.helpers.segmentation import segment_image

_COLOURS = {
    ".": (255, 255, 255),
    "a": (0, 0, 0),
}


def _image(rows: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Build a pixel grid from a character map and its opaque mask."""
    height = len(rows)
    width = len(rows[0])
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    for y, row in enumerate(rows):
        for x, character in enumerate(row):
            pixels[y, x] = _COLOURS[character]
    opaque = np.ones((height, width), dtype=bool)
    return pixels, opaque


def test_the_module_declares_its_public_names():
    assert segmentation.__all__ == ["Region", "Segmentation", "segment_image"]


def test_segmentation_returns_the_requested_number_of_clusters():
    pixels, opaque = _image(["aaa", "aaa", "aaa"])

    segmentation = segment_image(pixels, opaque, 4, DEFAULT_SEED)

    assert len(segmentation.centers) == 4


def test_segmentation_is_deterministic():
    pixels, opaque = _image(["aa.aa", "aa.aa", "aa.aa"])

    first = segment_image(pixels, opaque, 2, DEFAULT_SEED)
    second = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    assert np.array_equal(first.labels, second.labels)
    assert first.regions == second.regions


def test_blocks_touching_at_a_corner_form_one_region():
    pixels, opaque = _image(["aa..", "aa..", "..aa", "..aa"])

    segmentation = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    assert [region.area_px for region in segmentation.regions] == [8, 8]


def test_blocks_separated_by_a_gap_form_two_regions():
    pixels, opaque = _image(["aa.aa", "aa.aa", "aa.aa"])

    segmentation = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    assert [region.area_px for region in segmentation.regions] == [6, 6, 3]


def test_region_ids_are_ordered_by_descending_area():
    pixels, opaque = _image(["aa.aa", "aa.aa", "aa.aa"])

    segmentation = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    assert [region.id for region in segmentation.regions] == [1, 2, 3]


def test_ties_on_area_are_broken_by_the_first_pixel():
    pixels, opaque = _image(["aa.aa", "aa.aa", "aa.aa"])

    segmentation = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    assert segmentation.regions[0].first_pixel < segmentation.regions[1].first_pixel


def test_segmentation_labels_every_opaque_pixel():
    pixels, opaque = _image(["aa.aa", "aa.aa", "aa.aa"])

    segmentation = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    labels = segmentation.labels[opaque]

    assert set(labels.tolist()) <= set(range(len(segmentation.centers)))


def test_segmentation_leaves_the_transparent_pixels_out_of_the_regions():
    pixels, opaque = _image(["aa.aa", "aa.aa", "aa.aa"])
    opaque[0, 0] = False

    segmentation = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    assert segmentation.labels[0, 0] == -1
    assert sum(region.area_px for region in segmentation.regions) == 14


def test_segmentation_of_a_large_source_keeps_the_peak_memory_bounded():
    height, width = 1792, 2400
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    pixels[:, :, 0] = np.arange(width, dtype=np.uint8)
    opaque = np.ones((height, width), dtype=bool)

    tracemalloc.start()
    try:
        segment_image(pixels, opaque, 8, DEFAULT_SEED)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert peak < 200 * 1024 * 1024


def test_segmentation_of_a_per_pixel_varied_source_keeps_the_peak_memory_bounded():
    # tracemalloc follows the allocations of the Python interpreter only: the
    # arrays numpy allocates stay invisible to it, and tracing every
    # allocation of the labelling inflates its time by an order of magnitude.
    # The bound below therefore covers the Python-side cost only and gives no
    # signal on the 4.3 megapixel source the plan names. That worst case is
    # measured, and it is recorded in the README of the module for the area
    # map that inherits it.
    height, width = 300, 400
    generator = np.random.default_rng(DEFAULT_SEED)
    pixels = generator.integers(0, 256, (height, width, 3), dtype=np.uint8)
    opaque = np.ones((height, width), dtype=bool)

    tracemalloc.start()
    try:
        segment_image(pixels, opaque, 8, DEFAULT_SEED)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert peak < 80 * 1024 * 1024


def test_a_row_of_many_runs_keeps_every_block_in_its_own_region():
    pixels, opaque = _image(["a.a.a", "a.a.a", "a.a.a"])

    segmentation = segment_image(pixels, opaque, 2, DEFAULT_SEED)

    assert [region.area_px for region in segmentation.regions] == [3, 3, 3, 3, 3]
