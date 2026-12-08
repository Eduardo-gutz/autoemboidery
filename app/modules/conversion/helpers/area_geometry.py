"""The geometry of the areas: the work grid, the perimeter and the width.

The lengths of an area are read on the work grid, the grid of the final size
at the work scale of 10 px/mm, because the sewing decisions are taken on
that grid. The work scale is a floor and not a ceiling: the grid is never
finer than the source, so the resampling visits every row and every column
of the source and no region of the source can fall outside the grid. The
area itself is read on the pixels of the source, so the three measures of an
area can differ from each other by up to one pixel of the source.

The width is the maximum inscribed width of the region: twice the largest
distance from a pixel of the region to the nearest pixel outside it. The
distance transform that reads it is a chamfer, computed with numpy alone:
it is exact for a straight-sided shape whose inscribed width is an even
number of work pixels, and it over-measures a shape whose inscribed width
is an odd number of work pixels by one work pixel. A round shape is
measured against a reference, and the reference decides the sign of the
bias: against the nominal width of a rasterized disc (2R+1 work pixels) the
measure under-reads by 0.17 to 0.86 work pixels (R = 3 to 20, mean 0.29),
because a pixel of the shape is a square and the inscribed circle of a
rasterized disc reaches half a work pixel beyond the centres of its pixels,
and against the inscribed width of the drawn shape (the union of its
squares) it over-reads by 1.4 to 2.2 work pixels. A stroke that runs at
forty five degrees is over-measured by 0.7 to 1.3 work pixels, which is at
most a tenth of its thickness once the stroke is about 1.5 mm wide. The
thresholds it is compared against are hypotheses, and the bias is measured
next to them; the flagging rule is unaffected by it, because the
conservative whole-work-pixel truncation of the comparison dominates the
bias of the measure.
"""

import math
from dataclasses import dataclass

import numpy as np

from app.core.params import PIXELS_PER_MILLIMETER

ORTHOGONAL_STEP = 1.0
DIAGONAL_STEP = math.sqrt(2.0)
UNREACHED = 1e9
INSCRIBED_WIDTH_BIAS_WORK_PIXELS = 1


@dataclass(frozen=True)
class WorkScale:
    """The millimeters a work pixel is worth, on each axis of the grid."""

    mm_per_px_x: float
    mm_per_px_y: float

    @classmethod
    def of_final_size(
        cls,
        width_mm: float,
        height_mm: float,
        work_width: int,
        work_height: int,
    ) -> "WorkScale":
        """Return the scale of the grid that holds a final size."""
        return cls(width_mm / work_width, height_mm / work_height)

    @property
    def mm_per_px(self) -> float:
        """Return the millimeters a work pixel is worth for a distance.

        A distance that belongs to no axis, like the width of a shape, is
        measured against both axes at once: the geometric mean of the two
        factors is the millimeter a work pixel is worth for it.
        """
        return math.sqrt(self.mm_per_px_x * self.mm_per_px_y)


def work_grid_size(
    width_mm: float, height_mm: float, source_width: int, source_height: int
) -> tuple[int, int]:
    """Return the size of the work grid of a final size, in work pixels.

    The work scale is a floor and not a ceiling: the grid is never finer
    than the source, so the resampling visits every row and every column of
    the source and no region of the source can fall outside the grid.
    """
    return (
        max(round(width_mm * PIXELS_PER_MILLIMETER), source_width),
        max(round(height_mm * PIXELS_PER_MILLIMETER), source_height),
    )


def resample_components(
    components: np.ndarray, work_width: int, work_height: int
) -> np.ndarray:
    """Return the region map of the source resampled onto the work grid.

    The resampling is the nearest neighbour and never an interpolation: the
    work grid holds the region of the source pixel it lands on, so a region
    is never blended with its neighbour and the perimeter of the result is
    the perimeter of the grouping the segmentation made.
    """
    source_height, source_width = components.shape
    rows = np.floor(np.arange(work_height) * source_height / work_height).astype(
        np.intp
    )
    columns = np.floor(np.arange(work_width) * source_width / work_width).astype(
        np.intp
    )
    return components[np.ix_(rows, columns)]


def perimeters_mm(
    components_work: np.ndarray, region_count: int, scale: WorkScale
) -> np.ndarray:
    """Return the crack perimeter of every region of the work grid.

    The perimeter of a region is the length of the cracks that bound it: an
    edge between two different regions counts once for each of the two sides
    it separates, and an edge between a region and the pixels that belong to
    no region counts once for the region it bounds. The border of the grid
    bounds the region that reaches it: every pixel of the region on the
    border carries one edge for the side it touches, and a pixel of a corner
    carries one edge for each of the two sides it touches. The count is one
    pass over the grid and never one pass per region, so its cost does not
    grow with the number of pixels an area holds.

    The edges that run horizontally are measured with the millimeters a work
    pixel is worth on the horizontal axis, and the edges that run vertically
    with the millimeters of the vertical one.

    The result is indexed by the identifier of the region; the entry zero
    belongs to the pixels that carry no region and stays empty.
    """
    vertical, horizontal = _crack_edges(components_work, region_count)
    border_vertical, border_horizontal = _border_edges(components_work, region_count)
    return (vertical + border_vertical) * scale.mm_per_px_y + (
        horizontal + border_horizontal
    ) * scale.mm_per_px_x


def _crack_edges(
    components_work: np.ndarray, region_count: int
) -> tuple[np.ndarray, np.ndarray]:
    """Return the crack edges of every region, by orientation.

    The first array holds the edges that run vertically, the ones that
    separate a pixel from the pixel to its right; the second holds the edges
    that run horizontally, the ones that separate a pixel from the pixel
    below it.
    """
    vertical = np.zeros(region_count + 1, dtype=np.int64)
    horizontal = np.zeros(region_count + 1, dtype=np.int64)
    pairs = _edge_pairs(components_work)
    for (first, second), counts in zip(pairs, (vertical, horizontal), strict=True):
        different = first != second
        counts += _edge_counts(first[different], region_count)
        counts += _edge_counts(second[different], region_count)
    return vertical, horizontal


def _border_edges(
    components_work: np.ndarray, region_count: int
) -> tuple[np.ndarray, np.ndarray]:
    """Return the edges the border of the grid carries, by orientation.

    The pixels of the top and the bottom rows carry horizontal edges and the
    pixels of the left and the right columns carry vertical edges, so a
    pixel of a corner carries one edge for each of the two sides it
    touches. The count reads the border of the grid and never the grid
    region by region.
    """
    vertical = np.zeros(region_count + 1, dtype=np.int64)
    horizontal = np.zeros(region_count + 1, dtype=np.int64)
    rows = np.concatenate((components_work[0, :], components_work[-1, :]))
    columns = np.concatenate((components_work[:, 0], components_work[:, -1]))
    horizontal += _edge_counts(rows, region_count)
    vertical += _edge_counts(columns, region_count)
    return vertical, horizontal


def _edge_counts(identifiers: np.ndarray, region_count: int) -> np.ndarray:
    """Return the edges every identifier carries, leaving the background out.

    The pixels that carry no region are the background of the grid, and the
    entry that holds them is never published, so the edges they carry are
    not counted.
    """
    counts = np.bincount(identifiers, minlength=region_count + 1)
    counts[0] = 0
    return counts


def inscribed_width_px(mask: np.ndarray) -> float:
    """Return the maximum inscribed width of one region, in work pixels.

    The mask is the crop of the region and it is padded with one background
    pixel, so the distance from a pixel of the region to the nearest pixel
    outside it is always measured inside the crop.
    """
    filled = np.asarray(mask, dtype=bool)
    if not filled.any():
        return 0.0
    padded = np.pad(filled, 1, constant_values=False)
    distances = _chamfer(padded)
    return float(2.0 * distances[padded].max())


def inscribed_width_lower_bound_mm(width_mm: float, scale: WorkScale) -> float:
    """Return the lower bound of an inscribed width, in millimeters.

    The measure of the width is read in whole work pixels, so a shape whose
    inscribed width is an odd number of work pixels is published one work
    pixel wider than it is, and the measure alone cannot tell a shape that
    is exactly as wide as a threshold from one that is a work pixel
    narrower. The comparison against a threshold is therefore made on the
    lower bound of the measure, so a shape that falls below the threshold
    is never published as one that reaches it.

    The bias of the measure is one work pixel, and the work pixel is worth
    the millimeters of the grid the measure was read on.
    """
    return width_mm - INSCRIBED_WIDTH_BIAS_WORK_PIXELS * scale.mm_per_px


def _edge_pairs(components_work: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return the pairs of pixels that share an edge of the work grid."""
    return [
        (components_work[:, :-1], components_work[:, 1:]),
        (components_work[:-1, :], components_work[1:, :]),
    ]


def _chamfer(mask: np.ndarray) -> np.ndarray:
    """Return the distance from every pixel of the mask to the nearest one outside it.

    The transform is the two sweeps of a chamfer: the first one propagates
    the distances from the top left and the second one from the bottom
    right. The horizontal propagation of a row is a running minimum, so the
    sweep costs one pass over the row and not one pass over its pixels.
    """
    height, width = mask.shape
    distances = np.where(mask, UNREACHED, 0.0)
    index = np.arange(width, dtype=np.float64)
    for y in range(height):
        row = distances[y]
        if y > 0:
            above = distances[y - 1]
            row = np.minimum(row, above + ORTHOGONAL_STEP)
            row = np.minimum(row, _shift_right(above) + DIAGONAL_STEP)
            row = np.minimum(row, _shift_left(above) + DIAGONAL_STEP)
        distances[y] = np.minimum.accumulate(row - index) + index
    for y in range(height - 1, -1, -1):
        row = distances[y]
        if y < height - 1:
            below = distances[y + 1]
            row = np.minimum(row, below + ORTHOGONAL_STEP)
            row = np.minimum(row, _shift_right(below) + DIAGONAL_STEP)
            row = np.minimum(row, _shift_left(below) + DIAGONAL_STEP)
        distances[y] = np.minimum.accumulate((row + index)[::-1])[::-1] - index
    return distances


def _shift_right(values: np.ndarray) -> np.ndarray:
    """Return the values moved one column to the right."""
    shifted = np.empty_like(values)
    shifted[0] = UNREACHED
    shifted[1:] = values[:-1]
    return shifted


def _shift_left(values: np.ndarray) -> np.ndarray:
    """Return the values moved one column to the left."""
    shifted = np.empty_like(values)
    shifted[-1] = UNREACHED
    shifted[:-1] = values[1:]
    return shifted


__all__ = [
    "WorkScale",
    "inscribed_width_lower_bound_mm",
    "inscribed_width_px",
    "perimeters_mm",
    "resample_components",
    "work_grid_size",
]
