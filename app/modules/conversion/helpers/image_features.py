"""The measurements the classification heuristics read.

Two of the six readings are taken on a fixed color cube and do not move with
the color cap: the class must not depend on the cap that the class itself
decides, or the resolution of the cap would have no fixed point.
"""

from dataclasses import dataclass

import numpy as np

from app.modules.conversion.helpers.classification_thresholds import (
    DEFAULT_THRESHOLDS,
    ClassificationThresholds,
)
from app.modules.conversion.helpers.segmentation import Region, Segmentation

_LUMA_RED = 0.299
_LUMA_GREEN = 0.587
_LUMA_BLUE = 0.114


@dataclass(frozen=True)
class Measurements:
    """The readings a verdict is taken from, at one scope.

    `content_ratio` is the reading of the image scope and `fill_ratio` the
    reading of the region scope; the scope that does not apply leaves them
    empty.
    """

    dominant_colors: int
    intermediate_ratio: float
    color_occupancy: float
    edge_density: float
    local_variance: float
    content_ratio: float | None = None
    fill_ratio: float | None = None
    excluded_pixels: int = 0


@dataclass(frozen=True)
class ImageFeatures:
    """The per-pixel quantities the measurements read.

    The cube cells and the dominant cells are computed over the whole image:
    a cell that holds a small share of the image is not a color mode of the
    image, and the pixels that rest on it are the ones that lie between the
    modes.
    """

    pixels: np.ndarray
    opaque: np.ndarray
    gradient: np.ndarray
    variance: np.ndarray
    cells: np.ndarray
    histogram: np.ndarray
    dominant_cells: np.ndarray
    cube_size: int
    excluded_pixels: int
    component_order: np.ndarray
    component_offsets: np.ndarray

    def region_indices(self, region_id: int) -> np.ndarray:
        """Return the flat indices of the pixels of a region."""
        return self.component_order[
            self.component_offsets[region_id] : self.component_offsets[region_id + 1]
        ]


def compute_image_features(
    pixels: np.ndarray,
    opaque: np.ndarray,
    segmentation: Segmentation,
    thresholds: ClassificationThresholds = DEFAULT_THRESHOLDS,
) -> ImageFeatures:
    """Read the per-pixel quantities of the image."""
    height, width = pixels.shape[:2]
    bits = thresholds.occupancy_grid_bits
    cube_size = 2 ** (3 * bits)
    cells = np.full((height, width), -1, dtype=np.int32)
    measured = pixels[opaque]
    cell_values = _cube_cells(measured, bits)
    cells[opaque] = cell_values
    histogram = np.bincount(cell_values, minlength=cube_size)
    dominant_cells = histogram >= thresholds.intermediate_ratio * len(cell_values)
    flat_components = segmentation.components.ravel()
    order = np.argsort(flat_components, kind="stable")
    counts = np.bincount(flat_components, minlength=len(segmentation.regions) + 1)
    offsets = np.concatenate(([0], np.cumsum(counts)))
    return ImageFeatures(
        pixels=pixels,
        opaque=opaque,
        gradient=_gradient_magnitude(pixels, opaque),
        variance=_local_variance(pixels, opaque, thresholds.local_window),
        cells=cells,
        histogram=histogram,
        dominant_cells=dominant_cells,
        cube_size=cube_size,
        excluded_pixels=int(pixels.shape[0] * pixels.shape[1] - len(measured)),
        component_order=order,
        component_offsets=offsets,
    )


def measure_image_scope(
    features: ImageFeatures,
    segmentation: Segmentation,
    thresholds: ClassificationThresholds = DEFAULT_THRESHOLDS,
) -> Measurements:
    """Read the measurements of the whole image."""
    labels = segmentation.labels[features.opaque]
    total = int(labels.size)
    if total == 0:
        return Measurements(
            0,
            0.0,
            0.0,
            0.0,
            0.0,
            content_ratio=0.0,
            excluded_pixels=features.excluded_pixels,
        )
    counts = np.bincount(labels, minlength=len(segmentation.centers))
    shares = counts / total
    gradient = features.gradient[features.opaque]
    variance = features.variance[features.opaque]
    cells = features.cells[features.opaque]
    return Measurements(
        dominant_colors=int((shares >= thresholds.min_dominant_share).sum()),
        intermediate_ratio=float((~features.dominant_cells[cells]).mean()),
        color_occupancy=float((features.histogram > 0).sum()) / features.cube_size,
        edge_density=float((gradient >= thresholds.edge_magnitude_threshold).mean()),
        local_variance=float(variance.mean()),
        content_ratio=float(1.0 - shares.max()),
        excluded_pixels=features.excluded_pixels,
    )


def measure_region_scope(
    features: ImageFeatures,
    segmentation: Segmentation,
    region: Region,
    thresholds: ClassificationThresholds = DEFAULT_THRESHOLDS,
) -> Measurements:
    """Read the measurements of the pixels of a region."""
    indices = features.region_indices(region.id)
    if len(indices) == 0:
        return Measurements(0, 0.0, 0.0, 0.0, 0.0, fill_ratio=0.0)
    cells = features.cells.ravel()[indices]
    labels = segmentation.labels.ravel()[indices]
    gradient = features.gradient.ravel()[indices]
    variance = features.variance.ravel()[indices]
    left, top, right, bottom = region.bbox
    bounding_area = max(right - left, 0) * max(bottom - top, 0)
    return Measurements(
        dominant_colors=int(np.unique(labels).size),
        intermediate_ratio=float((~features.dominant_cells[cells]).mean()),
        color_occupancy=float(np.unique(cells).size) / features.cube_size,
        edge_density=float((gradient >= thresholds.edge_magnitude_threshold).mean()),
        local_variance=float(variance.mean()),
        fill_ratio=float(region.area_px / bounding_area) if bounding_area else 0.0,
    )


def _cube_cells(pixels: np.ndarray, bits: int) -> np.ndarray:
    """Return the cell of the color cube every pixel falls in.

    The cells are packed with bit shifts instead of a table of keys, so the
    occupancy of a megapixel source costs one histogram and not a sort.
    """
    levels = (pixels >> (8 - bits)).astype(np.int32)
    return (levels[:, 0] << (2 * bits)) | (levels[:, 1] << bits) | levels[:, 2]


def _gradient_magnitude(pixels: np.ndarray, opaque: np.ndarray) -> np.ndarray:
    """Return the gradient magnitude of every pixel of the image.

    The magnitude is the largest per-channel sum of the absolute central
    differences, and the border of the image replicates its own edge. A
    difference against a transparent neighbour is not taken: a transparent
    pixel carries no color, so the bytes stored under the alpha are bytes the
    author cannot see.
    """
    padded = np.pad(pixels.astype(np.int16), ((1, 1), (1, 1), (0, 0)), mode="edge")
    opaque_padded = np.pad(opaque, ((1, 1), (1, 1)), mode="edge")
    horizontal = padded[1:-1, 2:, :] - padded[1:-1, :-2, :]
    vertical = padded[2:, 1:-1, :] - padded[:-2, 1:-1, :]
    horizontal = np.where(
        _opaque_pair(opaque_padded[1:-1, 2:], opaque_padded[1:-1, :-2])[:, :, None],
        horizontal,
        0,
    )
    vertical = np.where(
        _opaque_pair(opaque_padded[2:, 1:-1], opaque_padded[:-2, 1:-1])[:, :, None],
        vertical,
        0,
    )
    magnitude = np.abs(horizontal) + np.abs(vertical)
    return magnitude.max(axis=2).astype(np.float64)


def _opaque_pair(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    """Return the mask of the positions where both neighbours carry a color."""
    return left & right


def _local_variance(pixels: np.ndarray, opaque: np.ndarray, window: int) -> np.ndarray:
    """Return the variance of the luma of every window of the image.

    The window is centred on every pixel, the border of the image replicates
    its own edge and the transparent pixels are left out of the window: they
    carry no color, so a variance that counted them would measure bytes the
    author cannot see.
    """
    height, width = pixels.shape[:2]
    luma = _luma(pixels)
    radius = window // 2
    padded = np.pad(luma, ((radius, radius), (radius, radius)), mode="edge")
    opaque_padded = np.pad(opaque, ((radius, radius), (radius, radius)), mode="edge")
    total = np.zeros((height, width), dtype=np.float64)
    squares = np.zeros((height, width), dtype=np.float64)
    count = np.zeros((height, width), dtype=np.float64)
    for row in range(window):
        for column in range(window):
            values = padded[row : row + height, column : column + width]
            inside = opaque_padded[row : row + height, column : column + width]
            total += values * inside
            squares += values * values * inside
            count += inside
    counted = np.where(count > 0.0, count, 1.0)
    return squares / counted - (total / counted) ** 2


def _luma(pixels: np.ndarray) -> np.ndarray:
    """Return the luma of every pixel of the image."""
    values = pixels.astype(np.float64)
    return (
        _LUMA_RED * values[:, :, 0]
        + _LUMA_GREEN * values[:, :, 1]
        + _LUMA_BLUE * values[:, :, 2]
    )


__all__ = [
    "ImageFeatures",
    "Measurements",
    "compute_image_features",
    "measure_image_scope",
    "measure_region_scope",
]
