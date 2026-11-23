"""Composition root of the library; it wires the modules and is not executable."""

from app import (
    Params,
    UnsupportedImageError,
    ValidationError,
    classify_image,
    inspect_image,
)

__all__ = [
    "Params",
    "UnsupportedImageError",
    "ValidationError",
    "classify_image",
    "inspect_image",
]
