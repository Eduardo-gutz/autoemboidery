"""The two public exceptions exposed by the library."""


class ValidationError(Exception):
    """Raised when the supplied input or parameters do not satisfy the contract."""

    code = "VALIDATION_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)


class UnsupportedImageError(Exception):
    """Raised when the image file is unreadable or uses an unsupported format."""

    code = "UNSUPPORTED_IMAGE"

    def __init__(self, message: str) -> None:
        super().__init__(message)


__all__ = ["UnsupportedImageError", "ValidationError"]
