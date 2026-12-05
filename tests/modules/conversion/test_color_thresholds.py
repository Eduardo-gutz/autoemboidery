"""The single tunable point of the color map capability.

Every number the color map compares against, and every fixed datum the thread
tables are checked against, live in one module: the calibration of the
palette happens by editing that file alone.
"""

import re
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.modules.conversion.helpers.color_thresholds import (
    DEFAULT_COLOR_THRESHOLDS,
    EXPECTED_THREADS_PER_PROFILE,
    REFERENCE_COLORS,
    REFERENCE_RANGE_SOURCE,
    REQUIRED_FAMILIES,
    THREADS_DIRECTORY_ENV_VAR,
    ColorThresholds,
)

CONVERSION_PACKAGE = (
    Path(__file__).resolve().parents[3] / "app" / "modules" / "conversion"
)
THRESHOLDS_MODULE = "color_thresholds.py"
CAPABILITY_NUMBERS = (r"\b0\.5\b", r"\b20\.0\b", r"\b0\.01\b")


def test_default_color_thresholds_carry_the_tolerance_of_the_weights():
    assert DEFAULT_COLOR_THRESHOLDS.weight_tolerance == 0.01


def test_default_color_thresholds_carry_the_ratio_of_the_strong_simplification():
    assert DEFAULT_COLOR_THRESHOLDS.strong_simplification_ratio == 0.5


def test_default_color_thresholds_carry_the_limit_of_the_reference_distance():
    assert DEFAULT_COLOR_THRESHOLDS.reference_delta_e_limit == 20.0


def test_default_color_thresholds_are_frozen():
    with pytest.raises(FrozenInstanceError):
        DEFAULT_COLOR_THRESHOLDS.weight_tolerance = 0.5


def test_a_color_thresholds_instance_carries_the_shipped_values():
    thresholds = ColorThresholds()

    assert thresholds.weight_tolerance == 0.01
    assert thresholds.strong_simplification_ratio == 0.5
    assert thresholds.reference_delta_e_limit == 20.0


def test_reference_colors_carry_the_eight_fixed_values():
    assert REFERENCE_COLORS == {
        "white": "#FFFFFF",
        "black": "#000000",
        "red": "#C8102E",
        "yellow": "#FFDF00",
        "green": "#00A14B",
        "teal": "#00AEEF",
        "blue": "#0F4C81",
        "magenta": "#E4007F",
    }


def test_required_families_cover_the_achromatics_and_the_nine_chromatic_families():
    assert REQUIRED_FAMILIES == (
        "white",
        "black",
        "grey",
        "red",
        "orange",
        "yellow",
        "green",
        "teal",
        "blue",
        "violet",
        "magenta",
        "brown",
    )


def test_expected_thread_count_per_profile_is_forty_four():
    assert EXPECTED_THREADS_PER_PROFILE == 44


def test_reference_range_source_marks_the_range_as_reference_material():
    assert REFERENCE_RANGE_SOURCE == "reference_range"


def test_threads_directory_environment_variable_is_the_override():
    assert THREADS_DIRECTORY_ENV_VAR == "AUTOEMBROIDERY_THREADS_DIR"


def test_the_numbers_of_the_capability_live_only_in_the_thresholds_module():
    outside = []
    for pattern in CAPABILITY_NUMBERS:
        for path in sorted(CONVERSION_PACKAGE.rglob("*.py")):
            for number, line in enumerate(path.read_text().splitlines(), start=1):
                if re.search(pattern, line) and path.name != THRESHOLDS_MODULE:
                    outside.append(f"{path.name}:{number}: {line.strip()}")

    assert outside == []
