"""The notice the color map and the area map share about a simplified palette."""

from app.modules.conversion.helpers.simplification import (
    is_strongly_simplified,
    simplification_notice,
)


def test_a_palette_where_every_color_has_its_own_thread_is_not_simplified():
    assert is_strongly_simplified(4, 4) is False


def test_a_palette_that_fell_on_fewer_threads_than_half_of_its_colors_is_simplified():
    assert is_strongly_simplified(4, 1) is True


def test_a_palette_that_fell_on_half_of_its_colors_is_not_simplified():
    assert is_strongly_simplified(4, 2) is False


def test_the_notice_names_the_colors_and_the_threads_it_counts():
    notice = simplification_notice(4, 1)

    assert "4 detected colors" in notice
    assert "1 distinct thread" in notice


def test_the_notice_speaks_of_one_thread_in_the_singular():
    assert "1 distinct thread for" in simplification_notice(4, 1)


def test_the_notice_speaks_of_several_threads_in_the_plural():
    assert "2 distinct threads for" in simplification_notice(4, 2)
