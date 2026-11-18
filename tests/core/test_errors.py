"""Contract of the two public exceptions."""

from app import UnsupportedImageError, ValidationError
from app.core.errors import UnsupportedImageError as CoreUnsupportedImageError
from app.core.errors import ValidationError as CoreValidationError


def test_validation_error_exposes_the_stable_code():
    assert ValidationError.code == "VALIDATION_ERROR"


def test_unsupported_image_error_exposes_the_stable_code():
    assert UnsupportedImageError.code == "UNSUPPORTED_IMAGE"


def test_validation_error_keeps_the_english_message():
    error = ValidationError("width_mm must be at least 30.0 mm, got 29.9.")

    assert str(error) == "width_mm must be at least 30.0 mm, got 29.9."


def test_unsupported_image_error_keeps_the_english_message():
    error = UnsupportedImageError("Unsupported image format 'GIF'.")

    assert str(error) == "Unsupported image format 'GIF'."


def test_validation_error_derives_from_exception():
    assert issubclass(ValidationError, Exception)


def test_unsupported_image_error_derives_from_exception():
    assert issubclass(UnsupportedImageError, Exception)


def test_unsupported_image_error_does_not_derive_from_validation_error():
    assert not issubclass(UnsupportedImageError, ValidationError)


def test_validation_error_does_not_derive_from_unsupported_image_error():
    assert not issubclass(ValidationError, UnsupportedImageError)


def test_public_api_exposes_the_validation_error():
    assert ValidationError is CoreValidationError


def test_public_api_exposes_the_unsupported_image_error():
    assert UnsupportedImageError is CoreUnsupportedImageError
