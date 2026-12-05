"""The pixel grid of an image and the mask of the pixels that hold a color.

The classification and the color map read the same grid of the same image, so
the unit lives here: a capability that read the pixels its own way would
measure a different image than the one the other capability published.
"""

import numpy as np
from PIL import Image


def read_pixels(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Return the RGB grid of the image and the mask of the pixels that hold a color.

    The mode is normalized first: a palette image carries indices, a grayscale
    image carries a single channel and a CMYK image carries four, and none of
    them can be measured as it is.
    """
    converted = image if image.mode == "RGBA" else image.convert("RGBA")
    array = np.asarray(converted)
    return np.ascontiguousarray(array[:, :, :3]), array[:, :, 3] > 0


__all__ = ["read_pixels"]
