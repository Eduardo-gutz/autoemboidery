"""Behaviour of the input inspection capability."""

from pathlib import Path

import pytest
from PIL import Image

from app import Params, UnsupportedImageError, ValidationError, inspect_image
from app.modules.conversion import inspect_image as module_inspect_image


def _properties(result: dict) -> tuple[int, int, str, bool]:
    """The image properties of an inspection result."""
    return (result["width"], result["height"], result["mode"], result["has_alpha"])


async def test_inspect_image_returns_properties_for_png_file(png_file: Path):
    result = await inspect_image(str(png_file))

    assert _properties(result) == (64, 32, "RGB", False)


async def test_inspect_image_result_carries_all_documented_keys(png_file: Path):
    result = await inspect_image(str(png_file))

    assert set(result) == {
        "width",
        "height",
        "mode",
        "has_alpha",
        "params",
        "warnings",
        "composed_image",
    }


def test_public_api_exposes_inspect_image():
    assert inspect_image is module_inspect_image


async def test_inspect_image_accepts_in_memory_image():
    image = Image.new("RGB", (10, 20))

    result = await inspect_image(image)

    assert _properties(result) == (10, 20, "RGB", False)


async def test_inspect_image_does_not_mutate_the_callers_image():
    image = Image.new("RGB", (10, 20), (4, 5, 6))

    await inspect_image(image)

    assert (image.mode, image.getpixel((0, 0))) == ("RGB", (4, 5, 6))


async def test_inspect_image_writes_no_file_for_an_in_memory_image(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)

    await inspect_image(Image.new("RGB", (10, 20)))

    assert list(tmp_path.iterdir()) == []


async def test_inspect_image_returns_properties_for_supported_formats(
    supported_image_file: Path,
):
    result = await inspect_image(str(supported_image_file))

    assert _properties(result) == (24, 16, "RGB", False)


async def test_inspect_image_rejects_unsupported_format(gif_file: Path):
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(str(gif_file))

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_names_the_rejected_format_in_the_message(gif_file: Path):
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(str(gif_file))

    assert "GIF" in str(rejection.value)


async def test_inspect_image_rejects_corrupt_file(corrupt_file: Path):
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(str(corrupt_file))

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_names_the_file_and_the_cause_for_a_corrupt_file(
    corrupt_file: Path,
):
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(str(corrupt_file))

    message = str(rejection.value)
    assert corrupt_file.name in message and "truncated" in message


async def test_inspect_image_rejects_missing_file(tmp_path: Path):
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(str(tmp_path / "missing.png"))

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_logs_the_rejection_with_the_error_code(
    corrupt_file: Path, caplog
):
    with pytest.raises(UnsupportedImageError):
        await inspect_image(str(corrupt_file))

    assert caplog.records[-1].code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_returns_accepted_params():
    image = Image.new("RGB", (10, 20))

    result = await inspect_image(
        image, Params(width_mm=100.0, aspect_ratio=2.0, fabric="terry")
    )

    assert result["params"] == {
        "width_mm": 100.0,
        "height_mm": 50.0,
        "aspect_ratio": 2.0,
        "max_colors": None,
        "stitch_budget": 120000,
        "remove_background": True,
        "fabric": "terry",
        "background_color": None,
        "detail_priority": "auto",
        "force_class": None,
        "seed": 20261105,
    }


async def test_inspect_image_without_params_needs_no_size():
    result = await inspect_image(Image.new("RGB", (10, 20)))

    assert result["params"] is None


async def test_inspect_image_rejects_final_size_below_minimum():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), Params(width_mm=29.9))

    assert rejection.value.code == "VALIDATION_ERROR"


async def test_inspect_image_names_the_minimum_and_the_rejected_size_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), Params(width_mm=29.9))

    message = str(rejection.value)
    assert "30.0" in message and "29.9" in message


async def test_inspect_image_rejects_request_without_any_dimension():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), Params())

    assert rejection.value.code == "VALIDATION_ERROR"


async def test_inspect_image_accepts_a_request_without_any_dimension_when_no_final_size_is_required():
    result = await inspect_image(
        Image.new("RGB", (10, 20)), Params(), require_final_size=False
    )

    accepted = result["params"]
    assert accepted["width_mm"] is None and accepted["height_mm"] is None


async def test_inspect_image_names_the_missing_dimension_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), Params())

    message = str(rejection.value)
    assert "at least one final dimension is required" in message.lower()


async def test_inspect_image_rejects_aspect_ratio_without_absolute_dimension():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), Params(aspect_ratio=2.0))

    assert rejection.value.code == "VALIDATION_ERROR"


async def test_inspect_image_names_width_mm_in_the_aspect_ratio_message():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), Params(aspect_ratio=2.0))

    assert "width_mm" in str(rejection.value)


async def test_inspect_image_rejects_derived_dimension_below_minimum():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(
            Image.new("RGB", (10, 20)), Params(width_mm=100.0, aspect_ratio=10.0)
        )

    assert rejection.value.code == "VALIDATION_ERROR"


async def test_inspect_image_names_the_derived_dimension_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(
            Image.new("RGB", (10, 20)), Params(width_mm=100.0, aspect_ratio=10.0)
        )

    assert "10.0" in str(rejection.value)


async def test_inspect_image_accepts_minimum_size():
    result = await inspect_image(Image.new("RGB", (10, 20)), Params(width_mm=30.0))

    assert result["params"]["width_mm"] == 30.0


async def test_inspect_image_logs_the_rejected_parameters_with_the_error_code(caplog):
    with pytest.raises(ValidationError):
        await inspect_image(Image.new("RGB", (10, 20)), Params(width_mm=29.9))

    assert caplog.records[-1].code == "VALIDATION_ERROR"


async def test_inspect_image_warns_when_resolution_is_insufficient():
    result = await inspect_image(Image.new("RGB", (40, 30)), Params(width_mm=200.0))

    assert len(result["warnings"]) == 1


async def test_inspect_image_warning_names_the_axis():
    result = await inspect_image(Image.new("RGB", (40, 30)), Params(width_mm=200.0))

    assert "width" in result["warnings"][0]


async def test_inspect_image_warning_names_the_effective_resolution():
    result = await inspect_image(Image.new("RGB", (40, 30)), Params(width_mm=200.0))

    assert "0.2" in result["warnings"][0]


async def test_inspect_image_warning_does_not_round_the_resolution_up_to_the_limit():
    """A rounded value could reach the limit and contradict the warning itself."""
    result = await inspect_image(Image.new("RGB", (3999, 100)), Params(width_mm=400.0))

    assert "9.9975 px/mm" in result["warnings"][0]


async def test_inspect_image_does_not_warn_when_resolution_is_sufficient():
    result = await inspect_image(Image.new("RGB", (2000, 1500)), Params(width_mm=100.0))

    assert result["warnings"] == []


async def test_inspect_image_evaluates_only_the_axes_with_a_final_target():
    result = await inspect_image(Image.new("RGB", (2000, 10)), Params(width_mm=100.0))

    assert result["warnings"] == []


async def test_inspect_image_warns_on_the_height_axis_when_both_dimensions_are_known():
    result = await inspect_image(
        Image.new("RGB", (2000, 10)), Params(width_mm=100.0, height_mm=100.0)
    )

    assert "height" in result["warnings"][0]


async def test_inspect_image_logs_the_low_resolution_warning(caplog):
    await inspect_image(Image.new("RGB", (40, 30)), Params(width_mm=200.0))

    assert "width" in caplog.records[-1].warning


async def test_inspect_image_composites_alpha_over_given_background():
    image = Image.new("RGBA", (4, 4), (255, 0, 0, 0))

    result = await inspect_image(
        image, Params(width_mm=100.0, background_color="#FFFFFF")
    )

    assert result["composed_image"].mode == "RGB"


async def test_inspect_image_composites_the_transparent_pixels_over_the_background():
    image = Image.new("RGBA", (4, 4), (255, 0, 0, 0))

    result = await inspect_image(
        image, Params(width_mm=100.0, background_color="#FFFFFF")
    )

    assert result["composed_image"].getpixel((0, 0)) == (255, 255, 255)


async def test_inspect_image_preserves_transparency_when_requested():
    image = Image.new("RGBA", (4, 4), (255, 0, 0, 0))

    result = await inspect_image(image, Params(width_mm=100.0, remove_background=False))

    assert result["composed_image"].mode == "RGBA"


async def test_inspect_image_keeps_the_alpha_channel_when_transparency_is_requested():
    image = Image.new("RGBA", (4, 4), (10, 20, 30, 128))

    result = await inspect_image(image, Params(width_mm=100.0, remove_background=False))

    composed_alpha = result["composed_image"].getchannel("A").tobytes()
    assert composed_alpha == image.getchannel("A").tobytes()


async def test_inspect_image_reports_the_alpha_of_the_source_image():
    image = Image.new("RGBA", (4, 4), (10, 20, 30, 128))

    result = await inspect_image(image, Params(width_mm=100.0))

    assert result["has_alpha"] is True


async def test_inspect_image_keeps_the_alpha_channel_when_no_background_is_indicated():
    image = Image.new("RGBA", (4, 4), (10, 20, 30, 128))

    result = await inspect_image(image, Params(width_mm=100.0))

    assert result["composed_image"].mode == "RGBA"


async def test_inspect_image_returns_the_source_image_when_there_is_no_alpha():
    image = Image.new("RGB", (4, 4), (10, 20, 30))

    result = await inspect_image(image, Params(width_mm=100.0))

    assert result["composed_image"].tobytes() == image.tobytes()


async def test_inspect_image_keeps_the_mode_of_a_source_without_alpha():
    """A source without transparency is returned as it is, background included."""
    image = Image.new("L", (4, 4), 128)

    result = await inspect_image(
        image, Params(width_mm=100.0, background_color="#FFFFFF")
    )

    assert result["composed_image"].mode == "L"


async def test_inspect_image_returns_the_same_properties_on_every_call(
    rgba_png_file: Path,
):
    params = Params(width_mm=100.0)

    first = await inspect_image(str(rgba_png_file), params)
    second = await inspect_image(str(rgba_png_file), params)

    properties = ("width", "height", "mode", "has_alpha")
    assert [first[key] for key in properties] == [second[key] for key in properties]


async def test_inspect_image_returns_the_same_params_on_every_call(rgba_png_file: Path):
    params = Params(width_mm=100.0, background_color="#FFFFFF")

    first = await inspect_image(str(rgba_png_file), params)
    second = await inspect_image(str(rgba_png_file), params)

    assert first["params"] == second["params"]


async def test_inspect_image_returns_the_same_warnings_on_every_call(
    rgba_png_file: Path,
):
    params = Params(width_mm=100.0)

    first = await inspect_image(str(rgba_png_file), params)
    second = await inspect_image(str(rgba_png_file), params)

    assert first["warnings"] == second["warnings"]


async def test_inspect_image_returns_the_same_composed_pixels_on_every_call(
    rgba_png_file: Path,
):
    params = Params(width_mm=100.0, background_color="#FFFFFF")

    first = await inspect_image(str(rgba_png_file), params)
    second = await inspect_image(str(rgba_png_file), params)

    assert first["composed_image"].tobytes() == second["composed_image"].tobytes()


async def test_inspect_image_writes_no_files(png_file: Path, tmp_path: Path):
    await inspect_image(str(png_file))

    assert sorted(path.name for path in tmp_path.iterdir()) == [png_file.name]


async def test_inspect_image_reports_the_alpha_of_a_palette_image(
    palette_png_file: Path,
):
    result = await inspect_image(str(palette_png_file))

    assert result["has_alpha"] is True


async def test_inspect_image_keeps_the_transparency_of_a_palette_image(
    palette_png_file: Path,
):
    result = await inspect_image(
        str(palette_png_file), Params(width_mm=100.0, remove_background=False)
    )

    assert result["composed_image"].info.get("transparency") == 0


async def test_inspect_image_composites_a_palette_image_over_the_background(
    palette_png_file: Path,
):
    result = await inspect_image(
        str(palette_png_file), Params(width_mm=100.0, background_color="#FFFFFF")
    )

    assert result["composed_image"].mode == "RGB"


async def test_inspect_image_composites_the_transparent_palette_pixels(
    palette_png_file: Path,
):
    result = await inspect_image(
        str(palette_png_file), Params(width_mm=100.0, background_color="#FFFFFF")
    )

    assert result["composed_image"].getpixel((0, 0)) == (255, 255, 255)


async def test_inspect_image_keeps_the_opaque_palette_pixels(
    palette_png_file: Path,
):
    result = await inspect_image(
        str(palette_png_file), Params(width_mm=100.0, background_color="#FFFFFF")
    )

    assert result["composed_image"].getpixel((31, 0)) == (1, 1, 1)


async def test_inspect_image_rejects_a_source_that_is_not_a_path_or_an_image():
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(123)

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_rejects_a_missing_source():
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(None)

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_names_the_rejected_source_type_in_the_message():
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(123)

    assert "int" in str(rejection.value)


async def test_inspect_image_rejects_a_path_with_a_null_byte():
    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image("/tmp/autoembroidery\0logo.png")

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_rejects_params_that_are_not_a_params_instance():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), {"width_mm": 100.0})

    assert rejection.value.code == "VALIDATION_ERROR"


async def test_inspect_image_names_the_rejected_params_type_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        await inspect_image(Image.new("RGB", (10, 20)), {"width_mm": 100.0})

    assert "dict" in str(rejection.value)


async def test_inspect_image_rejects_an_image_beyond_the_decompression_limit(
    png_file: Path, monkeypatch
):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)

    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(str(png_file))

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_inspect_image_names_the_file_of_an_image_beyond_the_limit(
    png_file: Path, monkeypatch
):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)

    with pytest.raises(UnsupportedImageError) as rejection:
        await inspect_image(str(png_file))

    assert png_file.name in str(rejection.value)
