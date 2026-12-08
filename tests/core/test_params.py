"""Boundary validation of the conversion parameters.

Some test names keep the `inspect_image` prefix, but they exercise the
parameter validator directly; the inspection path is covered in
tests/modules/conversion/test_inspection_service.py.
"""

import pytest

from app import Params, ValidationError
from app.core.params import Params as CoreParams


def test_public_api_exposes_params():
    assert Params is CoreParams


def test_params_exposes_the_documented_defaults():
    assert Params() == Params(
        width_mm=None,
        height_mm=None,
        aspect_ratio=None,
        max_colors=None,
        stitch_budget=120000,
        remove_background=True,
        fabric="cotton",
        background_color=None,
        detail_priority="auto",
        force_class=None,
        seed=20261105,
    )


def test_params_derives_the_height_from_the_aspect_ratio():
    accepted = Params(width_mm=100.0, aspect_ratio=2.0).validate()

    assert accepted.height_mm == 50.0


def test_params_derives_the_width_from_the_height_and_the_aspect_ratio():
    accepted = Params(height_mm=50.0, aspect_ratio=2.0).validate()

    assert accepted.width_mm == 100.0


def test_params_rejects_final_size_below_minimum():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=29.9).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_request_without_any_dimension():
    with pytest.raises(ValidationError) as rejection:
        Params().validate()

    assert "at least one final dimension is required" in str(rejection.value).lower()


def test_params_accepts_a_request_without_any_dimension_when_no_size_is_required():
    accepted = Params().validate(require_size=False)

    assert accepted.width_mm is None and accepted.height_mm is None


def test_params_rejects_aspect_ratio_without_absolute_dimension():
    with pytest.raises(ValidationError) as rejection:
        Params(aspect_ratio=2.0).validate()

    assert "width_mm" in str(rejection.value)


def test_params_rejects_derived_dimension_below_minimum():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, aspect_ratio=10.0).validate()

    assert "10.0" in str(rejection.value)


def test_params_accepts_minimum_size():
    accepted = Params(width_mm=30.0).validate()

    assert accepted.width_mm == 30.0


def test_params_rejects_inconsistent_dimensions():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, height_mm=50.0, aspect_ratio=3.0).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_non_positive_aspect_ratio():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, aspect_ratio=0.0).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


@pytest.mark.parametrize("max_colors", [1, 21])
def test_inspect_image_rejects_max_colors_out_of_range(max_colors):
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, max_colors=max_colors).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


@pytest.mark.parametrize("max_colors", [1, 21])
def test_inspect_image_names_max_colors_in_the_rejection_message(max_colors):
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, max_colors=max_colors).validate()

    assert "max_colors" in str(rejection.value)


@pytest.mark.parametrize("stitch_budget", [0, -1])
def test_inspect_image_rejects_non_positive_stitch_budget(stitch_budget):
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, stitch_budget=stitch_budget).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


@pytest.mark.parametrize("stitch_budget", [0, -1])
def test_inspect_image_names_stitch_budget_in_the_rejection_message(stitch_budget):
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, stitch_budget=stitch_budget).validate()

    assert "stitch_budget" in str(rejection.value)


def test_inspect_image_rejects_unknown_fabric():
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, fabric="linen").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_inspect_image_names_the_allowed_fabrics_in_the_rejection_message():
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, fabric="linen").validate()

    message = str(rejection.value)
    assert all(fabric in message for fabric in ("cotton", "terry", "acrylic"))


def test_inspect_image_rejects_invalid_background_color():
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, background_color="not-a-color").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_inspect_image_names_background_color_in_the_rejection_message():
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, background_color="not-a-color").validate()

    assert "background_color" in str(rejection.value)


def test_inspect_image_rejects_unknown_detail_priority():
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, detail_priority="everything").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_inspect_image_names_detail_priority_in_the_rejection_message():
    """Exercises the parameter validator directly, not the inspection path."""
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, detail_priority="everything").validate()

    assert "detail_priority" in str(rejection.value)


def test_params_accepts_a_forced_class():
    accepted = Params(width_mm=100.0, force_class="flat").validate()

    assert accepted.force_class == "flat"


def test_params_rejects_an_unknown_forced_class():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, force_class="sketch").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_names_the_allowed_classes_in_the_rejection_message():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, force_class="sketch").validate()

    message = str(rejection.value)
    assert all(kind in message for kind in ("flat", "gradient", "line", "photo"))


def test_params_rejects_a_forced_class_that_is_not_a_string():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, force_class=7).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_names_the_forced_class_type_in_the_rejection_message():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, force_class=7).validate()

    assert "force_class must be a string" in str(rejection.value)


@pytest.mark.parametrize(
    "params",
    [
        Params(width_mm=100.0, max_colors=2),
        Params(width_mm=100.0, max_colors=20),
        Params(width_mm=100.0, stitch_budget=1),
        Params(width_mm=100.0, fabric="acrylic"),
    ],
)
def test_inspect_image_accepts_boundary_values(params):
    """Exercises the parameter validator directly, not the inspection path."""
    accepted = params.validate()

    assert accepted == params


def test_inspect_image_accepts_a_hex_background_color():
    """Exercises the parameter validator directly, not the inspection path."""
    accepted = Params(width_mm=100.0, background_color="#FFFFFF").validate()

    assert accepted.background_color == "#FFFFFF"


def test_params_rejects_a_width_that_is_not_a_number():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm="abc").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_names_the_rejected_width_type_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm="abc").validate()

    assert "width_mm" in str(rejection.value)


def test_params_rejects_a_height_that_is_not_a_number():
    with pytest.raises(ValidationError) as rejection:
        Params(height_mm="abc").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_an_aspect_ratio_that_is_not_a_number():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, aspect_ratio="2.0").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_max_colors_that_is_not_an_integer():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, max_colors=2.5).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_stitch_budget_that_is_not_an_integer():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, stitch_budget=1.5).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_seed_that_is_not_an_integer():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, seed=1.5).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_negative_seed():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, seed=-1).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_names_the_rejected_seed_and_its_value_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, seed=-1).validate()

    assert "seed" in str(rejection.value)
    assert "-1" in str(rejection.value)


def test_params_accepts_a_seed_of_zero():
    assert Params(width_mm=100.0, seed=0).validate().seed == 0


def test_params_rejects_a_fabric_that_is_not_a_string():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, fabric=7).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_detail_priority_that_is_not_a_string():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, detail_priority=7).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_background_color_that_is_not_a_string():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, background_color=123).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_remove_background_that_is_not_a_boolean():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, remove_background="yes").validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_width_that_is_not_a_finite_number():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=float("nan")).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_an_infinite_width():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=float("inf")).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_a_height_that_is_not_a_finite_number():
    with pytest.raises(ValidationError) as rejection:
        Params(height_mm=float("nan")).validate()

    assert rejection.value.code == "VALIDATION_ERROR"


def test_params_rejects_an_aspect_ratio_that_is_not_a_finite_number():
    with pytest.raises(ValidationError) as rejection:
        Params(width_mm=100.0, aspect_ratio=float("nan")).validate()

    assert rejection.value.code == "VALIDATION_ERROR"
