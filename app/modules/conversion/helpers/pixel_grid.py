"""The pixel grid of an image and the mask of the pixels that hold a color.

The classification and the color map read the same grid of the same image, so
the unit lives here: a capability that read the pixels its own way would
measure a different image than the one the other capability published.
"""

import numpy as np
from PIL import Image

from app.modules.conversion.helpers.image_loader import check_bit_depth


def read_pixels(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Return the RGB grid of the image and the mask of the pixels that hold a color.

    The mode is normalized first: a palette image carries indices, a grayscale
    image carries a single channel and a CMYK image carries four, and none of
    them can be measured as it is. An image of more than 8 bits per channel
    is rejected: the normalization would clip its values in silence and the
    clipped values would be measured as if they were the original ones.
    """
    check_bit_depth(image)
    converted = image if image.mode == "RGBA" else image.convert("RGBA")
    array = np.asarray(converted)
    return np.ascontiguousarray(array[:, :, :3]), array[:, :, 3] > 0


__all__ = ["read_pixels"]
