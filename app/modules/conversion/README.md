# Conversion module

Public surface of the conversion feature: `inspect_image`, the first stage of the
conversion pipeline, and `classify_image`, the second one. The inspection validates
an input image and the optional conversion parameters, and reports the properties
of the image, the accepted parameters and every warning raised during the
inspection. The classification reads the same input and reports what kind of image
it is and what kind each of its regions is, with the measurements behind every
verdict.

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

```python
async def classify_image(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict
```

`classify_image` takes the same input as `inspect_image` — a filesystem path or an
already-open `PIL.Image.Image`, plus the optional conversion parameters — and
returns the class of the whole image and the class of each of its regions, with
the readings behind every verdict. It reuses the validated input path of the
inspection, so the loading, the format whitelist, the alpha composition, the
parameter validation and the two public exceptions are literally the same code.

## Result

### The inspection result

| Key | Type | Description |
| --- | --- | --- |
| `width` | `int` | Width of the source image, in pixels. |
| `height` | `int` | Height of the source image, in pixels. |
| `mode` | `str` | Pillow mode of the source image, for example `"RGB"` or `"RGBA"`. |
| `has_alpha` | `bool` | Whether the source image carries transparency. |
| `params` | `dict` or `None` | The accepted conversion parameters, or `None` when no request was supplied. |
| `warnings` | `list[str]` | English warnings raised during the inspection; empty when there is nothing to warn about. |
| `composed_image` | `PIL.Image.Image` | The source image with its transparency resolved against the requested background; a source without transparency is returned as it is. |

### The classification result

| Key | Type | Description |
| --- | --- | --- |
| `image` | `str` | The class of the whole image: `flat`, `line`, `gradient` or `photo`. |
| `image_class_source` | `str` | `detected` when the heuristics decided the class, `forced` when the author forced it with `Params.force_class`. |
| `regions` | `list[dict]` | The regions of the image; every region carries the keys of the region block below. |
| `region_count` | `int` | The number of regions found. |
| `color_count` | `int` | The number of clusters of the returned grouping, including the clusters that hold no pixel. |
| `max_colors` | `int` | The color cap the returned grouping was made with. It may differ from `default_max_colors` when the resolution did not settle. |
| `default_max_colors` | `int` | The color cap the class of the image decides — 8 for `flat` and `line`, 15 for `gradient` and `photo`. The field always reports that cap, whether the resolution settled or not. |
| `max_colors_source` | `str` | `class` when the class of the image decided the cap, `author` when the author indicated one with `Params.max_colors`. |
| `tonal_treatment` | `str` | The tonal treatment the class of the image requires: `fill`, `running` or `tonal`. |
| `detail_priority` | `dict` | The detail priority: `requested`, `effective` and `face_text_detection`. |
| `evidence` | `dict` | The readings behind the verdict of the image. |
| `warnings` | `list[str]` | English warnings raised during the classification; empty when there is nothing to warn about. |

#### The block of a region

| Key | Type | Description |
| --- | --- | --- |
| `id` | `int` | The identifier of the region. |
| `kind` | `str` | The class of the region: `flat`, `line`, `gradient` or `photo`. |
| `area_px` | `int` | The area of the region in the pixels of the source. |
| `area_mm2` | `float` or `None` | The area of the region in square millimeters, or `None` when the request carries no final size. |
| `priority` | `str` | `subject` for the region the detail priority privileged, `none` for the rest. |
| `evidence` | `dict` | The readings behind the verdict of the region. |

#### The block of the evidence

| Key | Type | Description |
| --- | --- | --- |
| `detected_class` | `str` | The class the heuristics measured, even when the class of the image was forced. |
| `rule` | `str` | The rule that fired, named after the class it decided. |
| `measurements` | `dict` | The readings the verdict was taken from. |
| `thresholds` | `dict` | The thresholds the readings were compared against. |
| `resolution_trace` | `list[dict]` | The passes of the resolution of the color cap. The block of the image only. |
| `converged` | `bool` | Whether the resolution settled on a single cap. `false` when the class flipped between two caps. The block of the image only. |
| `max_colors_by_class` | `dict` | The color cap every class decides. The block of the image only. |
| `tonal_treatment_by_class` | `dict` | The tonal treatment every class decides. The block of the image only. |

#### The readings of the evidence

| Key | Type | Description |
| --- | --- | --- |
| `dominant_colors` | `int` | The number of colors that hold a dominant share of the pixels. At the region scope it is 1 by construction — a region is one quantized color. |
| `intermediate_ratio` | `float` | The share of the pixels that lie between the color modes. |
| `color_occupancy` | `float` | The share of the color cube the pixels occupy. |
| `edge_density` | `float` | The share of the pixels whose gradient reaches the edge threshold. |
| `local_variance` | `float` | The mean variance of the luma in the local window. |
| `content_ratio` | `float` or `None` | The share of the pixels outside the largest color. Always `None` at the region scope: the region readings are the ones of the image. |
| `fill_ratio` | `float` or `None` | The share of its bounding box that the region fills. The region scope only. |
| `excluded_pixels` | `int` | The transparent pixels left out of the readings. Always `0` at the region scope: the region readings are the ones of the image. |

#### The block of the detail priority

| Key | Type | Description |
| --- | --- | --- |
| `requested` | `str` | The priority the author indicated: `auto`, `faces_text` or `none`. |
| `effective` | `str` | The priority that was applied: `auto` or `none`. |
| `face_text_detection` | `str` or `None` | `not_available` when the author asked for the face and text detection, `None` otherwise. |

## Accepted formats

PNG, JPEG, WEBP and BMP. Any other format is rejected with `UnsupportedImageError`.
An already-open image that carries no format is accepted as it is.

The classification accepts the same formats: it reuses the loader and the format
whitelist of the inspection.

## Exceptions

| Exception | Code | Raised when |
| --- | --- | --- |
| `ValidationError` | `VALIDATION_ERROR` | The supplied parameters do not satisfy the boundary contract. |
| `UnsupportedImageError` | `UNSUPPORTED_IMAGE` | The file is missing, unreadable, corrupt or in an unsupported format. |

The classification raises the same two exceptions with the same codes: the
loading, the format whitelist and the validation of the parameters are the code
path of the inspection, and no other error type exists in the library.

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

### The records of the classification

The classification follows the same convention: the message carries the action and
the fields carry the readings. It writes one record per classification and one more
when the author asked for a detection the library does not have yet:

```python
logger.debug(
    "Classified the image",
    image="flat",
    detected_class="flat",
    rule="flat",
    region_count=2,
    color_count=8,
    max_colors=8,
    max_colors_source="class",
)
```

```python
logger.warning("Face and text detection is not available", warning=notice)
```

The fields of the record are the ones the result reports: the class of the image,
the class the heuristics measured, the rule that fired, the counts and the cap.
No field collides with an attribute of `logging.LogRecord` and none is named
`event`, so the records reach the host as they are.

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

## The classification of the image and of its regions

The classification groups the pixels of the image into colors and into contiguous
regions, measures each scope and decides a class. A verdict is never a bare word:
it always comes with the readings that produced it.

### The four classes and how they are discriminated

The cascade is ordered and the first rule that matches wins. The name of that rule
is the `rule` of the verdict, so a misclassification can be read against the
readings that produced it.

| Order | Class | How it is discriminated |
| --- | --- | --- |
| 1 | `line` | Few dominant colors — at most `line_max_dominant_colors` — a high density of edge pixels — at least `line_min_edge_density` — and a small share of the drawing: the `fill_ratio` of a region is at most `line_max_fill_ratio`, and the `content_ratio` of the image at most `line_max_content_ratio`. |
| 2 | `photo` | A high occupancy of the color cube — at least `photo_min_color_occupancy` — and a high texture — a mean local variance of at least `photo_min_local_variance`. |
| 3 | `gradient` | Enough pixels lie between the color modes: the `intermediate_ratio` reaches `gradient_min_intermediate_ratio`. |
| 4 | `flat` | None of the rules above matched. |

The class of a region is measured the same way, on the readings of that region
alone: a region can carry a class different from the class of the image that
contains it.

### The thresholds are initial hypotheses

Every number a heuristic compares against lives in a single module,
`app/modules/conversion/helpers/classification_thresholds.py`, so the calibration
of the capability is the edition of one file.

> **The values shipped here are initial hypotheses, not calibrated constants.**
> The battery of physical validation (F17) is what calibrates them. Until then a
> verdict can be wrong, and `Params.force_class` is the way to correct it without
> waiting for the calibration.

| Threshold | What it decides |
| --- | --- |
| `min_dominant_share` | The share of the pixels a color must hold to be read as a dominant color. |
| `intermediate_ratio` | The share of the pixels a cell of the color cube must hold to be read as a color mode; the pixels below it are the intermediate ones. |
| `edge_magnitude_threshold` | The gradient a pixel must reach to be read as an edge. |
| `occupancy_grid_bits` | The resolution of the color cube the occupancy is read on. |
| `local_window` | The size of the window the local variance is read on. |
| `line_max_dominant_colors` | The number of dominant colors above which the image is not a line drawing. |
| `line_min_edge_density` | The density of edge pixels below which the image is not a line drawing. |
| `line_max_content_ratio` | The share of the image outside its largest color above which the image is not a line drawing. |
| `line_max_fill_ratio` | The share of its box that a region fills above which the region is not a line drawing. |
| `photo_min_color_occupancy` | The occupancy of the color cube below which the image is not a photograph. |
| `photo_min_local_variance` | The local variance below which the image is not a photograph. |
| `gradient_min_intermediate_ratio` | The share of intermediate pixels above which the image is a gradient. |
| `flat_max_dominant_colors` | The bound the grouping of a flat verdict honours when the class decides the cap: the cap of the flat class and this bound ship the same number, so the grouping never holds more clusters than the bound. An explicit `Params.max_colors` overrides the bound. No rule compares against it. |

The consequences the class decides live in the same module: `DEFAULT_MAX_COLORS`
holds the cap of every class and `TONAL_TREATMENT` the tonal treatment of every
class.

### Forcing the class

`Params.force_class` accepts `flat`, `gradient`, `line` or `photo`. When the
author supplies one:

- the class the result reports is the forced one, and `image_class_source` is
  `forced` instead of `detected`;
- the evidence keeps the class the heuristics measured in `evidence["detected_class"]`,
  so the discrepancy between the two stays visible;
- the three consequences of the class cascade from the forced class: the default
  color cap (`default_max_colors`), the tonal treatment (`tonal_treatment`) and the
  policy that privileges the subject;
- the regions keep the classes they were measured with — forcing the class of the
  image never forces the class of a region;
- an explicit `Params.max_colors` still wins over the cap of the forced class.

### The three branches of the detail priority

| Requested | Effective | `face_text_detection` | What happens |
| --- | --- | --- | --- |
| `none` | `none` | `None` | No region is privileged: every region carries the priority `none`. |
| `auto` | `auto` | `None` | The subject comes from the class of the image: a photo privileges the region with the highest local variance, every other class privileges the largest region of that class —and the largest region of the image when no region carries it. |
| `faces_text` | `auto` | `not_available` | The same distribution of priorities as `auto`, plus a warning that states that the face and text detection is not available yet. |

The face and text detection belongs to a later phase of the project. The request
is accepted, it behaves as `auto` and it says so: it never degrades in silence.

### The resolution of the color cap

The class decides the color cap and the cap decides the clustering the class is
measured on, so the two are resolved in a loop:

1. the image is clustered provisionally with `PROVISIONAL_MAX_COLORS`, 15;
2. the class is measured on that clustering;
3. the cap the class decides is derived from it — 8 for `flat` and `line`, 15 for
   `gradient` and `photo`;
4. when the derived cap differs from the provisional one, the image is clustered
   again with the derived cap and measured again;
5. the resolution rounds are bounded at `MAX_RESOLUTION_ITERATIONS`, 3, and every
   round after the first clusters with the cap the previous round resolved;
6. when the bound is reached without an agreement, one final clustering is
   materialised at the cap the resolution had settled on, and that grouping is
   the one the result carries.

When the author indicates `Params.max_colors`, that value wins: the image is
clustered once with it and the class is measured on that clustering.

The `resolution_trace` of the evidence reports every pass: its number, the cap it
clustered with, the class it measured, the rule that fired and the cap it
resolved to. The cap an entry reports as resolved is the cap the class that
drives the resolution asks for — the forced class when the author forced one,
the measured class otherwise — while `detected_class` keeps the class the
heuristics measured, so every entry stands on its own: the trace never
contradicts itself and never contradicts the `converged` flag.

When the bound is reached without an agreement the class flipped between two
caps, so the resolution has no fixed point. The evidence then reports
`converged` as `false`, `max_colors` reports the cap the returned grouping was
made with — the cap the resolution had settled on — and `default_max_colors`
reports the cap the class of the image decides. The two fields answer two
different questions, so they may differ on that path.

### The regions

The regions come from a deterministic segmentation: a seeded k-means++ over the
colors of the image and the 8-connected components of every quantized color. The
same image and the same parameters always produce the same regions. The
segmentation is internal to the capability: the area map (F4) reuses it, so the
project carries one segmentation and not two.

The area of a region is reported in the pixels of the source and in square
millimeters when the request carries a final size; without it `area_mm2` is `None`,
because there is no scale to reason about.

The worst case is measured, not estimated. The figures come from a seeded
per-pixel-noise source of each size — the adversarial one, because the labelling
builds one region object per region — and one process per measurement, so the
peak is the resident set of that process.

| Source | Segmentation unit | Classification | Regions |
| --- | --- | --- | --- |
| 700×700 — 0.49 MP | 0.7 s / 292 MB | 5.1 s / 834 MB | 366 232 |
| 1040×1040 — 1.08 MP | 1.4 s / 634 MB | 12.1 s / 1 468 MB | 810 292 |
| 1560×1560 — 2.43 MP | 3.4 s / 1 383 MB | 28.1 s / 2 403 MB | 1 808 000 |
| 2400×1792 — 4.30 MP | 5.2 s / 2 489 MB | 54.3 s / 2 599 MB | 3 222 383 |

The **segmentation unit** is the memory of the capability: it builds one region
object per region, so the 4.3 megapixel source holds 3.2 million of them. The
**classification** costs about ten times its time, because it measures every
region on its own and materialises a region block and an evidence block for
each of them.

The area map (F4) reuses this unit and inherits the cost; carrying the regions
lazily is F4's decision to take, not this slice's.

## Examples

`inspect_image` and `classify_image` are asynchronous functions: calling one of them
returns a coroutine, and `await` is only valid inside an asynchronous function or
inside a running event loop. A script that awaits at the top level raises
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

### A classification

The classification is called the same way and reports the class of the image, the
class of each region and the readings behind them:

```python
import asyncio

from app import Params, classify_image

result = asyncio.run(
    classify_image("logo.png", Params(width_mm=100.0, height_mm=100.0))
)

print(result["image"], result["image_class_source"])
print(result["default_max_colors"], result["max_colors"])
print(result["tonal_treatment"], result["detail_priority"])

for region in result["regions"]:
    print(region["id"], region["kind"], region["area_mm2"], region["priority"])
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
