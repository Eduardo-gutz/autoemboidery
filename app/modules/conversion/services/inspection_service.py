"""Inspection of the image that enters the conversion pipeline."""

from dataclasses import asdict
from pathlib import Path

import numpy as np
import structlog
from PIL import Image

from app.core.errors import UnsupportedImageError, ValidationError
from app.core.logger import get_logger
from app.core.params import PIXELS_PER_MILLIMETER, Params
from app.modules.conversion.helpers.alpha_compositor import compose_alpha
from app.modules.conversion.helpers.image_loader import image_has_alpha, load_image


async def inspect_image(
    image: str | Path | Image.Image,
    params: Params | None = None,
    *,
    require_final_size: bool = True,
) -> dict:
    """Inspect an image and report its properties, the accepted params and warnings.

    `require_final_size` relaxes only the demand of a final dimension in the
    parameters, for the capabilities that read an image without promising a
    final size. Every other rule of the parameter contract still applies and
    the rejection keeps its log record, its code and its message.
    """
    logger = get_logger(__name__)
    accepted = _accept_params(params, logger, require_final_size)
    loaded = _load_image(image, logger)
    width, height = loaded.size
    logger.debug("Inspected an image", width=width, height=height, mode=loaded.mode)
    warnings = _resolution_warnings(loaded, accepted, logger)
    composed = compose_alpha(
        loaded,
        background_color=accepted.background_color if accepted is not None else None,
        remove_background=accepted.remove_background if accepted is not None else True,
    )
    warnings += _colorless_warnings(composed, logger)
    return {
        "width": width,
        "height": height,
        "mode": loaded.mode,
        "has_alpha": image_has_alpha(loaded),
        "params": asdict(accepted) if accepted is not None else None,
        "warnings": warnings,
        "composed_image": composed,
    }


def _accept_params(
    params: Params | None,
    logger: structlog.stdlib.BoundLogger,
    require_final_size: bool = True,
) -> Params | None:
    """Validate the requested parameters and return the accepted values."""
    if params is None:
        return None
    try:
        if not isinstance(params, Params):
            raise ValidationError(
                f"params must be a Params instance, got {type(params).__name__}."
            )
        return params.validate(require_size=require_final_size)
    except ValidationError as exc:
        logger.error(
            "Rejected the conversion parameters",
            code=exc.code,
            reason=str(exc),
        )
        raise


def _resolution_warnings(
    image: Image.Image, accepted: Params | None, logger: structlog.stdlib.BoundLogger
) -> list[str]:
    """Warn about the axes whose source resolution falls below the work scale."""
    if accepted is None:
        return []
    warnings: list[str] = []
    width_mm = accepted.width_mm
    if width_mm is not None:
        warning = _axis_warning("width", image.width, width_mm)
        if warning is not None:
            warnings.append(warning)
    height_mm = accepted.height_mm
    if height_mm is not None:
        warning = _axis_warning("height", image.height, height_mm)
        if warning is not None:
            warnings.append(warning)
    for warning in warnings:
        logger.warning("Low resolution detected", warning=warning)
    return warnings


def _colorless_warnings(
    image: Image.Image, logger: structlog.stdlib.BoundLogger
) -> list[str]:
    """Warn about an image that carries no pixel with a color.

    The warning is a signal and not an error: an image without a single
    opaque pixel is a valid input, and the capabilities answer it with an
    empty result. It is evaluated on the composed image, the one the
    capabilities measure, and not on the source: a transparent background
    resolved against a background color leaves the image with colors.
    """
    if _holds_an_opaque_pixel(image):
        return []
    warning = (
        "The composed image holds no opaque pixel: the image carries no color "
        "and nothing can be measured on it."
    )
    logger.warning("The image carries no color", warning=warning)
    return [warning]


def _holds_an_opaque_pixel(image: Image.Image) -> bool:
    """Tell whether the image holds at least one pixel that carries a color."""
    if not image_has_alpha(image):
        return True
    alpha = np.asarray(image.convert("RGBA"))[:, :, 3]
    return bool((alpha > 0).any())


def _axis_warning(axis: str, source_px: int, final_mm: float) -> str | None:
    """Return the warning of an axis below the work scale, or None when it suffices."""
    effective = source_px / final_mm
    if effective >= PIXELS_PER_MILLIMETER:
        return None
    # The effective resolution is printed unrounded: a rounded value could reach
    # the work scale and make the warning contradict itself.
    return (
        f"Low resolution on the {axis} axis: {source_px} px over {final_mm} mm "
        f"is {effective} px/mm, below the required "
        f"{PIXELS_PER_MILLIMETER:.0f} px/mm."
    )


def _load_image(
    image: str | Path | Image.Image, logger: structlog.stdlib.BoundLogger
) -> Image.Image:
    """Load the image, reporting the rejection through the structured logger."""
    try:
        return load_image(image)
    except UnsupportedImageError as exc:
        logger.error(
            "Rejected the image input",
            code=exc.code,
            reason=str(exc),
        )
        raise


__all__ = ["inspect_image"]
