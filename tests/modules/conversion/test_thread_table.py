"""The reading and the validation of the thread tables of the profiles."""

import socket
from pathlib import Path

import pytest

from app.core.errors import ValidationError
from app.modules.conversion.helpers.thread_table import (
    Thread,
    load_thread_table,
    thread_table_path,
)

HEADER = "code,name,hex_srgb,family,max_stitch_length_mm"
VALID_ROWS = [
    "COT-001,White,#FFFFFF,white,4.0",
    "COT-002,Black,#000000,black,4.0",
]


def _write_table(
    directory: Path, rows: list[str] | None = None, profile: str = "cotton"
) -> Path:
    path = directory / f"{profile}.csv"
    lines = [HEADER, *(VALID_ROWS if rows is None else rows)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_thread_table_path_points_to_the_table_of_the_profile():
    path = thread_table_path("terry")

    assert path.name == "terry.csv"
    assert path.parent.name == "threads"
    assert path.parent.parent.name == "data"


def test_thread_table_path_follows_the_environment_override(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTOEMBROIDERY_THREADS_DIR", str(tmp_path))

    path = thread_table_path("cotton")

    assert path == tmp_path / "cotton.csv"


def test_thread_table_path_follows_the_explicit_directory(tmp_path):
    path = thread_table_path("acrylic", tmp_path)

    assert path == tmp_path / "acrylic.csv"


def test_thread_table_path_rejects_an_unknown_profile():
    with pytest.raises(ValidationError) as failure:
        thread_table_path("silk")

    assert failure.value.code == "VALIDATION_ERROR"
    assert "silk" in str(failure.value)


def test_load_thread_table_reads_the_rows_with_their_five_fields(tmp_path):
    _write_table(tmp_path)

    threads = load_thread_table("cotton", tmp_path)

    assert threads == (
        Thread(
            code="COT-001",
            name="White",
            hex_srgb="#FFFFFF",
            family="white",
            max_stitch_length_mm=4.0,
        ),
        Thread(
            code="COT-002",
            name="Black",
            hex_srgb="#000000",
            family="black",
            max_stitch_length_mm=4.0,
        ),
    )


def test_load_thread_table_keeps_the_order_of_the_table(tmp_path):
    _write_table(
        tmp_path, ["COT-002,Black,#000000,black,4.0", "COT-001,White,#FFFFFF,white,4.0"]
    )

    threads = load_thread_table("cotton", tmp_path)

    assert [thread.code for thread in threads] == ["COT-002", "COT-001"]


def test_load_thread_table_reads_a_table_saved_with_a_byte_order_mark(tmp_path):
    path = tmp_path / "cotton.csv"
    content = "\n".join([HEADER, *VALID_ROWS]) + "\n"
    path.write_bytes(b"\xef\xbb\xbf" + content.encode("utf-8"))

    threads = load_thread_table("cotton", tmp_path)

    assert [thread.code for thread in threads] == ["COT-001", "COT-002"]


def test_load_thread_table_reports_a_missing_table(tmp_path):
    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    assert failure.value.code == "VALIDATION_ERROR"
    assert str(tmp_path / "cotton.csv") in str(failure.value)


def test_load_thread_table_reports_a_missing_column(tmp_path):
    path = tmp_path / "cotton.csv"
    path.write_text(
        "code,name,hex_srgb,family\nCOT-001,White,#FFFFFF,white\n",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "max_stitch_length_mm" in message


def test_load_thread_table_rejects_a_table_with_the_old_spanish_header(tmp_path):
    path = tmp_path / "cotton.csv"
    path.write_text(
        "codigo,nombre,hex_srgb,familia,max_stitch_length_mm\n"
        "COT-001,White,#FFFFFF,white,4.0\n",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "'code' is missing" in message


def test_load_thread_table_reports_an_unexpected_column(tmp_path):
    path = tmp_path / "cotton.csv"
    path.write_text(
        f"{HEADER},extra\nCOT-001,White,#FFFFFF,white,4.0,x\n", encoding="utf-8"
    )

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "extra" in message


def test_load_thread_table_reports_an_invalid_color(tmp_path):
    path = _write_table(tmp_path, ["COT-001,White,not-a-color,white,4.0"])

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "not-a-color" in message


def test_load_thread_table_reports_a_duplicated_code(tmp_path):
    path = _write_table(
        tmp_path, ["COT-001,White,#FFFFFF,white,4.0", "COT-001,Black,#000000,black,4.0"]
    )

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "COT-001" in message


def test_load_thread_table_reports_a_non_numeric_stitch_length(tmp_path):
    path = _write_table(tmp_path, ["COT-001,White,#FFFFFF,white,long"])

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "long" in message


def test_load_thread_table_reports_a_non_positive_stitch_length(tmp_path):
    path = _write_table(tmp_path, ["COT-001,White,#FFFFFF,white,0.0"])

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "0.0" in message


@pytest.mark.parametrize("value", ["inf", "1e999"])
def test_load_thread_table_reports_a_non_finite_stitch_length(tmp_path, value):
    path = _write_table(tmp_path, [f"COT-001,White,#FFFFFF,white,{value}"])

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "max_stitch_length_mm" in message


def test_load_thread_table_reports_an_empty_name(tmp_path):
    path = _write_table(tmp_path, ["COT-001,,#FFFFFF,white,4.0"])

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "name" in message


def test_load_thread_table_reports_an_empty_family(tmp_path):
    path = _write_table(tmp_path, ["COT-001,White,#FFFFFF,,4.0"])

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "family" in message


def test_load_thread_table_reports_a_table_with_no_rows(tmp_path):
    path = tmp_path / "cotton.csv"
    path.write_text(f"{HEADER}\n", encoding="utf-8")

    with pytest.raises(ValidationError) as failure:
        load_thread_table("cotton", tmp_path)

    message = str(failure.value)
    assert str(path) in message
    assert "no rows" in message


def test_load_thread_table_reads_the_table_again_on_every_call(tmp_path):
    _write_table(tmp_path)
    first = load_thread_table("cotton", tmp_path)

    _write_table(tmp_path, ["COT-009,Grey,#808080,grey,4.0"])
    second = load_thread_table("cotton", tmp_path)

    assert first != second
    assert [thread.code for thread in second] == ["COT-009"]


def test_load_thread_table_writes_nothing(tmp_path):
    _write_table(tmp_path)
    before = sorted(path.name for path in tmp_path.iterdir())

    load_thread_table("cotton", tmp_path)

    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_load_thread_table_opens_no_socket(monkeypatch, tmp_path):
    _write_table(tmp_path)

    def _fail(*args, **kwargs):
        raise AssertionError("the thread table reader opened a socket")

    monkeypatch.setattr(socket, "socket", _fail)

    load_thread_table("cotton", tmp_path)
