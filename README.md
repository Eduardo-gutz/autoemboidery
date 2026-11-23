# autoembroidery

A Python library that turns images into machine-stitchable embroidery files.
The conversion pipeline is cut into vertical slices: each one delivers a
capability, from the inspection of the input image to the DST file the machine
reads.

The library is a package, not an application: no command line, no server, no
GUI. Its whole public surface is the set of asynchronous functions exported by
`app`.

## Documentation index

Each module under `app/modules/` carries its own README that documents its
public surface, its result, the formats it accepts, the exceptions it raises
and the rules it follows. **This file is the index of those documents.**

### Published modules

| Module | Capability | Public surface | Documentation |
| --- | --- | --- | --- |
| `app/modules/conversion/` | F1 — Inspection and validation of the input | `inspect_image` | [README](app/modules/conversion/README.md) |
| `app/modules/conversion/` | F2 — Classification of the image and of its regions | `classify_image` | [README](app/modules/conversion/README.md) |

### Capabilities in the roadmap

The capabilities below are fixed by the technical specification of the project.
Each one arrives as its own module under `app/modules/`, and its README joins
the table above on the day its slice lands.

| Capability | Public surface | Slice |
| --- | --- | --- |
| Color map and thread palette | `color_map` | F3 |
| Area map and geometry | `area_map` | F4 |
| Embroidery plan | `plan` | F5 |
| Background, cleanup and preparation | — | F6 |
| Vectorization and detail rules | — | F7 |
| Stitch generation | — | F8 |
| Sequencing and stitch order | — | F9 |
| DST file writer | — | F10 |
| Color sheet | — | F11 |
| Embroidery preview | — | F12 |
| DST reader | `read_dst` | F13 |
| Automatic evaluation and retry | — | F14 |
| Full conversion, report and delivery | `convert` | F15 |
| Determinism, reproducibility and packaging | — | F16 |
| Physical validation: the 30-image battery and its rubric | — | F17 |

## Public API

The package exports what is implemented so far. The names of the remaining
capabilities are fixed by the specification and arrive with their slice.

```python
from app import (
    Params,
    UnsupportedImageError,
    ValidationError,
    classify_image,
    inspect_image,
)
```

| Name | Kind | Description |
| --- | --- | --- |
| `inspect_image` | async function | Validates an image and the conversion parameters, and reports the properties of the image. See the [conversion module](app/modules/conversion/README.md). |
| `classify_image` | async function | Classifies an image and each of its regions, and reports the measurements behind every verdict. See the [conversion module](app/modules/conversion/README.md). |
| `Params` | dataclass | The conversion parameters accepted at the boundary. |
| `ValidationError` | exception | The parameters do not satisfy the boundary contract. Code: `VALIDATION_ERROR`. |
| `UnsupportedImageError` | exception | The image is missing, unreadable, corrupt or in an unsupported format. Code: `UNSUPPORTED_IMAGE`. |

### Example

```python
import asyncio

from app import Params, classify_image, inspect_image

result = asyncio.run(inspect_image("logo.png", Params(width_mm=100.0)))
print(result["width"], result["warnings"])

verdict = asyncio.run(classify_image("logo.png", Params(width_mm=100.0)))
print(verdict["image"], verdict["regions"][0]["kind"])
```

The [conversion module](app/modules/conversion/README.md#examples) documents the
ways to call the asynchronous API.

## Project layout

```
app/
  __init__.py              public API of the package
  main.py                  composition root — not executable
  core/                    shared infrastructure
    errors/                the two public exceptions
    utils/                 generic helpers with no business logic
    logger.py              the structured logger
    params.py              the conversion parameters and their validation
  modules/
    conversion/            F1, F2 — inspection of the input and classification
      README.md            the documentation of the module
data/
  eval/                    the battery of images for the physical validation
tests/                     mirrors the package tree
```

A module never imports another module: what is shared lives in `app/core/`.

## Development

The library requires **Python 3.14**.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Run the checks:

```bash
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

The suite runs the asynchronous tests through a hook of `tests/conftest.py`, so
no asynchronous plugin is required.

## Reference documents

The boundary validation is written by hand, in `app/core/params.py`. A declarative
schema was studied and the decision was to defer it: the parameters keep the
hand-written validators, and the decision is revisited at F2 with the real domain
objects in hand.
