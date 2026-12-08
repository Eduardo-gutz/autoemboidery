"""The area map: the areas of the image, their thread and their geometry."""

import inspect
import os
import socket
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

import app
from app.core.errors import UnsupportedImageError, ValidationError
from app.core.params import Params
from app.core.utils import parse_hex_color
from app.modules.conversion.helpers import cap_resolution
from app.modules.conversion.helpers.palette import PaletteEntry
from app.modules.conversion.helpers.thread_table import load_thread_table
from app.modules.conversion.services import area_map_service
from app.modules.conversion.services.area_map_service import area_map
from app.modules.conversion.services.classification_service import classify_image

TRANSPARENT = (255, 255, 255, 0)
BLACK = (0, 0, 0, 255)
MEDIUM_RED = (200, 16, 46, 255)
NEAR_RED = (208, 20, 50, 255)

HEADER = "code,name,hex_srgb,family,max_stitch_length_mm"
THREE_THREAD_ROWS = [
    "COT-001,White,#FFFFFF,white,4.0",
    "COT-002,Black,#000000,black,4.0",
    "COT-003,Medium Red,#C8102E,red,4.0",
]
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
DARK_TONES = (
    (10, 10, 10),
    (20, 20, 20),
    (30, 30, 30),
    (40, 40, 40),
    (50, 50, 50),
    (60, 60, 60),
)

IGNORED_DIRECTORIES = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}

WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


class _WriteRecorder:
    """Record the files the process opens for writing while a test arms it.

    The audit hook of the interpreter is the only way to tell a write the
    capability made from a file that somebody else touched: no metadata of a
    file tells the two apart. The interpreter never removes a hook, so it is
    installed by the test that needs it and the recording is scoped to the
    call that test makes: importing the module changes nothing.
    """

    def __init__(self) -> None:
        self._written: list[str] = []
        self._armed = False
        self._installed = False

    def install(self) -> None:
        """Install the audit hook, once, so the import of the module changes nothing."""
        if self._installed:
            return
        sys.addaudithook(self)
        self._installed = True

    def arm(self) -> None:
        """Start recording the files the process opens for writing."""
        self._written.clear()
        self._armed = True

    def disarm(self) -> None:
        """Stop recording, so the rest of the session is left untouched."""
        self._armed = False

    @property
    def written(self) -> list[str]:
        """Return the files recorded since the recorder was armed."""
        return list(self._written)

    def __call__(self, event: str, args: tuple) -> None:
        """Record the files the process opens for writing."""
        if not self._armed or event != "open":
            return
        path, _, flags = args
        if not isinstance(path, str) or not flags & WRITE_FLAGS:
            return
        if any(part in IGNORED_DIRECTORIES for part in Path(path).parts):
            return
        self._written.append(path)


_RECORDER = _WriteRecorder()

TOP_LEVEL_KEYS = {
    "areas",
    "area_count",
    "distinct_thread_count",
    "fabric",
    "max_colors",
    "max_colors_source",
    "max_colors_limited_by_table",
    "strong_simplification",
    "warnings",
}

AREA_KEYS = {
    "id",
    "area_px",
    "area_mm2",
    "bbox",
    "perimeter_mm",
    "width_mm",
    "thread",
    "palette_color",
    "palette_hex",
    "kind",
    "priority",
    "detail_notices",
}

THREAD_KEYS = {
    "code",
    "name",
    "hex_srgb",
    "family",
    "max_stitch_length_mm",
}


def transparent_canvas(size: tuple[int, int] = (64, 64)) -> Image.Image:
    """Return a canvas whose pixels carry no colour: they belong to no area."""
    return Image.new("RGBA", size, TRANSPARENT)


def two_squares() -> Image.Image:
    """Return two black squares on a canvas that carries no colour."""
    image = transparent_canvas()
    draw = ImageDraw.Draw(image)
    draw.rectangle((4, 4, 19, 19), fill=BLACK)
    draw.rectangle((40, 40, 55, 55), fill=BLACK)
    return image


def one_square() -> Image.Image:
    """Return a single black square on a canvas that carries no colour."""
    image = transparent_canvas()
    ImageDraw.Draw(image).rectangle((8, 8, 23, 23), fill=BLACK)
    return image


def opaque_pixels(image: Image.Image) -> int:
    """Return the number of pixels of the image that carry a colour."""
    array = np.asarray(image.convert("RGBA"))
    return int((array[:, :, 3] > 0).sum())


def tiny_square() -> Image.Image:
    """Return a single pixel on a canvas that carries no colour."""
    image = transparent_canvas()
    ImageDraw.Draw(image).rectangle((10, 10, 10, 10), fill=BLACK)
    return image


def two_halves() -> Image.Image:
    """Return one shape of two colours: its halves touch and never separate."""
    image = transparent_canvas()
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 8, 39, 39), fill=MEDIUM_RED)
    draw.rectangle((40, 8, 55, 39), fill=NEAR_RED)
    return image


def narrow_shape() -> Image.Image:
    """Return a shape of seven pixels on a grid of one work pixel per pixel."""
    image = transparent_canvas((300, 300))
    ImageDraw.Draw(image).rectangle((10, 10, 16, 16), fill=BLACK)
    return image


def even_narrow_shape() -> Image.Image:
    """Return a shape of eight pixels on a grid of one work pixel per pixel."""
    image = transparent_canvas((300, 300))
    ImageDraw.Draw(image).rectangle((10, 10, 17, 17), fill=BLACK)
    return image


def solid_image(size: int) -> Image.Image:
    """Return a canvas of one single color."""
    return Image.new("RGB", (size, size), (255, 255, 255))


def square_image(size: int, side: int) -> Image.Image:
    """Return a canvas whose black square never reaches the border."""
    image = solid_image(size)
    offset = (size - side) // 2
    ImageDraw.Draw(image).rectangle(
        (offset, offset, offset + side - 1, offset + side - 1), fill=BLACK
    )
    return image


def stroke_image(size: int, thickness: int) -> Image.Image:
    """Return a canvas whose black stroke runs across the whole width."""
    image = solid_image(size)
    ImageDraw.Draw(image).rectangle(
        (0, size // 2, size - 1, size // 2 + thickness - 1), fill=BLACK
    )
    return image


def _png_of_sixteen_bits_per_channel() -> bytes:
    """Return the bytes of a PNG whose samples carry sixteen bits per channel.

    Pillow cannot write one, and the library has to reject a file whose
    header declares a precision it cannot measure, so the bytes are built
    here: an IHDR that declares sixteen bits and one row of samples.
    """

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", 2, 1, 16, 2, 0, 0, 0)
    samples = struct.pack(">HHHHHH", 0x1122, 0x3355, 0x5555, 0x1122, 0x3355, 0x5555)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00" + samples))
        + chunk(b"IEND", b"")
    )


def _image_of_mode(mode: str) -> Image.Image:
    """Return an image of the given mode that carries a colour."""
    if mode == "LA":
        return Image.new("LA", (32, 32), (128, 255))
    if mode == "RGBA":
        return Image.new("RGBA", (32, 32), (10, 20, 30, 255))
    if mode == "P":
        image = Image.new("P", (32, 32), 1)
        image.putpalette(
            [channel for index in range(256) for channel in (index, index, index)]
        )
        return image
    return Image.new(mode, (32, 32))


def thin_lines_image(size: int = 400, lines: int = 40) -> Image.Image:
    """Return a canvas whose black lines are one pixel wide."""
    image = solid_image(size)
    draw = ImageDraw.Draw(image)
    for index in range(lines):
        column = 3 + index * 10
        draw.line((column, 10, column, size - 11), fill=BLACK, width=1)
    return image


def dark_tones_image() -> Image.Image:
    """Six dark tones that all fall on the two dark threads of the table."""
    image = Image.new("RGB", (32, 32 * len(DARK_TONES)))
    for index, tone in enumerate(DARK_TONES):
        image.paste(Image.new("RGB", (32, 32), tone), (0, index * 32))
    return image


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


def _forbidden_socket(*args, **kwargs):
    raise AssertionError("The area map must not open a socket.")


def _two_entries() -> tuple[PaletteEntry, ...]:
    """Return two palette entries that carry two different threads."""
    first, second = load_thread_table("cotton")[:2]
    return (
        PaletteEntry(
            color=parse_hex_color(first.hex_srgb),
            hex=first.hex_srgb,
            weight=0.75,
            thread=first,
        ),
        PaletteEntry(
            color=parse_hex_color(second.hex_srgb),
            hex=second.hex_srgb,
            weight=0.25,
            thread=second,
        ),
    )


def _palette_with_opposite_majorities(entries: tuple[PaletteEntry, ...]):
    """Return a palette builder that splits the pixels of every region.

    The pixels of the image come in the order of the rows, so the first
    region of the image is the first half of them and the second region is
    the second half. The first region gets a majority of three parts out of
    four for the first entry and the second one gets it for the second
    entry, so the two regions vote for two different entries.
    """

    def _build(pixels, opaque, max_colors, seed, threads):
        total = int(opaque.sum())
        region_size = total // 2
        assignment = np.empty(total, dtype=np.int32)
        assignment[: 3 * region_size // 4] = 0
        assignment[3 * region_size // 4 : region_size] = 1
        assignment[region_size : region_size + region_size // 4] = 0
        assignment[region_size + region_size // 4 :] = 1
        return entries, assignment

    return _build


def _palette_with_an_even_split(entries: tuple[PaletteEntry, ...]):
    """Return a palette builder that splits the pixels of the image in half."""

    def _build(pixels, opaque, max_colors, seed, threads):
        total = int(opaque.sum())
        assignment = np.empty(total, dtype=np.int32)
        assignment[: total // 2] = 0
        assignment[total // 2 :] = 1
        return entries, assignment

    return _build


def _geometry_of(result: dict) -> list[tuple]:
    """Return the geometry every area of a result carries."""
    return [
        (
            area["area_px"],
            area["bbox"],
            area["area_mm2"],
            area["perimeter_mm"],
            area["width_mm"],
        )
        for area in result["areas"]
    ]


def _perimeters_of(result: dict) -> list[float | None]:
    """Return the perimeter every area of a result carries."""
    return [area["perimeter_mm"] for area in result["areas"]]


def _oriented(image: Image.Image) -> Image.Image:
    """Return a copy of the image with the orientation tag of a rotated photo.

    The copy is what keeps the caller's image free of the tag: an image that
    carries it is measured on its visible axis, so the stored raster and the
    visible one would be the same measurement.
    """
    oriented = image.copy()
    exif = oriented.getexif()
    exif[0x0112] = 6
    oriented.info["exif"] = exif.tobytes()
    return oriented


FINAL_SIZE = Params(width_mm=32.0, height_mm=32.0)
NARROW_FINAL_SIZE = Params(width_mm=30.0, height_mm=30.0)


async def test_the_area_map_is_a_coroutine():
    assert inspect.iscoroutinefunction(area_map)


async def test_the_area_map_is_published_in_the_public_surface():
    assert app.area_map is area_map


async def test_the_result_publishes_the_documented_key_set():
    result = await area_map(two_squares())

    assert set(result) == TOP_LEVEL_KEYS


async def test_an_area_publishes_the_whole_documented_key_set():
    result = await area_map(two_squares())

    assert set(result["areas"][0]) == AREA_KEYS


async def test_a_thread_block_publishes_the_five_fields_of_the_thread():
    result = await area_map(two_squares())

    assert set(result["areas"][0]["thread"]) == THREAD_KEYS


async def test_the_area_map_accepts_a_filesystem_path(png_file: Path):
    result = await area_map(png_file)

    assert result["area_count"] >= 1


async def test_two_separated_shapes_give_two_areas():
    result = await area_map(two_squares())

    assert len(result["areas"]) == 2


async def test_one_continuous_shape_gives_one_area():
    result = await area_map(one_square())

    assert len(result["areas"]) == 1


async def test_a_continuous_shape_of_two_colours_gives_two_areas():
    result = await area_map(two_halves())

    assert len(result["areas"]) == 2


async def test_two_contiguous_areas_that_share_a_thread_stay_two_areas():
    result = await area_map(two_halves())

    codes = [area["thread"]["code"] for area in result["areas"]]

    assert len(codes) == 2
    assert codes[0] == codes[1]


async def test_the_sum_of_the_pixel_areas_is_the_number_of_opaque_pixels():
    image = two_squares()

    result = await area_map(image)

    assert sum(area["area_px"] for area in result["areas"]) == opaque_pixels(image)


async def test_without_a_final_size_the_three_millimetric_measures_are_none():
    result = await area_map(two_squares())

    assert all(area["area_mm2"] is None for area in result["areas"])
    assert all(area["perimeter_mm"] is None for area in result["areas"])
    assert all(area["width_mm"] is None for area in result["areas"])


async def test_the_area_identifiers_are_the_identifiers_of_the_regions():
    result = await area_map(two_squares())

    assert [area["id"] for area in result["areas"]] == [1, 2]


async def test_the_areas_arrive_by_descending_pixel_area():
    result = await area_map(two_squares())

    areas = [area["area_px"] for area in result["areas"]]

    assert areas == sorted(areas, reverse=True)


async def test_the_thread_of_an_area_belongs_to_the_table_of_the_profile():
    result = await area_map(two_squares())

    assert all(area["thread"]["code"].startswith("COT-") for area in result["areas"])


async def test_the_thread_of_an_area_is_the_one_of_the_palette_colour_that_covers_the_majority(
    monkeypatch,
):
    entries = _two_entries()
    monkeypatch.setattr(
        area_map_service,
        "build_palette_assignment",
        _palette_with_opposite_majorities(entries),
    )

    result = await area_map(two_squares())

    by_position = {area["bbox"][:2]: area for area in result["areas"]}
    assert by_position[(4, 4)]["thread"]["code"] == entries[0].thread.code
    assert by_position[(40, 40)]["thread"]["code"] == entries[1].thread.code


async def test_the_tie_of_the_vote_goes_to_the_first_published_entry(monkeypatch):
    entries = _two_entries()
    monkeypatch.setattr(
        area_map_service,
        "build_palette_assignment",
        _palette_with_an_even_split(entries),
    )

    result = await area_map(one_square())

    assert result["areas"][0]["thread"]["code"] == entries[0].thread.code


async def test_the_result_publishes_the_count_of_areas():
    result = await area_map(two_squares())

    assert result["area_count"] == 2


async def test_the_result_publishes_the_count_of_distinct_threads():
    result = await area_map(two_squares())

    assert result["distinct_thread_count"] == 1


async def test_the_result_publishes_the_fabric_profile():
    result = await area_map(two_squares())

    assert result["fabric"] == "cotton"


async def test_the_result_publishes_the_effective_cap():
    result = await area_map(two_squares())

    assert result["max_colors"] == 8


async def test_the_table_of_the_profile_shortens_the_effective_cap(
    monkeypatch, tmp_path: Path
):
    _write_table(tmp_path)
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    result = await area_map(two_squares())

    assert result["max_colors"] == 3
    assert result["max_colors_limited_by_table"] is True


async def test_the_result_publishes_the_source_of_the_effective_cap():
    result = await area_map(two_squares())

    assert result["max_colors_source"] == "class"


async def test_the_area_in_square_millimeters_is_the_one_the_classification_publishes():
    image = one_square()

    result = await area_map(image, FINAL_SIZE)
    classification = await classify_image(image, FINAL_SIZE)

    published = {
        region["id"]: region["area_mm2"] for region in classification["regions"]
    }
    assert {area["id"]: area["area_mm2"] for area in result["areas"]} == published


@pytest.mark.parametrize("force_class", ["flat", "gradient", "line", "photo"])
async def test_the_class_and_the_priority_of_an_area_are_the_ones_of_the_classification(
    gradient_image, force_class
):
    params = Params(width_mm=32.0, height_mm=32.0, force_class=force_class)

    areas = await area_map(gradient_image, params)
    classification = await classify_image(gradient_image, params)

    published = {
        region["id"]: (region["kind"], region["priority"])
        for region in classification["regions"]
    }
    assert {
        area["id"]: (area["kind"], area["priority"]) for area in areas["areas"]
    } == published


async def test_another_fabric_profile_changes_the_threads_and_leaves_the_geometry_untouched():
    image = Image.new("RGB", (32, 32), (245, 163, 172))

    cotton = await area_map(
        image, Params(width_mm=32.0, height_mm=32.0, fabric="cotton")
    )
    terry = await area_map(image, Params(width_mm=32.0, height_mm=32.0, fabric="terry"))

    assert cotton["areas"][0]["thread"]["code"] != terry["areas"][0]["thread"]["code"]
    assert _geometry_of(cotton) == _geometry_of(terry)


async def test_the_areas_of_two_sizes_are_proportional_to_the_square_of_the_size():
    image = one_square()

    small = await area_map(image, Params(width_mm=32.0, height_mm=32.0))
    large = await area_map(image, Params(width_mm=64.0, height_mm=64.0))

    assert large["areas"][0]["area_mm2"] == pytest.approx(
        small["areas"][0]["area_mm2"] * 4.0
    )


async def test_the_width_of_a_square_is_close_to_its_side():
    result = await area_map(one_square(), FINAL_SIZE)

    assert result["areas"][0]["width_mm"] == pytest.approx(8.0, abs=0.2)


async def test_the_perimeter_of_a_square_is_its_four_sides():
    result = await area_map(one_square(), FINAL_SIZE)

    assert result["areas"][0]["perimeter_mm"] == pytest.approx(32.0, abs=0.2)


async def test_no_area_publishes_a_width_of_zero_when_the_source_is_finer_than_the_grid():
    result = await area_map(thin_lines_image(), Params(width_mm=30.0, height_mm=30.0))

    assert all(area["width_mm"] != 0.0 for area in result["areas"])


async def test_no_notice_publishes_a_negative_measure():
    result = await area_map(thin_lines_image(), Params(width_mm=30.0, height_mm=30.0))

    measures = [
        notice["measure"]
        for area in result["areas"]
        for notice in area["detail_notices"]
    ]

    assert all(measure >= 0.0 for measure in measures)


async def test_the_perimeter_of_a_solid_image_is_the_border_of_the_grid():
    result = await area_map(solid_image(200), Params(width_mm=100.0, height_mm=100.0))

    assert result["areas"][0]["perimeter_mm"] == pytest.approx(400.0)


async def test_the_perimeter_of_an_interior_square_is_its_four_sides():
    result = await area_map(
        square_image(200, 50), Params(width_mm=100.0, height_mm=100.0)
    )
    square = min(result["areas"], key=lambda area: area["area_px"])

    assert square["perimeter_mm"] == pytest.approx(100.0)


async def test_the_width_of_a_stroke_is_measured_with_the_scale_of_the_grid():
    result = await area_map(
        stroke_image(2400, 10), Params(width_mm=100.0, height_mm=100.0)
    )
    stroke = min(result["areas"], key=lambda area: area["area_px"])

    assert stroke["width_mm"] == pytest.approx(0.4166666667, abs=1e-9)
    notice = next(
        notice
        for notice in stroke["detail_notices"]
        if notice["rule"] == "below_min_width"
    )
    assert notice["measure"] == pytest.approx(0.375)


async def test_the_published_width_of_a_shape_whose_true_width_is_odd_reads_one_work_pixel_wider():
    result = await area_map(narrow_shape(), NARROW_FINAL_SIZE)

    assert result["areas"][0]["width_mm"] == pytest.approx(0.8)


async def test_a_region_smaller_than_three_square_millimeters_is_published():
    result = await area_map(tiny_square(), FINAL_SIZE)

    assert len(result["areas"]) == 1


async def test_an_area_below_the_minimum_is_flagged_with_the_rule_that_triggered_it():
    result = await area_map(tiny_square(), FINAL_SIZE)

    rules = [notice["rule"] for notice in result["areas"][0]["detail_notices"]]

    assert rules == ["below_min_area", "below_min_width"]


async def test_a_shape_narrower_than_the_minimum_is_flagged_even_when_the_published_width_reaches_it():
    result = await area_map(narrow_shape(), NARROW_FINAL_SIZE)

    rules = [notice["rule"] for notice in result["areas"][0]["detail_notices"]]

    assert "below_min_width" in rules


async def test_a_shape_of_exactly_the_minimum_width_is_flagged_even_though_its_published_width_reaches_it():
    result = await area_map(even_narrow_shape(), NARROW_FINAL_SIZE)

    area = result["areas"][0]
    rules = [notice["rule"] for notice in area["detail_notices"]]

    assert area["width_mm"] == pytest.approx(0.8)
    assert "below_min_width" in rules


async def test_the_flag_carries_the_measure_that_triggered_it():
    result = await area_map(tiny_square(), FINAL_SIZE)

    notice = result["areas"][0]["detail_notices"][0]

    assert notice["measure"] == pytest.approx(0.25)
    assert notice["threshold"] == 3.0
    assert notice["unit"] == "mm2"


async def test_the_flag_of_the_width_carries_the_lower_bound_that_triggered_it():
    result = await area_map(narrow_shape(), NARROW_FINAL_SIZE)

    notice = next(
        notice
        for notice in result["areas"][0]["detail_notices"]
        if notice["rule"] == "below_min_width"
    )

    assert notice["measure"] == pytest.approx(0.7)
    assert notice["threshold"] == 0.8
    assert notice["unit"] == "mm"


async def test_a_detail_notice_carries_no_key_that_names_a_decision():
    result = await area_map(tiny_square(), FINAL_SIZE)

    forbidden = {
        "action",
        "treatment",
        "decision",
        "remove",
        "removed",
        "merge",
        "merged",
        "replace",
        "replacement",
        "thicken",
        "thickened",
        "convert",
        "converted",
    }

    assert all(
        not forbidden.intersection(notice)
        for notice in result["areas"][0]["detail_notices"]
    )


async def test_an_area_above_the_minimum_carries_no_notice():
    result = await area_map(one_square(), FINAL_SIZE)

    assert result["areas"][0]["detail_notices"] == []


async def test_the_warning_of_the_inspection_reaches_the_result():
    result = await area_map(two_squares(), FINAL_SIZE)

    assert any("Low resolution" in warning for warning in result["warnings"])


async def test_the_warning_of_the_colorless_image_reaches_the_result():
    result = await area_map(transparent_canvas())

    assert any("opaque" in warning for warning in result["warnings"])


async def test_the_colorless_image_leaves_the_area_map_empty():
    result = await area_map(transparent_canvas())

    assert result["area_count"] == 0
    assert result["areas"] == []


async def test_the_measures_of_an_oriented_image_are_the_measures_of_the_image_it_shows():
    stored = Image.new("RGB", (60, 30), (240, 240, 240))
    ImageDraw.Draw(stored).rectangle((5, 5, 20, 20), fill=(0, 0, 0))
    visible = stored.transpose(Image.Transpose.ROTATE_270)

    result = await area_map(_oriented(stored), FINAL_SIZE)
    reference = await area_map(visible, FINAL_SIZE)
    stored_result = await area_map(stored, FINAL_SIZE)

    assert _geometry_of(result) == _geometry_of(reference)
    assert _geometry_of(result) != _geometry_of(stored_result)


async def test_the_perimeter_of_an_oriented_image_follows_its_visible_axis():
    stored = Image.new("RGB", (60, 1200), (240, 240, 240))
    ImageDraw.Draw(stored).rectangle((20, 100, 39, 1099), fill=(0, 0, 0))
    visible = stored.transpose(Image.Transpose.ROTATE_270)
    params = Params(width_mm=30.0, height_mm=60.0)

    result = await area_map(_oriented(stored), params)
    reference = await area_map(visible, params)
    stored_result = await area_map(stored, params)

    assert _perimeters_of(result) == _perimeters_of(reference)
    assert _perimeters_of(result) != _perimeters_of(stored_result)


async def test_the_notice_of_the_strong_simplification_reaches_the_result(
    monkeypatch, tmp_path: Path
):
    _write_table(tmp_path, TWO_DARK_THREADS_ROWS)
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    result = await area_map(dark_tones_image(), Params(max_colors=6))

    assert result["strong_simplification"] is True
    assert result["warnings"][-1] == (
        "Strong simplification of the color palette: 2 distinct threads "
        "for 6 detected colors."
    )


async def test_two_calls_with_the_same_input_agree_exactly(gradient_image):
    first = await area_map(gradient_image)
    second = await area_map(gradient_image)

    assert first == second


async def test_the_area_map_rejects_an_unreadable_image_with_its_public_exception(
    corrupt_file: Path,
):
    with pytest.raises(UnsupportedImageError) as failure:
        await area_map(corrupt_file)

    assert failure.value.code == "UNSUPPORTED_IMAGE"


async def test_the_area_map_rejects_invalid_parameters_with_its_public_exception():
    with pytest.raises(ValidationError) as failure:
        await area_map(two_squares(), Params(fabric="silk"))

    assert failure.value.code == "VALIDATION_ERROR"


async def test_the_area_map_rejects_an_image_of_more_than_eight_bits_per_channel():
    image = Image.new("I;16", (32, 32), 40000)

    with pytest.raises(UnsupportedImageError) as failure:
        await area_map(image)

    assert failure.value.code == "UNSUPPORTED_IMAGE"


async def test_the_rejection_of_a_high_precision_image_names_the_mode():
    image = Image.new("I;16", (32, 32), 40000)

    with pytest.raises(UnsupportedImageError) as failure:
        await area_map(image)

    assert "I;16" in str(failure.value)
    assert "8 bits" in str(failure.value)


async def test_the_rejection_of_a_high_precision_image_is_logged_with_its_code(caplog):
    image = Image.new("I;16", (32, 32), 40000)

    with pytest.raises(UnsupportedImageError):
        await area_map(image)

    assert caplog.records[-1].code == "UNSUPPORTED_IMAGE"


@pytest.mark.parametrize(
    ("mode", "palette_hex"),
    [
        ("1", "#000000"),
        ("L", "#000000"),
        ("LA", "#808080"),
        ("P", "#010101"),
        ("CMYK", "#FFFFFF"),
        ("RGB", "#000000"),
        ("RGBA", "#0A141E"),
    ],
)
async def test_the_area_map_accepts_the_eight_bit_modes(mode, palette_hex):
    result = await area_map(_image_of_mode(mode))

    assert result["area_count"] == 1
    assert result["areas"][0]["palette_hex"] == palette_hex


async def test_the_area_map_rejects_a_png_of_more_than_eight_bits_per_channel(
    tmp_path: Path,
):
    path = tmp_path / "sixteen_bits.png"
    path.write_bytes(_png_of_sixteen_bits_per_channel())

    with pytest.raises(UnsupportedImageError) as failure:
        await area_map(path)

    assert failure.value.code == "UNSUPPORTED_IMAGE"


async def test_the_rejection_of_a_png_of_sixteen_bits_names_the_depth_it_declares(
    tmp_path: Path,
):
    path = tmp_path / "sixteen_bits.png"
    path.write_bytes(_png_of_sixteen_bits_per_channel())

    with pytest.raises(UnsupportedImageError) as failure:
        await area_map(path)

    assert "16" in str(failure.value)
    assert "8 bits" in str(failure.value)


async def test_a_final_size_whose_work_grid_cannot_be_reserved_is_rejected():
    with pytest.raises(ValidationError) as failure:
        await area_map(one_square(), Params(width_mm=100000, height_mm=100000))

    assert failure.value.code == "VALIDATION_ERROR"


async def test_the_work_grid_is_rejected_before_the_image_is_read(monkeypatch):
    def _never_read(*_args, **_kwargs):
        raise AssertionError("the image was read before the request was rejected")

    monkeypatch.setattr(area_map_service, "read_pixels", _never_read)

    with pytest.raises(ValidationError) as failure:
        await area_map(one_square(), Params(width_mm=100000, height_mm=100000))

    assert failure.value.code == "VALIDATION_ERROR"


async def test_the_work_grid_is_rejected_before_the_image_is_segmented(monkeypatch):
    segmented: list[bool] = []

    def _never_segment(*_args, **_kwargs):
        segmented.append(True)
        raise RuntimeError("the image was segmented before the request was rejected")

    monkeypatch.setattr(cap_resolution, "segment_image", _never_segment)

    with pytest.raises(ValidationError) as failure:
        await area_map(one_square(), Params(width_mm=100000, height_mm=100000))

    assert failure.value.code == "VALIDATION_ERROR"
    assert segmented == []


async def test_the_rejection_of_an_unreservable_work_grid_names_the_requested_size():
    with pytest.raises(ValidationError) as failure:
        await area_map(one_square(), Params(width_mm=100000, height_mm=100000))

    assert "100000" in str(failure.value)


async def test_the_rejection_of_an_unreservable_work_grid_is_logged_with_its_code(
    caplog,
):
    with pytest.raises(ValidationError):
        await area_map(one_square(), Params(width_mm=100000, height_mm=100000))

    assert caplog.records[-1].code == "VALIDATION_ERROR"


async def test_the_area_map_reports_a_work_grid_the_machine_cannot_reserve(
    monkeypatch,
):
    def _exhausted(*_args, **_kwargs):
        raise MemoryError("cannot allocate the work grid")

    monkeypatch.setattr(area_map_service, "resample_components", _exhausted)

    with pytest.raises(ValidationError) as failure:
        await area_map(one_square(), Params(width_mm=100.0, height_mm=100.0))

    assert failure.value.code == "VALIDATION_ERROR"


async def test_the_rejection_of_a_work_grid_the_machine_cannot_reserve_names_the_size(
    monkeypatch,
):
    def _exhausted(*_args, **_kwargs):
        raise MemoryError("cannot allocate the work grid")

    monkeypatch.setattr(area_map_service, "resample_components", _exhausted)

    with pytest.raises(ValidationError) as failure:
        await area_map(one_square(), Params(width_mm=100.0, height_mm=100.0))

    assert "100.0" in str(failure.value)


async def test_the_area_map_writes_no_file_in_the_repository():
    before = _repository_snapshot()
    _RECORDER.install()
    _RECORDER.arm()

    try:
        await area_map(two_squares())
    finally:
        _RECORDER.disarm()

    assert _RECORDER.written == []
    assert _repository_snapshot() == before


async def test_the_recorder_records_nothing_outside_the_call_that_arms_it(
    tmp_path: Path,
):
    _RECORDER.install()
    recorded = _RECORDER.written
    path = tmp_path / "touched.txt"

    path.write_text("touched", encoding="utf-8")

    assert _RECORDER.written == recorded


async def test_the_area_map_opens_no_socket(monkeypatch):
    monkeypatch.setattr(socket, "socket", _forbidden_socket)

    result = await area_map(two_squares())

    assert result["area_count"] == 2


async def test_the_width_of_every_area_is_measured_on_its_own_crop_of_the_work_grid(
    monkeypatch,
):
    measured: list[int] = []
    original = area_map_service.inscribed_width_px

    def _spy(mask):
        measured.append(mask.size)
        return original(mask)

    monkeypatch.setattr(area_map_service, "inscribed_width_px", _spy)

    await area_map(two_squares(), FINAL_SIZE)

    work_grid = 320 * 320
    assert measured
    assert max(measured) < work_grid
