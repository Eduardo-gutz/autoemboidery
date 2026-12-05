"""The palette of the color map: the colors of the image and their threads."""

import numpy as np
import pytest

from app.core.errors import ValidationError
from app.core.utils import parse_hex_color
from app.modules.conversion.helpers import palette
from app.modules.conversion.helpers.color_space import delta_e76, srgb_to_lab
from app.modules.conversion.helpers.color_thresholds import DEFAULT_COLOR_THRESHOLDS
from app.modules.conversion.helpers.palette import (
    build_palette,
    build_palette_assignment,
)
from app.modules.conversion.helpers.quantization import Quantization
from app.modules.conversion.helpers.thread_table import Thread

SEED = 20261105
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
RED = (200, 16, 46)
GREEN = (0, 161, 75)

THREADS = (
    Thread(
        code="T-001",
        name="White",
        hex_srgb="#FFFFFF",
        family="white",
        max_stitch_length_mm=4.0,
    ),
    Thread(
        code="T-002",
        name="Black",
        hex_srgb="#000000",
        family="black",
        max_stitch_length_mm=4.0,
    ),
    Thread(
        code="T-003",
        name="Red",
        hex_srgb="#C8102E",
        family="red",
        max_stitch_length_mm=4.0,
    ),
    Thread(
        code="T-004",
        name="Green",
        hex_srgb="#00A14B",
        family="green",
        max_stitch_length_mm=4.0,
    ),
)


def _grid(colors: list[tuple[int, int, int]]) -> tuple[np.ndarray, np.ndarray]:
    """Return a grid that holds the given colors, one pixel each."""
    array = np.zeros((1, len(colors), 3), dtype=np.uint8)
    for index, color in enumerate(colors):
        array[0, index] = color
    return array, np.ones((1, len(colors)), dtype=bool)


def _table_lab() -> np.ndarray:
    return srgb_to_lab(
        np.array([parse_hex_color(thread.hex_srgb) for thread in THREADS])
    )


def test_the_weights_of_the_palette_sum_to_one():
    """The weights are held to the bound of the module and to no other bound.

    The bound is absolute and strict: the shares are exact by construction,
    so the bound is the only room the drift of the summation has, and a
    bound of zero leaves none.
    """
    pixels, opaque = _grid([WHITE, BLACK, RED, WHITE, BLACK, RED])

    entries = build_palette(pixels, opaque, 3, SEED, THREADS)

    drift = abs(sum(entry.weight for entry in entries) - 1.0)
    assert drift < DEFAULT_COLOR_THRESHOLDS.weight_tolerance


def test_the_palette_never_holds_more_entries_than_the_cap():
    pixels, opaque = _grid([WHITE, BLACK, RED, GREEN])

    entries = build_palette(pixels, opaque, 2, SEED, THREADS)

    assert len(entries) <= 2


def test_the_transparent_pixels_contribute_neither_a_color_nor_a_weight():
    pixels = np.array([[[255, 255, 255], [0, 0, 0]]], dtype=np.uint8)
    opaque = np.array([[True, False]])

    entries = build_palette(pixels, opaque, 2, SEED, THREADS)

    assert [(entry.color, entry.weight) for entry in entries] == [
        ((255, 255, 255), 1.0)
    ]


def test_the_clusters_that_hold_no_pixel_are_dropped():
    pixels, opaque = _grid([WHITE, WHITE, WHITE, WHITE])

    entries = build_palette(pixels, opaque, 4, SEED, THREADS)

    assert len(entries) == 1


def test_the_entries_of_the_palette_are_ordered_by_descending_weight():
    pixels, opaque = _grid([WHITE, WHITE, WHITE, BLACK])

    entries = build_palette(pixels, opaque, 2, SEED, THREADS)

    weights = [entry.weight for entry in entries]
    assert weights == sorted(weights, reverse=True)


def _unsorted_quantize(values, max_colors, seed):
    """Return the clusters in an order the canonical one does not produce.

    The tie-break of the palette only becomes observable when the centres
    arrive in an order that differs from the one the tie-break imposes. The
    double holds as many clusters as the cap allows, so a palette built
    against it cannot answer to a cap the double ignored.
    """
    base = np.array([[100.0, 0.0, 0.0], [0.0, 0.0, 0.0]], dtype=np.float64)
    centers = np.tile(base, ((max_colors + 1) // 2, 1))[:max_colors]
    labels = np.arange(len(values), dtype=np.int32) % max_colors
    return Quantization(labels=labels, centers=centers)


def test_the_quantize_double_honours_the_cap_it_is_given():
    values = np.zeros((4, 3), dtype=np.float64)

    quantization = _unsorted_quantize(values, 3, SEED)

    assert len(quantization.centers) == 3


def test_the_order_of_the_palette_breaks_a_tie_by_the_centre_of_the_cluster(
    monkeypatch,
):
    pixels, opaque = _grid([WHITE, BLACK])
    monkeypatch.setattr(palette, "quantize", _unsorted_quantize)

    entries = build_palette(pixels, opaque, 2, SEED, THREADS)

    assert [entry.color for entry in entries] == [BLACK, WHITE]


def test_the_thread_of_every_entry_belongs_to_the_given_table():
    pixels, opaque = _grid([WHITE, BLACK, RED, GREEN])

    entries = build_palette(pixels, opaque, 4, SEED, THREADS)

    assert all(entry.thread in THREADS for entry in entries)


def test_no_thread_of_the_table_is_closer_to_a_published_color_than_the_assigned_one():
    pixels, opaque = _grid([WHITE, BLACK, RED, GREEN])

    entries = build_palette(pixels, opaque, 4, SEED, THREADS)

    table = _table_lab()
    for entry in entries:
        lab = srgb_to_lab(np.array([entry.color], dtype=np.float64))[0]
        distances = delta_e76(lab, table)
        assigned = [thread.code for thread in THREADS].index(entry.thread.code)
        assert float(distances[assigned]) == pytest.approx(float(distances.min()))


def test_the_published_color_is_the_hex_of_the_published_channels():
    pixels, opaque = _grid([WHITE, BLACK])

    entries = build_palette(pixels, opaque, 2, SEED, THREADS)

    for entry in entries:
        assert entry.hex == "#{:02X}{:02X}{:02X}".format(*entry.color)


def test_the_palette_is_the_same_for_the_same_seed():
    pixels, opaque = _grid([WHITE, BLACK, RED, GREEN])

    first = build_palette(pixels, opaque, 4, SEED, THREADS)
    second = build_palette(pixels, opaque, 4, SEED, THREADS)

    assert first == second


def test_build_palette_rejects_a_cap_below_one():
    pixels, opaque = _grid([WHITE, BLACK])

    with pytest.raises(ValidationError) as failure:
        build_palette(pixels, opaque, 0, SEED, THREADS)

    assert failure.value.code == "VALIDATION_ERROR"


def test_the_assignment_carries_the_same_entries_as_the_palette():
    pixels, opaque = _grid([WHITE, BLACK, RED, GREEN])

    entries = build_palette(pixels, opaque, 4, SEED, THREADS)
    assigned, _ = build_palette_assignment(pixels, opaque, 4, SEED, THREADS)

    assert assigned == entries


def test_the_assignment_holds_one_entry_per_opaque_pixel():
    pixels = np.array([[[255, 255, 255], [0, 0, 0]]], dtype=np.uint8)
    opaque = np.array([[True, False]])

    _, assignment = build_palette_assignment(pixels, opaque, 2, SEED, THREADS)

    assert len(assignment) == 1


def test_every_opaque_pixel_carries_a_published_entry():
    pixels, opaque = _grid([WHITE, BLACK, RED, GREEN])

    entries, assignment = build_palette_assignment(pixels, opaque, 4, SEED, THREADS)

    assert set(assignment.tolist()) <= set(range(len(entries)))


def test_the_counts_of_the_assignment_reproduce_the_published_weights():
    pixels, opaque = _grid([WHITE, WHITE, WHITE, BLACK, RED])

    entries, assignment = build_palette_assignment(pixels, opaque, 4, SEED, THREADS)

    counts = np.bincount(assignment, minlength=len(entries))
    weights = [count / len(assignment) for count in counts]
    assert weights == pytest.approx([entry.weight for entry in entries])


def test_the_assignment_follows_the_published_order_of_the_palette():
    """The published order and the order of the clusters are two orders.

    The clusters arrive sorted by their colour and the palette is published
    by descending weight, so the index of a cluster is not the index of its
    published entry. The assignment has to carry the published one.
    """
    pixels, opaque = _grid([WHITE, WHITE, WHITE, BLACK])

    entries, assignment = build_palette_assignment(pixels, opaque, 2, SEED, THREADS)

    published = [index for index, entry in enumerate(entries) if entry.color == WHITE]
    assert len(published) == 1
    assert assignment[:3].tolist() == [published[0]] * 3
    assert assignment[3] != published[0]


def test_the_assignment_of_an_image_without_an_opaque_pixel_is_empty():
    pixels = np.zeros((1, 2, 3), dtype=np.uint8)
    opaque = np.zeros((1, 2), dtype=bool)

    entries, assignment = build_palette_assignment(pixels, opaque, 2, SEED, THREADS)

    assert entries == ()
    assert len(assignment) == 0


def test_the_assignment_rejects_a_cap_below_one():
    pixels, opaque = _grid([WHITE, BLACK])

    with pytest.raises(ValidationError) as failure:
        build_palette_assignment(pixels, opaque, 0, SEED, THREADS)

    assert failure.value.code == "VALIDATION_ERROR"
