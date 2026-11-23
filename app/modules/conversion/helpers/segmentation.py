"""The deterministic segmentation the classification and the area map share.

The capability needs contiguous regions before the thread palette exists, so it
brings its own: a deterministic k-means++ over the pixels of the image and a
run-based union-find that labels the 8-connected components of every quantized
color. The area map reuses this unit, so the project carries one segmentation
and not two.
"""

from dataclasses import dataclass

import numpy as np

from app.modules.conversion.helpers.classification_thresholds import (
    ASSIGNMENT_CHUNK_PIXELS,
    MAX_SAMPLE_PIXELS,
)

_LLOYD_ITERATIONS = 25
_EXCLUDED_LABEL = -1
_NO_REGION = 0


@dataclass(frozen=True)
class Region:
    """A contiguous area of one quantized color."""

    id: int
    label: int
    area_px: int
    bbox: tuple[int, int, int, int]
    first_pixel: tuple[int, int]


@dataclass(frozen=True)
class Segmentation:
    """The colors the image was grouped into and the regions they form."""

    labels: np.ndarray
    components: np.ndarray
    centers: np.ndarray
    regions: tuple[Region, ...]


def segment_image(
    pixels: np.ndarray, opaque: np.ndarray, max_colors: int, seed: int
) -> Segmentation:
    """Group the pixels of the image into colors and into contiguous regions.

    `pixels` is the RGB grid of the image and `opaque` the mask of the pixels
    that carry a color. The excluded pixels belong to no color and to no
    region.
    """
    height, width = pixels.shape[:2]
    flat = pixels[opaque]
    centers = _cluster(flat, max_colors, seed)
    labels = _labels(flat, centers, height, width, opaque)
    components, regions = _regions(labels)
    return Segmentation(
        labels=labels,
        components=components,
        centers=centers,
        regions=tuple(regions),
    )


def _cluster(flat: np.ndarray, max_colors: int, seed: int) -> np.ndarray:
    """Return the color centres of the pixels, in a canonical order.

    The centres are returned sorted by their color, so the label of a color
    does not depend on the order the algorithm happened to pick them in.
    """
    if len(flat) == 0:
        return np.zeros((max_colors, 3), dtype=np.float64)
    generator = np.random.default_rng(seed)
    sample_size = min(len(flat), MAX_SAMPLE_PIXELS)
    sample = flat[generator.choice(len(flat), size=sample_size, replace=False)].astype(
        np.float64
    )
    centers = _lloyd(sample, _initial_centers(sample, max_colors, generator))
    return centers[np.lexsort((centers[:, 2], centers[:, 1], centers[:, 0]))]


def _initial_centers(
    sample: np.ndarray, max_colors: int, generator: np.random.Generator
) -> np.ndarray:
    """Draw the centres with the k-means++ rule and the seeded generator."""
    centers = np.empty((max_colors, sample.shape[1]), dtype=np.float64)
    first = int(generator.integers(len(sample)))
    centers[0] = sample[first]
    closest = ((sample - centers[0]) ** 2).sum(axis=1)
    for index in range(1, max_colors):
        total = float(closest.sum())
        if total <= 0.0:
            # Every remaining pixel coincides with a centre, so the draw
            # cannot be weighted by a distance that is zero everywhere.
            centers[index] = sample[int(generator.integers(len(sample)))]
        else:
            chosen = int(generator.choice(len(sample), p=closest / total))
            centers[index] = sample[chosen]
        distance = ((sample - centers[index]) ** 2).sum(axis=1)
        np.minimum(closest, distance, out=closest)
    return centers


def _lloyd(sample: np.ndarray, centers: np.ndarray) -> np.ndarray:
    """Move the centres to the mean of the pixels they hold."""
    for _ in range(_LLOYD_ITERATIONS):
        labels = _assign(sample, centers)
        counts = np.bincount(labels, minlength=len(centers))
        updated = centers.copy()
        for index in range(len(centers)):
            if counts[index]:
                updated[index] = sample[labels == index].mean(axis=0)
        if np.array_equal(updated, centers):
            break
        centers = updated
    return centers


def _assign(pixels: np.ndarray, centers: np.ndarray) -> np.ndarray:
    """Return the index of the nearest centre of every pixel, in chunks.

    The distance matrix is built one chunk at a time, so the peak memory of the
    assignment does not grow with the size of the image.
    """
    labels = np.empty(len(pixels), dtype=np.int32)
    for start in range(0, len(pixels), ASSIGNMENT_CHUNK_PIXELS):
        block = pixels[start : start + ASSIGNMENT_CHUNK_PIXELS].astype(np.float64)
        distances = _distances(block, centers)
        labels[start : start + len(block)] = np.argmin(distances, axis=1)
    return labels


def _distances(block: np.ndarray, centers: np.ndarray) -> np.ndarray:
    """Return the squared distance of every pixel of the block to every centre."""
    block_norm = (block * block).sum(axis=1)[:, None]
    center_norm = (centers * centers).sum(axis=1)[None, :]
    return block_norm - 2.0 * block.dot(centers.T) + center_norm


def _labels(
    flat: np.ndarray,
    centers: np.ndarray,
    height: int,
    width: int,
    opaque: np.ndarray,
) -> np.ndarray:
    """Return the color label of every pixel of the image."""
    labels = np.full((height, width), _EXCLUDED_LABEL, dtype=np.int32)
    labels[opaque] = _assign(flat, centers)
    return labels


def _regions(labels: np.ndarray) -> tuple[np.ndarray, list[Region]]:
    """Label the 8-connected components of the colors and describe them."""
    height = labels.shape[0]
    parent: list[int] = []

    def find(node: int) -> int:
        root = node
        while parent[root] != root:
            root = parent[root]
        while parent[node] != root:
            parent[node], node = root, parent[node]
        return root

    def union(left: int, right: int) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root == right_root:
            return
        if left_root < right_root:
            parent[right_root] = left_root
        else:
            parent[left_root] = right_root

    row_values: list[np.ndarray] = []
    row_starts: list[np.ndarray] = []
    row_ends: list[np.ndarray] = []
    row_nodes: list[np.ndarray] = []
    previous: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    for y in range(height):
        values, starts, ends = _row_runs(labels[y])
        nodes = np.full(len(values), -1, dtype=np.int64)
        kept = values >= 0
        base = len(parent)
        count = int(kept.sum())
        parent.extend(range(base, base + count))
        nodes[kept] = np.arange(base, base + count, dtype=np.int64)
        _merge_with_previous_row(previous, values, starts, ends, nodes, union)
        previous = _runs_by_label(values, starts, ends, nodes)
        row_values.append(values)
        row_starts.append(starts)
        row_ends.append(ends)
        row_nodes.append(nodes)

    roots = _roots(parent)
    return _describe(labels.shape, row_values, row_starts, row_ends, row_nodes, roots)


def _merge_with_previous_row(
    previous: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]],
    values: np.ndarray,
    starts: np.ndarray,
    ends: np.ndarray,
    nodes: np.ndarray,
    union,
) -> None:
    """Join the runs of a row with the runs of the row above it.

    Two runs are joined when they touch, and the neighbourhood is the 8-point
    one: a run that meets the row above only at a corner belongs to the same
    region.
    """
    for label, indices in _indices_by_label(values).items():
        group = previous.get(label)
        if group is None:
            continue
        previous_starts, previous_ends, previous_nodes = group
        lows = np.searchsorted(previous_ends, starts[indices], side="left")
        highs = np.searchsorted(previous_starts, ends[indices], side="right")
        for position, index in enumerate(indices.tolist()):
            node = int(nodes[index])
            for candidate in range(int(lows[position]), int(highs[position])):
                union(node, int(previous_nodes[candidate]))


def _row_runs(row: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return the labels, the starts and the exclusive ends of the runs."""
    width = len(row)
    if width == 0:
        empty = np.empty(0, dtype=np.int32)
        return empty, empty, empty
    changes = np.flatnonzero(row[1:] != row[:-1]) + 1
    starts = np.concatenate(([0], changes)).astype(np.int32)
    ends = np.concatenate((changes, [width])).astype(np.int32)
    return row[starts].astype(np.int32), starts, ends


def _indices_by_label(values: np.ndarray) -> dict[int, np.ndarray]:
    """Return the indices of the runs of every color of a row.

    The runs are grouped in one pass: the labels are sorted once and the
    groups are read off the boundaries of the sorted values, so the cost of a
    row grows with the number of its runs and not with the number of its
    colors. The sort is stable, so the indices of a color keep the order of
    the row.
    """
    groups: dict[int, np.ndarray] = {}
    kept = np.flatnonzero(values >= 0)
    if kept.size == 0:
        return groups
    kept_values = values[kept]
    order = np.argsort(kept_values, kind="stable")
    sorted_values = kept_values[order]
    sorted_indices = kept[order]
    boundaries = np.flatnonzero(sorted_values[1:] != sorted_values[:-1]) + 1
    starts = np.concatenate(([0], boundaries))
    ends = np.concatenate((boundaries, [len(sorted_values)]))
    for start, end in zip(starts.tolist(), ends.tolist(), strict=True):
        groups[int(sorted_values[start])] = sorted_indices[start:end]
    return groups


def _runs_by_label(
    values: np.ndarray,
    starts: np.ndarray,
    ends: np.ndarray,
    nodes: np.ndarray,
) -> dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Return the runs of every color of a row, grouped by color."""
    groups: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for label, indices in _indices_by_label(values).items():
        groups[label] = (starts[indices], ends[indices], nodes[indices])
    return groups


def _roots(parent: list[int]) -> np.ndarray:
    """Return the root of every node of the union-find."""
    roots = np.array(parent, dtype=np.int64)
    while True:
        jumped = roots[roots]
        if np.array_equal(jumped, roots):
            return roots
        roots = jumped


def _describe(
    shape: tuple[int, int],
    row_values: list[np.ndarray],
    row_starts: list[np.ndarray],
    row_ends: list[np.ndarray],
    row_nodes: list[np.ndarray],
    roots: np.ndarray,
) -> tuple[np.ndarray, list[Region]]:
    """Give an identifier to every region and describe it.

    The regions are ordered by descending area and the ones of equal area by
    their first pixel, so the identifiers of the result do not depend on the
    order the labelling met the regions in.
    """
    values = np.concatenate(row_values) if row_values else np.empty(0, np.int32)
    starts = np.concatenate(row_starts) if row_starts else np.empty(0, np.int32)
    ends = np.concatenate(row_ends) if row_ends else np.empty(0, np.int32)
    nodes = np.concatenate(row_nodes) if row_nodes else np.empty(0, np.int64)
    rows = (
        np.concatenate(
            [np.full(len(row), y, dtype=np.int64) for y, row in enumerate(row_ends)]
        )
        if row_ends
        else np.empty(0, np.int64)
    )
    kept = nodes >= 0
    components = np.zeros(shape, dtype=np.int32)
    if not kept.any():
        return components, []

    region_roots = roots[nodes[kept]]
    lengths = (ends[kept] - starts[kept]).astype(np.float64)
    areas = np.bincount(region_roots, weights=lengths)
    unique_roots, first_indices = np.unique(region_roots, return_index=True)
    first_rows = rows[kept][first_indices]
    first_columns = starts[kept][first_indices]
    order = np.lexsort((first_columns, first_rows, -areas[unique_roots]))

    identifiers = np.zeros(len(roots), dtype=np.int32)
    identifiers[unique_roots[order]] = np.arange(
        1, len(unique_roots) + 1, dtype=np.int32
    )

    empty = np.iinfo(np.int64).max
    min_row = np.full(len(roots), empty, dtype=np.int64)
    max_row = np.full(len(roots), -1, dtype=np.int64)
    min_column = np.full(len(roots), empty, dtype=np.int64)
    max_column = np.full(len(roots), -1, dtype=np.int64)
    np.minimum.at(min_row, region_roots, rows[kept])
    np.maximum.at(max_row, region_roots, rows[kept])
    np.minimum.at(min_column, region_roots, starts[kept])
    np.maximum.at(max_column, region_roots, ends[kept] - 1)

    region_labels = values[kept][first_indices]
    regions: list[Region] = []
    for position in order.tolist():
        root = int(unique_roots[position])
        regions.append(
            Region(
                id=int(identifiers[root]),
                label=int(region_labels[position]),
                area_px=int(areas[root]),
                bbox=(
                    int(min_column[root]),
                    int(min_row[root]),
                    int(max_column[root]) + 1,
                    int(max_row[root]) + 1,
                ),
                first_pixel=(int(first_rows[position]), int(first_columns[position])),
            )
        )

    for y, row in enumerate(row_nodes):
        safe = np.where(row >= 0, row, 0)
        region_ids = np.where(row >= 0, identifiers[roots[safe]], _NO_REGION)
        components[y] = np.repeat(region_ids, row_ends[y] - row_starts[y])
    return components, regions


__all__ = ["Region", "Segmentation", "segment_image"]
