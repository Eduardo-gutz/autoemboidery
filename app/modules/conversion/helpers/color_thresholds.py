"""The thresholds and the fixed data the color map reads.

This module is the single place the numbers of the capability live: every
bound a rule compares against, the bound the weights of the palette are held
to, and every fixed datum the thread tables are checked against. The rules
of the capability are therefore in one file, and every number in it says
what it bounds.

The reference colors are the constants the coverage rule of the tables is
checked with. The brief names the eight families but not their values, so
fixing them here is what turns "cover the gamut" into a checkable rule.
"""

from dataclasses import dataclass

REFERENCE_COLORS = {
    "white": "#FFFFFF",
    "black": "#000000",
    "red": "#C8102E",
    "yellow": "#FFDF00",
    "green": "#00A14B",
    "teal": "#00AEEF",
    "blue": "#0F4C81",
    "magenta": "#E4007F",
}

REQUIRED_FAMILIES = (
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

EXPECTED_THREADS_PER_PROFILE = 44
REFERENCE_RANGE_SOURCE = "reference_range"
THREADS_DIRECTORY_ENV_VAR = "AUTOEMBROIDERY_THREADS_DIR"


@dataclass(frozen=True)
class ColorThresholds:
    """The boundaries the color map compares its readings against.

    `weight_tolerance` is the absolute bound the shares of the pixels are
    held to. The weights are exact by construction (the count of a cluster
    over the number of opaque pixels), so the bound forgives the drift of
    the summation and nothing else; it is not a knob that reshapes the
    palette. `strong_simplification_ratio` is the share of the detected colors
    that may fall on a single thread before the palette is reported as
    strongly simplified. `reference_delta_e_limit` is the distance a thread of
    the table may hold from a reference color before the gamut of the table
    is not covered.
    """

    weight_tolerance: float = 0.01
    strong_simplification_ratio: float = 0.5
    reference_delta_e_limit: float = 20.0


DEFAULT_COLOR_THRESHOLDS = ColorThresholds()


__all__ = [
    "DEFAULT_COLOR_THRESHOLDS",
    "EXPECTED_THREADS_PER_PROFILE",
    "REFERENCE_COLORS",
    "REFERENCE_RANGE_SOURCE",
    "REQUIRED_FAMILIES",
    "THREADS_DIRECTORY_ENV_VAR",
    "ColorThresholds",
]
