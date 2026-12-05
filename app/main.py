"""Composition root of the library; it wires the modules and is not executable."""

from app import (
    Params,
    UnsupportedImageError,
    ValidationError,
    area_map,
    classify_image,
    color_map,
    inspect_image,
)

__all__ = [
    "Params",
    "UnsupportedImageError",
    "ValidationError",
    "area_map",
    "classify_image",
    "color_map",
    "inspect_image",
]
