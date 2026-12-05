"""The thresholds the area map measures the areas against.

The two numbers are the hypotheses the brief carries: a shape narrower than
0.8 mm and an area smaller than 3 mm2 are the ones the vectorization of a
later capability has to look at. They live in this one file and nowhere
else, so the battery of physical validation calibrates them by editing it
alone.

The values shipped here are initial hypotheses, not calibrated constants.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class AreaThresholds:
    """The boundaries the area map compares its measures against.

    `min_width_mm` is the narrowest width a shape may have and still be
    sewable, and `min_area_mm2` the smallest area it may have. Both are
    expressed in millimeters on the final size.
    """

    min_width_mm: float = 0.8
    min_area_mm2: float = 3.0


DEFAULT_AREA_THRESHOLDS = AreaThresholds()

__all__ = ["DEFAULT_AREA_THRESHOLDS", "AreaThresholds"]
