"""Fixtures and the async runner shared by the test suite."""

import asyncio
import inspect
import sys
from pathlib import Path

import pytest
from PIL import Image

_REPOSITORY_ROOT = Path(__file__).resolve().parent.parent

if str(_REPOSITORY_ROOT) not in sys.path:
    # The pytest console script does not put the working directory on the import
    # path, so the repository root is prepended here to keep the package
    # importable from a bare `pytest` run.
    sys.path.insert(0, str(_REPOSITORY_ROOT))


def pytest_pyfunc_call(pyfuncitem):
    """Run coroutine test functions without depending on an async pytest plugin."""
    test_function = pyfuncitem.obj
    if not inspect.iscoroutinefunction(test_function):
        return None
    parameters = inspect.signature(test_function).parameters
    kwargs = {
        name: value for name, value in pyfuncitem.funcargs.items() if name in parameters
    }
    asyncio.run(test_function(**kwargs))
    return True


@pytest.fixture
def png_file(tmp_path: Path) -> Path:
    """A 64x32 RGB PNG file."""
    path = tmp_path / "logo.png"
    Image.new("RGB", (64, 32), (12, 34, 56)).save(path, format="PNG")
    return path


@pytest.fixture(params=[".jpg", ".jpeg", ".webp", ".bmp"])
def supported_image_file(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    """A 24x16 RGB file in each of the supported image formats."""
    path = tmp_path / f"image{request.param}"
    Image.new("RGB", (24, 16), (9, 8, 7)).save(path)
    return path


@pytest.fixture
def gif_file(tmp_path: Path) -> Path:
    """A GIF file, in a format the library does not support."""
    path = tmp_path / "animation.gif"
    Image.new("RGB", (24, 16), (9, 8, 7)).save(path, format="GIF")
    return path


@pytest.fixture
def rgba_png_file(tmp_path: Path) -> Path:
    """A 64x32 RGBA PNG file carrying transparency."""
    path = tmp_path / "logo_rgba.png"
    Image.new("RGBA", (64, 32), (12, 34, 56, 128)).save(path, format="PNG")
    return path


@pytest.fixture
def palette_png_file(tmp_path: Path) -> Path:
    """A 32x16 palette PNG whose first palette entry is transparent."""
    path = tmp_path / "palette.png"
    image = Image.new("P", (32, 16), color=1)
    image.putpalette(
        [channel for index in range(256) for channel in (index, index, index)]
    )
    image.paste(0, (0, 0, 16, 16))
    image.save(path, format="PNG", transparency=0)
    return path


@pytest.fixture
def corrupt_file(tmp_path: Path) -> Path:
    """A PNG file whose payload is truncated."""
    source = tmp_path / "source.png"
    Image.new("RGB", (64, 32), (12, 34, 56)).save(source, format="PNG")
    payload = source.read_bytes()
    path = tmp_path / "corrupt.png"
    path.write_bytes(payload[: len(payload) // 2])
    return path
