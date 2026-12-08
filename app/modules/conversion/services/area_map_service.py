"""The area map: the areas of the image, their thread and their geometry.

The service reuses the validated input path of the inspection, the single
resolution of the color cap and the single segmentation of the
classification. The class and the priority of every region come from the
helper the classification itself uses, so the area map publishes the verdict
of the classification and never a second one.
"""

import math
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import structlog
from PIL import Image

from app.core.errors import ValidationError
from app.core.logger import get_logger
from app.core.params import Params
from app.modules.conversion.helpers.accepted_params import accepted_params
from app.modules.conversion.helpers.area_geometry import (
    WorkScale,
    inscribed_width_lower_bound_mm,
    inscribed_width_px,
    perimeters_mm,
    resample_components,
    work_grid_size,
)
from app.modules.conversion.helpers.area_thresholds import DEFAULT_AREA_THRESHOLDS
from app.modules.conversion.helpers.cap_resolution import resolve_color_cap
from app.modules.conversion.helpers.palette import (
    PaletteEntry,
    build_palette_assignment,
)
from app.modules.conversion.helpers.pixel_grid import read_pixels
from app.modules.conversion.helpers.region_verdicts import (
    RegionAssessment,
    assess_regions,
    resolve_detail_priority,
)
from app.modules.conversion.helpers.segmentation import Region, Segmentation
from app.modules.conversion.helpers.simplification import (
    STRONG_SIMPLIFICATION_CODE,
    is_strongly_simplified,
    simplification_notice,
)
from app.modules.conversion.helpers.thread_table import Thread, load_thread_table
from app.modules.conversion.services.inspection_service import inspect_image

CROP_MARGIN_WORK_PIXELS = 2
# The region map holds one identifier of 32 bits for every pixel of the work
# grid. The capacity check covers that map and not the whole pipeline, whose
# peak is dominated by the published areas and by the objects of the regions.
REGION_MAP_ITEM_BYTES = 4


@dataclass(frozen=True)
class Geometry:
    """The measures of the areas, read on the work grid of the final size."""

    scale: float
    work_scale: WorkScale
    perimeters: np.ndarray
    widths: np.ndarray


async def area_map(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict:
    """Return the areas of the image with their thread, their class and their geometry."""
    logger = get_logger(__name__)
    inspected = await inspect_image(image, params, require_final_size=False)
    accepted = accepted_params(inspected)
    threads = load_thread_table(accepted.fabric)
    _check_work_grid_capacity(accepted, inspected["width"], inspected["height"], logger)
    pixels, opaque = read_pixels(inspected["composed_image"])
    resolution = resolve_color_cap(
        pixels,
        opaque,
        accepted.max_colors,
        accepted.seed,
        accepted.force_class,
    )
    effective_class = accepted.force_class or resolution.kind
    effective_cap = min(resolution.cap, len(threads))
    entries, assignment = build_palette_assignment(
        pixels, opaque, effective_cap, accepted.seed, threads
    )
    effective_priority, _face_text_detection, notice = resolve_detail_priority(
        accepted.detail_priority
    )
    warnings = list(inspected["warnings"])
    if notice is not None:
        warnings.append(notice)
        logger.warning("Face and text detection is not available", warning=notice)
    assessments = assess_regions(
        resolution.features,
        resolution.segmentation,
        effective_class,
        effective_priority,
    )
    regions = resolution.segmentation.regions
    votes = _palette_votes(
        resolution.segmentation.components,
        opaque,
        assignment,
        len(entries),
        len(regions),
    )
    try:
        geometry = _geometry(
            resolution.segmentation,
            accepted,
            inspected["width"],
            inspected["height"],
        )
    except ValidationError as exc:
        logger.error(
            "Rejected the area map request",
            code=exc.code,
            reason=str(exc),
        )
        raise
    areas = [
        _area(region, assessment, entries[votes[region.id]], geometry)
        for region, assessment in zip(regions, assessments, strict=True)
    ]
    assigned = len({entry.thread.code for entry in entries})
    strong = is_strongly_simplified(len(entries), assigned)
    if strong:
        warnings.append(simplification_notice(len(entries), assigned))
        logger.warning(
            "Strong simplification of the color palette",
            code=STRONG_SIMPLIFICATION_CODE,
            detected_color_count=len(entries),
            assigned_thread_count=assigned,
            max_colors=effective_cap,
        )
    logger.debug(
        "Mapped the areas of the image",
        fabric=accepted.fabric,
        area_count=len(areas),
        distinct_thread_count=len({area["thread"]["code"] for area in areas}),
        max_colors=effective_cap,
        max_colors_source=resolution.cap_source,
    )
    return {
        "areas": areas,
        "area_count": len(areas),
        "distinct_thread_count": len({area["thread"]["code"] for area in areas}),
        "fabric": accepted.fabric,
        "max_colors": effective_cap,
        "max_colors_source": resolution.cap_source,
        "max_colors_limited_by_table": effective_cap < resolution.cap,
        "strong_simplification": strong,
        "warnings": warnings,
    }


def _palette_votes(
    components: np.ndarray,
    opaque: np.ndarray,
    assignment: np.ndarray,
    entry_count: int,
    region_count: int,
) -> np.ndarray:
    """Return the palette entry every region votes for.

    The vote is the entry that covers the majority of the pixels of the
    region, and the tie goes to the entry that comes first in the published
    palette, which is ordered by descending weight. The count is one pass
    per palette entry over the pixels of the image, never one pass per
    region, so its cost does not grow with the number of pixels an area
    holds.
    """
    region_of_pixel = components.ravel()[opaque.ravel()]
    best_count = np.zeros(region_count + 1, dtype=np.int64)
    best_entry = np.full(region_count + 1, -1, dtype=np.int32)
    for entry in range(entry_count):
        counts = np.bincount(
            region_of_pixel[assignment == entry], minlength=region_count + 1
        )
        better = counts > best_count
        best_count = np.where(better, counts, best_count)
        best_entry = np.where(better, entry, best_entry)
    return best_entry


def _geometry(
    segmentation: Segmentation,
    accepted: Params,
    source_width: int,
    source_height: int,
) -> Geometry | None:
    """Return the measures of the areas, or None when there is no final size.

    The perimeters are counted in one pass over the work grid and the widths
    are read on the crop of each region, so the extra work is proportional
    to the number of areas and to their geometry, and never a measurement of
    the whole image per area.
    """
    if accepted.width_mm is None or accepted.height_mm is None:
        return None
    work_width, work_height = work_grid_size(
        accepted.width_mm, accepted.height_mm, source_width, source_height
    )
    work_scale = WorkScale.of_final_size(
        accepted.width_mm, accepted.height_mm, work_width, work_height
    )
    components = _work_grid(segmentation.components, work_width, work_height, accepted)
    regions = segmentation.regions
    return Geometry(
        scale=(accepted.width_mm / source_width) * (accepted.height_mm / source_height),
        work_scale=work_scale,
        perimeters=perimeters_mm(components, len(regions), work_scale),
        widths=_widths(
            components,
            regions,
            source_width,
            source_height,
            work_width,
            work_height,
            work_scale,
        ),
    )


def _work_grid(
    components: np.ndarray, work_width: int, work_height: int, accepted: Params
) -> np.ndarray:
    """Return the region map of the source resampled onto the work grid.

    The grid is reserved before it is filled. The size of the final design
    belongs to the frame and not to the library, so no request is rejected
    for being large; a request is rejected when the grid it needs does not
    fit in the memory of the machine, which is a fact of the machine and not
    a limit of the product. The rejection travels through the public
    exception of the library, because a raw MemoryError would escape the
    contract and an allocation the operating system cannot satisfy would
    kill the process that asked for it.
    """
    try:
        return resample_components(components, work_width, work_height)
    except (MemoryError, ValueError) as exc:
        raise ValidationError(
            _work_grid_message(
                accepted,
                work_width,
                work_height,
                "the machine ran out of memory while it was reserved",
            )
        ) from exc


def _check_work_grid_capacity(
    accepted: Params,
    source_width: int,
    source_height: int,
    logger: structlog.stdlib.BoundLogger,
) -> None:
    """Reject a request whose work grid does not fit in the memory of the machine.

    The size of the grid depends only on the final size and on the size of
    the source, so the request can be refused before the image is read and
    segmented. The rejection of an impossible request is the cheap and
    actionable answer, and the work that follows it would be spent in vain.
    """
    if accepted.width_mm is None or accepted.height_mm is None:
        return
    work_width, work_height = work_grid_size(
        accepted.width_mm, accepted.height_mm, source_width, source_height
    )
    capacity = _memory_capacity_bytes()
    required = work_width * work_height * REGION_MAP_ITEM_BYTES
    if capacity is None or required <= capacity:
        return
    error = ValidationError(
        _work_grid_message(
            accepted,
            work_width,
            work_height,
            "the memory of this machine cannot hold it",
        )
    )
    logger.error(
        "Rejected the area map request",
        code=error.code,
        reason=str(error),
    )
    raise error


def _memory_capacity_bytes() -> int | None:
    """Return the memory the machine has, or None when it cannot be read."""
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError):
        return None


def _work_grid_message(
    accepted: Params, work_width: int, work_height: int, reason: str
) -> str:
    """Return the message of a rejected work grid."""
    return (
        f"The final size of {accepted.width_mm} x {accepted.height_mm} mm needs a "
        f"work grid of {work_width} x {work_height} pixels, and {reason}."
    )


def _widths(
    components: np.ndarray,
    regions: tuple[Region, ...],
    source_width: int,
    source_height: int,
    work_width: int,
    work_height: int,
    work_scale: WorkScale,
) -> np.ndarray:
    """Return the maximum inscribed width of every region, in millimeters.

    The crop of a region is its box on the work grid, expanded by two work
    pixels so the region is complete inside it, and the distance transform
    is measured on the crop alone. The box of the source is scaled onto the
    work grid, so the crop never cuts the region. The width is a distance
    that belongs to no axis, so it is measured with the millimeters a work
    pixel is worth for a distance.
    """
    scale_x = work_width / source_width
    scale_y = work_height / source_height
    widths = np.zeros(len(regions) + 1, dtype=np.float64)
    for region in regions:
        left, top, right, bottom = region.bbox
        crop_left = max(0, math.floor(left * scale_x) - CROP_MARGIN_WORK_PIXELS)
        crop_top = max(0, math.floor(top * scale_y) - CROP_MARGIN_WORK_PIXELS)
        crop_right = min(
            work_width, math.ceil(right * scale_x) + CROP_MARGIN_WORK_PIXELS
        )
        crop_bottom = min(
            work_height, math.ceil(bottom * scale_y) + CROP_MARGIN_WORK_PIXELS
        )
        mask = components[crop_top:crop_bottom, crop_left:crop_right] == region.id
        widths[region.id] = inscribed_width_px(mask) * work_scale.mm_per_px
    return widths


def _area(
    region: Region,
    assessment: RegionAssessment,
    entry: PaletteEntry,
    geometry: Geometry | None,
) -> dict:
    """Return the published block of one area."""
    area_mm2 = None
    perimeter_mm = None
    width_mm = None
    notices: list[dict] = []
    if geometry is not None:
        area_mm2 = region.area_px * geometry.scale
        perimeter_mm = float(geometry.perimeters[region.id])
        width_mm = float(geometry.widths[region.id])
        notices = _notices(area_mm2, width_mm, geometry.work_scale)
    return {
        "id": region.id,
        "area_px": region.area_px,
        "area_mm2": area_mm2,
        "bbox": region.bbox,
        "perimeter_mm": perimeter_mm,
        "width_mm": width_mm,
        "thread": _thread(entry.thread),
        "palette_color": entry.color,
        "palette_hex": entry.hex,
        "kind": assessment.kind,
        "priority": assessment.priority,
        "detail_notices": notices,
    }


def _notices(
    area_mm2: float | None, width_mm: float | None, scale: WorkScale
) -> list[dict]:
    """Return the flags an area carries, with the measure that triggered them.

    The flag is a signal and not a decision: the block names no action, no
    treatment and no outcome, because the rules of the detail belong to a
    later capability.

    The width is compared on its lower bound, because the measure of the
    width over-measures a shape whose inscribed width is an odd number of
    work pixels, and the flag has to reach the shapes that fall below the
    threshold even when the published measure reaches it.
    """
    notices = []
    if area_mm2 is not None and area_mm2 < DEFAULT_AREA_THRESHOLDS.min_area_mm2:
        notices.append(
            {
                "rule": "below_min_area",
                "measure": area_mm2,
                "threshold": DEFAULT_AREA_THRESHOLDS.min_area_mm2,
                "unit": "mm2",
            }
        )
    if width_mm is not None:
        lower_bound = inscribed_width_lower_bound_mm(width_mm, scale)
        if lower_bound < DEFAULT_AREA_THRESHOLDS.min_width_mm:
            notices.append(
                {
                    "rule": "below_min_width",
                    "measure": lower_bound,
                    "threshold": DEFAULT_AREA_THRESHOLDS.min_width_mm,
                    "unit": "mm",
                }
            )
    return notices


def _thread(thread: Thread) -> dict:
    """Return the published block of the thread of an area."""
    return {
        "code": thread.code,
        "name": thread.name,
        "hex_srgb": thread.hex_srgb,
        "family": thread.family,
        "max_stitch_length_mm": thread.max_stitch_length_mm,
    }


__all__ = ["area_map"]
