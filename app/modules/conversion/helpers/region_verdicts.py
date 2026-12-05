"""The verdict of every region, shared by the classification and the area map.

The two capabilities that read the regions need the same three things: the
class of every region, the priority the detail policy gave it and the
variance behind the verdict. The work is done once, here, so the area map
publishes the class and the priority the classification publishes and the
project carries one classification and not two.
"""

from dataclasses import dataclass

from app.modules.conversion.helpers.classifier import (
    PRIORITY_NONE,
    RegionVerdict,
    assign_priorities,
    classify_measurements,
)
from app.modules.conversion.helpers.image_features import (
    ImageFeatures,
    Measurements,
    measure_region_scope,
)
from app.modules.conversion.helpers.segmentation import Segmentation

_NOT_AVAILABLE = "not_available"


@dataclass(frozen=True)
class RegionAssessment:
    """The verdict of one region and the priority it was given."""

    id: int
    kind: str
    priority: str
    local_variance: float
    rule: str
    measurements: Measurements


def resolve_detail_priority(requested: str) -> tuple[str, str | None, str | None]:
    """Return the effective priority, the state of the detection and its notice.

    The face and text detection is not available yet, so the branch that asks
    for it behaves as the automatic one and says so instead of degrading
    silently.
    """
    if requested == "none":
        return "none", None, None
    if requested == "faces_text":
        return (
            "auto",
            _NOT_AVAILABLE,
            (
                "Face and text detection is not available yet: the detail priority "
                "was resolved from the image class."
            ),
        )
    return "auto", None, None


def assess_regions(
    features: ImageFeatures,
    segmentation: Segmentation,
    image_kind: str,
    priority_mode: str,
) -> tuple[RegionAssessment, ...]:
    """Return the verdict of every region and the priority it was given.

    `image_kind` is the class the priority policy reads, and it has to be
    the effective one: the class the author forced wins over the class the
    heuristics measured, and the priority follows the class that counts.
    """
    measured = []
    for region in segmentation.regions:
        measurements = measure_region_scope(features, segmentation, region)
        measured.append((region, measurements, classify_measurements(measurements)))
    candidates = [
        RegionVerdict(
            id=region.id,
            area_px=region.area_px,
            kind=verdict.kind,
            local_variance=measurements.local_variance,
        )
        for region, measurements, verdict in measured
    ]
    if priority_mode == "none":
        priorities = [PRIORITY_NONE] * len(candidates)
    else:
        priorities = assign_priorities(candidates, image_kind)
    return tuple(
        RegionAssessment(
            id=region.id,
            kind=verdict.kind,
            priority=priority,
            local_variance=measurements.local_variance,
            rule=verdict.rule,
            measurements=measurements,
        )
        for (region, measurements, verdict), priority in zip(
            measured, priorities, strict=True
        )
    )


__all__ = ["RegionAssessment", "assess_regions", "resolve_detail_priority"]
