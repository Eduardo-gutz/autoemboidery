# Conversion module

Public surface of the conversion feature: `inspect_image`, the first stage of the
conversion pipeline. It validates an input image and the optional conversion
parameters, and reports the properties of the image, the accepted parameters and
every warning raised during the inspection.

Part of the [documentation index](../../../README.md).

## Public surface

```python
async def inspect_image(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict
```

`image` accepts either a filesystem path to an image file or an already-open
`PIL.Image.Image`. The image is never mutated. `params` is optional: inspecting an
image alone is always allowed and requires no final size. When a `Params` instance
is supplied it is validated as a conversion request and the accepted values are
echoed back in the result.

## Result

| Key | Type | Description |
| --- | --- | --- |
| `width` | `int` | Width of the source image, in pixels. |
| `height` | `int` | Height of the source image, in pixels. |
| `mode` | `str` | Pillow mode of the source image, for example `"RGB"` or `"RGBA"`. |
| `has_alpha` | `bool` | Whether the source image carries transparency. |
| `params` | `dict` or `None` | The accepted conversion parameters, or `None` when no request was supplied. |
| `warnings` | `list[str]` | English warnings raised during the inspection; empty when there is nothing to warn about. |
| `composed_image` | `PIL.Image.Image` | The source image with its transparency resolved against the requested background; a source without transparency is returned as it is. |

## Accepted formats

PNG, JPEG, WEBP and BMP. Any other format is rejected with `UnsupportedImageError`.
An already-open image that carries no format is accepted as it is.

## Exceptions

| Exception | Code | Raised when |
| --- | --- | --- |
| `ValidationError` | `VALIDATION_ERROR` | The supplied parameters do not satisfy the boundary contract. |
| `UnsupportedImageError` | `UNSUPPORTED_IMAGE` | The file is missing, unreadable, corrupt or in an unsupported format. |

## Logging

The library logs through [structlog](https://www.structlog.org/), bridged to the
standard library. Every record is a real `logging.LogRecord`, so the handlers, the
formatters and the level of the host application keep working, and the structured
fields stay reachable as attributes of the record (`record.code`, `record.reason`).

### The contract

| # | Rule |
|---|---|
| **B1** | **The standard library bridge.** The records of the library are structlog records bridged to the standard library. Every record is a real `logging.LogRecord` and the structured fields (`code`, `reason`, `warning`, …) are reachable as attributes of it. |
| **B2** | **The call convention is structlog's.** `logger.error("Rejected the image input", code=…, reason=…)`. The standard library's `extra={…}` form is not supported: under the bridge it would land in the event dictionary under a key literally named `extra`, and the fields would be nested instead of reaching the record. Positional interpolation arguments are outside the supported convention as well: they are dropped and the placeholders stay literal, so `"hello %s"` is emitted as it is. |
| **B3** | **The library ships a default configuration; the host wins.** The library installs its default configuration lazily, at its first `get_logger()` call, and only when the host has not configured structlog (`structlog.is_configured()` is false). A host that configures structlog afterwards replaces it — structlog's configuration is last-writer-wins — for the loggers created **afterwards**; a logger object obtained before that keeps the chain it captured — and the library never re-installs its own. |
| **B4** | **The level belongs to the standard library.** The effective level of the standard library is the only gate. The library writes no level on any logger except its own `app` namespace, and it writes it once, when it installs its default configuration and the host has configured no level of its own. |
| **B5** | **The library's own JSON channel.** While the library's default configuration is in force, the records are rendered by the library as JSON lines on `sys.stderr`, with the fields `level`, `event` and `logger` plus the caller's fields, plus `exception` with the rendered traceback when the record carries one — the host's formatter renders the same traceback natively. The keys `level`, `logger` and `exception` belong to the library: a caller field that carries one of those names is dropped from the payload, so the payload keeps the shape documented here. `event` is not a usable field name: the bridge consumes it as the message, so passing it raises at the call site. The host can render them as well, so **a record may be rendered twice**. |
| **B6** | **The host takes over completely.** A host that configures structlog replaces the processors, the renderer and the factory of the library. The library's JSON channel, when the library installed it, stays installed but becomes inert when the host's configuration does not use the standard library. |
| **B7** | **No arbitration, no withdrawal, no ownership.** The library no longer suppresses its own rendering, no longer withdraws a level and no longer keeps a handler out of the way. The level of the library lives on the `app` carrier, so a host logger placed under `app.*` inherits it. |
| **B8** | **The never-crash guarantee is dropped.** A failure inside a handler is absorbed by the standard library (`logging.Handler.handleError` prints a traceback on stderr and the call returns). A failure inside a processor, a field whose name collides with an attribute of `logging.LogRecord` and a closed stderr reach the caller. |

### The canonical keys belong to the library's payload

The ownership rule of **B5** covers the **library's JSON payload**, not the standard
library's record. The bridge hands the event dictionary to the standard library as
`extra`, and the standard library attaches every key that is not an attribute of
`logging.LogRecord` to the record without a word. `level`, `logger` and `exception`
are such keys, so the record still carries the caller's field: `record.level` holds
the caller's value, while the record's own level stays in `record.levelname` and
`record.levelno`. A host that renders the record with its own formatter therefore
sees the caller's value — a formatter that uses `%(level)s` renders it instead of
failing on a field the standard library does not define. The library's own channel
masks the divergence, because the payload drops the colliding field. A caller field
whose name starts with an underscore is left out of the payload as well: the
underscore prefix is the namespace of the internal markers of structlog (`_record`,
`_from_structlog`), and those markers must not reach the library's JSON.

`event` is outside the rule: the bridge consumes it as the message
(`render_to_log_kwargs` moves it into `msg`), so a caller field named `event` never
reaches a record and raises at the call site instead:

```python
logger.warning("hello world", event="correlation-id")
# TypeError: BoundLogger.warning() got multiple values for argument 'event'
```

### The stdlib logger class

The library ships the standard library bridge, and the factory of that bridge
(`structlog.stdlib.LoggerFactory`) installs a logger class **process-wide**:
constructing it calls `logging.setLoggerClass(structlog.stdlib._FixedFindCallerLogger)`.
The library constructs the factory when it installs its default configuration, so the
class is replaced at the library's first `get_logger()` call, as long as the host
application has not configured structlog before it. A host application that configures
structlog with a factory of its own never triggers the replacement.

A host application that installed its own class before that point loses it:

```python
class HostLogger(logging.Logger):
    """A logger class that adds a correlation id to every record."""


logging.setLoggerClass(HostLogger)
get_logger("app.tests.hostclass")  # the first call of the library
logging.getLoggerClass()  # structlog.stdlib._FixedFindCallerLogger
```

Every logger the host application creates afterwards is a `_FixedFindCallerLogger`, in
every namespace; the ones it created before that point keep the class they were
created with. The host application installs its class again after the first call of
the library, and the loggers the library creates afterwards are then of the host's
class, so their records report the frames of structlog instead of the caller:

```python
logging.setLoggerClass(HostLogger)  # after the first get_logger() of the library
```

The host application triggers the same replacement when it configures structlog with
the standard library bridge itself: `structlog.stdlib.LoggerFactory` replaces the
logger class wherever it is constructed, so the library cannot contain it.

### Knobs

| Knob | Effect |
| --- | --- |
| `AUTOEMBROIDERY_LOG_LEVEL` | The level the library applies to its own namespace when the host application has configured neither a level nor structlog. It accepts `DEBUG`, `INFO`, `WARNING`, `ERROR` and `CRITICAL`; an unknown value falls back to `WARNING`. |
| `logging.getLogger("app").setLevel(level)` | The level of the whole `app` namespace. It wins from the moment the library has applied its own level, and the library never writes a level again. |
| `structlog.configure(...)` | The host takes over the processors, the renderer and the factory. The library installs its default configuration only while the host has not configured structlog, and it applies **no level either** in that case — the records then follow the level that the host's chain applies: the root logger's level when the host's chain reaches the standard library. |

### The level lives on the `app` namespace

The library writes its level once, on the `app` namespace, and only when it installs
its default configuration — that is, only while the host application has not
configured structlog — and only when the host application has configured no level of
its own: the namespace carries no explicit level and the root logger still carries
the `WARNING` the interpreter starts it with. A logger inherits the level of its
closest ancestor, so a host logger placed under `app.*` inherits the level of the
library:

```python
logging.getLogger("app.hostcomponent.worker").getEffectiveLevel()  # WARNING
```

The library never writes a level on a logger outside the `app` namespace, and it
never writes one on the root logger.

### A record may be rendered twice

The library keeps its own JSON channel installed, so a host that attaches a handler
to the standard library while the library's default configuration is in force sees
every record twice: once through the host's handler and once through the library's
channel. The remedy is one line:

```python
logging.getLogger("app").handlers.clear()
```

The remedy is order-dependent: the library installs its channel when it creates its
first logger, so the line must run **after** that first `get_logger()` call. A host
that clears the handlers at import time, before the library ever produced a logger,
gets the channel straight back. A host that configures structlog (knob 3) before
the library's first call never has the channel installed at all; a host that
configures it afterwards keeps the standard library as the sink and removes the
channel the same way, because the library never installs it again.

### A logging failure may reach the caller

The library does not shield the caller from a logging failure any more. A field
whose name collides with an attribute of `logging.LogRecord` raises at the call
site:

```python
logger.warning("hello world", name="a")
# KeyError: "Attempt to overwrite 'name' in LogRecord"
```

The same happens when a processor fails or when the channel is closed. Only a
failure inside a handler is absorbed, by `logging.Handler.handleError`.

## Resolution rule — warn, never block

When the request carries a final size, the source pixels are compared with the pixels
required at that size on the work scale of **10 px/mm** (equivalent to 1 px per
0.1 mm). Only the axes that have a final target are evaluated: an axis below the
scale produces a warning in `result["warnings"]`. The result is still returned and
the inspection is never blocked.

## Transparency

The alpha channel is resolved only when the source image carries transparency and a
background is indicated. In that case the composited image is an RGB image. With
`remove_background=False` the transparency is preserved and the alpha channel is
kept intact. With no background indicated the alpha channel is left as it is.

A source image without transparency is returned untouched: the composited image is
the source image itself, it keeps its own mode (`L`, `P`, `RGB`, ...) and the
indicated background is ignored.

## Examples

`inspect_image` is an asynchronous function: calling it returns a coroutine, and
`await` is only valid inside an asynchronous function or inside a running event
loop. A script that awaits at the top level raises
`SyntaxError: 'await' outside function`.

### A script

The shortest form, for a single call:

```python
import asyncio

from app import Params, inspect_image

result = asyncio.run(inspect_image("logo.png", Params(width_mm=100.0, fabric="terry")))

print(result["width"], result["height"], result["mode"])
print(result["params"])
print(result["warnings"])
```

### Several calls

Wrap the calls in an asynchronous function and run it with `asyncio.run`:

```python
import asyncio

from app import Params, inspect_image


async def main() -> None:
    result = await inspect_image("logo.png", Params(width_mm=100.0, fabric="terry"))
    print(result["width"], result["height"], result["mode"])
    print(result["params"])
    print(result["warnings"])


asyncio.run(main())
```

### An interactive session

```bash
PYTHONPATH=. .venv/bin/python -i
```

```text
>>> import asyncio
>>> from app import Params, inspect_image
>>> result = asyncio.run(inspect_image("logo.png", Params(width_mm=100.0)))
>>> result["width"]
```

### A test

The `await` goes directly inside an asynchronous test: the hook of
`tests/conftest.py` runs it with `asyncio.run`, so no asynchronous plugin is
needed. The `png_file` fixture of the suite provides a 64x32 PNG.

```python
from app import Params, inspect_image


async def test_inspects_the_image(png_file):
    result = await inspect_image(png_file, Params(width_mm=100.0))
    assert result["width"] == 64
```

### A notebook

In a notebook the `await` at the top of a cell works: the kernel compiles the cell
with top-level await enabled. IPython is not part of the runtime requirements, so
a notebook needs it installed apart:

```bash
.venv/bin/pip install ipykernel
```

```python
from app import Params, inspect_image

result = await inspect_image("logo.png", Params(width_mm=100.0))
```

### The line on the console

The inspection writes a structured record to the standard error when it raises a
warning, a low resolution for instance. That line is a log, not an error. To
silence it, raise the level of the library — see [Knobs](#knobs):

```bash
AUTOEMBROIDERY_LOG_LEVEL=ERROR .venv/bin/python your_script.py
```

### Running from outside the repository

The package is imported from the root of the repository. A script placed
elsewhere needs that root on the import path:

```bash
PYTHONPATH=/path/to/autoembroidery .venv/bin/python your_script.py
```
```
