"""Structured logging with levels, shared by every module of the library.

The records are structlog records bridged to the standard library: every
record is a real ``logging.LogRecord`` and the structured fields stay
reachable as attributes of it. The contract with the host application is
documented in app/modules/conversion/README.md.
"""

import logging
import os
import sys
from typing import TextIO

import structlog

LOG_LEVEL_ENV_VAR = "AUTOEMBROIDERY_LOG_LEVEL"
DEFAULT_LOG_LEVEL = "WARNING"
LOG_LEVEL_NAMES = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
APP_LOGGER_NAME = "app"

# The interpreter starts the root logger at WARNING. That default is not a
# decision of the host application, so it must not be read as one.
_DEFAULT_ROOT_LEVEL = logging.WARNING

# The attributes the standard library puts on a record are not caller fields.
# The set is derived from a fresh instance of the class, so an attribute added
# by a future interpreter does not leak into the payload. "message" and
# "asctime" are attached by logging.Formatter.format after the record is
# built, so they never appear in the constructor and are listed explicitly;
# "positional_args" is structlog's own marker and belongs to the same group.
_RESERVED_RECORD_FIELDS = frozenset(
    logging.LogRecord("", logging.INFO, "", 0, "", None, None).__dict__
) | frozenset({"message", "asctime", "positional_args"})

# The canonical keys of the payload belong to the library: a caller field that
# carries one of these names is dropped instead of overwriting the documented
# shape. The README section
# "The canonical keys belong to the library's payload" explains why the
# standard library does not protect them.
_CANONICAL_PAYLOAD_FIELDS = frozenset({"event", "exception", "level", "logger"})

# The chain ends in the standard library bridge: the last processor turns the
# event dictionary into the keyword arguments of the logging call. The level
# gate stays ahead of the renderer, so a discarded record does not pay for it.
_PROCESSORS = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.filter_by_level,
    structlog.processors.StackInfoRenderer(),
    structlog.stdlib.render_to_log_kwargs,
]

_RENDERER = structlog.processors.JSONRenderer(default=str)


class StructuredFormatter(logging.Formatter):
    """Renders a record as a JSON object with the event fields flattened.

    The keys ``level``, ``logger`` and ``exception`` belong to the library, so
    a caller field carrying one of them is dropped from the payload.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "level": record.levelname,
            "event": record.getMessage(),
            "logger": record.name,
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        payload.update(_extra_fields(record))
        return _RENDERER(None, "", payload)


def _extra_fields(record: logging.LogRecord) -> dict[str, object]:
    """Return the fields the caller attached to the record, minus the canonical ones.

    The exclusion covers the library's JSON payload only: the record still
    carries the caller's field, and the host's renderer sees it.
    """
    return {
        field: value
        for field, value in record.__dict__.items()
        if field not in _RESERVED_RECORD_FIELDS
        and field not in _CANONICAL_PAYLOAD_FIELDS
        and not field.startswith("_")
    }


class _LibraryHandler(logging.StreamHandler):
    """Renders the library records on the interpreter's stderr."""

    @property
    def stream(self) -> TextIO:
        """Return the interpreter's stderr, resolved on every write."""
        return sys.stderr

    @stream.setter
    def stream(self, value: TextIO) -> None:
        # The handler is built with the stderr of the moment, but the channel
        # must not be frozen: the test runners and the host applications
        # replace the interpreter's stderr after the handler is built.
        pass


def resolve_log_level() -> str:
    """Return the level configured for the environment, or the default when it is unknown."""
    configured = os.environ.get(LOG_LEVEL_ENV_VAR, DEFAULT_LOG_LEVEL).strip().upper()
    if configured not in LOG_LEVEL_NAMES:
        return DEFAULT_LOG_LEVEL
    return configured


def _is_default_root(logger: logging.Logger) -> bool:
    """Return True when the logger is the root logger at the level it starts with."""
    return logger is logging.getLogger() and logger.level == _DEFAULT_ROOT_LEVEL


def _apply_default_level() -> None:
    """Give the library namespace its default level when the host configured none.

    The level is written once, on the ``app`` namespace, and only when the
    namespace carries no explicit level and the root logger still carries the
    WARNING the interpreter starts it with. The README rule B4 and the section
    "The level lives on the app namespace" document it.
    """
    app_logger = logging.getLogger(APP_LOGGER_NAME)
    if app_logger.level != logging.NOTSET:
        return
    if not _is_default_root(logging.getLogger()):
        return
    app_logger.setLevel(logging.getLevelNamesMapping()[resolve_log_level()])


def _ensure_handler(logger: logging.Logger) -> None:
    """Attach the library channel to the namespace that carries the records."""
    if any(isinstance(handler, _LibraryHandler) for handler in logger.handlers):
        return
    handler = _LibraryHandler()
    handler.setFormatter(StructuredFormatter())
    logger.addHandler(handler)


def _install_default_configuration() -> None:
    """Install the library's default configuration, its channel and its level."""
    _ensure_handler(logging.getLogger(APP_LOGGER_NAME))
    _apply_default_level()
    # The factory of the bridge installs structlog's own logger class
    # process-wide, replacing a class the host installed before this call. The
    # README section "The stdlib logger class" documents it and its remedy.
    structlog.configure(
        processors=_PROCESSORS,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )


def get_logger(name: str = APP_LOGGER_NAME) -> structlog.stdlib.BoundLogger:
    """Return the logger of the given module, emitting structured records.

    The configuration is resolved on every call, so a host that configures
    structlog after the library took over without the library reinstalling
    anything.
    """
    if not structlog.is_configured():
        _install_default_configuration()
    return structlog.get_logger(name).bind()


__all__ = ["get_logger"]
