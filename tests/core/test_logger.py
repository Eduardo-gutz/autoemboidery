"""Contract of the structured logger."""

import contextlib
import io
import json
import logging
import sys

import pytest
import structlog

from app.core.logger import (
    LOG_LEVEL_ENV_VAR,
    StructuredFormatter,
    get_logger,
    resolve_log_level,
)


@contextlib.contextmanager
def host_without_logging():
    """Detach the root handlers so the library renders its own records.

    The test runners attach a capture handler to the root logger, and a handler
    there renders the records that the host application would render.
    """
    root_logger = logging.getLogger()
    handlers = root_logger.handlers[:]
    root_logger.handlers.clear()
    try:
        yield
    finally:
        root_logger.handlers[:] = handlers


def host_handler() -> logging.StreamHandler:
    """Return a handler of a host application that renders the records it receives."""
    return logging.StreamHandler(stream=io.StringIO())


class _CollectingHandler(logging.Handler):
    """Keep the records a host application receives, so the tests can read them."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class _CountingRenderer:
    """Count the records that reach a renderer of the processor chain."""

    def __init__(self, inner: structlog.processors.StackInfoRenderer) -> None:
        self._inner = inner
        self.calls = 0

    def __call__(
        self,
        logger: logging.Logger,
        name: str,
        event_dict: structlog.typing.EventDict,
    ) -> structlog.typing.EventDict:
        self.calls += 1
        return self._inner(logger, name, event_dict)


class _Unserializable:
    """A field the JSON renderer cannot encode, with a readable text form."""

    def __str__(self) -> str:
        return "unserializable payload"

    def __repr__(self) -> str:
        return "<unserializable payload>"


@contextlib.contextmanager
def collecting_handler():
    """Attach a collecting handler to the root logger."""
    handler = _CollectingHandler()
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    try:
        yield handler
    finally:
        root_logger.removeHandler(handler)


@contextlib.contextmanager
def library_chain_with_a_counting_renderer():
    """Install the chain of the library with a renderer that counts its records.

    The chain of the library is the one under test, so the counting renderer
    takes the place of the renderer it already carries: a record the level
    drops must not reach it. The fixture that keeps the suite pristine
    restores the global configuration afterwards.
    """
    get_logger("app.tests.chain")
    processors = list(structlog.get_config()["processors"])
    renderer_index = next(
        index
        for index, processor in enumerate(processors)
        if isinstance(processor, structlog.processors.StackInfoRenderer)
    )
    renderer = _CountingRenderer(processors[renderer_index])
    processors[renderer_index] = renderer
    structlog.configure(processors=processors)
    yield renderer


@contextlib.contextmanager
def host_level(level: int):
    """Set the level of the library namespace as a host application would."""
    app_logger = logging.getLogger("app")
    previous_level = app_logger.level
    app_logger.setLevel(level)
    try:
        yield
    finally:
        app_logger.setLevel(previous_level)


@contextlib.contextmanager
def library_namespace_without_level():
    """Release the level of the library namespace so the library configures it."""
    app_logger = logging.getLogger("app")
    previous_level = app_logger.level
    app_logger.setLevel(logging.NOTSET)
    try:
        yield
    finally:
        app_logger.setLevel(previous_level)


@contextlib.contextmanager
def host_root_level(level: int):
    """Set the level of the root logger as a host application would."""
    root_logger = logging.getLogger()
    previous_level = root_logger.level
    root_logger.setLevel(level)
    try:
        yield
    finally:
        root_logger.setLevel(previous_level)


def _restore_library_state() -> None:
    """Return the library namespace and structlog to their pristine state."""
    structlog.reset_defaults()
    structlog.contextvars.clear_contextvars()
    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.NOTSET)
    app_logger.handlers[:] = [
        handler
        for handler in app_logger.handlers
        if not isinstance(handler.formatter, StructuredFormatter)
    ]


@pytest.fixture(autouse=True)
def pristine_library_state():
    """Restore the library namespace and structlog's global configuration.

    The configuration of structlog is a process-global, last-writer-wins
    singleton, and this suite runs before the modules that read the records, so
    the state has to be restored before and after every test.
    """
    _restore_library_state()
    yield
    _restore_library_state()


def test_logger_formats_a_record_as_structured_fields():
    record = logging.LogRecord(
        "app.tests", logging.WARNING, __file__, 1, "Image rejected", None, None
    )
    record.code = "UNSUPPORTED_IMAGE"

    payload = json.loads(StructuredFormatter().format(record))

    assert payload == {
        "level": "WARNING",
        "event": "Image rejected",
        "logger": "app.tests",
        "code": "UNSUPPORTED_IMAGE",
    }


def test_logger_keeps_the_canonical_payload_when_a_caller_field_collides(capsys):
    """A caller field named like a canonical key does not corrupt the payload."""
    with host_without_logging():
        get_logger("app.tests.collision").warning(
            "hello world", level="x", logger="y", exception="z"
        )

        captured = capsys.readouterr().err

    payload = json.loads(captured)
    assert payload == {
        "level": "WARNING",
        "event": "hello world",
        "logger": "app.tests.collision",
    }


def test_logger_leaves_the_caller_field_on_the_record():
    """The record keeps the caller's field for the host's renderer."""
    with collecting_handler() as handler:
        get_logger("app.tests.collision_record").warning(
            "hello world", level="x", logger="y", exception="z"
        )

    record = handler.records[-1]
    assert record.level == "x"
    assert record.logger == "y"
    assert record.exception == "z"


def test_logger_rejects_a_caller_field_named_event():
    """The event name belongs to the message, so the bridge rejects it."""
    with pytest.raises(TypeError):
        get_logger("app.tests.event_collision").warning("hello world", event="goodbye")


def test_logger_keeps_the_traceback_when_a_caller_field_is_named_exception(capsys):
    """The traceback of the record wins over a caller field named exception."""
    with host_without_logging():
        try:
            raise ValueError("boom")
        except ValueError:
            get_logger("app.tests.exception_collision").exception(
                "Image rejected", exception="z"
            )

        captured = capsys.readouterr().err

    payload = json.loads(captured)
    assert "ValueError" in payload["exception"]
    assert payload["exception"] != "z"


def test_logger_reads_the_level_from_the_environment(monkeypatch):
    """The level of the library is read from the AUTOEMBROIDERY_LOG_LEVEL variable."""
    monkeypatch.setenv(LOG_LEVEL_ENV_VAR, "DEBUG")

    assert resolve_log_level() == "DEBUG"


def test_logger_falls_back_to_the_default_level_for_an_unknown_value(monkeypatch):
    monkeypatch.setenv(LOG_LEVEL_ENV_VAR, "LOUD")

    assert resolve_log_level() == "WARNING"


def test_logger_applies_the_configured_level(monkeypatch):
    monkeypatch.setenv(LOG_LEVEL_ENV_VAR, "ERROR")

    with library_namespace_without_level():
        get_logger("app.tests.logger")

        assert (
            logging.getLogger("app.tests.logger").getEffectiveLevel() == logging.ERROR
        )


def test_logger_keeps_the_level_set_by_the_host_application(monkeypatch):
    monkeypatch.setenv(LOG_LEVEL_ENV_VAR, "DEBUG")

    with host_level(logging.CRITICAL):
        get_logger("app.tests.host_level")

        assert (
            logging.getLogger("app.tests.host_level").getEffectiveLevel()
            == logging.CRITICAL
        )


def test_logger_lets_the_host_application_silence_the_records(capsys):
    with host_level(logging.ERROR), host_without_logging():
        get_logger("app.tests.silence").warning("hello world")

        captured = capsys.readouterr().err

    assert captured == ""


def test_logger_delivers_exactly_one_record_to_the_host_application():
    root_logger = logging.getLogger()
    handler = host_handler()
    root_logger.addHandler(handler)
    try:
        get_logger("app.tests.host").warning("hello world")
    finally:
        root_logger.removeHandler(handler)

    assert handler.stream.getvalue().splitlines() == ["hello world"]


def test_logger_renders_exactly_one_structured_record_when_the_host_has_not_configured_logging(
    capsys,
):
    with host_without_logging():
        get_logger("app.tests.own").warning("hello world")

        captured = capsys.readouterr().err

    payload = json.loads(captured)
    assert payload == {
        "level": "WARNING",
        "event": "hello world",
        "logger": "app.tests.own",
    }


def test_logger_formats_the_exception_of_a_record():
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord(
            "app.tests",
            logging.ERROR,
            __file__,
            1,
            "Image rejected",
            None,
            sys.exc_info(),
        )

    payload = json.loads(StructuredFormatter().format(record))

    assert "ValueError" in payload.get("exception", "")


def test_logger_renders_a_field_that_is_not_json_serializable(capsys):
    """A field the JSON renderer cannot encode is rendered as its text form."""
    with host_without_logging():
        get_logger("app.tests.unserializable").warning(
            "hello world", blob=_Unserializable()
        )

        captured = capsys.readouterr().err

    payload = json.loads(captured)
    assert payload["blob"] == "unserializable payload"


def test_logger_reports_a_record_it_could_not_render(monkeypatch, capsys):
    """The rendering failure does not reach the caller."""

    def _fail_to_format(self, record):
        raise RuntimeError("the formatter is broken")

    monkeypatch.setattr(StructuredFormatter, "format", _fail_to_format)

    with host_without_logging():
        get_logger("app.tests.broken").warning("hello world")

        captured = capsys.readouterr().err

    assert "Logging error" in captured


def test_logger_applies_the_default_level_when_nobody_configured_logging(monkeypatch):
    monkeypatch.delenv(LOG_LEVEL_ENV_VAR, raising=False)

    with library_namespace_without_level():
        get_logger("app.tests.default_level")

        assert (
            logging.getLogger("app.tests.default_level").getEffectiveLevel()
            == logging.WARNING
        )


def test_logger_does_not_overwrite_the_level_the_host_set_on_the_library_namespace():
    with host_level(logging.CRITICAL):
        get_logger("app.tests.namespace_level")

        assert logging.getLogger("app").level == logging.CRITICAL


def test_logger_does_not_overwrite_the_level_the_host_sets_after_its_own():
    get_logger("app.tests.later_level")

    logging.getLogger("app").setLevel(logging.ERROR)

    assert logging.getLogger("app").level == logging.ERROR


def test_logger_follows_the_level_the_host_set_on_the_library_namespace():
    with host_level(logging.CRITICAL):
        get_logger("app.tests.namespace_effective")

        assert (
            logging.getLogger("app.tests.namespace_effective").getEffectiveLevel()
            == logging.CRITICAL
        )


def test_logger_does_not_overwrite_the_level_the_host_set_on_the_root_logger():
    with host_root_level(logging.DEBUG):
        get_logger("app.tests.root_level")

        assert logging.getLogger().level == logging.DEBUG


def test_logger_follows_the_level_the_host_set_on_the_root_logger():
    """The library namespace keeps its own level once the library applied it."""
    get_logger("app.tests.root_effective")

    with host_root_level(logging.DEBUG):
        get_logger("app.tests.root_effective")

        assert (
            logging.getLogger("app.tests.root_effective").getEffectiveLevel()
            == logging.WARNING
        )


def test_logger_does_not_overwrite_the_not_set_level_the_host_set_on_the_library_namespace():
    """The library applies its default level when the host configured none."""
    with host_level(logging.NOTSET):
        get_logger("app.tests.inherited_namespace")

        assert logging.getLogger("app").level == logging.WARNING


def test_logger_follows_the_root_level_when_the_host_clears_the_library_namespace_level():
    with host_level(logging.NOTSET), host_root_level(logging.DEBUG):
        get_logger("app.tests.inherited_effective")

        assert (
            logging.getLogger("app.tests.inherited_effective").getEffectiveLevel()
            == logging.DEBUG
        )


def test_logger_does_not_clamp_the_level_of_a_host_logger_under_the_library_namespace():
    with host_root_level(logging.DEBUG):
        get_logger("app.tests.own_logger")

        host_logger = logging.getLogger("app.hostcomponent.worker")

        assert host_logger.getEffectiveLevel() == logging.DEBUG


def test_logger_does_not_clamp_the_level_of_a_logger_outside_the_library_namespace():
    with host_root_level(logging.DEBUG):
        get_logger("thirdparty.thing")

        assert logging.getLogger("thirdparty.thing").level == logging.NOTSET


def test_logger_lets_the_host_silence_the_records_through_the_root_logger(capsys):
    with host_root_level(logging.ERROR), host_without_logging():
        get_logger("app.tests.silenced_by_root").warning("hello world")

        captured = capsys.readouterr().err

    assert captured == ""


def test_logger_delivers_the_event_fields_as_record_attributes():
    """The bridge delivers the event and the fields on a real record."""
    with collecting_handler() as handler:
        get_logger("app.tests.bridge").warning("hello world", code="UNSUPPORTED_IMAGE")

    record = handler.records[-1]
    assert isinstance(record, logging.LogRecord)
    assert record.getMessage() == "hello world"
    assert record.code == "UNSUPPORTED_IMAGE"


def test_logger_merges_the_context_variables():
    structlog.contextvars.bind_contextvars(scope="inspection")

    with collecting_handler() as handler:
        get_logger("app.tests.context").warning("hello world")

    assert handler.records[-1].scope == "inspection"


def test_logger_does_not_configure_structlog_when_the_host_already_did():
    host_processors = [structlog.processors.JSONRenderer()]
    structlog.configure(processors=host_processors)

    get_logger("app.tests.host_configured")

    assert structlog.get_config()["processors"] == host_processors


def test_logger_resolves_the_configuration_on_every_call():
    get_logger("app.tests.first_call")
    host_processors = [structlog.processors.JSONRenderer()]
    structlog.configure(processors=host_processors)

    get_logger("app.tests.second_call")

    assert structlog.get_config()["processors"] == host_processors


def test_logger_applies_its_level_to_the_whole_library_namespace(monkeypatch):
    monkeypatch.setenv(LOG_LEVEL_ENV_VAR, "ERROR")

    get_logger("app.tests.namespace")

    host_logger = logging.getLogger("app.hostcomponent.worker")

    assert host_logger.getEffectiveLevel() == logging.ERROR


def test_logger_renders_the_exception_of_a_logged_call(capsys):
    with host_without_logging():
        try:
            raise ValueError("boom")
        except ValueError:
            get_logger("app.tests.exception").exception("Image rejected")

        captured = capsys.readouterr().err

    payload = json.loads(captured)
    assert "ValueError" in payload.get("exception", "")


def test_logger_delivers_the_fields_through_the_idiomatic_call_convention():
    with collecting_handler() as handler:
        get_logger("app.tests.convention").warning(
            "Image rejected", code="UNSUPPORTED_IMAGE"
        )

    assert handler.records[-1].code == "UNSUPPORTED_IMAGE"


def test_logger_replaces_the_stdlib_logger_class_the_host_installed():
    """The factory of the library installs its own logger class process-wide."""

    class HostLogger(logging.Logger):
        """The logger class a host application installed for its own records."""

    previous_class = logging.getLoggerClass()
    logging.setLoggerClass(HostLogger)
    try:
        get_logger("app.tests.hostclass")

        replacement_class = logging.getLoggerClass()
        assert replacement_class is not HostLogger
        assert isinstance(logging.getLogger("app.tests.hostclass"), replacement_class)
    finally:
        logging.setLoggerClass(previous_class)


def test_logger_applies_no_level_when_the_host_configured_structlog_first(monkeypatch):
    """The library installs no level when the host already configured structlog."""
    monkeypatch.setenv(LOG_LEVEL_ENV_VAR, "DEBUG")
    structlog.configure(processors=[structlog.processors.JSONRenderer()])

    get_logger("app.tests.host_configured")

    assert logging.getLogger("app").level == logging.NOTSET


def test_logger_follows_the_root_level_when_the_host_configured_structlog_first():
    """The records of the library follow the root logger in that case."""
    structlog.configure(processors=[structlog.processors.JSONRenderer()])

    with host_root_level(logging.DEBUG):
        get_logger("app.tests.host_configured_root")

        assert (
            logging.getLogger("app.tests.host_configured_root").getEffectiveLevel()
            == logging.DEBUG
        )


def test_logger_keeps_the_chain_it_captured_when_the_host_configured_structlog():
    """A logger obtained before the host configured structlog keeps its chain."""
    early_logger = get_logger("app.tests.early")

    structlog.configure(processors=[structlog.processors.KeyValueRenderer()])

    with collecting_handler() as handler:
        early_logger.warning("early message", code="EARLY")

    assert handler.records[-1].code == "EARLY"


def test_logger_drops_an_injected_event_attribute():
    """An event attribute injected by the standard library does not reach the payload."""
    with collecting_handler() as handler:
        get_logger("app.tests.native_event")
        logging.getLogger("app").warning("hello world", extra={"event": "injected"})

    payload = json.loads(StructuredFormatter().format(handler.records[-1]))

    assert payload["event"] == "hello world"
    assert "injected" not in payload


def test_logger_drops_an_injected_level_attribute():
    """A level attribute injected by the standard library does not reach the payload."""
    with collecting_handler() as handler:
        get_logger("app.tests.native_level")
        logging.getLogger("app").warning("hello world", extra={"level": "x"})

    payload = json.loads(StructuredFormatter().format(handler.records[-1]))

    assert payload["level"] == "WARNING"
    assert "x" not in payload


def test_logger_keeps_the_level_of_the_record_after_a_collision():
    """A colliding level field does not corrupt the level attributes of the record."""
    with collecting_handler() as handler:
        get_logger("app.tests.collision").warning("hello world", level="x")

    record = handler.records[-1]
    assert record.level == "x"
    assert record.levelname == "WARNING"
    assert record.levelno == logging.WARNING


def test_logger_drops_a_debug_record_that_carries_a_colliding_level_field():
    """The colliding field does not open the gate of a record the level drops."""
    with collecting_handler() as handler:
        get_logger("app.tests.gate").debug("dropped", level="x")

    assert handler.records == []


def test_logger_drops_a_record_before_the_renderer_of_the_chain():
    """The level gate of the chain runs before the renderer of the chain."""
    with library_chain_with_a_counting_renderer() as renderer:
        get_logger("app.tests.chain").debug("dropped")

    assert renderer.calls == 0


def test_logger_delivers_a_kept_record_to_the_renderer_of_the_chain():
    """A record the level keeps reaches the renderer of the chain."""
    with library_chain_with_a_counting_renderer() as renderer:
        get_logger("app.tests.chain").warning("kept")

    assert renderer.calls == 1
