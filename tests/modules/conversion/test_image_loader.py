"""The loader of the image sources the conversion module accepts."""

from PIL import Image

from app.modules.conversion.helpers.image_loader import load_image


def test_the_loader_returns_the_image_itself_when_it_carries_no_orientation():
    # Pillow copies the whole raster to transpose nothing, and the copy of
    # a raster of four megapixels costs more memory than the measurement.
    image = Image.new("RGB", (8, 8))

    assert load_image(image) is image


def test_the_loader_applies_the_orientation_the_image_carries():
    image = Image.new("RGB", (60, 30))
    exif = image.getexif()
    exif[0x0112] = 6
    image.info["exif"] = exif.tobytes()

    loaded = load_image(image)

    assert loaded.size == (30, 60)
