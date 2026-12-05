"""The verdict of every region, shared by the classification and the area map."""

from app.modules.conversion.helpers.classifier import PRIORITY_NONE, PRIORITY_SUBJECT
from app.modules.conversion.helpers.image_features import compute_image_features
from app.modules.conversion.helpers.pixel_grid import read_pixels
from app.modules.conversion.helpers.region_verdicts import (
    assess_regions,
    resolve_detail_priority,
)
from app.modules.conversion.helpers.segmentation import segment_image

SEED = 20261105
MAX_COLORS = 4


def _grouping(image):
    """Return the segmentation of the image and the features it is read on."""
    pixels, opaque = read_pixels(image)
    segmentation = segment_image(pixels, opaque, MAX_COLORS, SEED)
    features = compute_image_features(pixels, opaque, segmentation)
    return segmentation, features


def test_the_none_policy_resolves_to_no_priority_at_all():
    assert resolve_detail_priority("none") == ("none", None, None)


def test_the_faces_text_policy_resolves_to_auto_and_says_the_detection_is_missing():
    effective, detection, notice = resolve_detail_priority("faces_text")

    assert effective == "auto"
    assert detection == "not_available"
    assert "Face and text detection is not available" in notice


def test_the_auto_policy_resolves_to_auto_without_a_notice():
    assert resolve_detail_priority("auto") == ("auto", None, None)


def test_the_assessments_cover_every_region_of_the_segmentation(flat_logo):
    segmentation, features = _grouping(flat_logo)

    assessments = assess_regions(features, segmentation, "flat", "auto")

    assert [assessment.id for assessment in assessments] == [
        region.id for region in segmentation.regions
    ]


def test_the_kind_of_an_assessment_is_the_class_of_its_region(flat_logo):
    segmentation, features = _grouping(flat_logo)

    assessments = assess_regions(features, segmentation, "flat", "auto")

    assert all(
        assessment.kind in {"flat", "line", "gradient", "photo"}
        for assessment in assessments
    )
    assert len({assessment.kind for assessment in assessments}) == 1


def test_the_photo_policy_privileges_the_region_with_the_highest_variance(mixed_image):
    segmentation, features = _grouping(mixed_image)

    assessments = assess_regions(features, segmentation, "photo", "auto")

    privileged = [item for item in assessments if item.priority == PRIORITY_SUBJECT]
    assert len(privileged) == 1
    assert privileged[0].local_variance == max(
        item.local_variance for item in assessments
    )


def test_the_flat_policy_privileges_the_largest_region_of_that_class(mixed_image):
    segmentation, features = _grouping(mixed_image)

    assessments = assess_regions(features, segmentation, "flat", "auto")

    privileged = [item for item in assessments if item.priority == PRIORITY_SUBJECT]
    flat = [assessment for assessment in assessments if assessment.kind == "flat"]
    largest = max(
        flat,
        key=lambda assessment: segmentation.regions[assessment.id - 1].area_px,
    )
    assert privileged[0].id == largest.id


def test_the_none_mode_gives_no_region_a_priority(flat_logo):
    segmentation, features = _grouping(flat_logo)

    assessments = assess_regions(features, segmentation, "flat", "none")

    assert all(assessment.priority == PRIORITY_NONE for assessment in assessments)


def test_the_assessments_carry_the_readings_the_verdict_was_taken_from(flat_logo):
    segmentation, features = _grouping(flat_logo)

    assessments = assess_regions(features, segmentation, "flat", "auto")

    assert all(assessment.measurements is not None for assessment in assessments)
    assert all(
        assessment.rule in {"flat", "line", "gradient", "photo"}
        for assessment in assessments
    )
