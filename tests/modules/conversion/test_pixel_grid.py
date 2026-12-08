"""The pixel grid of an image and the mask of the pixels that hold a color."""

import pytest
from PIL import Image

from app.core.errors import UnsupportedImageError
from app.modules.conversion.helpers.pixel_grid import read_pixels


def test_the_pixel_grid_rejects_an_image_of_more_than_eight_bits_per_channel():
    # The loader rejects the high precision modes, and the grid rejects them
    # again for the caller that hands over an image it loaded on its own.
    image = Image.new("I;16", (32, 32), 40000)

    with pytest.raises(UnsupportedImageError) as failure:
        read_pixels(image)

    assert failure.value.code == "UNSUPPORTED_IMAGE"
