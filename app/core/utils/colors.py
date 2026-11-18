"""Parsing of the color notations accepted at the library boundary."""

from app.core.errors import ValidationError

SHORT_HEX_LENGTH = 3
LONG_HEX_LENGTH = 6
HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


def parse_hex_color(value: str) -> tuple[int, int, int]:
    """Return the RGB channels of a hex color, rejecting any other notation."""
    if not isinstance(value, str):
        raise ValidationError(
            f"'{value}' is not a hex color: expected a string, "
            f"got {type(value).__name__}."
        )
    digits = value.removeprefix("#")
    if len(digits) == SHORT_HEX_LENGTH:
        digits = "".join(digit * 2 for digit in digits)
    channels = _channels(digits)
    if channels is None:
        raise ValidationError(
            f"'{value}' is not a hex color: expected '#RGB', '#RRGGBB', 'RGB' or 'RRGGBB'."
        )
    return channels


def _channels(digits: str) -> tuple[int, int, int] | None:
    """Return the channels of a six-digit hex string, or None when it is not one."""
    if len(digits) != LONG_HEX_LENGTH:
        return None
    if not all(digit in HEX_DIGITS for digit in digits):
        return None
    return (
        int(digits[0:2], 16),
        int(digits[2:4], 16),
        int(digits[4:6], 16),
    )


__all__ = ["parse_hex_color"]
