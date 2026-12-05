"""The assignment of a color to the thread that stands closest to it."""

import numpy as np
import pytest

from app.core.errors import ValidationError
from app.core.utils import parse_hex_color
from app.modules.conversion.helpers.color_space import delta_e76, srgb_to_lab
from app.modules.conversion.helpers.thread_matcher import nearest_thread
from app.modules.conversion.helpers.thread_table import Thread

THREADS = (
    Thread(
        code="AAA-001",
        name="White",
        hex_srgb="#FFFFFF",
        family="white",
        max_stitch_length_mm=4.0,
    ),
    Thread(
        code="BBB-002",
        name="Red",
        hex_srgb="#C8102E",
        family="red",
        max_stitch_length_mm=4.0,
    ),
    Thread(
        code="CCC-003",
        name="Blue",
        hex_srgb="#0F4C81",
        family="blue",
        max_stitch_length_mm=4.0,
    ),
)


def _lab(hex_srgb: str) -> np.ndarray:
    return srgb_to_lab(np.array([parse_hex_color(hex_srgb)]))[0]


def _distances(color_lab: np.ndarray, threads: tuple[Thread, ...]) -> np.ndarray:
    table = srgb_to_lab(
        np.array([parse_hex_color(thread.hex_srgb) for thread in threads])
    )
    return delta_e76(color_lab, table)


def test_nearest_thread_returns_the_thread_of_the_smallest_distance():
    color = _lab("#E4007F")

    thread, _ = nearest_thread(color, THREADS)

    distances = _distances(color, THREADS)
    assert thread.code == THREADS[int(np.argmin(distances))].code


def test_nearest_thread_leaves_no_other_thread_closer():
    color = _lab("#00A14B")

    _, distance = nearest_thread(color, THREADS)

    assert all(distance <= float(other) for other in _distances(color, THREADS))


def test_nearest_thread_returns_the_distance_of_the_thread_it_returns():
    color = _lab("#C8102E")

    thread, distance = nearest_thread(color, THREADS)

    index = [candidate.code for candidate in THREADS].index(thread.code)
    assert distance == pytest.approx(float(_distances(color, THREADS)[index]))


def test_nearest_thread_breaks_an_exact_tie_by_the_code():
    tied = (
        Thread(
            code="ZZZ-009",
            name="Tie",
            hex_srgb="#808080",
            family="grey",
            max_stitch_length_mm=4.0,
        ),
        Thread(
            code="AAA-001",
            name="Tie",
            hex_srgb="#808080",
            family="grey",
            max_stitch_length_mm=4.0,
        ),
    )

    thread, _ = nearest_thread(_lab("#808080"), tied)

    assert thread.code == "AAA-001"


def test_nearest_thread_returns_the_only_thread_of_a_table_of_one():
    only = (THREADS[0],)

    thread, _ = nearest_thread(_lab("#C8102E"), only)

    assert thread.code == "AAA-001"


def test_nearest_thread_rejects_an_empty_table():
    with pytest.raises(ValidationError) as failure:
        nearest_thread(_lab("#C8102E"), ())

    assert failure.value.code == "VALIDATION_ERROR"
