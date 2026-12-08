"""The classification of the image and of its regions."""

import logging
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import app
from app import (
    Params,
    UnsupportedImageError,
    ValidationError,
    classify_image,
)
from app.modules.conversion.helpers import cap_resolution
from app.modules.conversion.helpers.classification_thresholds import (
    DEFAULT_MAX_COLORS,
    DEFAULT_THRESHOLDS,
    MAX_RESOLUTION_ITERATIONS,
    PROVISIONAL_MAX_COLORS,
)
from app.modules.conversion.helpers.classifier import FLAT, GRADIENT, Verdict
from app.modules.conversion.helpers.segmentation import Segmentation, segment_image

PATCH_AREA_PX = 24 * 24


def _flipping_classifier() -> Callable[[object], Verdict]:
    """Return a classifier whose class flips between two caps on every call.

    The flip is what makes the resolution of the cap oscillate: the class
    demands the cap the previous pass did not use.
    """
    calls = 0

    def classify(measurements: object) -> Verdict:
        nonlocal calls
        calls += 1
        kind = FLAT if calls % 2 else GRADIENT
        return Verdict(kind, kind)

    return classify


def _settling_classifier() -> Callable[[object], Verdict]:
    """Return a classifier whose class flips once and then agrees.

    The flip on the first call and the agreement afterwards make the
    resolution settle on the third round: the class that flipped once asks
    for the cap the second round resolved.
    """
    calls = 0

    def classify(measurements: object) -> Verdict:
        nonlocal calls
        calls += 1
        kind = FLAT if calls == 1 else GRADIENT
        return Verdict(kind, kind)

    return classify


def _capturing_segmenter(recorded: list[Segmentation]) -> Callable[..., Segmentation]:
    """Return a segmenter that records the groupings it produces.

    The recording is what lets a test read the clustering the service really
    made, instead of the numbers the service publishes about it.
    """

    def segment(
        pixels: np.ndarray, opaque: np.ndarray, max_colors: int, seed: int
    ) -> Segmentation:
        grouping = segment_image(pixels, opaque, max_colors, seed)
        recorded.append(grouping)
        return grouping

    return segment


def _region_filling_more_than(result: dict, ratio: float) -> dict:
    """Return the region that fills more of its box than the given share."""
    matches = [
        region
        for region in result["regions"]
        if region["evidence"]["measurements"]["fill_ratio"] >= ratio
    ]
    assert len(matches) == 1
    return matches[0]


def _region_filling_less_than(result: dict, ratio: float) -> dict:
    """Return the region that fills less of its box than the given share."""
    matches = [
        region
        for region in result["regions"]
        if region["evidence"]["measurements"]["fill_ratio"] < ratio
    ]
    assert len(matches) == 1
    return matches[0]


def _subject_region(result: dict) -> dict:
    """Return the region the detail priority privileged."""
    privileged = [
        region for region in result["regions"] if region["priority"] == "subject"
    ]
    assert len(privileged) == 1
    return privileged[0]


def _local_variances(result: dict) -> dict[int, float]:
    """Return the local variance every region was measured with."""
    return {
        region["id"]: region["evidence"]["measurements"]["local_variance"]
        for region in result["regions"]
    }


def _colorless_canvas() -> Image.Image:
    """Return a canvas whose pixels carry no colour."""
    return Image.new("RGBA", (32, 32), (255, 255, 255, 0))


def test_the_package_exports_the_classification():
    assert "classify_image" in app.__all__


async def test_the_classification_of_a_flat_logo_is_flat(flat_logo):
    result = await classify_image(flat_logo)

    assert result["image"] == "flat"


async def test_the_classification_of_a_line_drawing_is_line(line_drawing):
    result = await classify_image(line_drawing)

    assert result["image"] == "line"


async def test_the_classification_of_a_gradient_is_gradient(gradient_image):
    result = await classify_image(gradient_image)

    assert result["image"] == "gradient"


async def test_the_classification_of_a_photo_is_photo(photo_image):
    result = await classify_image(photo_image)

    assert result["image"] == "photo"


async def test_the_filled_region_of_the_mixed_image_is_flat(mixed_image):
    result = await classify_image(mixed_image)

    filled = _region_filling_more_than(result, 0.9)

    assert filled["kind"] == "flat"


async def test_the_stroke_region_of_the_mixed_image_is_line(mixed_image):
    result = await classify_image(mixed_image)

    stroke = _region_filling_less_than(result, 0.35)

    assert stroke["kind"] == "line"


async def test_a_region_can_differ_from_the_image_that_contains_it(mixed_image):
    result = await classify_image(mixed_image)

    kinds = {region["kind"] for region in result["regions"]}

    assert not kinds <= {result["image"]}


async def test_the_photo_that_carries_a_gradient_patch_is_a_photo(
    photo_with_gradient_patch,
):
    result = await classify_image(photo_with_gradient_patch)

    assert result["image"] == "photo"


async def test_a_region_of_the_photo_is_a_gradient(photo_with_gradient_patch):
    result = await classify_image(photo_with_gradient_patch)

    kinds = {region["kind"] for region in result["regions"]}

    assert "gradient" in kinds


async def test_no_region_of_the_photo_is_a_photo(photo_with_gradient_patch):
    result = await classify_image(photo_with_gradient_patch)

    kinds = {region["kind"] for region in result["regions"]}

    assert "photo" not in kinds


async def test_the_gradient_regions_cover_the_patch(photo_with_gradient_patch):
    result = await classify_image(photo_with_gradient_patch)

    covered = sum(
        region["area_px"]
        for region in result["regions"]
        if region["kind"] == "gradient"
    )

    assert covered >= 0.9 * PATCH_AREA_PX


async def test_the_region_count_matches_the_number_of_regions(flat_logo):
    result = await classify_image(flat_logo)

    assert result["region_count"] == len(result["regions"])


async def test_the_color_count_matches_the_colors_of_the_returned_clustering(
    flat_logo, monkeypatch
):
    groupings: list[Segmentation] = []
    monkeypatch.setattr(
        cap_resolution, "segment_image", _capturing_segmenter(groupings)
    )

    result = await classify_image(flat_logo)

    assert result["color_count"] == len(groupings[-1].centers)


async def test_the_color_count_counts_the_clusters_that_hold_no_pixel(
    flat_logo, monkeypatch
):
    groupings: list[Segmentation] = []
    monkeypatch.setattr(
        cap_resolution, "segment_image", _capturing_segmenter(groupings)
    )

    result = await classify_image(flat_logo)

    grouping = groupings[-1]
    labels = grouping.labels[grouping.labels >= 0]

    assert len(grouping.centers) == result["max_colors"]
    assert result["color_count"] == len(grouping.centers)
    assert len(np.unique(labels)) == 2


async def test_every_result_carries_the_detected_class(flat_logo):
    result = await classify_image(flat_logo)

    evidences = [result["evidence"]] + [
        region["evidence"] for region in result["regions"]
    ]

    assert all("detected_class" in evidence for evidence in evidences)


async def test_the_evidence_carries_the_six_measurements(flat_logo):
    result = await classify_image(flat_logo)

    measurements = result["evidence"]["measurements"]

    assert {
        "dominant_colors",
        "intermediate_ratio",
        "color_occupancy",
        "edge_density",
        "local_variance",
        "content_ratio",
    } <= set(measurements)


async def test_the_evidence_carries_the_thresholds_it_compared_against(flat_logo):
    result = await classify_image(flat_logo)

    assert result["evidence"]["thresholds"] == asdict(DEFAULT_THRESHOLDS)


async def test_the_evidence_of_a_region_carries_the_same_shape(flat_logo):
    result = await classify_image(flat_logo)

    region_evidence = result["regions"][0]["evidence"]

    assert set(region_evidence["measurements"]) == set(
        result["evidence"]["measurements"]
    )


async def test_every_region_carries_one_dominant_color(mixed_image):
    result = await classify_image(mixed_image)

    counts = [
        region["evidence"]["measurements"]["dominant_colors"]
        for region in result["regions"]
    ]

    assert set(counts) == {1}


async def test_the_classification_of_a_flat_logo_is_detected(flat_logo):
    result = await classify_image(flat_logo)

    assert result["image_class_source"] == "detected"


async def test_the_classification_returns_the_regions_of_the_image(flat_logo):
    result = await classify_image(flat_logo)

    assert result["regions"]


async def test_every_region_carries_the_documented_keys(flat_logo):
    result = await classify_image(flat_logo)

    keys = {key for region in result["regions"] for key in region}
    assert keys == {"id", "kind", "area_px", "area_mm2", "priority", "evidence"}


async def test_the_area_of_a_region_is_none_without_a_final_size(flat_logo):
    result = await classify_image(flat_logo)

    assert all(region["area_mm2"] is None for region in result["regions"])


async def test_the_area_of_a_region_follows_the_stretch_of_the_request(flat_logo):
    result = await classify_image(flat_logo, Params(width_mm=100.0, height_mm=50.0))

    scale = (100.0 / 64) * (50.0 / 64)

    assert all(
        region["area_mm2"] == region["area_px"] * scale for region in result["regions"]
    )


async def test_the_classification_logs_the_class_of_the_image(flat_logo, caplog):
    caplog.set_level(logging.DEBUG, logger="app")

    await classify_image(flat_logo)

    assert caplog.records[-1].image == "flat"


def test_the_composition_root_declares_no_entry_point():
    source = (Path(app.__file__).parent / "main.py").read_text(encoding="utf-8")

    assert "__main__" not in source
    assert "argparse" not in source


async def test_the_default_cap_of_a_flat_image_is_eight(flat_logo):
    result = await classify_image(flat_logo)

    assert result["default_max_colors"] == 8


async def test_the_grouping_of_a_flat_verdict_holds_no_more_colors_than_the_bound(
    flat_logo,
):
    result = await classify_image(flat_logo)

    assert result["image"] == "flat"
    assert result["color_count"] <= DEFAULT_THRESHOLDS.flat_max_dominant_colors


async def test_the_default_cap_of_a_line_image_is_eight(line_drawing):
    result = await classify_image(line_drawing)

    assert result["default_max_colors"] == 8


async def test_the_default_cap_of_a_gradient_image_is_fifteen(gradient_image):
    result = await classify_image(gradient_image)

    assert result["default_max_colors"] == 15


async def test_the_default_cap_of_a_photo_image_is_fifteen(photo_image):
    result = await classify_image(photo_image)

    assert result["default_max_colors"] == 15


async def test_the_cap_without_an_explicit_one_is_the_cap_of_the_class(flat_logo):
    result = await classify_image(flat_logo)

    assert result["max_colors"] == result["default_max_colors"]


async def test_the_source_of_the_cap_is_the_class_without_an_explicit_one(flat_logo):
    result = await classify_image(flat_logo)

    assert result["max_colors_source"] == "class"


async def test_an_explicit_cap_is_respected(flat_logo):
    result = await classify_image(
        flat_logo, Params(width_mm=100.0, height_mm=100.0, max_colors=4)
    )

    assert result["max_colors"] == 4


async def test_the_source_of_an_explicit_cap_is_the_author(flat_logo):
    result = await classify_image(
        flat_logo, Params(width_mm=100.0, height_mm=100.0, max_colors=4)
    )

    assert result["max_colors_source"] == "author"


async def test_the_colors_of_an_explicit_cap_are_the_colors_of_the_grouping(flat_logo):
    result = await classify_image(
        flat_logo, Params(width_mm=100.0, height_mm=100.0, max_colors=4)
    )

    assert result["color_count"] == 4


async def test_the_resolution_starts_with_the_provisional_cap(flat_logo):
    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert trace[0]["max_colors"] == PROVISIONAL_MAX_COLORS


async def test_the_resolution_runs_a_second_pass_when_the_cap_changes(flat_logo):
    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert len(trace) > 1


async def test_the_resolution_stops_when_the_cap_does_not_change(gradient_image):
    result = await classify_image(gradient_image)

    trace = result["evidence"]["resolution_trace"]

    assert len(trace) == 1


async def test_the_resolution_trace_holds_no_more_passes_than_the_bound(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert len(trace) <= MAX_RESOLUTION_ITERATIONS + 1


async def test_a_resolution_that_does_not_settle_materialises_the_resolved_cap(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert len(trace) == MAX_RESOLUTION_ITERATIONS + 1


async def test_the_last_pass_reports_the_resolved_cap(flat_logo):
    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert trace[-1]["resolved_max_colors"] == result["max_colors"]


async def test_the_last_pass_clusters_with_the_reported_cap(flat_logo):
    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert trace[-1]["max_colors"] == result["max_colors"]


async def test_the_evidence_says_that_the_resolution_settled(flat_logo):
    result = await classify_image(flat_logo)

    assert result["evidence"]["converged"] is True


async def test_the_flat_logo_resolves_in_two_rounds(flat_logo):
    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert len(trace) == 2
    assert trace[-1]["max_colors"] == 8


async def test_a_resolution_that_settles_can_report_three_passes(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _settling_classifier())

    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert len(trace) == 3
    assert result["evidence"]["converged"] is True


async def test_the_gradient_resolves_in_one_round(gradient_image):
    result = await classify_image(gradient_image)

    trace = result["evidence"]["resolution_trace"]

    assert len(trace) == 1
    assert trace[0]["max_colors"] == 15


async def test_the_gradient_says_that_the_resolution_settled(gradient_image):
    result = await classify_image(gradient_image)

    assert result["evidence"]["converged"] is True


async def test_the_grouping_of_an_unsettled_resolution_holds_the_resolved_cap(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    assert result["max_colors"] == 8
    assert result["color_count"] == 8


async def test_the_default_cap_is_the_cap_of_the_class_of_an_unsettled_resolution(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    assert result["default_max_colors"] == DEFAULT_MAX_COLORS[result["image"]]


async def test_every_pass_of_the_trace_reports_the_cap_of_the_class_it_measured(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert all(
        entry["resolved_max_colors"] == DEFAULT_MAX_COLORS[entry["detected_class"]]
        for entry in trace
    )


async def test_every_pass_of_the_trace_agrees_with_its_own_caps(flat_logo, monkeypatch):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert all(
        entry["converged"] == (entry["max_colors"] == entry["resolved_max_colors"])
        for entry in trace
    )


async def test_the_converged_flag_is_the_one_of_the_last_pass(flat_logo, monkeypatch):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert result["evidence"]["converged"] == trace[-1]["converged"]


async def test_a_resolution_that_does_not_settle_carries_the_resolved_cap(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())
    groupings: list[Segmentation] = []
    monkeypatch.setattr(
        cap_resolution, "segment_image", _capturing_segmenter(groupings)
    )

    result = await classify_image(flat_logo)

    assert len(groupings[-1].centers) == result["max_colors"] == 8


async def test_the_evidence_says_that_the_resolution_did_not_settle(
    flat_logo, monkeypatch
):
    monkeypatch.setattr(cap_resolution, "classify_measurements", _flipping_classifier())

    result = await classify_image(flat_logo)

    trace = result["evidence"]["resolution_trace"]

    assert result["evidence"]["converged"] is False
    assert trace[-1]["converged"] is False


async def test_the_forced_class_is_the_class_of_the_image(gradient_image):
    result = await classify_image(
        gradient_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    assert result["image"] == "flat"


async def test_a_forced_class_is_declared_as_forced(gradient_image):
    result = await classify_image(
        gradient_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    assert result["image_class_source"] == "forced"


async def test_the_evidence_keeps_the_class_the_heuristics_measured(gradient_image):
    result = await classify_image(
        gradient_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    assert result["evidence"]["detected_class"] == "gradient"


async def test_every_pass_of_the_trace_reports_the_cap_of_the_forced_class(
    gradient_image,
):
    result = await classify_image(
        gradient_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    trace = result["evidence"]["resolution_trace"]

    assert all(
        entry["resolved_max_colors"] == DEFAULT_MAX_COLORS["flat"] for entry in trace
    )


async def test_every_pass_of_the_trace_keeps_the_class_it_measured_when_a_class_is_forced(
    gradient_image,
):
    result = await classify_image(
        gradient_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    trace = result["evidence"]["resolution_trace"]

    assert all(entry["detected_class"] == "gradient" for entry in trace)


async def test_the_default_cap_of_a_forced_class_is_the_cap_of_that_class(
    gradient_image,
):
    result = await classify_image(
        gradient_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    assert result["default_max_colors"] == 8


async def test_the_tonal_treatment_of_a_forced_class_is_the_treatment_of_that_class(
    gradient_image,
):
    result = await classify_image(
        gradient_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    assert result["tonal_treatment"] == "fill"


async def test_an_explicit_cap_wins_over_the_cap_of_the_forced_class(gradient_image):
    result = await classify_image(
        gradient_image,
        Params(width_mm=100.0, height_mm=100.0, force_class="flat", max_colors=4),
    )

    assert result["max_colors"] == 4


async def test_the_regions_keep_the_classes_they_measured(mixed_image):
    result = await classify_image(
        mixed_image, Params(width_mm=100.0, height_mm=100.0, force_class="flat")
    )

    kinds = {region["kind"] for region in result["regions"]}

    assert kinds != {"flat"}


async def test_the_photo_policy_privileges_the_region_with_the_highest_variance(
    mixed_image,
):
    result = await classify_image(
        mixed_image, Params(width_mm=100.0, height_mm=100.0, force_class="photo")
    )

    subject = _subject_region(result)

    assert subject["id"] == max(
        _local_variances(result), key=_local_variances(result).get
    )


async def test_the_photo_policy_does_not_privilege_the_largest_region(mixed_image):
    result = await classify_image(
        mixed_image, Params(width_mm=100.0, height_mm=100.0, force_class="photo")
    )

    subject = _subject_region(result)

    assert subject["area_px"] != max(region["area_px"] for region in result["regions"])


async def test_no_region_is_privileged_when_the_detail_priority_is_none(flat_logo):
    result = await classify_image(
        flat_logo, Params(width_mm=100.0, height_mm=100.0, detail_priority="none")
    )

    assert {region["priority"] for region in result["regions"]} == {"none"}


async def test_exactly_one_region_is_privileged_when_the_detail_priority_is_auto(
    flat_logo,
):
    result = await classify_image(
        flat_logo, Params(width_mm=100.0, height_mm=100.0, detail_priority="auto")
    )

    priorities = [region["priority"] for region in result["regions"]]

    assert priorities.count("subject") == 1


async def test_the_faces_text_branch_privileges_the_same_region_as_auto(flat_logo):
    automatic = await classify_image(
        flat_logo, Params(width_mm=100.0, height_mm=100.0, detail_priority="auto")
    )
    faces = await classify_image(
        flat_logo,
        Params(width_mm=100.0, height_mm=100.0, detail_priority="faces_text"),
    )

    assert [region["priority"] for region in faces["regions"]] == [
        region["priority"] for region in automatic["regions"]
    ]


async def test_the_faces_text_branch_declares_the_detection_unavailable(flat_logo):
    result = await classify_image(
        flat_logo,
        Params(width_mm=100.0, height_mm=100.0, detail_priority="faces_text"),
    )

    assert result["detail_priority"]["face_text_detection"] == "not_available"


async def test_the_faces_text_branch_warns_about_the_missing_detection(flat_logo):
    result = await classify_image(
        flat_logo,
        Params(width_mm=100.0, height_mm=100.0, detail_priority="faces_text"),
    )

    assert any(
        "Face and text detection is not available" in warning
        for warning in result["warnings"]
    )


async def test_the_detail_priority_block_reports_the_requested_and_the_effective(
    flat_logo,
):
    result = await classify_image(
        flat_logo,
        Params(width_mm=100.0, height_mm=100.0, detail_priority="faces_text"),
    )

    block = result["detail_priority"]

    assert (block["requested"], block["effective"]) == ("faces_text", "auto")


async def test_the_tonal_treatment_of_a_flat_image_is_fill(flat_logo):
    result = await classify_image(flat_logo)

    assert result["tonal_treatment"] == "fill"


async def test_the_tonal_treatment_of_a_line_image_is_running(line_drawing):
    result = await classify_image(line_drawing)

    assert result["tonal_treatment"] == "running"


async def test_the_tonal_treatment_of_a_gradient_image_is_tonal(gradient_image):
    result = await classify_image(gradient_image)

    assert result["tonal_treatment"] == "tonal"


async def test_the_tonal_treatment_of_a_photo_image_is_tonal(photo_image):
    result = await classify_image(photo_image)

    assert result["tonal_treatment"] == "tonal"


async def test_an_open_image_and_a_file_produce_the_same_class(flat_logo, tmp_path):
    path = tmp_path / "logo.png"
    flat_logo.save(path)

    from_file = await classify_image(path)
    from_memory = await classify_image(flat_logo)

    assert from_file["image"] == from_memory["image"]


async def test_an_unsupported_format_is_rejected(gif_file):
    with pytest.raises(UnsupportedImageError):
        await classify_image(gif_file)


async def test_the_rejection_of_an_unsupported_format_carries_its_code(gif_file):
    with pytest.raises(UnsupportedImageError) as rejection:
        await classify_image(gif_file)

    assert rejection.value.code == "UNSUPPORTED_IMAGE"


async def test_the_rejection_of_an_unsupported_format_names_the_format(gif_file):
    with pytest.raises(UnsupportedImageError) as rejection:
        await classify_image(gif_file)

    assert "GIF" in str(rejection.value)


async def test_a_corrupt_file_is_rejected(corrupt_file):
    with pytest.raises(UnsupportedImageError):
        await classify_image(corrupt_file)


async def test_invalid_parameters_are_rejected(flat_logo):
    with pytest.raises(ValidationError) as rejection:
        await classify_image(flat_logo, Params(width_mm=100.0, force_class="sketch"))

    assert rejection.value.code == "VALIDATION_ERROR"


async def test_two_calls_with_the_same_input_return_the_same_result(flat_logo):
    first = await classify_image(flat_logo)
    second = await classify_image(flat_logo)

    assert first == second


async def test_the_classification_writes_no_file(tmp_path):
    path = tmp_path / "logo.png"
    Image.new("RGB", (32, 32), (10, 20, 30)).save(path)

    await classify_image(path)

    assert [entry.name for entry in tmp_path.iterdir()] == ["logo.png"]


async def test_the_warning_of_the_colorless_image_reaches_the_classification():
    result = await classify_image(_colorless_canvas())

    assert any("opaque" in warning for warning in result["warnings"])


async def test_the_colorless_image_leaves_the_classification_empty():
    result = await classify_image(_colorless_canvas())

    assert result["region_count"] == 0
    assert result["regions"] == []


# The helpers of the color map capability read the thread tables by design.
# The classification must not consult them: it decides the class and the cap
# of the image without knowing which threads exist.
THREAD_READING_HELPERS = frozenset(
    {"thread_table.py", "thread_matcher.py", "palette.py"}
)


def test_the_classification_helpers_do_not_read_a_thread_table():
    helpers = Path(app.__file__).parent / "modules" / "conversion" / "helpers"

    sources = "\n".join(
        source.read_text(encoding="utf-8")
        for source in sorted(helpers.glob("*.py"))
        if source.name not in THREAD_READING_HELPERS
    )

    assert "thread_table" not in sources.lower()
