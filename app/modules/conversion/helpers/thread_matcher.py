"""The assignment of a color to the thread that stands closest to it.

The metric is the CIELAB distance of the color space and the choice is
always its minimum: the area map of a later stage assigns its threads with
this same helper over the same table, so both stages speak of one palette.
"""

import numpy as np

from app.core.errors import ValidationError
from app.core.utils import parse_hex_color
from app.modules.conversion.helpers.color_space import delta_e76, srgb_to_lab
from app.modules.conversion.helpers.thread_table import Thread


def nearest_thread(
    color_lab: np.ndarray, threads: tuple[Thread, ...]
) -> tuple[Thread, float]:
    """Return the thread of the table that stands closest to the color given.

    The distance is the CIELAB distance between the color and the color of
    the thread. An exact tie is broken by the code of the thread, so the
    choice does not depend on the order the rows of the table hold.
    """
    if not threads:
        raise ValidationError("A thread table with no rows assigns no thread.")
    distances = delta_e76(color_lab, _table_lab(threads))
    index = min(
        range(len(threads)),
        key=lambda position: (float(distances[position]), threads[position].code),
    )
    return threads[index], float(distances[index])


def _table_lab(threads: tuple[Thread, ...]) -> np.ndarray:
    """Return the CIELAB coordinates of the colors of the threads."""
    colors = np.array(
        [parse_hex_color(thread.hex_srgb) for thread in threads], dtype=np.float64
    )
    return srgb_to_lab(colors)


__all__ = ["nearest_thread"]
