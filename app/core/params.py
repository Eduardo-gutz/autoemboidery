"""The conversion parameters and their boundary validation."""

import math
from dataclasses import dataclass, replace

from app.core.errors import ValidationError
from app.core.utils import parse_hex_color

DEFAULT_STITCH_BUDGET = 120000
DEFAULT_SEED = 20261105
DEFAULT_FABRIC = "cotton"
DEFAULT_DETAIL_PRIORITY = "auto"
PIXELS_PER_MILLIMETER = 10.0
MINIMUM_FINAL_DIMENSION_MM = 30.0
ASPECT_RATIO_TOLERANCE = 1e-9
MIN_COLORS = 2
MAX_COLORS = 20
ALLOWED_FABRICS = ("cotton", "terry", "acrylic")
ALLOWED_DETAIL_PRIORITIES = ("auto", "faces_text", "none")
ALLOWED_CLASSES = ("flat", "gradient", "line", "photo")


@dataclass
class Params:
    """The conversion parameters accepted by the library."""

    width_mm: float | None = None
    height_mm: float | None = None
    aspect_ratio: float | None = None
    max_colors: int | None = None
    stitch_budget: int = DEFAULT_STITCH_BUDGET
    remove_background: bool = True
    fabric: str = DEFAULT_FABRIC
    background_color: str | None = None
    detail_priority: str = DEFAULT_DETAIL_PRIORITY
    force_class: str | None = None
    seed: int = DEFAULT_SEED

    def validate(self, require_size: bool = True) -> "Params":
        """Return the accepted parameters, with the missing dimension derived.

        `require_size` guards only the check that demands a final dimension:
        the capabilities that read an image without promising a final size
        relax it, and every other rule of the contract still applies.
        """
        _check_field_types(self)
        _check_aspect_ratio(self.aspect_ratio)
        _check_max_colors(self.max_colors)
        _check_stitch_budget(self.stitch_budget)
        _check_seed(self.seed)
        _check_fabric(self.fabric)
        _check_background_color(self.background_color)
        _check_detail_priority(self.detail_priority)
        _check_force_class(self.force_class)
        width_mm = self.width_mm
        height_mm = self.height_mm
        if width_mm is not None:
            _check_minimum_dimension("width_mm", width_mm)
        if height_mm is not None:
            _check_minimum_dimension("height_mm", height_mm)
        if width_mm is None and height_mm is None and require_size:
            raise ValidationError(_missing_dimension_message(self.aspect_ratio))
        if (
            self.aspect_ratio is not None
            and width_mm is not None
            and height_mm is not None
            and abs(width_mm / height_mm - self.aspect_ratio) > ASPECT_RATIO_TOLERANCE
        ):
            implied = width_mm / height_mm
            raise ValidationError(
                f"Inconsistent final size: width_mm {width_mm} and height_mm {height_mm} "
                f"imply an aspect ratio of {implied:.4f}, but {self.aspect_ratio} was requested."
            )
        if self.aspect_ratio is not None:
            if height_mm is None and width_mm is not None:
                height_mm = width_mm / self.aspect_ratio
                _check_derived_dimension(
                    "height_mm",
                    height_mm,
                    f"width_mm {width_mm} and aspect_ratio {self.aspect_ratio}",
                )
            elif width_mm is None and height_mm is not None:
                width_mm = height_mm * self.aspect_ratio
                _check_derived_dimension(
                    "width_mm",
                    width_mm,
                    f"height_mm {height_mm} and aspect_ratio {self.aspect_ratio}",
                )
        return replace(self, width_mm=width_mm, height_mm=height_mm)


def _check_field_types(params: "Params") -> None:
    """Reject every field whose type does not match the parameter contract."""
    _check_number("width_mm", params.width_mm)
    _check_number("height_mm", params.height_mm)
    _check_number("aspect_ratio", params.aspect_ratio)
    _check_integer("max_colors", params.max_colors)
    _check_integer("stitch_budget", params.stitch_budget)
    _check_text("fabric", params.fabric)
    _check_text("detail_priority", params.detail_priority)
    _check_text("background_color", params.background_color)
    _check_text("force_class", params.force_class)
    _check_flag("remove_background", params.remove_background)


def _check_number(name: str, value: float | None) -> None:
    """Reject a numeric field that does not hold a finite number."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a number, got {type(value).__name__}.")
    if not math.isfinite(value):
        raise ValidationError(f"{name} must be a finite number, got {value}.")


def _check_integer(name: str, value: int | None) -> None:
    """Reject an integer field that does not hold an integer."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{name} must be an integer, got {type(value).__name__}.")


def _check_text(name: str, value: str | None) -> None:
    """Reject a text field that does not hold a string."""
    if value is None:
        return
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be a string, got {type(value).__name__}.")


def _check_flag(name: str, value: bool) -> None:
    """Reject a boolean field that does not hold a boolean."""
    if not isinstance(value, bool):
        raise ValidationError(f"{name} must be a boolean, got {type(value).__name__}.")


def _missing_dimension_message(aspect_ratio: float | None) -> str:
    if aspect_ratio is None:
        return (
            "At least one final dimension is required: provide width_mm or height_mm "
            "in millimeters."
        )
    return (
        "An aspect ratio alone does not define a scale: provide width_mm or height_mm "
        "in millimeters as well."
    )


def _check_aspect_ratio(aspect_ratio: float | None) -> None:
    if aspect_ratio is None:
        return
    if aspect_ratio <= 0:
        raise ValidationError(
            f"aspect_ratio must be greater than 0, got {aspect_ratio}."
        )


def _check_max_colors(max_colors: int | None) -> None:
    if max_colors is None:
        return
    if max_colors < MIN_COLORS or max_colors > MAX_COLORS:
        raise ValidationError(
            f"max_colors must be between {MIN_COLORS} and {MAX_COLORS}, got {max_colors}."
        )


def _check_stitch_budget(stitch_budget: int) -> None:
    if stitch_budget <= 0:
        raise ValidationError(
            f"stitch_budget must be greater than 0, got {stitch_budget}."
        )


def _check_seed(seed: int) -> None:
    """Reject a seed that is not a non-negative integer.

    The seed is the one the generator of numpy reads, and it rejects a
    negative value on its own with a raw ValueError that no caller of the
    library can catch as a contract failure, so the boundary rejects it
    first, with the public exception and the value that was rejected.
    """
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValidationError(f"seed must be an integer, got {type(seed).__name__}.")
    if seed < 0:
        raise ValidationError(f"seed must be greater than or equal to 0, got {seed}.")


def _check_fabric(fabric: str) -> None:
    if fabric not in ALLOWED_FABRICS:
        allowed = ", ".join(ALLOWED_FABRICS)
        raise ValidationError(
            f"Unknown fabric '{fabric}': only {allowed} are supported."
        )


def _check_background_color(background_color: str | None) -> None:
    if background_color is None:
        return
    try:
        parse_hex_color(background_color)
    except ValidationError as exc:
        raise ValidationError(f"Invalid background_color: {exc}") from exc


def _check_detail_priority(detail_priority: str) -> None:
    if detail_priority not in ALLOWED_DETAIL_PRIORITIES:
        allowed = ", ".join(ALLOWED_DETAIL_PRIORITIES)
        raise ValidationError(
            f"Unknown detail_priority '{detail_priority}': only {allowed} are supported."
        )


def _check_force_class(force_class: str | None) -> None:
    if force_class is None:
        return
    if force_class not in ALLOWED_CLASSES:
        allowed = ", ".join(ALLOWED_CLASSES)
        raise ValidationError(
            f"Unknown force_class '{force_class}': only {allowed} are supported."
        )


def _check_minimum_dimension(name: str, value: float) -> None:
    if value < MINIMUM_FINAL_DIMENSION_MM:
        raise ValidationError(
            f"{name} must be at least {MINIMUM_FINAL_DIMENSION_MM} mm, got {value}."
        )


def _check_derived_dimension(name: str, value: float, source: str) -> None:
    if value < MINIMUM_FINAL_DIMENSION_MM:
        raise ValidationError(
            f"The {name} derived from {source} is {value} mm, below the minimum of "
            f"{MINIMUM_FINAL_DIMENSION_MM} mm."
        )


__all__ = ["Params"]
