"""The CIELAB (D65) space and the metric the palette is measured in."""

import numpy as np
import pytest

from app.modules.conversion.helpers.color_space import (
    delta_e76,
    lab_to_srgb,
    srgb_to_lab,
)

WHITE = (255.0, 255.0, 255.0)
BLACK = (0.0, 0.0, 0.0)
RED = (255.0, 0.0, 0.0)


def test_srgb_to_lab_maps_white_to_the_luminance_of_unity():
    lab = srgb_to_lab(np.array([WHITE]))

    assert lab[0][0] == pytest.approx(100.0, abs=0.01)
    assert lab[0][1] == pytest.approx(0.0, abs=0.01)
    assert lab[0][2] == pytest.approx(0.0, abs=0.01)


def test_srgb_to_lab_maps_black_to_zero_luminance():
    lab = srgb_to_lab(np.array([BLACK]))

    assert lab[0][0] == pytest.approx(0.0, abs=0.01)


def test_srgb_to_lab_maps_pure_red_to_the_published_cielab_values():
    lab = srgb_to_lab(np.array([RED]))

    assert lab[0][0] == pytest.approx(53.24, abs=0.05)
    assert lab[0][1] == pytest.approx(80.09, abs=0.05)
    assert lab[0][2] == pytest.approx(67.20, abs=0.05)


def test_lab_to_srgb_returns_the_color_of_a_lab_value():
    srgb = lab_to_srgb(srgb_to_lab(np.array([RED])))

    assert srgb[0][0] == pytest.approx(255.0, abs=1.0)
    assert srgb[0][1] == pytest.approx(0.0, abs=1.0)
    assert srgb[0][2] == pytest.approx(0.0, abs=1.0)


def test_the_round_trip_of_a_seeded_set_of_colors_returns_every_channel():
    generator = np.random.default_rng(20261105)
    pixels = generator.integers(0, 256, (256, 3)).astype(np.float64)

    restored = lab_to_srgb(srgb_to_lab(pixels))

    assert np.all(np.abs(restored - pixels) <= 1.0)


def test_delta_e76_of_a_color_with_itself_is_zero():
    distance = delta_e76(
        np.array([53.24, 80.09, 67.20]), np.array([53.24, 80.09, 67.20])
    )

    assert distance == 0.0


def test_delta_e76_measures_the_distance_between_white_and_black():
    white = srgb_to_lab(np.array([WHITE]))[0]
    black = srgb_to_lab(np.array([BLACK]))[0]

    distance = delta_e76(white, black)

    assert distance == pytest.approx(100.0, abs=0.01)


def test_delta_e76_measures_a_color_against_a_table_of_colors():
    table = np.array([[100.0, 0.0, 0.0], [0.0, 0.0, 0.0]])

    distances = delta_e76(np.array([50.0, 0.0, 0.0]), table)

    assert distances == pytest.approx([50.0, 50.0], abs=0.01)
