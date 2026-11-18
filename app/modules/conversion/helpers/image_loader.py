"""Opening the image sources accepted by the conversion module."""

import os
from pathlib import Path

from PIL import Image

from app.core.errors import UnsupportedImageError

SUPPORTED_FORMATS = ("PNG", "JPEG", "WEBP", "BMP")
_READ_FAILURES = (OSError, SyntaxError, ValueError, Image.DecompressionBombError)


def load_image(source: str | Path | Image.Image) -> Image.Image:
    """Return the loaded image for the given path or already-open image."""
    if isinstance(source, Image.Image):
        _load_open_image(source)
        _check_supported_format(source)
        return source
    if not isinstance(source, (str, os.PathLike)):
        raise UnsupportedImageError(
            f"Unsupported image source of type '{type(source).__name__}': expected a "
            "filesystem path or an already-open PIL image."
        )
    path = Path(source)
    image: Image.Image | None = None
    try:
        image = Image.open(path)
        image.load()
    except _READ_FAILURES as exc:
        if image is not None:
            image.close()
        raise UnsupportedImageError(f"Cannot read image file '{path}': {exc}") from exc
    _check_supported_format(image)
    return image


def _load_open_image(image: Image.Image) -> None:
    """Decode an already-open image, mapping the decode failures to the public error."""
    try:
        image.load()
    except _READ_FAILURES as exc:
        raise UnsupportedImageError(f"Cannot read the provided image: {exc}") from exc


def _check_supported_format(image: Image.Image) -> None:
    """Reject the images whose format the library does not support."""
    image_format = image.format
    if image_format is None:
        return
    if image_format not in SUPPORTED_FORMATS:
        supported = ", ".join(SUPPORTED_FORMATS)
        raise UnsupportedImageError(
            f"Unsupported image format '{image_format}': only {supported} images are supported."
        )


def image_has_alpha(image: Image.Image) -> bool:
    """Tell whether the image carries transparency, as an alpha band or as palette info."""
    return "A" in image.getbands() or image.info.get("transparency") is not None


__all__ = ["image_has_alpha", "load_image"]
