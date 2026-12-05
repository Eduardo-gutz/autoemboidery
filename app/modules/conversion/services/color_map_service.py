"""The color map of the conversion: the colors of the image and their threads.

The service reuses the validated input path of the inspection, resolves the
color cap with the rule of the classification and assigns every color to the
thread of the fabric profile that stands closest to it.
"""

from pathlib import Path

from PIL import Image

from app.core.logger import get_logger
from app.core.params import Params
from app.modules.conversion.helpers.accepted_params import accepted_params
from app.modules.conversion.helpers.cap_resolution import resolve_color_cap
from app.modules.conversion.helpers.color_thresholds import REFERENCE_RANGE_SOURCE
from app.modules.conversion.helpers.palette import PaletteEntry, build_palette
from app.modules.conversion.helpers.pixel_grid import read_pixels
from app.modules.conversion.helpers.simplification import (
    STRONG_SIMPLIFICATION_CODE,
    is_strongly_simplified,
    simplification_notice,
)
from app.modules.conversion.helpers.thread_table import load_thread_table
from app.modules.conversion.services.inspection_service import inspect_image


async def color_map(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict:
    """Return the colors of the image and the thread that stands for each one."""
    logger = get_logger(__name__)
    inspected = await inspect_image(image, params, require_final_size=False)
    accepted = accepted_params(inspected)
    threads = load_thread_table(accepted.fabric)
    pixels, opaque = read_pixels(inspected["composed_image"])
    resolution = resolve_color_cap(
        pixels,
        opaque,
        accepted.max_colors,
        accepted.seed,
        accepted.force_class,
    )
    effective_cap = min(resolution.cap, len(threads))
    entries = build_palette(pixels, opaque, effective_cap, accepted.seed, threads)
    colors = [_color(entry) for entry in entries]
    assigned = len({entry.thread.code for entry in entries})
    strong = is_strongly_simplified(len(entries), assigned)
    warnings = list(inspected["warnings"])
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
        "Mapped the colors of the image",
        fabric=accepted.fabric,
        detected_color_count=len(entries),
        assigned_thread_count=assigned,
        max_colors=effective_cap,
        max_colors_source=resolution.cap_source,
    )
    return {
        "colors": colors,
        "fabric": accepted.fabric,
        "max_colors": effective_cap,
        "max_colors_source": resolution.cap_source,
        "max_colors_limited_by_table": effective_cap < resolution.cap,
        "available_thread_count": len(threads),
        "detected_color_count": len(entries),
        "assigned_thread_count": assigned,
        "strong_simplification": strong,
        "thread_range_source": REFERENCE_RANGE_SOURCE,
        "warnings": warnings,
    }


def _color(entry: PaletteEntry) -> dict:
    """Return the published block of one color of the palette."""
    thread = entry.thread
    return {
        "color": entry.color,
        "hex": entry.hex,
        "weight": entry.weight,
        "thread": {
            "code": thread.code,
            "name": thread.name,
            "hex_srgb": thread.hex_srgb,
            "family": thread.family,
            "max_stitch_length_mm": thread.max_stitch_length_mm,
        },
    }


__all__ = ["STRONG_SIMPLIFICATION_CODE", "color_map"]
