"""The color map: the colors of the image and the threads that stand for them."""

import logging
import os
import socket
import sys
from pathlib import Path

import pytest
from PIL import Image

import app
from app.core.errors import UnsupportedImageError, ValidationError
from app.core.params import Params
from app.modules.conversion.helpers.color_thresholds import DEFAULT_COLOR_THRESHOLDS
from app.modules.conversion.helpers.thread_table import load_thread_table
from app.modules.conversion.services.color_map_service import color_map

HEADER = "code,name,hex_srgb,family,max_stitch_length_mm"
THREE_THREAD_ROWS = [
    "COT-001,White,#FFFFFF,white,4.0",
    "COT-002,Black,#000000,black,4.0",
    "COT-003,Medium Red,#C8102E,red,4.0",
]

NEAR_BLACK_TONES = ((20, 20, 20), (22, 22, 22), (24, 24, 24), (26, 26, 26))

DARK_TONES = (
    (10, 10, 10),
    (20, 20, 20),
    (30, 30, 30),
    (40, 40, 40),
    (50, 50, 50),
    (60, 60, 60),
)

TWO_DARK_THREADS_ROWS = [
    "COT-001,Deep Black,#0A0A0A,black,4.0",
    "COT-002,Dark Grey,#1A1A1A,grey,4.0",
    "COT-003,White,#FFFFFF,white,4.0",
    "COT-004,Medium Red,#C8102E,red,4.0",
    "COT-005,Deep Blue,#0F4C81,blue,4.0",
    "COT-006,Green,#00A14B,green,4.0",
    "COT-007,Yellow,#FFDF00,yellow,4.0",
    "COT-008,Magenta,#E4007F,magenta,4.0",
]

RESULT_KEYS = {
    "assigned_thread_count",
    "available_thread_count",
    "colors",
    "detected_color_count",
    "fabric",
    "max_colors",
    "max_colors_limited_by_table",
    "max_colors_source",
    "strong_simplification",
    "thread_range_source",
    "warnings",
}

COLOR_KEYS = {"color", "hex", "thread", "weight"}

THREAD_KEYS = {
    "code",
    "family",
    "hex_srgb",
    "max_stitch_length_mm",
    "name",
}

IGNORED_DIRECTORIES = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}

WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

_WRITTEN_FILES: list[str] = []


def _record_the_files_opened_for_writing(event: str, args: tuple) -> None:
    """Record the files the process opens for writing.

    The audit hook of the interpreter is the only way to tell a write the
    capability made from a file that somebody else touched: no metadata of a
    file tells the two apart.
    """
    if event != "open":
        return
    path, _, flags = args
    if not isinstance(path, str) or not flags & WRITE_FLAGS:
        return
    if any(part in IGNORED_DIRECTORIES for part in Path(path).parts):
        return
    _WRITTEN_FILES.append(path)


sys.addaudithook(_record_the_files_opened_for_writing)


@pytest.fixture
def near_black_image() -> Image.Image:
    """Four near-black tones that all fall on the same thread of the cotton table."""
    image = Image.new("RGB", (32, 32 * len(NEAR_BLACK_TONES)))
    for index, tone in enumerate(NEAR_BLACK_TONES):
        image.paste(Image.new("RGB", (32, 32), tone), (0, index * 32))
    return image


@pytest.fixture
def dark_tones_image() -> Image.Image:
    """Six dark tones that all fall on the two dark threads of the table."""
    image = Image.new("RGB", (32, 32 * len(DARK_TONES)))
    for index, tone in enumerate(DARK_TONES):
        image.paste(Image.new("RGB", (32, 32), tone), (0, index * 32))
    return image


async def test_the_color_map_returns_the_documented_keys(flat_logo):
    result = await color_map(flat_logo)

    assert set(result) == RESULT_KEYS


async def test_the_result_marks_the_thread_range_as_reference_material(flat_logo):
    result = await color_map(flat_logo)

    assert result["thread_range_source"] == "reference_range"


async def test_every_color_carries_exactly_the_documented_keys(flat_logo):
    result = await color_map(flat_logo)

    assert all(set(color) == COLOR_KEYS for color in result["colors"])


async def test_the_thread_of_a_color_carries_the_five_documented_fields(flat_logo):
    result = await color_map(flat_logo)

    assert all(set(color["thread"]) == THREAD_KEYS for color in result["colors"])


async def test_the_colors_are_ordered_by_descending_weight(flat_logo):
    result = await color_map(flat_logo)

    weights = [color["weight"] for color in result["colors"]]

    assert weights == sorted(weights, reverse=True)


async def test_the_published_weights_sum_to_one(flat_logo):
    result = await color_map(flat_logo)

    drift = abs(sum(color["weight"] for color in result["colors"]) - 1.0)
    assert drift < DEFAULT_COLOR_THRESHOLDS.weight_tolerance


async def test_the_published_weights_are_the_shares_of_the_opaque_pixels():
    image = Image.new("RGBA", (32, 32), (255, 0, 0, 0))
    image.paste(Image.new("RGBA", (16, 32), (0, 0, 0, 255)), (0, 0))

    result = await color_map(image)

    assert [color["weight"] for color in result["colors"]] == [1.0]


async def test_the_author_cap_limits_the_number_of_colors(flat_logo):
    result = await color_map(flat_logo, Params(max_colors=2))

    assert len(result["colors"]) <= 2


async def test_the_package_root_exports_the_color_map():
    assert app.color_map is color_map


def _write_table(
    directory: Path,
    rows: list[str] | None = None,
    profile: str = "cotton",
) -> Path:
    """Write a table of threads in the directory the tables are read from."""
    path = directory / f"{profile}.csv"
    lines = [HEADER, *(THREE_THREAD_ROWS if rows is None else rows)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _repository_snapshot() -> dict[str, int]:
    """Return the files of the repository with their size.

    The caches and the virtual environment are left out: the test run writes
    in them on its own and the capability must not be charged for it. The
    modification time is left out too: a file that was only touched was not
    written, and no metadata of a file tells the two apart.
    """
    root = Path(__file__).resolve().parents[3]
    snapshot: dict[str, int] = {}
    for directory, dirnames, filenames in root.walk(top_down=True):
        dirnames[:] = [name for name in dirnames if name not in IGNORED_DIRECTORIES]
        for name in filenames:
            path = directory / name
            snapshot[str(path.relative_to(root))] = path.stat().st_size
    return snapshot


def test_the_repository_snapshot_ignores_the_touch_of_a_file():
    """A file that was only touched was not written."""
    path = Path(__file__)
    original = path.stat()
    before = _repository_snapshot()
    try:
        os.utime(path, None)

        assert _repository_snapshot() == before
    finally:
        os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))


async def test_the_color_map_reports_a_missing_thread_table(
    flat_logo, monkeypatch, tmp_path
):
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    with pytest.raises(ValidationError) as failure:
        await color_map(flat_logo)

    assert str(tmp_path / "cotton.csv") in str(failure.value)


async def test_the_color_map_reports_a_malformed_thread_table(
    flat_logo, monkeypatch, tmp_path
):
    path = _write_table(tmp_path, ["COT-001,White,not-a-color,white,4.0"])
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    with pytest.raises(ValidationError) as failure:
        await color_map(flat_logo)

    message = str(failure.value)
    assert str(path) in message
    assert "not-a-color" in message


async def test_the_color_map_reports_a_thread_table_with_no_rows(
    flat_logo, monkeypatch, tmp_path
):
    path = _write_table(tmp_path, [])
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    with pytest.raises(ValidationError) as failure:
        await color_map(flat_logo)

    assert str(path) in str(failure.value)


async def test_the_effective_cap_never_exceeds_the_threads_of_the_profile(
    flat_logo, monkeypatch, tmp_path
):
    _write_table(tmp_path)
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    result = await color_map(flat_logo)

    assert result["max_colors"] == 3
    assert result["max_colors_limited_by_table"] is True
    assert result["available_thread_count"] == 3


async def test_asking_for_more_colors_than_the_profile_has_threads_is_trimmed(
    flat_logo, monkeypatch, tmp_path
):
    _write_table(tmp_path)
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    result = await color_map(flat_logo, Params(max_colors=8))

    assert result["max_colors"] == 3
    assert result["max_colors_source"] == "author"
    assert result["max_colors_limited_by_table"] is True


async def test_the_author_cap_is_the_effective_cap_when_the_table_is_larger(
    flat_logo,
):
    result = await color_map(flat_logo, Params(max_colors=4))

    assert result["max_colors"] == 4
    assert result["max_colors_source"] == "author"
    assert result["max_colors_limited_by_table"] is False


async def test_the_cap_of_the_class_is_the_effective_cap_when_the_author_gives_none(
    flat_logo,
):
    result = await color_map(flat_logo)

    assert result["max_colors"] == 8
    assert result["max_colors_source"] == "class"
    assert result["max_colors_limited_by_table"] is False


async def test_the_cap_of_the_class_of_a_gradient_is_fifteen(gradient_image):
    result = await color_map(gradient_image)

    assert result["max_colors"] == 15
    assert result["max_colors_source"] == "class"


async def test_the_result_names_the_fabric_profile_that_was_used(flat_logo):
    result = await color_map(flat_logo, Params(fabric="terry"))

    assert result["fabric"] == "terry"


async def test_the_detected_count_is_the_number_of_colors_of_the_palette(flat_logo):
    result = await color_map(flat_logo)

    assert result["detected_color_count"] == len(result["colors"])


async def test_the_assigned_count_is_the_number_of_distinct_threads(flat_logo):
    result = await color_map(flat_logo)

    assert result["assigned_thread_count"] == len(
        {color["thread"]["code"] for color in result["colors"]}
    )


async def test_a_palette_that_collapses_on_few_threads_is_strongly_simplified(
    near_black_image,
):
    result = await color_map(near_black_image, Params(max_colors=4))

    assert result["strong_simplification"] is True


async def test_the_strong_simplification_warning_carries_the_stable_code(
    caplog, near_black_image
):
    with caplog.at_level(logging.WARNING):
        await color_map(near_black_image, Params(max_colors=4))

    assert caplog.records[-1].code == "STRONG_SIMPLIFICATION"


async def test_the_strong_simplification_warning_carries_the_counts_of_the_palette(
    caplog, near_black_image
):
    with caplog.at_level(logging.WARNING):
        await color_map(near_black_image, Params(max_colors=4))

    record = caplog.records[-1]

    assert record.detected_color_count == 4
    assert record.assigned_thread_count == 1
    assert record.max_colors == 4


async def test_the_strong_simplification_notice_is_appended_to_the_warnings(
    near_black_image,
):
    result = await color_map(near_black_image, Params(max_colors=4))

    assert result["warnings"]


async def test_the_simplification_notice_names_a_single_thread_in_the_singular(
    near_black_image,
):
    result = await color_map(near_black_image, Params(max_colors=4))

    assert result["warnings"][-1] == (
        "Strong simplification of the color palette: 1 distinct thread "
        "for 4 detected colors."
    )


async def test_the_simplification_notice_names_many_threads_in_the_plural(
    dark_tones_image, monkeypatch, tmp_path
):
    _write_table(tmp_path, TWO_DARK_THREADS_ROWS)
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    result = await color_map(dark_tones_image, Params(max_colors=6))

    assert result["warnings"][-1] == (
        "Strong simplification of the color palette: 2 distinct threads "
        "for 6 detected colors."
    )


async def test_a_palette_that_keeps_its_threads_does_not_warn(caplog, flat_logo):
    with caplog.at_level(logging.WARNING):
        await color_map(flat_logo)

    assert not [
        record
        for record in caplog.records
        if getattr(record, "code", None) == "STRONG_SIMPLIFICATION"
    ]


def _forbidden_socket(*args, **kwargs):
    raise AssertionError("The color map must not open a socket.")


def _substituted_table(directory: Path, code: str) -> Path:
    """Copy the table of the cotton profile and move one of its threads to a green."""
    source = Path(__file__).resolve().parents[3] / "data" / "threads" / "cotton.csv"
    rows = []
    for line in source.read_text(encoding="utf-8").splitlines():
        fields = line.split(",")
        if fields[0] == code:
            fields[2] = "#00FF00"
        rows.append(",".join(fields))
    path = directory / "cotton.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _colors_and_weights(result: dict) -> list[tuple]:
    """Return the colors and the weights of a result, without the threads."""
    return [
        (color["color"], color["hex"], color["weight"]) for color in result["colors"]
    ]


async def test_the_color_map_accepts_an_already_open_image(flat_logo):
    result = await color_map(flat_logo)

    assert result["detected_color_count"] >= 1


async def test_the_color_map_accepts_the_supported_formats(supported_image_file):
    result = await color_map(supported_image_file)

    assert result["detected_color_count"] >= 1


async def test_the_color_map_rejects_a_format_the_library_does_not_support(gif_file):
    with pytest.raises(UnsupportedImageError) as failure:
        await color_map(gif_file)

    assert failure.value.code == "UNSUPPORTED_IMAGE"


async def test_the_color_map_rejects_parameters_that_break_the_contract(flat_logo):
    with pytest.raises(ValidationError) as failure:
        await color_map(flat_logo, Params(fabric="silk"))

    assert failure.value.code == "VALIDATION_ERROR"


async def test_the_color_map_works_without_a_final_size(flat_logo):
    result = await color_map(flat_logo, Params(max_colors=4))

    assert result["colors"]


async def test_two_calls_with_the_same_image_and_parameters_agree(flat_logo):
    first = await color_map(flat_logo, Params(max_colors=4))
    second = await color_map(flat_logo, Params(max_colors=4))

    assert first == second


async def test_the_same_image_in_a_file_and_in_memory_agrees(flat_logo, tmp_path):
    path = tmp_path / "logo.png"
    flat_logo.save(path)

    from_file = await color_map(path)
    from_memory = await color_map(flat_logo)

    assert from_file == from_memory


async def test_the_color_map_writes_no_file(flat_logo, tmp_path):
    path = tmp_path / "logo.png"
    flat_logo.save(path)
    before = sorted(item.name for item in tmp_path.iterdir())

    await color_map(path)

    assert sorted(item.name for item in tmp_path.iterdir()) == before


async def test_the_color_map_writes_no_file_in_the_repository(flat_logo):
    before = _repository_snapshot()
    written = len(_WRITTEN_FILES)

    await color_map(flat_logo)

    assert _WRITTEN_FILES[written:] == []
    assert _repository_snapshot() == before


async def test_the_color_map_opens_no_socket(flat_logo, monkeypatch):
    monkeypatch.setattr(socket, "socket", _forbidden_socket)

    result = await color_map(flat_logo)

    assert result["detected_color_count"] >= 1


@pytest.mark.parametrize("profile", ["cotton", "terry", "acrylic"])
async def test_the_thread_of_a_color_belongs_to_the_table_of_the_profile(
    flat_logo, profile
):
    result = await color_map(flat_logo, Params(fabric=profile))
    codes = {thread.code for thread in load_thread_table(profile)}

    assert all(color["thread"]["code"] in codes for color in result["colors"])


async def test_the_terry_profile_assigns_a_thread_of_a_narrower_gamut():
    pale = Image.new("RGB", (32, 32), (245, 163, 172))

    cotton = await color_map(pale, Params(fabric="cotton", max_colors=2))
    terry = await color_map(pale, Params(fabric="terry", max_colors=2))

    assert (
        cotton["colors"][0]["thread"]["hex_srgb"]
        != terry["colors"][0]["thread"]["hex_srgb"]
    )


@pytest.mark.parametrize(
    ("profile", "prefix"),
    [("cotton", "COT-"), ("terry", "TER-"), ("acrylic", "ACR-")],
)
async def test_the_thread_of_a_color_comes_from_the_table_of_its_profile(
    profile, prefix
):
    pale = Image.new("RGB", (32, 32), (245, 163, 172))

    result = await color_map(pale, Params(fabric=profile, max_colors=2))

    assert result["colors"][0]["thread"]["code"].startswith(prefix)


async def test_the_warning_of_the_colorless_image_reaches_the_color_map():
    result = await color_map(Image.new("RGBA", (32, 32), (255, 255, 255, 0)))

    assert any("opaque" in warning for warning in result["warnings"])


async def test_the_colorless_image_leaves_the_color_map_empty():
    result = await color_map(Image.new("RGBA", (32, 32), (255, 255, 255, 0)))

    assert result["detected_color_count"] == 0
    assert result["colors"] == []


async def test_substituting_the_content_of_a_table_changes_only_the_assignments(
    flat_logo, monkeypatch, tmp_path
):
    first = await color_map(flat_logo)
    _substituted_table(tmp_path, first["colors"][0]["thread"]["code"])
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    second = await color_map(flat_logo)

    assert _colors_and_weights(second) == _colors_and_weights(first)
    assert second["max_colors"] == first["max_colors"]
    assert second["colors"][0]["thread"]["code"] != first["colors"][0]["thread"]["code"]
