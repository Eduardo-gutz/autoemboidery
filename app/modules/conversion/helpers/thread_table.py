"""The thread tables of the fabric profiles and the validation of their rows.

The tables are the author's material and they are read on every call, so a
substituted table is visible on the next conversion without touching the
pipeline. There is no default palette and no fallback: a missing or a
malformed table fails explicitly, because a conversion that silently used
another palette would publish threads the author never chose.

The family vocabulary is not validated against the one this module knows:
a real catalogue may name its families differently, and the only rule a row
must satisfy is to name one.
"""

import csv
import math
import os
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import ValidationError
from app.core.params import ALLOWED_FABRICS
from app.core.utils import parse_hex_color
from app.modules.conversion.helpers.color_thresholds import THREADS_DIRECTORY_ENV_VAR

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
THREADS_DIRECTORY = "threads"
DATA_DIRECTORY = "data"

# The columns of the tables are the ones the brief fixes, and they carry the
# names of the code: the author reads a table next to the code that rejects
# it, and a second language between the two would only add a translation to
# keep in the head.
EXPECTED_COLUMNS = ("code", "name", "hex_srgb", "family", "max_stitch_length_mm")


@dataclass(frozen=True)
class Thread:
    """One row of the table of a fabric profile."""

    code: str
    name: str
    hex_srgb: str
    family: str
    max_stitch_length_mm: float


def thread_table_path(profile: str, directory: Path | str | None = None) -> Path:
    """Return the path of the table of the given profile.

    The directory of the tables is the one given, the one of the environment
    override or the one of the repository. The profile is checked against the
    fabrics of the library, because it names a file of that directory.
    """
    if profile not in ALLOWED_FABRICS:
        allowed = ", ".join(ALLOWED_FABRICS)
        raise ValidationError(
            f"Unknown fabric '{profile}': only {allowed} are supported."
        )
    return _threads_directory(directory) / f"{profile}.csv"


def load_thread_table(
    profile: str, directory: Path | str | None = None
) -> tuple[Thread, ...]:
    """Read the table of the given profile and validate every row of it.

    Every row is validated as it is read, so a table that carries a broken
    row fails as a whole instead of publishing a palette that is partly
    wrong. A table that holds no row at all is rejected too: a palette with
    no thread in it would blame the caller for a cap it never set.
    """
    path = thread_table_path(profile, directory)
    if not path.is_file():
        raise ValidationError(f"Thread table not found: {path}")
    # The tables are authored in editors that write a byte order mark, and the
    # mark would otherwise hide in the name of the first column.
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        _check_header(path, reader.fieldnames)
        threads: list[Thread] = []
        codes: set[str] = set()
        for line, row in enumerate(reader, start=2):
            threads.append(_read_row(path, line, row, codes))
    if not threads:
        raise ValidationError(f"Thread table {path}: the table holds no rows.")
    return tuple(threads)


def _threads_directory(directory: Path | str | None) -> Path:
    """Return the directory the tables are read from."""
    if directory is not None:
        return Path(directory)
    override = os.environ.get(THREADS_DIRECTORY_ENV_VAR)
    if override:
        return Path(override)
    return REPOSITORY_ROOT / DATA_DIRECTORY / THREADS_DIRECTORY


def _check_header(path: Path, fieldnames: list[str] | None) -> None:
    """Reject a table whose header does not carry the columns of the brief."""
    if not fieldnames:
        raise ValidationError(f"Thread table {path}: the header is empty.")
    for column in EXPECTED_COLUMNS:
        if column not in fieldnames:
            raise ValidationError(
                f"Thread table {path}: the column '{column}' is missing."
            )
    for column in fieldnames:
        if column not in EXPECTED_COLUMNS:
            raise ValidationError(
                f"Thread table {path}: the column '{column}' is not expected."
            )


def _read_row(
    path: Path, line: int, row: dict[str, str | None], codes: set[str]
) -> Thread:
    """Return the thread of one row of the table, rejecting any broken datum."""
    values = {column: (row.get(column) or "").strip() for column in EXPECTED_COLUMNS}
    code = values["code"]
    if not code:
        raise _reject(path, line, "code", "an empty value")
    if code in codes:
        raise _reject(path, line, "code", f"the duplicated code '{code}'")
    name = values["name"]
    if not name:
        raise _reject(path, line, "name", "an empty value")
    family = values["family"]
    if not family:
        raise _reject(path, line, "family", "an empty value")
    color = values["hex_srgb"]
    try:
        parse_hex_color(color)
    except ValidationError as exc:
        raise _reject(path, line, "hex_srgb", f"the invalid color '{color}'") from exc
    length = _stitch_length(path, line, values["max_stitch_length_mm"])
    codes.add(code)
    return Thread(
        code=code,
        name=name,
        hex_srgb=color,
        family=family,
        max_stitch_length_mm=length,
    )


def _stitch_length(path: Path, line: int, value: str) -> float:
    """Return the maximum stitch length of a row, rejecting any broken number."""
    try:
        length = float(value)
    except ValueError as exc:
        raise _reject(
            path, line, "max_stitch_length_mm", f"the invalid stitch length '{value}'"
        ) from exc
    if not math.isfinite(length):
        raise _reject(
            path,
            line,
            "max_stitch_length_mm",
            f"the non-finite stitch length '{value}'",
        )
    if not length > 0.0:
        raise _reject(
            path,
            line,
            "max_stitch_length_mm",
            f"the non-positive stitch length '{value}'",
        )
    return length


def _reject(path: Path, line: int, column: str, detail: str) -> ValidationError:
    """Return the rejection of a broken datum, naming the file and the datum."""
    return ValidationError(
        f"Thread table {path}: row {line} has {detail} in the column '{column}'."
    )


__all__ = [
    "EXPECTED_COLUMNS",
    "Thread",
    "load_thread_table",
    "thread_table_path",
]
