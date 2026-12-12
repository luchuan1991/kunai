"""Minimal ctypes binding for the OpenSlide 4.x native library.

Why this module exists
----------------------
The main runtime environment is Python 3.7 (``radiomics_lab``).  No official
``openslide-python`` release supports *both* Python 3.7 *and* the OpenSlide 4.x
native library that ships with ``openslide-bin`` (1.4.x requires >=3.10, 1.3.x
requires >=3.8, and the 3.7-compatible 1.2.x only speaks the OpenSlide 3.x ABI).
The native ``libopenslide-1.dll`` itself loads and runs fine under 3.7, so this
module drives it directly through ``ctypes`` and exposes just the small slice of
the ``openslide.OpenSlide`` interface that :class:`SlideReader` needs.

Without this, a whole-slide ``.svs`` opened in the main env falls back to a PIL
full-image decode and trips ``DecompressionBombError`` on the gigapixel level 0.
Through OpenSlide the pyramid is read lazily and never fully decoded.

This is a drop-in for the subset used by the pipeline: ``OpenSlide`` with
``level_count`` / ``level_dimensions`` / ``level_downsamples`` / ``properties`` /
``get_best_level_for_downsample`` / ``read_region`` / ``get_thumbnail`` /
``close``, plus the module-level ``PROPERTY_NAME_OBJECTIVE_POWER`` constant.
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import POINTER, byref, c_char_p, c_double, c_int32, c_int64, c_uint32, c_void_p
from pathlib import Path
from typing import List, Optional, Tuple

PROPERTY_NAME_OBJECTIVE_POWER = "openslide.objective-power"
PROPERTY_NAME_MPP_X = "openslide.mpp-x"
PROPERTY_NAME_MPP_Y = "openslide.mpp-y"


class OpenSlideError(Exception):
    """Raised when the OpenSlide library reports an error on a slide."""


class OpenSlideUnsupportedFormatError(OpenSlideError):
    """Raised when the native library cannot recognise the slide format."""


if sys.platform == "win32":
    _DLL_NAME = "libopenslide-1.dll"
elif sys.platform == "darwin":
    _DLL_NAME = "libopenslide.1.dylib"
else:
    _DLL_NAME = "libopenslide.so.1"


def _site_packages_candidates() -> List[Path]:
    roots: List[Path] = []
    prefix = Path(sys.prefix)
    roots.append(prefix / "Lib" / "site-packages" / "openslide_bin")
    roots.append(prefix / "lib" / "site-packages" / "openslide_bin")
    version_dir = "python%d.%d" % (sys.version_info[0], sys.version_info[1])
    roots.append(prefix / "lib" / version_dir / "site-packages" / "openslide_bin")
    return roots


def _candidate_dll_paths() -> List[Path]:
    """Locations to probe for the native library, in priority order."""

    candidates: List[Path] = []
    env_dll = os.environ.get("HUANGSIR_OPENSLIDE_DLL")
    if env_dll:
        candidates.append(Path(env_dll))
    env_dir = os.environ.get("HUANGSIR_OPENSLIDE_DIR")
    if env_dir:
        candidates.append(Path(env_dir) / _DLL_NAME)

    # Both product environments live side by side under ``.mamba/envs``.  The AI
    # environment always installs ``openslide-bin`` and the clinical+HE route
    # depends on it, so its DLL is reliably present even when reading slides
    # from the Python 3.7 main-env pipeline process.  Resolve the sibling env
    # from the running interpreter's own prefix first: this points at the real
    # ``.mamba`` tree in both production and worktree checkouts (which do not
    # copy ``.mamba``), unlike a path guessed from this file's location.
    sibling_envs = Path(sys.prefix).parent
    for env_name in ("radiomics_lab", "radiomics_ai"):
        candidates.append(
            sibling_envs / env_name / "Lib" / "site-packages" / "openslide_bin" / _DLL_NAME
        )

    repo_root = Path(__file__).resolve().parents[2]
    mamba_envs = repo_root / ".mamba" / "envs"
    for env_name in ("radiomics_lab", "radiomics_ai"):
        candidates.append(
            mamba_envs / env_name / "Lib" / "site-packages" / "openslide_bin" / _DLL_NAME
        )

    for root in _site_packages_candidates():
        candidates.append(root / _DLL_NAME)

    candidates.append(Path(__file__).resolve().parent / "_vendor_openslide" / _DLL_NAME)
    return candidates


def _configure(lib: ctypes.CDLL) -> None:
    lib.openslide_detect_vendor.restype = c_char_p
    lib.openslide_detect_vendor.argtypes = [c_char_p]
    lib.openslide_open.restype = c_void_p
    lib.openslide_open.argtypes = [c_char_p]
    lib.openslide_get_error.restype = c_char_p
    lib.openslide_get_error.argtypes = [c_void_p]
    lib.openslide_get_level_count.restype = c_int32
    lib.openslide_get_level_count.argtypes = [c_void_p]
    lib.openslide_get_level_dimensions.restype = None
    lib.openslide_get_level_dimensions.argtypes = [c_void_p, c_int32, POINTER(c_int64), POINTER(c_int64)]
    lib.openslide_get_level_downsample.restype = c_double
    lib.openslide_get_level_downsample.argtypes = [c_void_p, c_int32]
    lib.openslide_get_best_level_for_downsample.restype = c_int32
    lib.openslide_get_best_level_for_downsample.argtypes = [c_void_p, c_double]
    lib.openslide_get_property_value.restype = c_char_p
    lib.openslide_get_property_value.argtypes = [c_void_p, c_char_p]
    lib.openslide_read_region.restype = None
    lib.openslide_read_region.argtypes = [c_void_p, POINTER(c_uint32), c_int64, c_int64, c_int32, c_int64, c_int64]
    lib.openslide_close.restype = None
    lib.openslide_close.argtypes = [c_void_p]


def _load_library() -> Optional[ctypes.CDLL]:
    for candidate in _candidate_dll_paths():
        try:
            if not candidate or not candidate.exists():
                continue
        except OSError:
            continue
        directory = str(candidate.parent)
        # OpenSlide 4.x bundles its dependencies, but keep the loader able to
        # resolve any sibling DLLs on every supported interpreter.
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(directory)  # type: ignore[attr-defined]
            except OSError:
                pass
        os.environ["PATH"] = directory + os.pathsep + os.environ.get("PATH", "")
        try:
            lib = ctypes.CDLL(str(candidate))
        except OSError:
            continue
        try:
            _configure(lib)
        except AttributeError:
            # A library missing expected symbols is not a usable OpenSlide.
            continue
        return lib
    return None


_LIBRARY = None  # type: Optional[ctypes.CDLL]
_LIBRARY_LOADED = False


def _require_library() -> Optional[ctypes.CDLL]:
    global _LIBRARY, _LIBRARY_LOADED
    if not _LIBRARY_LOADED:
        _LIBRARY_LOADED = True
        _LIBRARY = _load_library()
    return _LIBRARY


def available() -> bool:
    """Return whether the native OpenSlide library could be loaded."""

    try:
        return _require_library() is not None
    except Exception:  # noqa: BLE001
        return False


def _resampling_filter():
    from PIL import Image

    resampling = getattr(Image, "Resampling", None)
    if resampling is not None:
        return resampling.LANCZOS
    return Image.LANCZOS


def _region_to_rgba_image(buffer, width: int, height: int):
    """Convert an OpenSlide premultiplied-ARGB buffer into a straight RGBA image."""

    import numpy as np
    from PIL import Image

    width = int(width)
    height = int(height)
    # Native little-endian ARGB32 lands in memory as B, G, R, A bytes.
    flat = np.frombuffer(buffer, dtype=np.uint8).reshape(height, width, 4)
    blue = flat[:, :, 0].astype(np.uint16)
    green = flat[:, :, 1].astype(np.uint16)
    red = flat[:, :, 2].astype(np.uint16)
    alpha = flat[:, :, 3].astype(np.uint16)

    out = np.empty((height, width, 4), dtype=np.uint8)
    opaque = alpha > 0
    safe_alpha = np.where(opaque, alpha, np.uint16(1))
    for index, channel in enumerate((red, green, blue)):
        straight = np.minimum(np.uint16(255), (channel * 255 + safe_alpha // 2) // safe_alpha)
        out[:, :, index] = np.where(opaque, straight, np.uint16(0)).astype(np.uint8)
    out[:, :, 3] = alpha.astype(np.uint8)
    return Image.fromarray(out, "RGBA")


class _Properties:
    """Read-only view over OpenSlide slide properties."""

    def __init__(self, lib: ctypes.CDLL, osr: c_void_p):
        self._lib = lib
        self._osr = osr

    def get(self, name: str, default=None):
        value = self._lib.openslide_get_property_value(self._osr, str(name).encode("utf-8"))
        if value is None:
            return default
        return value.decode("utf-8", "replace")

    def __getitem__(self, name: str):
        value = self.get(name)
        if value is None:
            raise KeyError(name)
        return value

    def __contains__(self, name: str) -> bool:
        return self.get(name) is not None


class OpenSlide:
    """ctypes-backed drop-in for the subset of ``openslide.OpenSlide`` we use."""

    def __init__(self, filename):
        lib = _require_library()
        if lib is None:
            raise OpenSlideError("未找到可用的 OpenSlide 原生库（libopenslide-1.dll）。")
        self._lib = lib
        self._osr = None  # type: Optional[c_void_p]
        handle = lib.openslide_open(str(filename).encode("utf-8"))
        if not handle:
            raise OpenSlideUnsupportedFormatError(
                "OpenSlide 无法识别该切片格式：%s" % filename
            )
        self._osr = c_void_p(handle)
        error = lib.openslide_get_error(self._osr)
        if error is not None:
            message = error.decode("utf-8", "replace")
            self.close()
            raise OpenSlideError(message)

        count = int(lib.openslide_get_level_count(self._osr))
        dimensions: List[Tuple[int, int]] = []
        downsamples: List[float] = []
        for level in range(max(0, count)):
            width = c_int64()
            height = c_int64()
            lib.openslide_get_level_dimensions(self._osr, level, byref(width), byref(height))
            dimensions.append((int(width.value), int(height.value)))
            downsamples.append(float(lib.openslide_get_level_downsample(self._osr, level)))
        self.level_count = count
        self.level_dimensions = tuple(dimensions)
        self.level_downsamples = tuple(downsamples)
        self.properties = _Properties(lib, self._osr)

    @property
    def dimensions(self) -> Tuple[int, int]:
        return self.level_dimensions[0]

    def _check_error(self) -> None:
        if self._osr is None:
            return
        error = self._lib.openslide_get_error(self._osr)
        if error is not None:
            raise OpenSlideError(error.decode("utf-8", "replace"))

    def get_best_level_for_downsample(self, downsample: float) -> int:
        if self._osr is None:
            raise OpenSlideError("切片已关闭。")
        return int(
            self._lib.openslide_get_best_level_for_downsample(self._osr, c_double(float(downsample)))
        )

    def read_region(self, location, level, size):
        from PIL import Image

        if self._osr is None:
            raise OpenSlideError("切片已关闭。")
        width = int(size[0])
        height = int(size[1])
        if width <= 0 or height <= 0:
            return Image.new("RGBA", (max(0, width), max(0, height)))
        buffer = (c_uint32 * (width * height))()
        self._lib.openslide_read_region(
            self._osr,
            buffer,
            int(location[0]),
            int(location[1]),
            int(level),
            width,
            height,
        )
        self._check_error()
        return _region_to_rgba_image(buffer, width, height)

    def get_thumbnail(self, size):
        from PIL import Image

        max_width = max(1, int(size[0]))
        max_height = max(1, int(size[1]))
        base_width, base_height = self.level_dimensions[0]
        downsample = max(
            base_width / float(max_width),
            base_height / float(max_height),
        )
        level = self.get_best_level_for_downsample(downsample)
        level = min(max(0, level), self.level_count - 1)
        level_width, level_height = self.level_dimensions[level]
        region = self.read_region((0, 0), level, (level_width, level_height))
        background = Image.new("RGB", region.size, (255, 255, 255))
        alpha = region.split()[3] if region.mode == "RGBA" else None
        background.paste(region, mask=alpha)
        background.thumbnail((max_width, max_height), _resampling_filter())
        return background

    def close(self) -> None:
        if getattr(self, "_osr", None) is not None:
            try:
                self._lib.openslide_close(self._osr)
            finally:
                self._osr = None

    def __enter__(self) -> "OpenSlide":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


__all__ = [
    "OpenSlide",
    "OpenSlideError",
    "OpenSlideUnsupportedFormatError",
    "PROPERTY_NAME_OBJECTIVE_POWER",
    "PROPERTY_NAME_MPP_X",
    "PROPERTY_NAME_MPP_Y",
    "available",
]
