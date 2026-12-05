"""The coverage rule the three shipped thread tables must satisfy.

The tables are the author's material and they are not versioned, so these
tests are what tells the author that the tables they edited still cover the
gamut the capability promises.
"""

import numpy as np
import pytest

from app.core.utils import parse_hex_color
from app.modules.conversion.helpers.color_space import delta_e76, srgb_to_lab
from app.modules.conversion.helpers.color_thresholds import (
    DEFAULT_COLOR_THRESHOLDS,
    EXPECTED_THREADS_PER_PROFILE,
    REFERENCE_COLORS,
    REQUIRED_FAMILIES,
)
from app.modules.conversion.helpers.thread_table import Thread, load_thread_table

PROFILES = ("cotton", "terry", "acrylic")
PROFILE_MAX_STITCH_LENGTH = {"cotton": 4.0, "terry": 3.0, "acrylic": 4.0}
PASTEL_PRONE_FAMILIES = ("red", "orange", "yellow", "green", "magenta", "violet")


def _threads_lab(threads: tuple[Thread, ...]) -> np.ndarray:
    return srgb_to_lab(
        np.array([parse_hex_color(thread.hex_srgb) for thread in threads])
    )


def _light_tone(threads: tuple[Thread, ...], family: str) -> Thread:
    candidates = [
        thread
        for thread in threads
        if thread.family == family and thread.name.startswith("Light ")
    ]
    assert len(candidates) == 1
    return candidates[0]


def _lightness(hex_srgb: str) -> float:
    return float(srgb_to_lab(np.array([parse_hex_color(hex_srgb)]))[0][0])


@pytest.mark.parametrize("profile", PROFILES)
def test_the_table_of_a_profile_holds_forty_four_rows(profile):
    threads = load_thread_table(profile)

    assert len(threads) == EXPECTED_THREADS_PER_PROFILE


@pytest.mark.parametrize("profile", PROFILES)
def test_the_codes_of_the_table_of_a_profile_are_unique(profile):
    threads = load_thread_table(profile)

    assert len({thread.code for thread in threads}) == len(threads)


@pytest.mark.parametrize("profile", PROFILES)
def test_the_table_of_a_profile_holds_the_achromatic_families(profile):
    families = {thread.family for thread in load_thread_table(profile)}

    assert {"white", "black", "grey"} <= families


@pytest.mark.parametrize("profile", PROFILES)
def test_the_table_of_a_profile_holds_every_required_family(profile):
    families = {thread.family for thread in load_thread_table(profile)}

    assert set(REQUIRED_FAMILIES) <= families


@pytest.mark.parametrize("profile", PROFILES)
def test_the_nearest_thread_of_a_profile_is_within_the_limit_of_every_reference_color(
    profile,
):
    threads = load_thread_table(profile)
    table = _threads_lab(threads)

    distances = []
    for reference in REFERENCE_COLORS.values():
        lab = srgb_to_lab(np.array([parse_hex_color(reference)]))[0]
        distances.append(float(np.min(delta_e76(lab, table))))

    assert max(distances) <= DEFAULT_COLOR_THRESHOLDS.reference_delta_e_limit


@pytest.mark.parametrize("profile", PROFILES)
def test_every_row_of_a_profile_carries_the_maximum_stitch_length_of_the_profile(
    profile,
):
    threads = load_thread_table(profile)

    assert {thread.max_stitch_length_mm for thread in threads} == {
        PROFILE_MAX_STITCH_LENGTH[profile]
    }


@pytest.mark.parametrize("family", PASTEL_PRONE_FAMILIES)
def test_the_light_tone_of_the_terry_table_is_deeper_than_the_cotton_one(family):
    cotton = _light_tone(load_thread_table("cotton"), family)
    terry = _light_tone(load_thread_table("terry"), family)

    assert _lightness(terry.hex_srgb) < _lightness(cotton.hex_srgb)
