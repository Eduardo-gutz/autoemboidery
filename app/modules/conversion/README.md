# Conversion module

Public surface of the conversion feature: `inspect_image`, the first stage of the
conversion pipeline, `classify_image`, the second one, `color_map`, the third, and
`area_map`, the fourth. The inspection validates an input image and the optional
conversion parameters, and reports the properties of the image, the accepted
parameters and every warning raised during the inspection. The classification reads
the same input and reports what kind of image it is and what kind each of its
regions is, with the measurements behind every verdict. The color map reads the
same input again and reports the colors of the image, the weight of each one and
the thread of the fabric profile that stands for it. The area map reads it once
more and reports the areas of the image with their thread, their class, their
detail priority and their geometry.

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

```python
async def color_map(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict
```

`color_map` takes the same input as the two stages before it — a filesystem path
or an already-open `PIL.Image.Image`, plus the optional conversion parameters —
and returns the colors of the image with the thread that stands for each one. It
reuses the validated input path of the inspection and the color cap rule of the
classification, so the loading, the format whitelist, the alpha composition, the
parameter validation and the two public exceptions are literally the same code.

The color map needs no final size: `color_map("logo.png")` is a complete request.

```python
async def area_map(
    image: str | Path | Image.Image, params: Params | None = None
) -> dict
```

`area_map` takes the same input as the three stages before it — a filesystem path
or an already-open `PIL.Image.Image`, plus the optional conversion parameters —
and returns the areas of the image with the thread that stands for each one, the
class and the detail priority the classification gave to its region and the
geometry of the area. It reuses the validated input path of the inspection, the
color cap rule of the classification, its single segmentation and the palette of
the color map, so the loading, the format whitelist, the alpha composition, the
parameter validation and the two public exceptions are literally the same code.

The area map needs no final size: `area_map("logo.png")` is a complete request.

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
| `color_count` | `int` | The number of clusters of the returned grouping, including the clusters that hold no pixel. It can therefore be greater than the `detected_color_count` of `color_map`, which counts only the colors that hold a pixel. |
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

### The color map result

| Key | Type | Description |
| --- | --- | --- |
| `colors` | `list[dict]` | The colors of the image; every color carries the keys of the color block below. |
| `fabric` | `str` | The fabric profile whose table was read: `cotton`, `terry` or `acrylic`. |
| `max_colors` | `int` | The effective color cap: the cap the request resolved, trimmed to the number of threads the profile holds. |
| `max_colors_source` | `str` | `class` when the class of the image decided the cap, `author` when the author indicated one with `Params.max_colors`. |
| `max_colors_limited_by_table` | `bool` | Whether the table of the profile shortened the cap. With the three shipped profiles it is always `false`: their tables hold 44 threads each and the cap never exceeds 20. |
| `available_thread_count` | `int` | The number of threads the table of the profile holds. |
| `detected_color_count` | `int` | The number of colors detected in the image. It counts only the colors that hold a pixel, so it can be lower than the `color_count` of `classify_image`, which counts the clusters of the grouping whether or not they hold a pixel. |
| `assigned_thread_count` | `int` | The number of distinct threads the detected colors were assigned to. |
| `strong_simplification` | `bool` | Whether the palette collapsed on fewer threads than it should. |
| `thread_range_source` | `str` | The origin of the thread range: `reference_range`. |
| `warnings` | `list[str]` | English warnings raised during the color map; empty when there is nothing to warn about. |

#### The block of a color

| Key | Type | Description |
| --- | --- | --- |
| `color` | `tuple[int, int, int]` | The color of the image, as its three sRGB channels from 0 to 255. |
| `hex` | `str` | The hexadecimal notation of the color, for example `"#C8102E"`. |
| `weight` | `float` | The share of the opaque pixels that carry this color. The weights of the palette sum to one. |
| `thread` | `dict` | The thread that stands for the color; it carries the keys of the thread block below. |

#### The block of a thread

| Key | Type | Description |
| --- | --- | --- |
| `code` | `str` | The code of the thread, the identifier the author gives it in the table. |
| `name` | `str` | The name of the thread. |
| `hex_srgb` | `str` | The hexadecimal notation of the color of the thread. |
| `family` | `str` | The family of the thread: `white`, `black`, `grey` or one of the nine chromatic families. |
| `max_stitch_length_mm` | `float` | The maximum length of a fill stitch of the profile, in millimeters. |

### The area map result

| Key | Type | Description |
| --- | --- | --- |
| `areas` | `list[dict]` | The areas of the image; every area carries the keys of the area block below. |
| `area_count` | `int` | The number of areas found. It is the number of regions of the segmentation, because no area is ever dropped. |
| `distinct_thread_count` | `int` | The number of distinct threads the areas were assigned to. It can be lower than the number of areas, because two areas can share a thread. |
| `fabric` | `str` | The fabric profile whose table was read: `cotton`, `terry` or `acrylic`. |
| `max_colors` | `int` | The effective color cap: the cap the request resolved, trimmed to the number of threads the profile holds. |
| `max_colors_source` | `str` | `class` when the class of the image decided the cap, `author` when the author indicated one with `Params.max_colors`. |
| `max_colors_limited_by_table` | `bool` | Whether the table of the profile shortened the cap. With the three shipped profiles it is always `false`: their tables hold 44 threads each and the cap never exceeds 20. |
| `strong_simplification` | `bool` | Whether the palette collapsed on fewer threads than it should. |
| `warnings` | `list[str]` | English warnings raised during the area map; empty when there is nothing to warn about. |

#### The block of an area

| Key | Type | Description |
| --- | --- | --- |
| `id` | `int` | The identifier of the area. It is the identifier of the region of the segmentation the area comes from. |
| `area_px` | `int` | The area of the area in the pixels of the source. |
| `area_mm2` | `float` or `None` | The area of the area in square millimeters, or `None` when the request carries no final size. |
| `bbox` | `tuple[int, int, int, int]` | The box of the area in the pixels of the source: left, top, right and bottom, the right and the bottom exclusive. |
| `perimeter_mm` | `float` or `None` | The crack perimeter of the area in millimeters, read on the work grid, or `None` when the request carries no final size. |
| `width_mm` | `float` or `None` | The maximum inscribed width of the area in millimeters, or `None` when the request carries no final size. |
| `thread` | `dict` | The thread that stands for the area; it carries the keys of the thread block above. |
| `palette_color` | `tuple[int, int, int]` | The color of the palette the thread comes from, as its three sRGB channels from 0 to 255. |
| `palette_hex` | `str` | The hexadecimal notation of that color, for example `"#C8102E"`. |
| `kind` | `str` | The class of the area: `flat`, `line`, `gradient` or `photo`. It is the class the classification gave to the region. |
| `priority` | `str` | The detail priority of the area: `subject` for the region the detail priority privileged, `none` for the rest. |
| `detail_notices` | `list[dict]` | The flags the area carries; empty when none of its measures fell below its threshold. |

#### The block of a detail notice

| Key | Type | Description |
| --- | --- | --- |
| `rule` | `str` | The rule that fired: `below_min_area` or `below_min_width`. |
| `measure` | `float` | The measure that triggered the flag. |
| `threshold` | `float` | The threshold the measure was compared against. |
| `unit` | `str` | The unit of the measure and of the threshold: `mm2` or `mm`. |

## Accepted formats

PNG, JPEG, WEBP and BMP. Any other format is rejected with `UnsupportedImageError`.
An already-open image that carries no format is accepted as it is.

The classification accepts the same formats: it reuses the loader and the format
whitelist of the inspection.

The color map accepts the same formats: it reuses the loader and the format
whitelist of the inspection too.

The area map accepts the same formats: it reuses the loader and the format
whitelist of the inspection too.

**The orientation stored in the file is applied.** The loader applies the EXIF
orientation before anything reads the image, so the library measures the image
**as it is seen** and not as it was stored: a photo that carries the orientation
tag is measured on its visible axes. An image without the tag is left exactly as
it is. This changes what the inspection reports for an oriented photo: a
portrait stored as 60 × 30 pixels with the orientation 6 is reported as
**30 × 60**, and the millimetric measures follow that axis.

**The modes of more than 8 bits per channel are rejected.** The library measures
8 bits per channel: an image of a higher precision (`I;16`, `I`, `F`) is clipped
to 8 bits in silence by the conversion to RGBA, and the clipped values would
be measured as if they were the original ones. Such an image is rejected with
`UnsupportedImageError` and the message names the mode and the eight bits the
library measures. The 8-bit modes — `1`, `L`, `LA`, `P`, `CMYK`, `RGB` and
`RGBA` — are accepted as they are.

## Exceptions

| Exception | Code | Raised when |
| --- | --- | --- |
| `ValidationError` | `VALIDATION_ERROR` | The supplied parameters do not satisfy the boundary contract, or the work grid of the final size does not fit in the memory of the machine. |
| `UnsupportedImageError` | `UNSUPPORTED_IMAGE` | The file is missing, unreadable, corrupt, in an unsupported format, or carries more than 8 bits per channel. |

The classification raises the same two exceptions with the same codes: the
loading, the format whitelist and the validation of the parameters are the code
path of the inspection, and no other error type exists in the library.

The color map raises the same two exceptions with the same codes, and it raises
them for the same reasons: the loading, the format whitelist and the validation
of the parameters are the code path of the inspection. A missing or a malformed
thread table is a `ValidationError` as well, and its message names the file and
the datum that broke.

The area map raises the same two exceptions with the same codes, and it raises
them for the same reasons: the loading, the format whitelist and the validation
of the parameters are the code path of the inspection. A missing or a malformed
thread table is a `ValidationError` as well, and its message names the file, the
row, the column and the value that broke.

The area map adds **one rejection of its own**: the **work grid** of the final
size cannot be reserved. The size of the final design belongs to the frame and
not to the library, so **no request is rejected for being large**; a request is
rejected when the grid it needs does not fit in the memory of the machine,
which is a fact of the machine and not a limit of the product. The message
names the final size that was asked for, the grid it would need and the fact
that the machine could not hold it, the rejection is logged with the code
`VALIDATION_ERROR`, and a raw `MemoryError` never escapes the contract.

**The guard is a pre-check, and it does not see the whole pipeline.** It
compares the grid with the **total** physical memory of the machine — the
figure the operating system publishes, not the memory that is free — and it
weighs the grid at **4 bytes per pixel**, which is the cost of the region map
alone. The real peak of a run is dominated by the published areas, the
per-region objects and the chamfer crops, so a request that passes the guard
can still be killed by the operating system. Inside a container with a cgroup
limit the guard never fires, because the figure it reads is the memory of the
**host** and not the limit of the container. The guard exists to turn the
commonest impossible request into an actionable error instead of a killed
process; it is not a promise that a request that passes it will fit.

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

### The records of the color map

The color map follows the same convention: the message carries the action and the
fields carry the readings. It writes one record per mapping, and one more when
the palette collapsed on fewer threads than it should:

```python
logger.debug(
    "Mapped the colors of the image",
    fabric="cotton",
    detected_color_count=4,
    assigned_thread_count=4,
    max_colors=8,
    max_colors_source="class",
)
```

```python
logger.warning(
    "Strong simplification of the color palette",
    code="STRONG_SIMPLIFICATION",
    detected_color_count=4,
    assigned_thread_count=1,
    max_colors=8,
)
```

The code of the warning is stable: every warning of that kind carries
`STRONG_SIMPLIFICATION`, so the report of a later stage tells a strong
simplification from any other notice without reading the message. No field
collides with an attribute of `logging.LogRecord` and none is named `event`, so
the records reach the host as they are.

### The records of the area map

The area map follows the same convention: the message carries the action and
the fields carry the readings. It writes one record per mapping:

```python
logger.debug(
    "Mapped the areas of the image",
    fabric="cotton",
    area_count=2,
    distinct_thread_count=1,
    max_colors=8,
    max_colors_source="class",
)
```

The two warnings it writes are the records the color map and the classification
write, with the same messages and the same codes, because the area map publishes
the same palette and resolves the same detail priority:

```python
logger.warning(
    "Strong simplification of the color palette",
    code="STRONG_SIMPLIFICATION",
    detected_color_count=4,
    assigned_thread_count=1,
    max_colors=8,
)
```

```python
logger.warning("Face and text detection is not available", warning=notice)
```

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

### The image that carries no color

An image whose composed image holds **no opaque pixel** carries no color, so
nothing can be measured on it. The inspection publishes a warning that says so,
and the classification, the color map and the area map **inherit** it, because
the three copy the warnings of the inspection: an empty result is never silent.
The warning is evaluated on the **composed** image, the one the capabilities
measure, so a transparent source resolved against a background color leaves the
image with colors and raises no warning.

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
peak is the resident set of that process. The peak is never taken with
`tracemalloc`, which inflates the time and the memory of a numpy workload by an
order of magnitude and would publish a wrong figure.

The **area map** is measured **with a final size**, because its geometry only
exists when the request carries one: a final **width of 100 mm** — the
reference working size of the brief — with the height that keeps the aspect
ratio of the source. The work grid of that size is the **maximum** between the
work scale and the resolution of the source, on each axis, so the grid is
never finer than the source: 1000 × 1000 pixels for the 700 × 700 source,
1040 × 1040 for the 1040 × 1040 source, 1560 × 1560 for the 1560 × 1560 source
and 2400 × 1792 for the 4.30 MP source. The 700 × 700 source falls below the
work scale at that size (7 px/mm), which the inspection reports as a warning
and never as an error. The cost of the classification does not depend on the
final size: the size only scales the `area_mm2` of every region. Every figure of
the table is the **worst of the runs recorded for that source and that stage**,
each run in its own process: ten runs of the area map on each square source and
six on the 4.30 MP one, six runs of the segmentation and of the classification
on the square sources and three on the 4.30 MP one. The published figure is
never lower than any run of the pool, and two kinds of run are out of it: the
runs that measured the 4.30 MP source the other way round, because they
measured another image, and the runs of the revision that decimates the grid,
because they measured another revision of the capability — they are the before
column of the price of the correction, below. **The time of a run reproduces
between the runs of a source** — 21 % at the most, and 17 %, 16 %, 20 % and 7 %
for the area map of the four sources — **while the peak of the resident set
moves by about a quarter** on the square sources (25 %, 24 % and 27 %) **and by
almost a half on the 4.30 MP one** (47 %). The peak is the least reproducible
figure of the table.

| Source | Segmentation unit | Classification | Area map | Regions |
| --- | --- | --- | --- | --- |
| 700×700 — 0.49 MP | 0.7 s / 317 MB | 5.7 s / 920 MB | 25.7 s / 1 006 MB | 366 232 |
| 1040×1040 — 1.08 MP | 1.5 s / 644 MB | 11.9 s / 1 987 MB | 50.5 s / 2 162 MB | 810 292 |
| 1560×1560 — 2.43 MP | 3.2 s / 1 441 MB | 27.2 s / 4 444 MB | 116.6 s / 4 409 MB | 1 808 000 |
| 2400×1792 — 4.30 MP | 5.1 s / 2 533 MB | 45.6 s / 4 335 MB | 181.9 s / 6 397 MB | 3 222 383 |

The **segmentation unit** is the memory of the capability: it builds one region
object per region, so the 4.3 megapixel source holds 3.2 million of them. The
**classification** costs about eight times its time, because it measures every
region on its own and materialises a region block and an evidence block for
each of them.

The **area map** is now the **heaviest stage of the pipeline** and it does not
hide behind the classification: it is **four times slower in every row**
(181.9 s against 45.6 s on the 4.30 MP source, 25.7 s against 5.7 s on the
smallest one) and it **holds more memory in three rows out of four** (6 397 MB
against 4 335 MB on the 4.30 MP source; on the 2.43 MP source the
classification is the one that holds more, 4 444 MB against 4 409 MB).

**That is the price of the correction.** The work grid is now the source
itself — 2400 × 1792 pixels instead of the 1000 × 747 pixels of the grid that
decimated it — so the geometry of every region is read on a grid that carries
every pixel of the source. On the 1560 × 1560 source the grid that decimated
left 922 400 of the 1 808 000 areas without a width and without a perimeter at
all, and the grid that never decimates gives every one of them a geometry.
Measured on the same machine, in the same session and with the same method —
the revision that decimates the grid, three runs of the area map per source —
the time of the area map went from 22.0 / 45.3 / 64.4 / 79.5 s to
25.7 / 50.5 / 116.6 / 181.9 s, and the peak of the resident set from
941 / 2 160 / 3 991 / 4 543 MB to 1 006 / 2 162 / 4 409 / 6 397 MB.

**The price is in the time, and it shows where the source is finer than the
work scale.** The grid of the old revision was 1000 × 1000 pixels on every
square source and 1000 × 747 on the 4.30 MP one; the grid of the new one is
the source itself wherever the source is finer than the work scale. On the
700 × 700 source the two grids are the same — 1000 × 1000, finer than the
source — and the time moves by a sixth (22.0 s against 25.7 s). On the
1040 × 1040 one the grid grew from 1000 × 1000 to 1040 × 1040 and the time
moved by a tenth (45.3 s against 50.5 s). On the two sources the work scale
does not reach, the 1560 × 1560 one and the 4.30 MP one, the old grid
decimated them and the correction costs 1.8 and 2.3 times the time
(64.4 s against 116.6 s and 79.5 s against 181.9 s). The peak of the resident
set moves far less than the time does, and its move stays inside the spread of
the measurement — 47 % on the 4.30 MP source — where the move of the time does
not: the time spread there is 7 %.

What it spends the time on is still the **width of every area**: the distance
transform is read on the crop of every region of the grid, one call per area,
and it is the largest share of the run (three quarters of it on the smallest
source, read from a profile of the run; the distance transform of the regions
alone is close to three fifths); the verdict of every region, measured through
the helper the classification uses, takes the rest. What it spends the memory
on is the **published areas**: one block per region, with its thread and its
notices, and no evidence block beside it.

The area map (F4) reuses this unit and inherits the cost: its areas are
published **eagerly**, because the contract asks for one area per region and a
lazy list is not a list of areas. What stays lazy is everything the published
area does not carry: no evidence block per region, no measurement of the whole
image per region and no second copy of the per-region readings.

## The color map and the thread palette

### The effective color cap

The cap of the color map is the cap of the classification and not a second rule:
the cap of the author when `Params.max_colors` carries one, and the cap the class
of the image decides otherwise — 8 for `flat` and `line`, 15 for `gradient` and
`photo`.

The effective cap is the smaller of that cap and the number of threads the
profile holds. Asking for more colors than the profile has threads is trimmed,
never refused: `max_colors` reports the effective cap, `max_colors_source` says
who decided it (`class` or `author`) and `max_colors_limited_by_table` says
whether the table shortened it. With the three shipped tables the flag is always
`false` — they hold 44 threads each and the cap never exceeds 20 — and it only
turns `true` with a smaller table, such as the catalog of the author.

### The thread tables of the fabric profiles

The threads of a profile live in a CSV file and not in the code: the table is
data, so a real catalog can replace the reference one without touching the
pipeline. The file is `<repo root>/data/threads/<profile>.csv`, where `<profile>`
is `cotton`, `terry` or `acrylic`, and the environment variable
`AUTOEMBROIDERY_THREADS_DIR` overrides the directory it is read from:

```bash
export AUTOEMBROIDERY_THREADS_DIR=/path/to/threads
```

The header of a table is the one the brief fixes, and its columns carry the
English names of the code: the table is authored in the same language as the
module that reads it, so the column named in a rejection is the column the
author sees in the file.

```text
code,name,hex_srgb,family,max_stitch_length_mm
```

Every row is validated as it is read: the code is not empty and is not repeated,
the name and the family are not empty, the color is a valid sRGB value and the
maximum stitch length is a number greater than zero. A broken row rejects the
whole table with a `ValidationError` whose message names the file, the row, the
column and the value.

There is **no default palette and no fallback**: a missing or a malformed table
fails explicitly, because a conversion that silently used another palette would
publish threads the author never chose. The tables are read on every call, so a
substituted table is visible on the next conversion.

The tables are the author's material and they are **not versioned**: a fresh
clone without `data/threads/` fails explicitly, which is the correct behavior and
not a defect.

### The coverage rule of the tables

Covering the gamut is three checkable rules, and every table of every profile
satisfies them:

1. **The reference-color rule.** The eight reference colors are fixed constants:
   white `#FFFFFF`, black `#000000`, red `#C8102E`, yellow `#FFDF00`, green
   `#00A14B`, teal `#00AEEF`, blue `#0F4C81` and magenta `#E4007F`. For each of
   them, the nearest thread of the table is within **ΔE76 ≤ 20**.
2. **The achromatic rule.** The table holds at least one `white`, one `black` and
   one `grey` row.
3. **The family rule.** The table holds at least one row of each of the nine
   chromatic families: `red`, `orange`, `yellow`, `green`, `teal`, `blue`,
   `violet`, `magenta` and `brown`.

Each shipped table holds **44 rows**: 8 achromatics (white, black and 6 greys)
plus the nine chromatic families with 4 tones each. The profiles differ in the
light end: the terry table replaces the light tone of the six pastel-prone
families with a deeper variant, because pale tones sink into the pile of a
towel. The same pale color therefore gets a different thread in terry than in
cotton, while the colors, their order and their weights stay the same.

### The warning of a strong simplification

When the detected colors fall on fewer distinct threads than half of them, the
palette was simplified further than the image asks for (RF-03). The color map
declares it three ways: `strong_simplification` is `true`, the notice is appended
to `warnings`, and the structured logger writes a warning whose stable code is
`STRONG_SIMPLIFICATION`. The threshold is the `strong_simplification_ratio`
(0.5) of the thresholds module, the single tunable point of the capability.

### The range is a reference range, not the physical catalog

The shipped tables are a **standard reference range** (of the Isacord/Madeira
kind), written by hand, and **not the physical catalog of the author**. The
result declares it in every call: `thread_range_source` is `reference_range`, so
the report of a later stage carries the assumption instead of hiding it.

The concrete range of every profile stays open (**P-1 / D-3**): the physical
catalog of the author is the best source, and it can replace the reference tables
**without touching the pipeline** — only the CSV files change, and the coverage
rule above tells whether the new table still covers the gamut.

Until the range is closed, the quality of the palette is a hypothesis. The
battery of physical validation (F17) is what measures it.

## The area map and the geometry

The area map publishes the areas of the image as the segmentation already cut
them: one area per region, never dropped and never merged. The areas arrive in
the order of the segmentation, by descending pixel area and then by the first
pixel of the region, and the identifier of an area is the identifier of the
region it comes from.

### The work scale and the millimetric measures

The lengths of the areas are read on the **work grid**, the grid of the final
size, because the sewing decisions are taken on that grid. The millimetric
measures exist **only when the request carries a final size**: without one,
`area_mm2`, `perimeter_mm` and `width_mm` are `None` for every area, because
there is no scale to reason about. It is the same rule the classification
follows for the `area_mm2` of its regions.

**The work scale of 10 px/mm (equivalent to about 254 ppi) is a floor and not a
ceiling.** The grid is the **maximum** between the work scale and the
resolution of the source, on each axis: a source of 2400 × 1792 pixels at a
final size of 100 mm gives a grid of 2400 × 1792 pixels, and a source of 200 ×
200 pixels at the same size gives a grid of 1000 × 1000. The grid is never
finer than the source, so the resampling that reads it visits every row and
every column of the source and **no region of the source can fall outside the
grid**. The work scale is the minimum resolution the sewing decisions are
taken on; a source that is finer than it is measured on its own pixels instead
of being decimated.

The **millimeters a work pixel is worth are the ones of the grid itself**, on
each axis: `width_mm / work_width` on the horizontal one and `height_mm /
work_height` on the vertical one. The perimeter is a sum of edges and every
edge is converted with the factor of **its own axis**: the edges that run
horizontally with the millimeters of the horizontal axis, the ones that run
vertically with the millimeters of the vertical one. The width is a distance
that belongs to no axis, so it is converted with the **geometric mean** of the
two factors.

The three measures do not come from the same grid. `area_mm2` is computed from
the **pixels of the source**, with the exact rule the classification already
uses, so the area of an area and the area of its region in the classification
are the same number. The perimeter and the width are read on the **work grid**,
so the three can differ from each other by up to **one pixel of the source**.

### The conventions of the two lengths

**The perimeter is the crack length of the region on the work grid**: the length
of the edges that separate the region from a different region, counted on the
4-neighbourhood of the grid, with every edge counted once for each of the two
sides it separates. The perimeter of a square of side S work pixels is
therefore 4·S work pixels, and the perimeter of a stroke of w work pixels is
2·w + 2.

**The border of the grid bounds the region that reaches it.** The outer edge of
the grid is a boundary of the region that touches it, and it counts: every pixel
of the region on the border carries one edge for the side it touches, and a
pixel of a corner carries one edge for each of the two sides it touches. A
square that bleeds to the edge of the image therefore publishes the perimeter of
its four sides and not the sum of the cracks inside it: an image of 200 × 200
pixels at a final size of 100 × 100 mm publishes a perimeter of **400 mm**, the
four sides of a square of 100 mm, while a square of 50 × 50 pixels that never
reaches the border still publishes **100 mm**. The convention applies to every
region, and it is why the perimeter of an area that touches the border of the
design is longer than the sum of its inner cracks.

**The width is twice the maximum of the distance transform** of the region: the
distance from a pixel of the region to the nearest pixel outside it, read on the
crop of the region. It is exact for a straight-sided shape whose width is an
even number of work pixels, and it over-measures an odd one by one work pixel:
a square of 7 work pixels is published as 8. A work pixel is worth the
millimeters of the grid the measure was read on — 0.1 mm when the grid sits at
the work scale and less on a finer grid. A round shape is measured against a
reference, and **the reference decides the sign of the bias**: against the
nominal width of a rasterized disc — `2R+1` work pixels — the measure
under-reads by 0.17 to 0.86 work pixels (R = 3 to 20, mean 0.29), and against
the inscribed width of the drawn shape — the union of its squares — it
over-reads by 1.4 to 2.2 work pixels. A stroke that runs at forty five degrees
is over-measured by 0.7 to 1.3 work pixels, which is at most a tenth of its
thickness once the stroke is about 1.5 mm wide.

The bias is stated next to the
[thresholds](#the-detail-thresholds-are-initial-hypotheses), because the width
is an approximation of the Euclidean inscribed width: the transform is a chamfer
computed with numpy alone, and scipy is not a dependency of this project and
must not become one. The **flagging rule is unaffected** by the bias: the
comparison is made on the lower bound of the measure, one whole work pixel
below it, and that conservative truncation dominates the bias of the measure.

**The comparison against the width threshold is truncated.** The published
`width_mm` keeps the value of the distance transform, but the flag is raised on
the **lower bound** of that measure, one work pixel below it, so a shape whose
true width is 0.7 mm — published as 0.8 mm — **is** flagged `below_min_width`.
The published width and the flag can therefore disagree by one work pixel, and
the measure the notice carries is the lower bound and not the published width.

**The size of that truncation depends on the grid, and so does the flag.** The
work pixel the bound sits one below is worth the millimeters of the grid the
measure was read on: 0.1 mm when the grid sits at the work scale and **less on
a finer grid**. A shape that misses the threshold by less than that pixel is
therefore **flagged less often on a fine grid than on a coarse one**: the
`below_min_width` flag is **less conservative** the finer the source is. It is
the price of an exact measure — the bias of the measure is one work pixel
either way, and that pixel is worth fewer millimeters the finer the grid is —
and it is the reason the flag is read as a candidate and never as a decision.

**The truncation has a cost, and the cost is paid at the exact boundary.** A
shape whose true width is **exactly** the minimum of 0.8 mm — eight work pixels
— is **also** flagged `below_min_width`: its published width is 0.8 mm and the
lower bound the flag is raised on is 0.7 mm. The measure cannot tell a shape of
seven work pixels from one of eight, because the distance transform reads both
as eight, so the comparison runs one work pixel early and the shape that sits
exactly on the minimum is announced as a candidate. The published width and the
flag disagree by one work pixel at that boundary too, and the block that
carries them is self-contradictory on purpose: the rule is conservative, so a
shape that a later capability may well sew reaches the planner as a candidate.

### The detail thresholds are initial hypotheses

Every number the area map compares its measures against lives in a single
module, `app/modules/conversion/helpers/area_thresholds.py`, so the calibration
of the capability is the edition of one file.

> **The values shipped here are initial hypotheses, not calibrated constants.**
> The battery of physical validation (F17) is what calibrates them. Until then a
> flag can be wrong, and a flag is only a flag.

| Threshold | What it decides |
| --- | --- |
| `min_width_mm` | The narrowest width a shape may have and still be sewable: 0.8 mm. |
| `min_area_mm2` | The smallest area a shape may have and still be sewable: 3 mm². |

The `min_width_mm` threshold is compared against the **lower bound** of the
published width, and that bound is one **work pixel** below it. The pixel is
worth the millimeters of the grid the measure was read on, so the flag is
**less conservative on a fine grid**: the same shape can be flagged on a coarse
grid and not on a fine one. The
[conventions of the two lengths](#the-conventions-of-the-two-lengths) say how
that bound is computed and what it costs.

### The area map measures and flags, it never decides

An area that falls below one of the thresholds is published as a **candidate**,
with the measure that triggered the flag and the threshold it was compared
against. The block of a notice names a rule, a measure, a threshold and a unit,
and nothing else: it carries no action, no treatment, no removal, no merge and
no replacement key. What to do with a candidate belongs to the capability that
plans the work, not to the one that measures it.

### The thread, the class and the priority of an area

The **thread of an area is the thread of the palette color that covers the
majority of its pixels**: the color of the palette of the fabric profile, the
same one the color map publishes, and a tie goes to the color that comes first in
the palette, which is ordered by descending weight. The count is one pass per
palette color over the pixels of the image, never one pass per area, so its cost
does not grow with the number of pixels an area holds.

The **areas are the regions of the segmentation the project already has**: the
classification segments the image and the area map reuses that segmentation, so
the project carries one segmentation and not two. Two contiguous areas that
share a thread stay two areas — grouping the areas by color is the job of the
plan, not of the map.

The **class and the priority of an area are the ones the classification already
gave to its region**. The area map classifies nothing: it calls the helper the
classification itself calls, so the verdict of an area and the verdict of its
region are the same verdict, and the project carries one classification and not
two.

## Examples

`inspect_image`, `classify_image`, `color_map` and `area_map` are asynchronous
functions: calling one of them returns a coroutine, and `await` is only valid
inside an asynchronous function or inside a running event loop. A script that
awaits at the top level raises `SyntaxError: 'await' outside function`.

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

### A color map

The color map needs no final size and reports the colors of the image with the
thread that stands for each one:

```python
import asyncio

from app import Params, color_map

result = asyncio.run(color_map("logo.png", Params(max_colors=8, fabric="cotton")))

for color in result["colors"]:
    print(color["hex"], color["weight"], color["thread"]["code"])
```

### An area map

The area map needs no final size either, and it reports the areas of the image
with the thread that stands for each one:

```python
import asyncio

from app import Params, area_map

result = asyncio.run(area_map("logo.png", Params(max_colors=8, fabric="cotton")))

for area in result["areas"]:
    print(area["id"], area["area_px"], area["thread"]["code"], area["kind"])
```

With a final size the same areas carry their millimetric geometry, and an area
below a threshold carries the flag that says so:

```python
import asyncio

from app import Params, area_map

result = asyncio.run(area_map("logo.png", Params(width_mm=100.0, height_mm=100.0)))

for area in result["areas"]:
    print(
        area["id"],
        area["area_mm2"],
        area["perimeter_mm"],
        area["width_mm"],
        area["detail_notices"],
    )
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
