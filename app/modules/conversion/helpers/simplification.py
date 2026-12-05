"""The notice the color map and the area map share about a simplified palette.

The two capabilities publish the same palette and therefore the same state
of the simplification. The reading lives here so both say the same thing
about the same palette, instead of each keeping its own copy of the rule.
"""

from app.modules.conversion.helpers.color_thresholds import DEFAULT_COLOR_THRESHOLDS

STRONG_SIMPLIFICATION_CODE = "STRONG_SIMPLIFICATION"


def is_strongly_simplified(detected: int, assigned: int) -> bool:
    """Return True when the palette collapsed on fewer threads than it should."""
    ratio = DEFAULT_COLOR_THRESHOLDS.strong_simplification_ratio
    return assigned < detected * ratio


def simplification_notice(detected: int, assigned: int) -> str:
    """Return the notice that tells the report the palette was simplified."""
    threads = "thread" if assigned == 1 else "threads"
    return (
        f"Strong simplification of the color palette: {assigned} distinct {threads} "
        f"for {detected} detected colors."
    )


__all__ = [
    "STRONG_SIMPLIFICATION_CODE",
    "is_strongly_simplified",
    "simplification_notice",
]
