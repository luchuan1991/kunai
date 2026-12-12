from __future__ import annotations

import fnmatch
import os
import stat
from pathlib import Path
from typing import Iterable, Iterator, Optional, Sequence


class UnsafePathError(ValueError):
    pass


def is_reparse_point(path: Path) -> bool:
    try:
        attributes = int(getattr(path.lstat(), "st_file_attributes", 0) or 0)
    except OSError:
        return False
    return bool(attributes & 0x400)


def _lexical_absolute(path: Path) -> Path:
    """Return an absolute, normalized path without resolving links."""

    return Path(os.path.abspath(str(path.expanduser())))


def _inspect_components(path: Path, root: Path, allow_missing: bool = False):
    """lstat every existing component and never resolve through a link."""

    absolute = _lexical_absolute(path)
    parts = absolute.parts
    if not parts:
        raise UnsafePathError("无法规范化路径：%s" % path)
    current = Path(parts[0])
    status = None
    for index, part in enumerate(parts):
        if index:
            current = current / part
        try:
            status = current.lstat()
        except FileNotFoundError as exc:
            if allow_missing:
                return None
            raise UnsafePathError("路径不存在：%s（声明路径 %s）" % (current, root)) from exc
        except OSError as exc:
            raise UnsafePathError("无法读取路径组件元数据：%s（声明路径 %s）" % (current, root)) from exc
        attributes = int(getattr(status, "st_file_attributes", 0) or 0)
        if stat.S_ISLNK(status.st_mode) or bool(attributes & 0x400):
            raise UnsafePathError(
                "路径包含符号链接或 junction，拒绝跨目录读取：%s（声明路径 %s）" % (current, root)
            )
    return status


def inspect_path_no_reparse(
    path_value: object,
    root_value: Optional[object] = None,
    allow_missing: bool = False,
):
    """Return lstat metadata after checking every component, fail-closed.

    When ``root_value`` is supplied, containment is lexical: neither the root
    nor the candidate is resolved through a symlink or junction.
    """

    path = Path(str(path_value)).expanduser()
    if root_value is not None:
        root = Path(str(root_value)).expanduser()
        root_status = _inspect_components(root, root, allow_missing=False)
        if not stat.S_ISDIR(root_status.st_mode):
            raise UnsafePathError("声明根路径不是普通目录：%s" % root)
        absolute_root = _lexical_absolute(root)
        absolute_path = _lexical_absolute(path)
        try:
            absolute_path.relative_to(absolute_root)
        except ValueError as exc:
            raise UnsafePathError("候选路径越出声明根目录：%s（根目录 %s）" % (path, root)) from exc
    else:
        root = path
    return _inspect_components(path, root, allow_missing=allow_missing)


def require_regular_file_no_reparse(path_value: object, root_value: Optional[object] = None) -> Path:
    path = Path(str(path_value)).expanduser()
    status = inspect_path_no_reparse(path, root_value=root_value, allow_missing=False)
    if not stat.S_ISREG(status.st_mode):
        raise UnsafePathError("候选路径不是普通文件：%s" % path)
    return path


def require_directory_no_reparse(path_value: object) -> Path:
    path = Path(str(path_value)).expanduser()
    status = inspect_path_no_reparse(path, allow_missing=False)
    if not stat.S_ISDIR(status.st_mode):
        raise UnsafePathError("声明路径不是普通目录：%s" % path)
    return path


def iter_files_no_reparse(root_value: object) -> Iterator[Path]:
    """Yield regular files without ever following a symlink/junction."""

    root = Path(str(root_value)).expanduser()
    root_status = inspect_path_no_reparse(root, allow_missing=True)
    if root_status is None:
        return
    if stat.S_ISREG(root_status.st_mode):
        yield root
        return
    if not stat.S_ISDIR(root_status.st_mode):
        raise UnsafePathError("输入路径既不是文件也不是目录：%s" % root)
    absolute_root = _lexical_absolute(root)

    def fail_walk(error):
        raise UnsafePathError("无法枚举输入目录：%s" % getattr(error, "filename", root)) from error

    for current_text, directory_names, file_names in os.walk(
        str(root),
        topdown=True,
        onerror=fail_walk,
        followlinks=False,
    ):
        current = Path(current_text)
        inspect_path_no_reparse(current, root_value=root)
        safe_directories = []
        for name in sorted(directory_names, key=str.casefold):
            child = current / name
            child_status = inspect_path_no_reparse(child, root_value=root)
            if not stat.S_ISDIR(child_status.st_mode):
                raise UnsafePathError("输入目录项不是普通目录：%s" % child)
            try:
                _lexical_absolute(child).relative_to(absolute_root)
            except ValueError as exc:
                raise UnsafePathError("输入子目录越出声明根目录：%s" % child) from exc
            safe_directories.append(name)
        directory_names[:] = safe_directories
        for name in sorted(file_names, key=str.casefold):
            child = current / name
            child_status = inspect_path_no_reparse(child, root_value=root)
            try:
                _lexical_absolute(child).relative_to(absolute_root)
            except ValueError as exc:
                raise UnsafePathError("输入文件越出声明根目录：%s" % child) from exc
            if stat.S_ISREG(child_status.st_mode):
                yield child
            else:
                raise UnsafePathError("输入文件项不是普通文件：%s" % child)


def validate_tree_no_reparse(root_value: object) -> Path:
    """Recursively reject every link/junction before a tree consumer runs."""

    root = require_directory_no_reparse(root_value)
    for _ in iter_files_no_reparse(root):
        pass
    return root


def _immediate_regular_files_no_reparse(root: Path) -> Sequence[Path]:
    require_directory_no_reparse(root)
    try:
        with os.scandir(str(root)) as entries:
            children = sorted((root / entry.name for entry in entries), key=lambda item: str(item).casefold())
    except OSError as exc:
        raise UnsafePathError("无法枚举声明目录：%s" % root) from exc
    files = []
    for child in children:
        status = inspect_path_no_reparse(child, root_value=root)
        if stat.S_ISREG(status.st_mode):
            files.append(child)
        elif not stat.S_ISDIR(status.st_mode):
            raise UnsafePathError("目录包含非普通文件项：%s" % child)
    return files


def find_preferred_file_no_reparse(
    source_value: object,
    preferred_names: Iterable[str],
    fallback_patterns: Iterable[str],
    direct_suffixes: Optional[Iterable[str]] = None,
    missing_ok: bool = True,
) -> Optional[Path]:
    """Discover one immediate regular file without glob/link traversal."""

    source = Path(str(source_value)).expanduser()
    status = inspect_path_no_reparse(source, allow_missing=missing_ok)
    if status is None:
        return None
    suffixes = None if direct_suffixes is None else {str(value).lower() for value in direct_suffixes}
    if stat.S_ISREG(status.st_mode):
        if suffixes is not None and source.suffix.lower() not in suffixes:
            return None
        return require_regular_file_no_reparse(source)
    if not stat.S_ISDIR(status.st_mode):
        raise UnsafePathError("预计算来源不是普通文件或目录：%s" % source)

    for raw_name in preferred_names:
        name = str(raw_name)
        if not name or Path(name).name != name:
            raise UnsafePathError("预计算首选文件名不安全：%s" % name)
        candidate = source / name
        candidate_status = inspect_path_no_reparse(candidate, root_value=source, allow_missing=True)
        if candidate_status is None:
            continue
        if not stat.S_ISREG(candidate_status.st_mode):
            raise UnsafePathError("预计算首选候选不是普通文件：%s" % candidate)
        return require_regular_file_no_reparse(candidate, root_value=source)

    candidates = _immediate_regular_files_no_reparse(source)
    for raw_pattern in fallback_patterns:
        pattern = str(raw_pattern)
        if not pattern or "/" in pattern or "\\" in pattern:
            raise UnsafePathError("预计算候选模式不安全：%s" % pattern)
        matches = [candidate for candidate in candidates if fnmatch.fnmatch(candidate.name, pattern)]
        if matches:
            return require_regular_file_no_reparse(matches[0], root_value=source)
    return None


__all__ = [
    "UnsafePathError",
    "find_preferred_file_no_reparse",
    "inspect_path_no_reparse",
    "is_reparse_point",
    "iter_files_no_reparse",
    "require_directory_no_reparse",
    "require_regular_file_no_reparse",
    "validate_tree_no_reparse",
]
