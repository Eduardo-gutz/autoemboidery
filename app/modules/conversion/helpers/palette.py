"""The palette of the color map: the colors of the image and their threads.

The pixels are grouped in the CIELAB space, because the brief asks the
quantization of the color map to happen in that space and not in the RGB
space the segmentation of the classification uses. The two groupings agree
on the number of colors and differ on the partition of the pixels.

The thread is assigned against the color that is published, and not against
the centre of the cluster: the published data is then exactly what the
assignment used, so the nearest thread of a color is verifiable from the
result alone.
"""

from dataclasses import dataclass

import numpy as np

from app.core.errors import ValidationError
from app.modules.conversion.helpers.color_space import lab_to_srgb, srgb_to_lab
from app.modules.conversion.helpers.quantization import quantize
from app.modules.conversion.helpers.thread_matcher import nearest_thread
from app.modules.conversion.helpers.thread_table import Thread


@dataclass(frozen=True)
class PaletteEntry:
    """One color of the image and the thread that stands for it."""

    color: tuple[int, int, int]
    hex: str
    weight: float
    thread: Thread


def build_palette(
    pixels: np.ndarray,
    opaque: np.ndarray,
    max_colors: int,
    seed: int,
    threads: tuple[Thread, ...],
) -> tuple[PaletteEntry, ...]:
    """Return the colors of the image and the thread that stands for each one.

    The entries are ordered by descending weight and the ties are broken by
    the centre of the cluster, so the order never depends on the thread
    table: substituting a table changes the assignments and nothing else.
    """
    entries, _ = build_palette_assignment(pixels, opaque, max_colors, seed, threads)
    return entries


def build_palette_assignment(
    pixels: np.ndarray,
    opaque: np.ndarray,
    max_colors: int,
    seed: int,
    threads: tuple[Thread, ...],
) -> tuple[tuple[PaletteEntry, ...], np.ndarray]:
    """Return the colors of the image and the entry every opaque pixel falls on.

    The assignment holds one index per opaque pixel, in the order the opaque
    pixels come in, and the index is the one of the published entry the
    pixel belongs to. The clusters of the grouping arrive sorted by their
    colour and the palette is published by descending weight, so the index
    of a cluster is not the index of its published entry: the assignment is
    remapped before it is published.

    The pixels that carry no colour belong to no entry and to no region, so
    the array holds an index for the opaque pixels only.
    """
    if max_colors < 1:
        raise ValidationError(f"The color cap must be at least 1, got {max_colors}.")
    visible = pixels[opaque]
    if len(visible) == 0:
        return (), np.empty(0, dtype=np.int32)
    quantization = quantize(srgb_to_lab(visible), max_colors, seed)
    counts = np.bincount(quantization.labels, minlength=len(quantization.centers))
    total = int(counts.sum())
    entries = []
    for index, center in enumerate(quantization.centers):
        count = int(counts[index])
        if count == 0:
            continue
        color = _published_color(center)
        thread, _ = nearest_thread(
            srgb_to_lab(np.array([color], dtype=np.float64))[0], threads
        )
        entry = PaletteEntry(
            color=color,
            hex=_hex(color),
            weight=count / total,
            thread=thread,
        )
        entries.append((entry, center, index))
    entries.sort(key=lambda item: (-item[0].weight, *item[1]))
    published = np.full(len(quantization.centers), -1, dtype=np.int32)
    for position, (_, _, cluster) in enumerate(entries):
        published[cluster] = position
    return (
        tuple(entry for entry, _, _ in entries),
        published[quantization.labels],
    )


def _published_color(center: np.ndarray) -> tuple[int, int, int]:
    """Return the sRGB color the centre of a cluster publishes."""
    srgb = lab_to_srgb(center.reshape(1, 3))[0]
    return (
        round(float(srgb[0])),
        round(float(srgb[1])),
        round(float(srgb[2])),
    )


def _hex(color: tuple[int, int, int]) -> str:
    """Return the hexadecimal notation of an sRGB color."""
    return "#{:02X}{:02X}{:02X}".format(*color)


__all__ = ["PaletteEntry", "build_palette", "build_palette_assignment"]
