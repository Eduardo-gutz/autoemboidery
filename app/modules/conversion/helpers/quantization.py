"""The seeded k-means++ that groups values in any color space.

The unit is agnostic to the space it clusters in: it takes a matrix of
`(N, C)` values and returns a label per value together with the centres of
the clusters. The same algorithm therefore groups the pixels of an image in
RGB and in CIELAB, and the project carries one clustering implementation
instead of one per space.
"""

from dataclasses import dataclass

import numpy as np

MAX_SAMPLE_PIXELS = 50000
ASSIGNMENT_CHUNK_PIXELS = 50000
LLOYD_ITERATIONS = 25


@dataclass(frozen=True, eq=False)
class Quantization:
    """The clusters the values were grouped into and the label of every value.

    The equality is left to the identity of the object: the fields hold
    arrays, and comparing them raises instead of telling whether two
    groupings are the same.
    """

    labels: np.ndarray
    centers: np.ndarray


def quantize(values: np.ndarray, max_colors: int, seed: int) -> Quantization:
    """Group the values given into at most `max_colors` clusters.

    The centres are returned sorted by their columns, so the label of a
    cluster does not depend on the order the algorithm happened to pick its
    centres in.
    """
    matrix = np.asarray(values)
    if len(matrix) == 0:
        return Quantization(
            labels=np.zeros(0, dtype=np.int32),
            centers=np.zeros((max_colors, matrix.shape[1]), dtype=np.float64),
        )
    centers = _cluster(matrix, max_colors, seed)
    return Quantization(labels=_assign(matrix, centers), centers=centers)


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
    for _ in range(LLOYD_ITERATIONS):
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


__all__ = [
    "ASSIGNMENT_CHUNK_PIXELS",
    "LLOYD_ITERATIONS",
    "MAX_SAMPLE_PIXELS",
    "Quantization",
    "quantize",
]
