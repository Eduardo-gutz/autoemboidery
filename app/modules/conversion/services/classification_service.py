"""The classification of the image and of its regions.

The service reuses the validated input path of the inspection: the loading,
the format whitelist, the alpha composition, the parameter validation and the
two public exceptions are the same code, so the classification cannot drift
away from the contract the inspection publishes.
"""

from dataclasses import asdict
from pathlib import Path

from PIL import Image

from app.core.logger import get_logger
from app.core.params import Params
from app.modules.conversion.helpers.accepted_params import accepted_params
from app.modules.conversion.helpers.cap_resolution import (
    CapResolution,
    resolve_color_cap,
)
from app.modules.conversion.helpers.classification_thresholds import (
    DEFAULT_MAX_COLORS,
    DEFAULT_THRESHOLDS,
    TONAL_TREATMENT,
)
from app.modules.conversion.helpers.classifier import (
    default_max_colors,
    tonal_treatment,
)
from app.modules.conversion.helpers.image_features import Measurements
from app.modules.conversion.helpers.pixel_grid import read_pixels
from app.modules.conversion.helpers.region_verdicts import (
    RegionAssessment,
    assess_regions,
    resolve_detail_priority,
)
from app.modules.conversion.services.inspection_service import inspect_image

_DETECTED = "detected"
_FORCED = "forced"
_CLASS = "class"
_AUTHOR = "author"


async def classify_image(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict:
    """Classify an image and its regions, and report the readings behind it."""
    logger = get_logger(__name__)
    inspected = await inspect_image(image, params)
    accepted = accepted_params(inspected)
    pixels, opaque = read_pixels(inspected["composed_image"])
    resolution = resolve_color_cap(
        pixels,
        opaque,
        accepted.max_colors,
        accepted.seed,
        accepted.force_class,
    )
    effective_class = accepted.force_class or resolution.kind
    source = _FORCED if accepted.force_class is not None else _DETECTED
    cap_source = _AUTHOR if accepted.max_colors is not None else _CLASS
    warnings = list(inspected["warnings"])
    effective_priority, face_text_detection, notice = resolve_detail_priority(
        accepted.detail_priority
    )
    if notice is not None:
        warnings.append(notice)
        logger.warning("Face and text detection is not available", warning=notice)
    regions = _regions(
        resolution,
        accepted,
        effective_class,
        effective_priority,
        inspected["width"],
        inspected["height"],
    )
    logger.debug(
        "Classified the image",
        image=effective_class,
        detected_class=resolution.kind,
        rule=resolution.rule,
        region_count=len(regions),
        color_count=len(resolution.segmentation.centers),
        max_colors=resolution.cap,
        max_colors_source=cap_source,
    )
    return {
        "image": effective_class,
        "regions": regions,
        "image_class_source": source,
        "region_count": len(regions),
        "color_count": len(resolution.segmentation.centers),
        "max_colors": resolution.cap,
        "default_max_colors": default_max_colors(effective_class),
        "max_colors_source": cap_source,
        "tonal_treatment": tonal_treatment(effective_class),
        "detail_priority": {
            "requested": accepted.detail_priority,
            "effective": effective_priority,
            "face_text_detection": face_text_detection,
        },
        "evidence": _image_evidence(resolution),
        "warnings": warnings,
    }


def _regions(
    resolution: CapResolution,
    accepted: Params,
    effective_class: str,
    effective_priority: str,
    width: int,
    height: int,
) -> list[dict]:
    """Return the regions of the image with their verdict and their priority."""
    assessments = assess_regions(
        resolution.features,
        resolution.segmentation,
        effective_class,
        effective_priority,
    )
    scale = _scale(accepted, width, height)
    regions = []
    for region, assessment in zip(
        resolution.segmentation.regions, assessments, strict=True
    ):
        regions.append(
            {
                "id": region.id,
                "kind": assessment.kind,
                "area_px": region.area_px,
                "area_mm2": region.area_px * scale if scale is not None else None,
                "priority": assessment.priority,
                "evidence": _region_evidence(assessment.measurements, assessment),
            }
        )
    return regions


def _scale(accepted: Params, width: int, height: int) -> float | None:
    """Return the factor that turns the source pixels into square millimeters.

    The regions stay in the pixels of the source: the resampling to the work
    scale and the geometry in millimeters belong to the area map.
    """
    if accepted.width_mm is None or accepted.height_mm is None:
        return None
    return (accepted.width_mm / width) * (accepted.height_mm / height)


def _image_evidence(resolution: CapResolution) -> dict:
    """Return the readings, the thresholds and the trace behind the verdict."""
    return {
        "detected_class": resolution.kind,
        "rule": resolution.rule,
        "measurements": asdict(resolution.measurements),
        "thresholds": asdict(DEFAULT_THRESHOLDS),
        "resolution_trace": resolution.trace,
        "converged": resolution.converged,
        "max_colors_by_class": dict(DEFAULT_MAX_COLORS),
        "tonal_treatment_by_class": dict(TONAL_TREATMENT),
    }


def _region_evidence(measurements: Measurements, assessment: RegionAssessment) -> dict:
    """Return the readings, the thresholds and the rule behind a region."""
    return {
        "detected_class": assessment.kind,
        "rule": assessment.rule,
        "measurements": asdict(measurements),
        "thresholds": asdict(DEFAULT_THRESHOLDS),
    }


__all__ = ["classify_image"]
