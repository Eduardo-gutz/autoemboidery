"""The geometry of the areas: the work grid, the perimeter and the width."""

import math

import numpy as np
import pytest

from app.modules.conversion.helpers.area_geometry import (
    WorkScale,
    inscribed_width_lower_bound_mm,
    inscribed_width_px,
    perimeters_mm,
    resample_components,
    work_grid_size,
)

WORK_SCALE = WorkScale(0.1, 0.1)


def _square(side: int) -> np.ndarray:
    """Return the mask of a square of the given side."""
    return np.ones((side, side), dtype=bool)


def _band(thickness: int, length: int) -> np.ndarray:
    """Return the mask of a stroke of the given thickness and length."""
    return np.ones((thickness, length), dtype=bool)


def _diagonal_band(offset: int) -> np.ndarray:
    """Return the mask of a stroke that runs at forty five degrees."""
    side = 2 * offset + 1
    rows, columns = np.mgrid[0:side, 0:side]
    return np.abs(columns - rows) <= offset


def _grid(regions: list[tuple[int, int, int, int]], size: int) -> np.ndarray:
    """Return a region map that holds one block per given region."""
    components = np.zeros((size, size), dtype=np.int32)
    for identifier, left, top, right, bottom in regions:
        components[top:bottom, left:right] = identifier
    return components


def test_the_work_grid_holds_ten_pixels_per_millimeter():
    assert work_grid_size(100.0, 50.0, 200, 200) == (1000, 500)


def test_the_work_grid_rounds_the_size_to_the_nearest_pixel():
    assert work_grid_size(10.04, 20.06, 100, 100) == (100, 201)


def test_the_work_grid_is_never_finer_than_the_source():
    assert work_grid_size(100.0, 100.0, 2400, 1792) == (2400, 1792)


def test_the_work_grid_keeps_the_work_scale_on_the_axis_the_source_does_not_reach():
    assert work_grid_size(100.0, 50.0, 2400, 40) == (2400, 500)


def test_the_resampled_grid_keeps_a_region_finer_than_the_work_scale():
    components = np.zeros((1200, 1200), dtype=np.int32)
    components[1001:1004, 1001:1004] = 1
    work_width, work_height = work_grid_size(30.0, 30.0, 1200, 1200)

    work = resample_components(components, work_width, work_height)

    assert 1 in np.unique(work)


def test_the_resampled_grid_keeps_the_whole_set_of_regions_of_a_finer_source():
    components = np.zeros((1200, 1200), dtype=np.int32)
    components[1001:1004, 1001:1004] = 1
    components[10:20, 10:20] = 2
    work_width, work_height = work_grid_size(30.0, 30.0, 1200, 1200)

    work = resample_components(components, work_width, work_height)

    assert set(np.unique(work)) == set(np.unique(components))


def test_the_square_reports_a_width_of_its_side():
    assert inscribed_width_px(_square(8)) == 8.0


def test_the_square_of_an_odd_side_reports_a_width_one_work_pixel_wider():
    assert inscribed_width_px(_square(7)) == 8.0


def test_the_lower_bound_of_a_width_is_one_work_pixel_below_the_measure():
    assert inscribed_width_lower_bound_mm(0.8, WORK_SCALE) == pytest.approx(0.7)


def test_the_lower_bound_of_a_width_follows_the_scale_of_the_grid():
    assert inscribed_width_lower_bound_mm(0.8, WorkScale(0.05, 0.05)) == pytest.approx(
        0.75
    )


def test_the_width_of_a_distance_is_measured_with_the_geometric_mean_of_the_axes():
    # The width belongs to no axis, so it is measured against both of them at
    # once. A grid whose two axes differ is the only case that tells the
    # geometric mean from the value of one single axis.
    assert WorkScale(0.2, 0.05).mm_per_px == pytest.approx(0.1)


def test_the_lower_bound_of_a_width_follows_the_geometric_mean_of_the_axes():
    assert inscribed_width_lower_bound_mm(0.8, WorkScale(0.2, 0.05)) == pytest.approx(
        0.7
    )


def test_the_horizontal_stroke_reports_a_width_of_its_thickness():
    assert inscribed_width_px(_band(4, 21)) == 4.0


def test_the_vertical_stroke_reports_a_width_of_its_thickness():
    assert inscribed_width_px(_band(21, 4)) == 4.0


def test_the_single_pixel_reports_a_width_of_two_pixels():
    assert inscribed_width_px(np.ones((1, 1), dtype=bool)) == 2.0


def test_the_diagonal_stroke_reports_a_width_within_ten_percent():
    offset = 7
    thickness = (2 * offset + 1) / math.sqrt(2.0)

    width = inscribed_width_px(_diagonal_band(offset))

    assert abs(width - thickness) <= 0.10 * thickness


def test_the_perimeter_of_a_square_is_four_times_its_side():
    components = _grid([(1, 1, 1, 9, 9)], 10)

    perimeters = perimeters_mm(components, 1, WORK_SCALE)

    assert perimeters[1] == pytest.approx(4 * 8 / 10.0)


def test_the_perimeter_of_a_stroke_is_twice_its_length_plus_two():
    components = _grid([(1, 1, 1, 7, 2)], 10)

    perimeters = perimeters_mm(components, 1, WORK_SCALE)

    assert perimeters[1] == pytest.approx((2 * 6 + 2) / 10.0)


def test_the_perimeter_of_two_touching_regions_counts_the_shared_edge_on_both():
    components = _grid([(1, 1, 1, 4, 5), (2, 4, 1, 7, 5)], 10)

    perimeters = perimeters_mm(components, 2, WORK_SCALE)

    assert perimeters[1] == pytest.approx((2 * 4 + 2 * 3) / 10.0)
    assert perimeters[2] == pytest.approx((2 * 4 + 2 * 3) / 10.0)


def test_the_entry_of_the_background_in_the_perimeters_stays_empty():
    components = _grid([(1, 1, 1, 9, 9)], 10)

    perimeters = perimeters_mm(components, 1, WORK_SCALE)

    assert perimeters[0] == 0.0


def test_the_perimeter_of_a_region_is_unaffected_by_the_pixels_that_surround_it():
    # The same region, once alone in the background and once inside another region.
    alone = _grid([(1, 1, 1, 5, 5)], 10)
    surrounded = np.full((10, 10), 2, dtype=np.int32)
    surrounded[1:5, 1:5] = 1

    assert (
        perimeters_mm(surrounded, 2, WORK_SCALE)[1]
        == perimeters_mm(alone, 1, WORK_SCALE)[1]
    )


def test_the_perimeter_of_a_region_that_fills_the_grid_is_the_border_of_the_grid():
    components = np.ones((10, 10), dtype=np.int32)

    perimeters = perimeters_mm(components, 1, WORK_SCALE)

    assert perimeters[1] == pytest.approx(4.0)


def test_the_perimeter_of_a_region_at_the_border_counts_the_side_it_touches():
    components = np.ones((4, 4), dtype=np.int32)
    components[2:, :] = 2

    perimeters = perimeters_mm(components, 2, WORK_SCALE)

    # Four pixels of the top side, four of the bottom one and two on each side.
    assert perimeters[1] == pytest.approx((4 + 4 + 2 + 2) / 10.0)


def test_the_perimeter_of_a_region_in_the_middle_counts_no_border():
    components = np.zeros((10, 10), dtype=np.int32)
    components[3:7, 3:7] = 1

    perimeters = perimeters_mm(components, 1, WORK_SCALE)

    assert perimeters[1] == pytest.approx(16 / 10.0)


def test_the_horizontal_and_the_vertical_edges_are_measured_with_their_own_axis():
    components = np.zeros((10, 10), dtype=np.int32)
    components[3:8, 3:6] = 1

    perimeters = perimeters_mm(components, 1, WorkScale(0.2, 0.05))

    # A rectangle of three columns and five rows: ten vertical edges of
    # 0.05 mm and six horizontal edges of 0.2 mm. A square would publish the
    # same sum with the axes swapped, and the guard would hold nothing.
    assert perimeters[1] == pytest.approx(10 * 0.05 + 6 * 0.2)


def test_the_resampled_grid_keeps_every_region_of_the_source():
    components = _grid([(1, 0, 0, 10, 10), (2, 10, 0, 20, 20)], 20)

    work = resample_components(components, 10, 10)

    assert set(np.unique(work)) == {0, 1, 2}


def test_the_resampled_grid_repeats_the_pixels_of_the_source():
    components = _grid([(1, 0, 0, 10, 10), (2, 10, 10, 20, 20)], 20)

    work = resample_components(components, 10, 10)

    assert work[0, 0] == 1
    assert work[9, 9] == 2
    assert work[0, 9] == 0
    assert work[9, 0] == 0
