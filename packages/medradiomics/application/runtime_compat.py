"""Small, explicit runtime fixes for copied Windows environments.

Python 3.7 predates ``os.add_dll_directory``.  When a conda environment is
started directly, Windows can therefore miss DLLs stored in ``Library/bin``
even when the files are present.  Load only the known runtime dependency by
absolute path; never scan or load arbitrary project DLLs.
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional


_DLL_DIRECTORY_HANDLES: List[object] = []
_DLL_HANDLES: List[object] = []


def _runtime_directories(prefix: Optional[Path] = None) -> List[Path]:
    environment = Path(prefix or sys.prefix).resolve()
    return [
        environment,
        environment / "DLLs",
        environment / "Library" / "bin",
        environment / "Library" / "usr" / "bin",
    ]


def prepare_windows_runtime(prefix: Optional[Path] = None) -> Dict[str, object]:
    """Prepare the copied conda runtime and preload SQLite on Python 3.7."""

    if os.name != "nt":
        return {"platform": os.name, "prepared": True, "loaded": []}

    directories = [path for path in _runtime_directories(prefix) if path.is_dir()]
    existing_path = os.environ.get("PATH", "")
    known = {item.casefold() for item in existing_path.split(os.pathsep) if item}
    prepend = [str(path) for path in directories if str(path).casefold() not in known]
    if prepend:
        os.environ["PATH"] = os.pathsep.join(prepend + [existing_path])

    search_directory = ""
    library_bin = Path(prefix or sys.prefix) / "Library" / "bin"
    if hasattr(os, "add_dll_directory"):
        for directory in directories:
            try:
                _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(str(directory)))
            except OSError:
                continue
    elif library_bin.is_dir():
        # Python 3.7 has no per-directory DLL API. Restrict the legacy process
        # search directory to this environment's signed/managed runtime folder.
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.SetDllDirectoryW.argtypes = [ctypes.c_wchar_p]
        kernel32.SetDllDirectoryW.restype = ctypes.c_int
        if kernel32.SetDllDirectoryW(str(library_bin)):
            search_directory = str(library_bin)

    loaded: List[str] = []
    sqlite_dll = library_bin / "sqlite3.dll"
    if sqlite_dll.is_file():
        try:
            handle = ctypes.WinDLL(str(sqlite_dll))
            _DLL_HANDLES.append(handle)
            loaded.append(str(sqlite_dll))
        except OSError as exc:
            return {
                "platform": os.name,
                "prepared": False,
                "loaded": loaded,
                "error": "SQLite runtime preload failed: {}".format(exc),
            }

    return {
        "platform": os.name,
        "prepared": True,
        "loaded": loaded,
        "searchDirectory": search_directory,
    }
