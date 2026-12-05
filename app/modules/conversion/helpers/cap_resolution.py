"""The resolution of the color cap, shared by the classification and the color map.

The class of the image decides the color cap and the cap decides the grouping
the class is measured on, so the resolution clusters, measures and re-clusters
until the two agree. The capabilities that need a cap read it here, so the
project carries one rule for the cap and not two.
"""

from dataclasses import dataclass

import numpy as np

from app.modules.conversion.helpers.classification_thresholds import (
    MAX_RESOLUTION_ITERATIONS,
    PROVISIONAL_MAX_COLORS,
)
from app.modules.conversion.helpers.classifier import (
    Verdict,
    classify_measurements,
    default_max_colors,
)
from app.modules.conversion.helpers.image_features import (
    ImageFeatures,
    Measurements,
    compute_image_features,
    measure_image_scope,
)
from app.modules.conversion.helpers.segmentation import Segmentation, segment_image

AUTHOR = "author"
CLASS = "class"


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


@dataclass(frozen=True)
class CapResolution:
    """The cap the resolution settled on and the readings behind it."""

    kind: str
    rule: str
    cap: int
    resolved_cap: int
    cap_source: str
    segmentation: Segmentation
    features: ImageFeatures
    measurements: Measurements
    trace: list[dict]
    converged: bool


def resolve_color_cap(
    pixels: np.ndarray,
    opaque: np.ndarray,
    max_colors: int | None,
    seed: int,
    force_class: str | None,
) -> CapResolution:
    """Resolve the color cap of the image and the grouping it was resolved on.

    `max_colors` is the cap the author indicated, or `None` when the author
    indicated none and the class of the image decides it. `force_class` is the
    class the author forced, or `None` when the class was measured.
    """
    trace, last = _resolution(pixels, opaque, max_colors, seed, force_class)
    return CapResolution(
        kind=last.verdict.kind,
        rule=last.verdict.rule,
        cap=last.cap,
        resolved_cap=last.resolved,
        cap_source=AUTHOR if max_colors is not None else CLASS,
        segmentation=last.segmentation,
        features=last.features,
        measurements=last.measurements,
        trace=trace,
        converged=last.converged,
    )


def _resolution(
    pixels: np.ndarray,
    opaque: np.ndarray,
    max_colors: int | None,
    seed: int,
    force_class: str | None,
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
    cap = _opening_cap(max_colors)
    passes: list[_Pass] = []
    for _ in range(MAX_RESOLUTION_ITERATIONS):
        current = _measure(cap, pixels, opaque, max_colors, seed, force_class)
        passes.append(current)
        if current.converged:
            break
        cap = current.resolved
    last = passes[-1]
    if not last.converged:
        materialised = _measure(
            last.resolved, pixels, opaque, max_colors, seed, force_class
        )
        passes.append(materialised)
        last = materialised
    return _trace(passes), last


def _opening_cap(max_colors: int | None) -> int:
    """Return the cap the resolution opens with."""
    if max_colors is not None:
        return max_colors
    return PROVISIONAL_MAX_COLORS


def _measure(
    cap: int,
    pixels: np.ndarray,
    opaque: np.ndarray,
    max_colors: int | None,
    seed: int,
    force_class: str | None,
) -> _Pass:
    """Return the pass of the resolution that clusters with the given cap."""
    segmentation = segment_image(pixels, opaque, cap, seed)
    features = compute_image_features(pixels, opaque, segmentation)
    measurements = measure_image_scope(features, segmentation)
    verdict = classify_measurements(measurements)
    effective_class = force_class or verdict.kind
    resolved = (
        max_colors if max_colors is not None else default_max_colors(effective_class)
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


__all__ = [
    "AUTHOR",
    "CLASS",
    "CapResolution",
    "resolve_color_cap",
]
