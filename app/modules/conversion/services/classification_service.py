"""The classification of the image and of its regions.

The service reuses the validated input path of the inspection: the loading,
the format whitelist, the alpha composition, the parameter validation and the
two public exceptions are the same code, so the classification cannot drift
away from the contract the inspection publishes.
"""

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.logger import get_logger
from app.core.params import Params
from app.modules.conversion.helpers.classification_thresholds import (
    DEFAULT_MAX_COLORS,
    DEFAULT_THRESHOLDS,
    MAX_RESOLUTION_ITERATIONS,
    PROVISIONAL_MAX_COLORS,
    TONAL_TREATMENT,
)
from app.modules.conversion.helpers.classifier import (
    RegionVerdict,
    Verdict,
    assign_priorities,
    classify_measurements,
    default_max_colors,
    tonal_treatment,
)
from app.modules.conversion.helpers.image_features import (
    ImageFeatures,
    Measurements,
    compute_image_features,
    measure_image_scope,
    measure_region_scope,
)
from app.modules.conversion.helpers.segmentation import Segmentation, segment_image
from app.modules.conversion.services.inspection_service import inspect_image

_DETECTED = "detected"
_FORCED = "forced"
_CLASS = "class"
_AUTHOR = "author"
_NOT_AVAILABLE = "not_available"


@dataclass(frozen=True)
class _Pass:
    """One pass of the resolution loop and what it measured."""

    cap: int
    segmentation: Segmentation
    features: ImageFeatures
    measurements: Measurements
    verdict: Verdict
    resolved: int

    @property
    def converged(self) -> bool:
        """Return True when the class the pass measured demands the cap it used."""
        return self.resolved == self.cap


async def classify_image(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict:
    """Classify an image and its regions, and report the readings behind it."""
    logger = get_logger(__name__)
    inspected = await inspect_image(image, params)
    accepted = _accepted_params(inspected)
    pixels, opaque = _read_pixels(inspected["composed_image"])
    trace, last = _resolution(pixels, opaque, accepted)
    effective_class = accepted.force_class or last.verdict.kind
    source = _FORCED if accepted.force_class is not None else _DETECTED
    cap_source = _AUTHOR if accepted.max_colors is not None else _CLASS
    warnings = list(inspected["warnings"])
    effective_priority, face_text_detection, notice = _detail_priority(
        accepted.detail_priority
    )
    if notice is not None:
        warnings.append(notice)
        logger.warning("Face and text detection is not available", warning=notice)
    regions = _regions(
        last,
        accepted,
        effective_class,
        effective_priority,
        inspected["width"],
        inspected["height"],
    )
    logger.debug(
        "Classified the image",
        image=effective_class,
        detected_class=last.verdict.kind,
        rule=last.verdict.rule,
        region_count=len(regions),
        color_count=len(last.segmentation.centers),
        max_colors=last.cap,
        max_colors_source=cap_source,
    )
    return {
        "image": effective_class,
        "regions": regions,
        "image_class_source": source,
        "region_count": len(regions),
        "color_count": len(last.segmentation.centers),
        "max_colors": last.cap,
        "default_max_colors": default_max_colors(effective_class),
        "max_colors_source": cap_source,
        "tonal_treatment": tonal_treatment(effective_class),
        "detail_priority": {
            "requested": accepted.detail_priority,
            "effective": effective_priority,
            "face_text_detection": face_text_detection,
        },
        "evidence": _image_evidence(last, trace),
        "warnings": warnings,
    }


def _accepted_params(inspected: dict) -> Params:
    """Return the accepted parameters of the inspection."""
    accepted = inspected["params"]
    if accepted is None:
        return Params()
    return Params(**accepted)


def _read_pixels(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Return the RGB grid of the image and the mask of the pixels that hold a color.

    The mode is normalised first: a palette image carries indices, a grayscale
    image carries a single channel and a CMYK image carries four, and none of
    them can be measured as it is.
    """
    converted = image if image.mode == "RGBA" else image.convert("RGBA")
    array = np.asarray(converted)
    return np.ascontiguousarray(array[:, :, :3]), array[:, :, 3] > 0


def _resolution(
    pixels: np.ndarray, opaque: np.ndarray, accepted: Params
) -> tuple[list[dict], _Pass]:
    """Return the trace of the resolution loop and the pass it returns.

    The class decides the color cap and the cap decides the clustering the
    class is measured on, so the loop clusters, measures and re-clusters until
    the two agree. The bound keeps the loop finite.

    Every pass after the first clusters with the cap the previous pass
    resolved, so the re-clustering the agreement needs is counted inside the
    bound of the rounds. When the bound is reached without an agreement the
    class flipped between two caps and the resolution has no fixed point: one
    final clustering is materialised at the cap the resolution had settled on,
    and that grouping is the one the result carries.
    """
    cap = _opening_cap(accepted)
    passes: list[_Pass] = []
    for _ in range(MAX_RESOLUTION_ITERATIONS):
        current = _measure(cap, pixels, opaque, accepted)
        passes.append(current)
        if current.converged:
            break
        cap = current.resolved
    last = passes[-1]
    if not last.converged:
        materialised = _measure(last.resolved, pixels, opaque, accepted)
        passes.append(materialised)
        last = materialised
    return _trace(passes), last


def _opening_cap(accepted: Params) -> int:
    """Return the cap the resolution opens with."""
    if accepted.max_colors is not None:
        return accepted.max_colors
    return PROVISIONAL_MAX_COLORS


def _measure(
    cap: int, pixels: np.ndarray, opaque: np.ndarray, accepted: Params
) -> _Pass:
    """Return the pass of the resolution that clusters with the given cap."""
    segmentation = segment_image(pixels, opaque, cap, accepted.seed)
    features = compute_image_features(pixels, opaque, segmentation)
    measurements = measure_image_scope(features, segmentation)
    verdict = classify_measurements(measurements)
    effective_class = accepted.force_class or verdict.kind
    resolved = (
        accepted.max_colors
        if accepted.max_colors is not None
        else default_max_colors(effective_class)
    )
    return _Pass(cap, segmentation, features, measurements, verdict, resolved)


def _trace(passes: list[_Pass]) -> list[dict]:
    """Return the trace of the passes of the resolution.

    Every pass reports the cap it clustered with, the class it measured, the
    rule that fired and the cap it resolved to. The cap a pass reports as
    resolved is the cap its own class asks for, so every entry stands on its
    own and the last entry cannot contradict the flag that says whether the
    resolution settled.
    """
    trace: list[dict] = []
    for index, pass_ in enumerate(passes):
        trace.append(
            {
                "pass": index + 1,
                "max_colors": pass_.cap,
                "detected_class": pass_.verdict.kind,
                "rule": pass_.verdict.rule,
                "resolved_max_colors": pass_.resolved,
                "converged": pass_.converged,
            }
        )
    return trace


def _detail_priority(requested: str) -> tuple[str, str | None, str | None]:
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


def _regions(
    last: _Pass,
    accepted: Params,
    effective_class: str,
    effective_priority: str,
    width: int,
    height: int,
) -> list[dict]:
    """Return the regions of the image with their verdict and their priority."""
    measured = []
    for region in last.segmentation.regions:
        measurements = measure_region_scope(last.features, last.segmentation, region)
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
    if effective_priority == "none":
        priorities = ["none"] * len(candidates)
    else:
        priorities = assign_priorities(candidates, effective_class)
    scale = _scale(accepted, width, height)
    regions = []
    for (region, measurements, verdict), priority in zip(
        measured, priorities, strict=True
    ):
        regions.append(
            {
                "id": region.id,
                "kind": verdict.kind,
                "area_px": region.area_px,
                "area_mm2": region.area_px * scale if scale is not None else None,
                "priority": priority,
                "evidence": _region_evidence(measurements, verdict),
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


def _image_evidence(last: _Pass, trace: list[dict]) -> dict:
    """Return the readings, the thresholds and the trace behind the verdict."""
    return {
        "detected_class": last.verdict.kind,
        "rule": last.verdict.rule,
        "measurements": asdict(last.measurements),
        "thresholds": asdict(DEFAULT_THRESHOLDS),
        "resolution_trace": trace,
        "converged": last.converged,
        "max_colors_by_class": dict(DEFAULT_MAX_COLORS),
        "tonal_treatment_by_class": dict(TONAL_TREATMENT),
    }


def _region_evidence(measurements: Measurements, verdict: Verdict) -> dict:
    """Return the readings, the thresholds and the rule behind a region."""
    return {
        "detected_class": verdict.kind,
        "rule": verdict.rule,
        "measurements": asdict(measurements),
        "thresholds": asdict(DEFAULT_THRESHOLDS),
    }


__all__ = ["classify_image"]
