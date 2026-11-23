"""The verdict the measurements decide and the consequences the class carries.

The cascade is ordered: the first rule that matches wins, and the verdict
names the rule that fired so a misclassification can be read against the
readings that produced it. The class also carries the three consequences the
pipeline derives from it: the default color cap, the tonal treatment and the
policy that privileges the subject.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.modules.conversion.helpers.classification_thresholds import (
    DEFAULT_MAX_COLORS,
    DEFAULT_THRESHOLDS,
    TONAL_TREATMENT,
    ClassificationThresholds,
)
from app.modules.conversion.helpers.image_features import Measurements

FLAT = "flat"
LINE = "line"
GRADIENT = "gradient"
PHOTO = "photo"

PRIORITY_SUBJECT = "subject"
PRIORITY_NONE = "none"


@dataclass(frozen=True)
class Verdict:
    """The class of a scope and the rule that produced it."""

    kind: str
    rule: str


@dataclass(frozen=True)
class RegionVerdict:
    """The verdict of a region and the readings the subject selection reads."""

    id: int
    area_px: int
    kind: str
    local_variance: float


def classify_measurements(
    measurements: Measurements,
    thresholds: ClassificationThresholds = DEFAULT_THRESHOLDS,
) -> Verdict:
    """Return the class of the readings and the rule that produced it.

    The line rule reads the share the drawing fills: the content ratio at the
    image scope and the fill ratio at the region scope.
    """
    if _is_line(measurements, thresholds):
        return Verdict(LINE, LINE)
    if _is_photo(measurements, thresholds):
        return Verdict(PHOTO, PHOTO)
    if measurements.intermediate_ratio >= thresholds.gradient_min_intermediate_ratio:
        return Verdict(GRADIENT, GRADIENT)
    return Verdict(FLAT, FLAT)


def default_max_colors(kind: str) -> int:
    """Return the color cap the class decides."""
    return DEFAULT_MAX_COLORS[kind]


def tonal_treatment(kind: str) -> str:
    """Return the tonal treatment the class decides."""
    return TONAL_TREATMENT[kind]


def select_subject(regions: Sequence[RegionVerdict], image_kind: str) -> int | None:
    """Return the identifier of the region that carries the subject.

    The photo policy privileges the region with the highest local variance,
    because the detail of a photo is what the variance reads. Every other
    class privileges the largest region of that class, and the largest region
    of the image when no region carries the class.
    """
    if not regions:
        return None
    if image_kind == PHOTO:
        return max(regions, key=lambda region: (region.local_variance, -region.id)).id
    matching = [region for region in regions if region.kind == image_kind]
    candidates = matching or list(regions)
    return max(candidates, key=lambda region: (region.area_px, -region.id)).id


def assign_priorities(regions: Sequence[RegionVerdict], image_kind: str) -> list[str]:
    """Return the priority of every region, in the order the regions came in."""
    subject = select_subject(regions, image_kind)
    return [
        PRIORITY_SUBJECT if region.id == subject else PRIORITY_NONE
        for region in regions
    ]


def _is_line(measurements: Measurements, thresholds: ClassificationThresholds) -> bool:
    """Return True when the readings match the signature of a line drawing."""
    if measurements.dominant_colors > thresholds.line_max_dominant_colors:
        return False
    if measurements.edge_density < thresholds.line_min_edge_density:
        return False
    if measurements.fill_ratio is not None:
        return measurements.fill_ratio <= thresholds.line_max_fill_ratio
    if measurements.content_ratio is None:
        return False
    return measurements.content_ratio <= thresholds.line_max_content_ratio


def _is_photo(measurements: Measurements, thresholds: ClassificationThresholds) -> bool:
    """Return True when the readings match the signature of a photograph."""
    if measurements.color_occupancy < thresholds.photo_min_color_occupancy:
        return False
    return measurements.local_variance >= thresholds.photo_min_local_variance


__all__ = [
    "FLAT",
    "GRADIENT",
    "LINE",
    "PHOTO",
    "PRIORITY_NONE",
    "PRIORITY_SUBJECT",
    "RegionVerdict",
    "Verdict",
    "assign_priorities",
    "classify_measurements",
    "default_max_colors",
    "select_subject",
    "tonal_treatment",
]
