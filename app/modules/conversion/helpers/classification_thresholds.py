"""The thresholds and the consequences the classification heuristics read.

This module is the single tunable point of the capability: every number a
heuristic compares against, the two consequence tables the class decides and the
bounds of the resolution loop live here, so the battery of physical validation
calibrates them by editing this file alone.

`flat_max_dominant_colors` is the one number no rule compares against: it is a
bound the returned result honours when the class decides the cap. The grouping
a flat verdict carries is made with the cap of the flat class, and the bound and
that cap ship the same number, so the grouping never holds more clusters than
the bound. An explicit `Params.max_colors` overrides the bound, because the
author's cap wins over the class. The calibration of the battery tunes it as the
bound of the flat grouping, not as a criterion of the cascade.

The values shipped here are initial hypotheses, not calibrated constants.
"""

from dataclasses import dataclass

from app.modules.conversion.helpers.quantization import (
    ASSIGNMENT_CHUNK_PIXELS,
    MAX_SAMPLE_PIXELS,
)

PROVISIONAL_MAX_COLORS = 15
MAX_RESOLUTION_ITERATIONS = 3


@dataclass(frozen=True)
class ClassificationThresholds:
    """The boundaries the classification heuristics compare their readings against.

    `min_dominant_share` is the share of the pixels a color cluster must hold
    to be read as a dominant color. `intermediate_ratio` is the share of the
    pixels a cell of the color cube must hold to be read as a color mode:
    the pixels of the occupied cells below it are the intermediate ones, the
    ones that lie between the modes instead of on them.
    """

    min_dominant_share: float = 0.02
    edge_magnitude_threshold: float = 64.0
    occupancy_grid_bits: int = 4
    local_window: int = 3
    intermediate_ratio: float = 0.02
    line_max_dominant_colors: int = 4
    line_min_edge_density: float = 0.20
    line_max_content_ratio: float = 0.60
    line_max_fill_ratio: float = 0.35
    photo_min_color_occupancy: float = 0.05
    photo_min_local_variance: float = 120.0
    gradient_min_intermediate_ratio: float = 0.15
    flat_max_dominant_colors: int = 8


DEFAULT_THRESHOLDS = ClassificationThresholds()

DEFAULT_MAX_COLORS = {
    "flat": 8,
    "line": 8,
    "gradient": 15,
    "photo": 15,
}

TONAL_TREATMENT = {
    "flat": "fill",
    "line": "running",
    "gradient": "tonal",
    "photo": "tonal",
}


__all__ = [
    "ASSIGNMENT_CHUNK_PIXELS",
    "DEFAULT_MAX_COLORS",
    "DEFAULT_THRESHOLDS",
    "MAX_RESOLUTION_ITERATIONS",
    "MAX_SAMPLE_PIXELS",
    "PROVISIONAL_MAX_COLORS",
    "TONAL_TREATMENT",
    "ClassificationThresholds",
]
