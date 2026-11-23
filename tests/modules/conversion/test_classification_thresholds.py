"""The single tunable point of the classification capability.

Every number the classification heuristics compare against, and the two
consequence tables the class decides, live in one module: the battery of
physical validation calibrates them by editing that file alone.
"""

from dataclasses import FrozenInstanceError

import pytest

from app.modules.conversion.helpers.classification_thresholds import (
    DEFAULT_MAX_COLORS,
    DEFAULT_THRESHOLDS,
    MAX_RESOLUTION_ITERATIONS,
    MAX_SAMPLE_PIXELS,
    PROVISIONAL_MAX_COLORS,
    TONAL_TREATMENT,
)


def test_default_max_colors_maps_every_class_to_its_cap():
    assert DEFAULT_MAX_COLORS == {
        "flat": 8,
        "line": 8,
        "gradient": 15,
        "photo": 15,
    }


def test_tonal_treatment_maps_every_class_to_its_treatment():
    assert TONAL_TREATMENT == {
        "flat": "fill",
        "line": "running",
        "gradient": "tonal",
        "photo": "tonal",
    }


def test_default_thresholds_are_frozen():
    with pytest.raises(FrozenInstanceError):
        DEFAULT_THRESHOLDS.min_dominant_share = 0.5


def test_default_thresholds_pin_the_measurement_boundaries():
    thresholds = DEFAULT_THRESHOLDS

    assert thresholds.min_dominant_share == 0.02
    assert thresholds.edge_magnitude_threshold == 64.0
    assert thresholds.occupancy_grid_bits == 4
    assert thresholds.local_window == 3


def test_default_thresholds_pin_the_rule_boundaries():
    thresholds = DEFAULT_THRESHOLDS

    assert thresholds.line_max_dominant_colors == 4
    assert thresholds.line_min_edge_density == 0.20
    assert thresholds.line_max_content_ratio == 0.60
    assert thresholds.line_max_fill_ratio == 0.35
    assert thresholds.photo_min_color_occupancy == 0.05
    assert thresholds.photo_min_local_variance == 120.0
    assert thresholds.gradient_min_intermediate_ratio == 0.15
    assert thresholds.flat_max_dominant_colors == 8


def test_max_sample_pixels_bounds_the_clustering_sample():
    assert MAX_SAMPLE_PIXELS == 50000


def test_provisional_max_colors_opens_the_resolution_loop():
    assert PROVISIONAL_MAX_COLORS == 15


def test_max_resolution_iterations_bounds_the_resolution_loop():
    assert MAX_RESOLUTION_ITERATIONS == 3
