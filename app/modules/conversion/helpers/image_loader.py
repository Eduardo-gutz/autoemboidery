"""Opening the image sources accepted by the conversion module."""

import os
from pathlib import Path

from PIL import Image, ImageOps

from app.core.errors import UnsupportedImageError

SUPPORTED_FORMATS = ("PNG", "JPEG", "WEBP", "BMP")
MAXIMUM_BITS_PER_CHANNEL = 8
_HIGH_DEPTH_MODES = ("I", "F")
_READ_FAILURES = (OSError, SyntaxError, ValueError, Image.DecompressionBombError)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_HEADER_BYTES = 26
_ORIENTATION_TAG = 0x0112


def load_image(source: str | Path | Image.Image) -> Image.Image:
    """Return the loaded image for the given path or already-open image.

    The orientation the camera stored is applied before anything reads the
    image, so the library measures the image as it is seen and not as it was
    stored: a photo that carries the orientation tag is measured on its
    visible axes. The tag is applied to both kinds of source, the path and
    the already-open image.
    """
    if isinstance(source, Image.Image):
        _load_open_image(source)
        _check_supported_format(source)
        check_bit_depth(source)
        return _apply_orientation(source)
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
    check_bit_depth(image)
    _check_png_bit_depth(path, image)
    return _apply_orientation(image)


def _load_open_image(image: Image.Image) -> None:
    """Decode an already-open image, mapping the decode failures to the public error."""
    try:
        image.load()
    except _READ_FAILURES as exc:
        raise UnsupportedImageError(f"Cannot read the provided image: {exc}") from exc


def _apply_orientation(image: Image.Image) -> Image.Image:
    """Return the image with the orientation the camera stored applied.

    An image that carries no orientation tag is returned as it is: Pillow
    copies the whole raster to transpose nothing, and the copy of a raster
    of four megapixels costs more memory than the measurement that follows.
    """
    if image.getexif().get(_ORIENTATION_TAG) is None:
        return image
    return ImageOps.exif_transpose(image)


def _check_png_bit_depth(path: Path, image: Image.Image) -> None:
    """Reject a PNG that carries more bits per channel than the library measures.

    Pillow reports a PNG of sixteen bits per channel as an image of eight
    bits and clips the samples in silence, so the mode of the image does not
    tell that the values were truncated before the library ever saw them.
    The header of the file does tell it, and the header is read before the
    raster is measured.
    """
    if image.format != "PNG":
        return
    depth = _png_bit_depth(path)
    if depth is None or depth <= MAXIMUM_BITS_PER_CHANNEL:
        return
    raise UnsupportedImageError(
        f"Unsupported PNG bit depth '{depth}': the library measures "
        f"{MAXIMUM_BITS_PER_CHANNEL} bits per channel."
    )


def _png_bit_depth(path: Path) -> int | None:
    """Return the bit depth the header of the PNG declares, or None when it cannot be read."""
    try:
        with path.open("rb") as handle:
            header = handle.read(_PNG_HEADER_BYTES)
    except OSError:
        return None
    if len(header) < _PNG_HEADER_BYTES or header[:8] != _PNG_SIGNATURE:
        return None
    return header[24]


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


def check_bit_depth(image: Image.Image) -> None:
    """Reject an image whose channels carry more bits than the library measures.

    The library measures 8 bits per channel: an image of a higher precision
    is clipped to 8 bits by the conversion to RGBA, in silence, and the
    clipped values would be measured as if they were the original ones.
    The rejection names the mode, so the caller knows what to convert
    before it hands the image over.
    """
    if image.mode.startswith(_HIGH_DEPTH_MODES):
        raise UnsupportedImageError(
            f"Unsupported image mode '{image.mode}': the library measures "
            f"{MAXIMUM_BITS_PER_CHANNEL} bits per channel."
        )


__all__ = ["check_bit_depth", "image_has_alpha", "load_image"]
