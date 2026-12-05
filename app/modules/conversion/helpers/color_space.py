"""The CIELAB (D65) space and the metric the palette is measured in.

The conversion is arithmetic over numpy arrays: the library carries no color
management dependency, so the whole space is described by the two matrices
below, the D65 white point of the 2-degree observer and the sRGB companding.
The two matrices are the ones the sRGB specification publishes, and the
inverse of the first one is the second, so the round trip returns the channel
it started from.
"""

import numpy as np

SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ]
)

XYZ_TO_SRGB = np.array(
    [
        [3.2404542, -1.5371385, -0.4985314],
        [-0.9692660, 1.8760108, 0.0415560],
        [0.0556434, -0.2040259, 1.0572252],
    ]
)

D65_WHITE_POINT = np.array([0.95047, 1.0, 1.08883])

_DELTA = 6.0 / 29.0
_DELTA_CUBED = _DELTA**3
_DELTA_SLOPE = 3.0 * _DELTA**2
_DELTA_OFFSET = 4.0 / 29.0
_DECODED_THRESHOLD = 0.04045
_DECODED_SLOPE = 12.92
_ENCODED_THRESHOLD = 0.0031308
_ENCODED_SLOPE = 12.92
_ENCODED_GAMMA = 2.4


def srgb_to_lab(pixels: np.ndarray) -> np.ndarray:
    """Return the CIELAB (D65) coordinates of the sRGB values given.

    `pixels` holds the sRGB channels in the 0-255 range and the result holds
    one `(L, a, b)` triple per pixel.
    """
    values = np.asarray(pixels, dtype=np.float64) / 255.0
    linear = _decode(values)
    xyz = linear @ SRGB_TO_XYZ.T
    f = _compand(xyz / D65_WHITE_POINT)
    lightness = 116.0 * f[:, 1] - 16.0
    a = 500.0 * (f[:, 0] - f[:, 1])
    b = 200.0 * (f[:, 1] - f[:, 2])
    return np.column_stack((lightness, a, b))


def lab_to_srgb(lab: np.ndarray) -> np.ndarray:
    """Return the sRGB values of the CIELAB coordinates given, in the 0-255 range."""
    values = np.asarray(lab, dtype=np.float64)
    fy = (values[:, 0] + 16.0) / 116.0
    fx = fy + values[:, 1] / 500.0
    fz = fy - values[:, 2] / 200.0
    scaled = np.column_stack((_expand(fx), _expand(fy), _expand(fz)))
    linear = (scaled * D65_WHITE_POINT) @ XYZ_TO_SRGB.T
    return np.clip(_encode(linear) * 255.0, 0.0, 255.0)


def delta_e76(a: np.ndarray, b: np.ndarray) -> float | np.ndarray:
    """Return the Euclidean distance between colors of the CIELAB space.

    The two arguments broadcast against each other, so a single color can be
    measured against a whole table of colors.
    """
    difference = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    distance = np.sqrt((difference * difference).sum(axis=-1))
    if distance.ndim == 0:
        return float(distance)
    return distance


def _decode(values: np.ndarray) -> np.ndarray:
    """Return the linear-light values of the sRGB values given."""
    low = values / _DECODED_SLOPE
    high = np.power(np.maximum(values + 0.055, 0.0) / 1.055, _ENCODED_GAMMA)
    return np.where(values <= _DECODED_THRESHOLD, low, high)


def _encode(linear: np.ndarray) -> np.ndarray:
    """Return the sRGB values of the linear-light values given."""
    low = linear * _ENCODED_SLOPE
    high = 1.055 * np.power(np.maximum(linear, 0.0), 1.0 / _ENCODED_GAMMA) - 0.055
    return np.where(linear <= _ENCODED_THRESHOLD, low, high)


def _compand(scaled: np.ndarray) -> np.ndarray:
    """Return the companded values of the scaled tristimulus values given."""
    high = np.power(np.maximum(scaled, 0.0), 1.0 / 3.0)
    low = scaled / _DELTA_SLOPE + _DELTA_OFFSET
    return np.where(scaled > _DELTA_CUBED, high, low)


def _expand(f: np.ndarray) -> np.ndarray:
    """Return the scaled tristimulus values of the companded values given."""
    high = f**3
    low = _DELTA_SLOPE * (f - _DELTA_OFFSET)
    return np.where(f > _DELTA, high, low)


__all__ = [
    "D65_WHITE_POINT",
    "SRGB_TO_XYZ",
    "XYZ_TO_SRGB",
    "delta_e76",
    "lab_to_srgb",
    "srgb_to_lab",
]
