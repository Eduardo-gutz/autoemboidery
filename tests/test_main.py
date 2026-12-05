"""The composition module re-exports the public surface of the library."""

from app import inspect_image, main


def test_main_exposes_the_public_surface():
    assert set(main.__all__) == {
        "Params",
        "UnsupportedImageError",
        "ValidationError",
        "area_map",
        "classify_image",
        "color_map",
        "inspect_image",
    }


def test_main_exposes_the_same_inspect_image_as_the_package():
    assert main.inspect_image is inspect_image
