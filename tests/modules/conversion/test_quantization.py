"""The seeded k-means++ that groups values in any color space."""

import numpy as np

from app.core.params import DEFAULT_SEED
from app.modules.conversion.helpers import quantization
from app.modules.conversion.helpers.quantization import Quantization, quantize

_LAB_GROUPS = (
    ([50.0, 0.0, 0.0], 10),
    ([80.0, 20.0, 30.0], 10),
    ([20.0, -10.0, 5.0], 10),
)


def _lab_matrix() -> np.ndarray:
    """Return a CIELAB matrix of three well separated groups."""
    rows = []
    for centre, count in _LAB_GROUPS:
        rows.extend([centre] * count)
    return np.array(rows, dtype=np.float64)


def test_quantize_returns_one_label_per_value():
    values = _lab_matrix()

    result = quantize(values, 3, DEFAULT_SEED)

    assert len(result.labels) == len(values)


def test_quantize_returns_the_requested_number_of_centers():
    result = quantize(_lab_matrix(), 3, DEFAULT_SEED)

    assert len(result.centers) == 3


def test_quantize_sorts_the_centers_by_their_three_columns():
    result = quantize(_lab_matrix(), 3, DEFAULT_SEED)

    ordered = result.centers[
        np.lexsort((result.centers[:, 2], result.centers[:, 1], result.centers[:, 0]))
    ]
    assert np.array_equal(result.centers, ordered)


def test_quantize_groups_every_value_under_its_nearest_center():
    result = quantize(_lab_matrix(), 3, DEFAULT_SEED)

    distances = np.linalg.norm(
        _lab_matrix()[:, None, :] - result.centers[None, :, :], axis=2
    )
    assert np.array_equal(result.labels, np.argmin(distances, axis=1))


def test_quantize_returns_the_same_labels_and_centers_for_the_same_seed():
    values = _lab_matrix()

    first = quantize(values, 3, DEFAULT_SEED)
    second = quantize(values, 3, DEFAULT_SEED)

    assert np.array_equal(first.labels, second.labels)
    assert np.array_equal(first.centers, second.centers)


def test_the_assignment_never_builds_a_block_larger_than_the_chunk(monkeypatch):
    sizes: list[int] = []
    original = quantization._distances

    def counting(block: np.ndarray, centers: np.ndarray) -> np.ndarray:
        sizes.append(len(block))
        return original(block, centers)

    monkeypatch.setattr(quantization, "_distances", counting)
    values = np.zeros((quantization.ASSIGNMENT_CHUNK_PIXELS * 2 + 10, 3))

    quantize(values, 2, DEFAULT_SEED)

    assert max(sizes) == quantization.ASSIGNMENT_CHUNK_PIXELS


def test_comparing_two_quantizations_compares_their_identity():
    first = Quantization(labels=np.zeros(2, dtype=np.int32), centers=np.zeros((1, 3)))
    second = Quantization(labels=np.zeros(2, dtype=np.int32), centers=np.zeros((1, 3)))

    comparison = first == second

    assert comparison is False
