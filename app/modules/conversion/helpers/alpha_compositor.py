"""Resolution of the transparency of the image against the requested background."""

from PIL import Image

from app.core.utils import parse_hex_color
from app.modules.conversion.helpers.image_loader import image_has_alpha


def compose_alpha(
    image: Image.Image,
    background_color: str | None = None,
    remove_background: bool = True,
) -> Image.Image:
    """Return the image with its transparency resolved against the background."""
    if not image_has_alpha(image):
        return image
    if not remove_background or background_color is None:
        return image
    red, green, blue = parse_hex_color(background_color)
    background = Image.new("RGBA", image.size, (red, green, blue, 255))
    return Image.alpha_composite(background, image.convert("RGBA")).convert("RGB")


__all__ = ["compose_alpha"]
