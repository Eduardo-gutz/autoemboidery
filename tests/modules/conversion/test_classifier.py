"""The verdict the measurements decide and the consequences the class carries."""

from app.modules.conversion.helpers.classifier import (
    RegionVerdict,
    assign_priorities,
    classify_measurements,
    default_max_colors,
    select_subject,
    tonal_treatment,
)
from app.modules.conversion.helpers.image_features import Measurements


def _readings(**overrides) -> Measurements:
    """Return the readings of an image scope, with the given ones replaced."""
    values = {
        "dominant_colors": 2,
        "intermediate_ratio": 0.0,
        "color_occupancy": 0.0,
        "edge_density": 0.0,
        "local_variance": 0.0,
        "content_ratio": 0.0,
    }
    values.update(overrides)
    return Measurements(**values)


def _region(identifier: int, area: int, kind: str = "line", variance: float = 0.0):
    """Return the verdict of a region."""
    return RegionVerdict(
        id=identifier, area_px=area, kind=kind, local_variance=variance
    )


def test_a_sparse_and_edgy_image_is_classified_as_line():
    verdict = classify_measurements(_readings(edge_density=0.5, content_ratio=0.2))

    assert verdict.kind == "line"


def test_the_line_verdict_reports_the_line_rule():
    verdict = classify_measurements(_readings(edge_density=0.5, content_ratio=0.2))

    assert verdict.rule == "line"


def test_an_occupied_and_noisy_image_is_classified_as_photo():
    verdict = classify_measurements(
        _readings(color_occupancy=0.6, local_variance=900.0)
    )

    assert verdict.kind == "photo"


def test_the_photo_verdict_reports_the_photo_rule():
    verdict = classify_measurements(
        _readings(color_occupancy=0.6, local_variance=900.0)
    )

    assert verdict.rule == "photo"


def test_an_image_full_of_intermediate_pixels_is_classified_as_gradient():
    verdict = classify_measurements(_readings(intermediate_ratio=0.9))

    assert verdict.kind == "gradient"


def test_the_gradient_verdict_reports_the_gradient_rule():
    verdict = classify_measurements(_readings(intermediate_ratio=0.9))

    assert verdict.rule == "gradient"


def test_an_image_that_matches_no_rule_is_classified_as_flat():
    verdict = classify_measurements(
        _readings(
            dominant_colors=2,
            color_occupancy=0.001,
            local_variance=0.0,
            intermediate_ratio=0.01,
            edge_density=0.05,
        )
    )

    assert verdict.kind == "flat"


def test_the_flat_verdict_reports_the_flat_rule():
    verdict = classify_measurements(
        _readings(
            dominant_colors=2,
            color_occupancy=0.001,
            local_variance=0.0,
            intermediate_ratio=0.01,
            edge_density=0.05,
        )
    )

    assert verdict.rule == "flat"


def test_a_region_that_fills_little_of_its_box_is_classified_as_line():
    verdict = classify_measurements(
        _readings(edge_density=0.5, content_ratio=None, fill_ratio=0.2)
    )

    assert verdict.kind == "line"


def test_a_region_that_fills_its_box_is_not_classified_as_line():
    verdict = classify_measurements(
        _readings(edge_density=0.5, content_ratio=None, fill_ratio=0.9)
    )

    assert verdict.kind != "line"


def test_the_default_color_cap_of_the_flat_class_is_eight():
    assert default_max_colors("flat") == 8


def test_the_default_color_cap_of_the_gradient_class_is_fifteen():
    assert default_max_colors("gradient") == 15


def test_the_tonal_treatment_of_the_line_class_is_running():
    assert tonal_treatment("line") == "running"


def test_the_tonal_treatment_of_the_photo_class_is_tonal():
    assert tonal_treatment("photo") == "tonal"


def test_exactly_one_region_carries_the_subject():
    regions = [_region(1, 100), _region(2, 50)]

    priorities = assign_priorities(regions, "line")

    assert priorities.count("subject") == 1


def test_every_region_but_the_subject_carries_no_priority():
    regions = [_region(1, 100), _region(2, 50)]

    priorities = assign_priorities(regions, "line")

    assert priorities == ["subject", "none"]


def test_the_subject_is_the_largest_region_of_the_class_of_the_image():
    regions = [_region(1, 50, kind="flat"), _region(2, 100, kind="line")]

    assert select_subject(regions, "line") == 2


def test_a_tie_on_area_is_broken_by_the_lowest_region_id():
    regions = [_region(1, 100), _region(2, 100)]

    assert select_subject(regions, "line") == 1


def test_the_photo_policy_privileges_the_region_with_the_highest_variance():
    regions = [
        _region(1, 100, kind="flat", variance=10.0),
        _region(2, 50, variance=90.0),
    ]

    assert select_subject(regions, "photo") == 2


def test_the_largest_region_is_the_subject_when_no_region_matches_the_class():
    regions = [_region(1, 50, kind="flat"), _region(2, 100, kind="flat")]

    assert select_subject(regions, "line") == 2
