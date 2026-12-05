"""Public API of the autoembroidery library."""

from app.core.errors import UnsupportedImageError, ValidationError
from app.core.params import Params
from app.modules.conversion import (
    classify_image,
    color_map,
    inspect_image,
)

__all__ = [
    "Params",
    "UnsupportedImageError",
    "ValidationError",
    "classify_image",
    "color_map",
    "inspect_image",
]
