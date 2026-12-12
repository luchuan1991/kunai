#!/usr/bin/env python3
"""成图源码静态预检（fig4sci.check）。

Static preflight for publication-figure Python and R source files.

The validator is intentionally dependency-free. It checks portable source-level
requirements before the selected backend renders the figure; it does not claim
to validate statistics or replace visual inspection.

The rule structure incorporates and refactors ideas from the Apache-2.0
academic-figure-skill QA workflow without retaining its path-bound runners.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

LEVEL_ORDER = {"PASS": 0, "WARN": 1, "FAIL": 2}
PYTHON_SUFFIXES = {".py"}
R_SUFFIXES = {".r", ".rmd", ".qmd"}


@dataclass(frozen=True)
class Finding:
    check_id: str
    level: str
    message: str
    evidence: list[str]

    @property
    def passed(self) -> bool:
        return self.level == "PASS"


def finding(check_id: str, level: str, message: str, evidence: Iterable[str] = ()) -> Finding:
    if level not in LEVEL_ORDER:
        raise ValueError(f"unknown finding level: {level}")
    return Finding(check_id, level, message, list(evidence))


def detect_backend(path: Path, requested: str) -> str:
    if requested != "auto":
        return requested
    suffix = path.suffix.lower()
    if suffix in PYTHON_SUFFIXES:
        return "python"
    if suffix in R_SUFFIXES:
        return "r"
    raise ValueError(f"cannot infer backend from {path.name}; pass --backend python or --backend r")


def regex_hits(patterns: Iterable[str], source: str, flags: int = re.IGNORECASE) -> list[str]:
    hits: list[str] = []
    for pattern in patterns:
        match = re.search(pattern, source, flags)
        if match:
            hits.append(match.group(0).strip())
    return hits


def check_syntax(source: str, backend: str) -> Finding:
    if backend == "python":
        try:
            ast.parse(source)
        except SyntaxError as exc:
            location = f"line {exc.lineno}" if exc.lineno else "unknown line"
            return finding("SOURCE-SYNTAX", "FAIL", f"Python syntax error at {location}: {exc.msg}")
        return finding("SOURCE-SYNTAX", "PASS", "Python source parses successfully")

    pairs = {"(": ")", "[": "]", "{": "}"}
    stack: list[str] = []
    quote: str | None = None
    escaped = False
    for char in source:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if quote:
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
        elif char in pairs:
            stack.append(char)
        elif char in pairs.values():
            if not stack or pairs[stack.pop()] != char:
                return finding("SOURCE-SYNTAX", "FAIL", "R source has unbalanced brackets")
    if stack or quote:
        return finding("SOURCE-SYNTAX", "FAIL", "R source has unbalanced brackets or quotes")
    return finding(
        "SOURCE-SYNTAX",
        "WARN",
        "Basic R delimiter check passed; run Rscript parse() when R is available",
    )


#: 调用本包样式入口等价于写全 rcParams 契约（字体族 / fonttype / 细轴 / 墨色）
_STYLE_API = r"apply_publication_style\s*\("


def check_font_family(source: str, backend: str) -> Finding:
    if re.search(_STYLE_API, source):
        return finding(
            "FONT-FAMILY",
            "PASS",
            "Font family is fixed by the fig4sci style preset (Arial-first fallback chain)",
        )
    families = regex_hits(
        [
            r"Arial",
            r"Helvetica",
            r"Liberation Sans",
            r"sans-serif",
            r"base_family\s*=\s*['\"]sans['\"]",
        ],
        source,
    )
    if families:
        return finding(
            "FONT-FAMILY", "PASS", "A publication-safe sans-serif family is configured", families
        )
    label = "matplotlib rcParams" if backend == "python" else "ggplot/theme or graphics device"
    return finding(
        "FONT-FAMILY", "FAIL", f"No explicit publication-safe font family found in {label}"
    )


def explicit_font_sizes(source: str) -> list[float]:
    patterns = [
        r"(?:font\.size|fontsize|labelsize|titlesize|legend\.fontsize)\s*['\"]?\s*[:=]\s*(\d+(?:\.\d+)?)",
        # 字典键写法：plt.rcParams['font.size'] = 24 / rc({'font.size': 24})
        # 上游 29 个示例脚本全部用这种形式，旧版正则漏检导致字号检查长期停在 WARN
        r"['\"](?:font\.size|fontsize|labelsize|titlesize|legend\.fontsize)['\"]\s*\]?\s*[:=]\s*(\d+(?:\.\d+)?)",
        r"base_size\s*=\s*(\d+(?:\.\d+)?)",
        r"element_text\s*\([^)]*?size\s*=\s*(\d+(?:\.\d+)?)",
    ]
    values: list[float] = []
    for pattern in patterns:
        values.extend(
            float(value) for value in re.findall(pattern, source, re.IGNORECASE | re.DOTALL)
        )
    return values


def check_font_sizes(source: str, _backend: str) -> Finding:
    sizes = explicit_font_sizes(source)
    if not sizes:
        return finding(
            "FONT-SIZE",
            "WARN",
            "No explicit text sizes found; verify readability at final physical size",
        )
    minimum = min(sizes)
    if minimum < 5:
        return finding(
            "FONT-SIZE", "FAIL", f"Explicit text size falls below the 5 pt floor: {minimum:g} pt"
        )
    return finding(
        "FONT-SIZE", "PASS", f"All detected text sizes are at least 5 pt (minimum {minimum:g} pt)"
    )


def check_mathtext_glyph_floor(source: str, backend: str) -> Finding:
    if backend != "python":
        return finding(
            "FONT-GLYPH-FLOOR", "PASS", "Python mathtext superscript scaling is not applicable"
        )
    hits = regex_hits([r"\$[^$\n]*[\^_](?:\{[^}]+\}|[^$\s])[^$\n]*\$"], source, flags=0)
    if not hits:
        return finding(
            "FONT-GLYPH-FLOOR", "PASS", "No mathtext superscript/subscript expression detected"
        )
    sizes = explicit_font_sizes(source)
    if not sizes:
        return finding(
            "FONT-GLYPH-FLOOR",
            "WARN",
            "Mathtext superscript/subscript detected without an auditable parent font size; inspect the exported PDF",
            hits,
        )
    minimum_parent = min(sizes)
    estimated_script = minimum_parent * 0.7
    if estimated_script < 5:
        return finding(
            "FONT-GLYPH-FLOOR",
            "WARN",
            f"Mathtext may shrink script glyphs below 5 pt (about {estimated_script:.2f} pt from a {minimum_parent:g} pt parent); use a Unicode glyph or audit PDF Tf operators",
            hits,
        )
    return finding(
        "FONT-GLYPH-FLOOR",
        "PASS",
        f"Detected mathtext parent sizes imply script glyphs of about {estimated_script:.2f} pt or larger; confirm in the PDF",
        hits,
    )


def literal_legend_labels(source: str, backend: str) -> list[str]:
    if backend == "python":
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return []
        labels: list[str] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            call_name = ""
            if isinstance(node.func, ast.Attribute):
                call_name = node.func.attr
            elif isinstance(node.func, ast.Name):
                call_name = node.func.id
            label_calls = {
                "plot",
                "bar",
                "barh",
                "scatter",
                "errorbar",
                "fill_between",
                "hist",
                "axhline",
                "axvline",
                "legend",
            }
            for keyword in node.keywords:
                if (
                    call_name in label_calls
                    and keyword.arg == "label"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ):
                    labels.append(keyword.value.value)
                elif (
                    call_name == "legend"
                    and keyword.arg == "labels"
                    and isinstance(keyword.value, (ast.List, ast.Tuple))
                ):
                    labels.extend(
                        item.value
                        for item in keyword.value.elts
                        if isinstance(item, ast.Constant) and isinstance(item.value, str)
                    )
        return labels

    labels: list[str] = []
    for content in re.findall(r"labels\s*=\s*c\(([^)]*)\)", source, re.IGNORECASE | re.DOTALL):
        labels.extend(re.findall(r"['\"]([^'\"]+)['\"]", content))
    return labels


_MATH_STRING = re.compile(r'(?<![rR])"((?:[^"\\]|\\.)*)"')


def check_mathtext_escapes(source: str, backend: str) -> Finding:
    """非原始字符串里的 mathtext：``\t``/``\n`` 会被当转义吃掉。

    ``"$g<\\tau$"`` 在 Python 里先变成 ``$g<TAB>au$``，渲染出来是 ``g < au``——
    字形看着像希腊字母，只是错得不出声。图里出现 ``\tau`` ``\theta`` 这类命令时
    一律用 ``r"..."``。
    """
    if backend != "python":
        return finding("MATHTEXT-ESCAPE", "PASS", "Not applicable to the R backend")
    hits = []
    for match in _MATH_STRING.finditer(source):
        body = match.group(1)
        if "$" not in body:
            continue
        if re.search(r"\\[a-zA-Z]", body):
            hits.append(body.strip()[:60])
    if not hits:
        return finding("MATHTEXT-ESCAPE", "PASS", "Mathtext strings are raw or escape-free")
    return finding(
        "MATHTEXT-ESCAPE",
        "WARN",
        "Mathtext in a non-raw string: \\t/\\n will be eaten (use r\"...\")",
        hits[:5],
    )


def check_legend_label_case(source: str, backend: str) -> Finding:
    labels = [
        label for label in literal_legend_labels(source, backend) if label and label != "_nolegend_"
    ]
    lower_initial = []
    for label in labels:
        first_alpha = re.search(r"[A-Za-z]", re.sub(r"^\s*\+\s*", "", label))
        if first_alpha and first_alpha.group(0).islower():
            lower_initial.append(label)
    if lower_initial:
        return finding(
            "LEGEND-LABEL-CASE",
            "WARN",
            "Literal legend labels should start with display-style capitalization while preserving canonical model names",
            lower_initial,
        )
    if labels:
        return finding(
            "LEGEND-LABEL-CASE",
            "PASS",
            "Detected literal legend labels start with display-style capitalization",
        )
    return finding("LEGEND-LABEL-CASE", "PASS", "No auditable literal legend labels detected")


def check_interpolation_monotonicity(source: str, backend: str) -> Finding:
    if backend != "python" or not re.search(r"\bnp\.interp\s*\(", source):
        return finding(
            "INTERP-MONOTONIC",
            "PASS",
            "No NumPy interpolation requiring an increasing x-grid detected",
        )
    guards = regex_hits(
        [
            r"interp_(?:need_dec|monotone|strict)",
            r"np\.diff\s*\([^)]*\)\s*[><]=?\s*0",
            r"np\.argsort\s*\(",
            r"\[\s*::\s*-1\s*\]",
        ],
        source,
    )
    if guards:
        return finding(
            "INTERP-MONOTONIC",
            "PASS",
            "NumPy interpolation has an explicit monotonicity/reordering safeguard",
            guards,
        )
    return finding(
        "INTERP-MONOTONIC",
        "WARN",
        "np.interp requires an increasing xp grid and can silently return plausible wrong values for decreasing curves; assert monotonicity or reverse/sort xp and fp together",
        ["np.interp("],
    )


def check_uncertainty_encoding(source: str, _backend: str) -> Finding:
    stochastic = regex_hits(
        [
            r"\bseed(?:s|_[A-Za-z0-9_]+)?\b",
            r"random_state",
            r"\b(?:cv|cross_validation|validation)_folds?\b",
            r"\bfold_(?:id|index|score|scores|metric|metrics|mean|median)\b",
            r"\bn_folds?\b",
            r"\bn_splits\b",
            r"\b(?:train|test|validation|data|random)_split\b",
        ],
        source,
    )
    summaries = regex_hits([r"\bmedian\b", r"\bmean\b", r"\baverage\b"], source)
    if not stochastic or not summaries:
        return finding(
            "UNCERTAINTY-ENCODING",
            "PASS",
            "No stochastic aggregate requiring a variability audit was inferred",
        )
    encodings = regex_hits(
        [
            r"\b(?:xerr|yerr)\s*=",
            r"\.errorbar\s*\(",
            r"\.fill_between\s*\(",
            r"geom_(?:errorbar|ribbon|linerange|pointrange)\s*\(",
        ],
        source,
    )
    if encodings:
        return finding(
            "UNCERTAINTY-ENCODING",
            "PASS",
            "A stochastic aggregate and uncertainty encoding are both present; still verify every comparable panel",
            encodings,
        )
    return finding(
        "UNCERTAINTY-ENCODING",
        "WARN",
        "Seed/fold/split aggregates are present without an obvious error bar or uncertainty band",
        [*stochastic, *summaries],
    )


def check_rotation_anchor(source: str, backend: str) -> Finding:
    if backend != "python":
        return finding("ROTATION-ANCHOR", "PASS", "Matplotlib rotation anchoring is not applicable")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return finding(
            "ROTATION-ANCHOR",
            "WARN",
            "Rotation anchoring could not be audited until Python syntax is valid",
        )

    anchored_receivers: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "set_rotation_mode" or not node.args:
            continue
        argument = node.args[0]
        if isinstance(argument, ast.Constant) and argument.value == "anchor":
            anchored_receivers.add(ast.dump(node.func.value, include_attributes=False))

    rotated: list[str] = []
    unanchored: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        line = getattr(node, "lineno", "?")
        rotation_keyword = next(
            (keyword for keyword in node.keywords if keyword.arg == "rotation"), None
        )
        if rotation_keyword is not None:
            evidence = f"line {line}: rotation=..."
            rotated.append(evidence)
            mode_keyword = next(
                (keyword for keyword in node.keywords if keyword.arg == "rotation_mode"), None
            )
            anchored = (
                mode_keyword is not None
                and isinstance(mode_keyword.value, ast.Constant)
                and mode_keyword.value.value == "anchor"
            )
            if not anchored:
                unanchored.append(evidence)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "set_rotation":
            evidence = f"line {line}: set_rotation(...)"
            rotated.append(evidence)
            receiver = ast.dump(node.func.value, include_attributes=False)
            if receiver not in anchored_receivers:
                unanchored.append(evidence)

    if not rotated:
        return finding("ROTATION-ANCHOR", "PASS", "No rotated Matplotlib text detected")
    if not unanchored:
        return finding(
            "ROTATION-ANCHOR",
            "PASS",
            "Every detected rotated text call uses anchor-based placement",
            rotated,
        )
    return finding(
        "ROTATION-ANCHOR",
        "WARN",
        "Some rotated text calls lack rotation_mode='anchor' and may cross their intended anchors after rotation",
        unanchored,
    )


def check_annotation_workarounds(source: str, backend: str) -> Finding:
    if backend != "python":
        return finding(
            "ANNOTATION-WORKAROUND", "PASS", "No Matplotlib annotation workaround audit required"
        )
    hits = regex_hits(
        [
            r"(?:LABEL|ANNOTATION)_Y\s*=\s*[-+]?\d+(?:\.\d+)?",
            r"bbox\s*=\s*dict\s*\([^)]*(?:facecolor|fc)\s*=\s*['\"](?:white|#fff(?:fff)?)['\"]",
        ],
        source,
    )
    if hits:
        return finding(
            "ANNOTATION-WORKAROUND",
            "WARN",
            "Hard-coded annotation heights or opaque white text masks can collide with uncertainty or cut visible gaps in curves; position from rendered/data bounds instead",
            hits,
        )
    return finding(
        "ANNOTATION-WORKAROUND",
        "PASS",
        "No high-risk hard-coded label height or opaque white text mask detected",
    )


def check_colormaps(source: str, _backend: str) -> Finding:
    hits = regex_hits(
        [
            r"(?:cmap|palette|colormap)\s*=\s*['\"](?:jet|rainbow|hsv)['\"]",
            r"plt\.cm\.(?:jet|rainbow|hsv)\b",
            r"scale_(?:color|fill)_(?:gradientn|distiller)\s*\([^)]*(?:rainbow|jet|hsv)",
            r"\brainbow\s*\(",
        ],
        source,
    )
    if hits:
        return finding(
            "COLOR-MAP", "FAIL", "Rainbow/jet/hsv color mapping is not publication-safe", hits
        )
    return finding("COLOR-MAP", "PASS", "No rainbow/jet/hsv color mapping detected")


@dataclass(frozen=True)
class _ExportHints:
    """从源码 AST 里读出的导出证据（正则拿不到的部分）。"""

    formats: frozenset[str]
    dpi_values: tuple[int, ...]


#: 触发「这是一次文件导出」的调用名
_EXPORT_CALLS = {
    "savefig",
    "write_image",
    "write_html_image",
    "imsave",
    "ggsave",
    "finalize_figure",  # 本项目的导出封装，形参 formats=[...] 同样算证据
    "svglite",
    "cairo_pdf",
    "tiff",
    "png",
    "jpeg",
    "pdf",
}

#: 可以把字符串集合枚举出来的迭代器调用
_LITERAL_SEQ_CALLS = {"list", "tuple", "set", "sorted", "frozenset"}


def _const_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _iterable_strings(node: ast.AST | None) -> set[str]:
    """把 ``["png", "pdf"]`` / ``("svg",)`` / ``list({"a", "b"})`` 解成字符串集合。"""
    if node is None:
        return set()
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        out = set()
        for item in node.elts:
            value = _const_str(item)
            if value is not None:
                out.add(value.lower())
        return out
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id in _LITERAL_SEQ_CALLS and node.args:
            return _iterable_strings(node.args[0])
    return set()


def _formats_from_filename(node: ast.AST, loop_vars: dict[str, set[str]]) -> set[str]:
    """从文件名实参里取导出格式：字面量后缀、f-string 常量段、循环变量枚举。"""
    found: set[str] = set()

    literal = _const_str(node)
    if literal is not None:
        for match in re.finditer(r"\.(pdf|svg|eps|png|tiff?|jpe?g)\b", literal, re.IGNORECASE):
            found.add(match.group(1).lower().replace("jpeg", "jpg").replace("tiff", "tif"))

    if isinstance(node, ast.JoinedStr):
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                for match in re.finditer(
                    r"\.(pdf|svg|eps|png|tiff?|jpe?g)\b", part.value, re.IGNORECASE
                ):
                    found.add(match.group(1).lower().replace("jpeg", "jpg").replace("tiff", "tif"))
            elif isinstance(part, ast.FormattedValue):
                name = part.value.id if isinstance(part.value, ast.Name) else None
                if name and name in loop_vars:
                    found |= loop_vars[name]

    if isinstance(node, (ast.BinOp, ast.Call)):
        for child in ast.walk(node):
            if isinstance(child, ast.Constant) and isinstance(child.value, str):
                for match in re.finditer(
                    r"\.(pdf|svg|eps|png|tiff?|jpe?g)\b", child.value, re.IGNORECASE
                ):
                    found.add(match.group(1).lower().replace("jpeg", "jpg").replace("tiff", "tif"))
    return found


def _loop_string_vars(tree: ast.AST) -> dict[str, set[str]]:
    """收集循环变量的取值集合。

    支持两种写法：
    ``for ext in ("png", "pdf")`` 与
    ``for ext, dpi in [("png", 600), ("pdf", 600)]``（多目标按位对齐）。
    """
    mapping: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.For, ast.comprehension)):
            continue
        target = node.target
        iterable = node.iter

        if isinstance(target, ast.Name):
            values = _iterable_strings(iterable)
            if values:
                mapping.setdefault(target.id, set()).update(values)
            continue

        # 多目标：把 [(a1, b1), (a2, b2)] 按位拆成 [a1, a2] / [b1, b2]
        if not isinstance(target, (ast.Tuple, ast.List)):
            continue
        if not isinstance(iterable, (ast.List, ast.Tuple)):
            continue
        for index, sub_target in enumerate(target.elts):
            if not isinstance(sub_target, ast.Name):
                continue
            values = set()
            for item in iterable.elts:
                if not isinstance(item, (ast.Tuple, ast.List)) or index >= len(item.elts):
                    continue
                value = _const_str(item.elts[index])
                if value is not None:
                    values.add(value.lower())
            if values:
                mapping.setdefault(sub_target.id, set()).update(values)
    return mapping


def _loop_int_vars(tree: ast.AST) -> dict[str, set[int]]:
    """收集 ``for ext, dpi in [("png", 600)]`` 这类循环变量里的整数取值。"""
    mapping: dict[str, set[int]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.For, ast.comprehension)):
            continue
        target, iterable = node.target, node.iter
        if isinstance(target, ast.Name):
            if isinstance(iterable, (ast.List, ast.Tuple, ast.Set)):
                ints = {
                    item.value
                    for item in iterable.elts
                    if isinstance(item, ast.Constant) and isinstance(item.value, int)
                }
                if ints:
                    mapping.setdefault(target.id, set()).update(ints)
            continue
        if not isinstance(target, (ast.Tuple, ast.List)):
            continue
        if not isinstance(iterable, (ast.List, ast.Tuple)):
            continue
        for index, sub in enumerate(target.elts):
            if not isinstance(sub, ast.Name):
                continue
            ints = set()
            for item in iterable.elts:
                if not isinstance(item, (ast.Tuple, ast.List)) or index >= len(item.elts):
                    continue
                cell = item.elts[index]
                if isinstance(cell, ast.Constant) and isinstance(cell.value, int):
                    ints.add(cell.value)
            if ints:
                mapping.setdefault(sub.id, set()).update(ints)
    return mapping


def _dpi_from_calls(tree: ast.AST) -> tuple[int, ...]:
    """抓 ``dpi=600``、``dpi=dpi or 600``、``dpi=dpi``（循环变量）里的整数值。"""
    values: set[int] = set()
    loop_ints = _loop_int_vars(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg not in {"dpi", "res", "resolution"}:
                continue
            if isinstance(kw.value, ast.Name) and kw.value.id in loop_ints:
                values |= loop_ints[kw.value.id]
            for child in ast.walk(kw.value):
                if isinstance(child, ast.Constant) and isinstance(child.value, int):
                    if 72 <= child.value <= 4800:
                        values.add(child.value)
    return tuple(sorted(values))


@lru_cache(maxsize=64)
def _export_hints(source: str) -> _ExportHints:
    """解析源码，返回正则容易漏掉的导出证据。

    正则看不清这三种写法，而它们在生产脚本里很常见：

    1. ``for ext in ("png", "pdf"): fig.savefig(f"{out}.{ext}")``；
    2. ``finalize_figure(fig, path, formats=["png", "pdf"])``；
    3. ``savefig(p, dpi=dpi or 600)``。

    Args:
        source: Python 源码文本。

    Returns:
        ``_ExportHints``；源码无法解析时返回空证据（由 SOURCE-SYNTAX 单独报错）。
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return _ExportHints(frozenset(), ())

    formats: set[str] = set()
    loop_vars = _loop_string_vars(tree)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name not in _EXPORT_CALLS:
            continue

        if node.args:
            formats |= _formats_from_filename(node.args[0], loop_vars)
        for kw in node.keywords:
            if kw.arg in {"formats", "format", "fmt", "ext", "suffix"}:
                declared = _iterable_strings(kw.value)
                if declared:
                    formats |= {v.lstrip(".") for v in declared}
                else:
                    single = _const_str(kw.value)
                    if single:
                        formats.add(single.lstrip(".").lower())

    # finalize_figure(..., formats=[...]) 这类封装的形参也叫 formats，上面已覆盖
    return _ExportHints(frozenset(formats), _dpi_from_calls(tree))


def check_editable_text(source: str, backend: str) -> Finding:
    if backend == "python":
        if re.search(_STYLE_API, source):
            return finding(
                "EDITABLE-TEXT",
                "PASS",
                "apply_publication_style() sets svg.fonttype='none' and pdf.fonttype=42",
            )
        has_svg = bool(
            re.search(r"svg\.fonttype['\"]?\s*[:=]\s*['\"]none['\"]", source, re.IGNORECASE)
        )
        has_pdf = bool(re.search(r"pdf\.fonttype['\"]?\s*[:=]\s*42\b", source, re.IGNORECASE))
        if has_svg and has_pdf:
            return finding(
                "EDITABLE-TEXT", "PASS", "SVG and PDF editable-text settings are configured"
            )
        missing = []
        if not has_svg:
            missing.append("svg.fonttype='none'")
        if not has_pdf:
            missing.append("pdf.fonttype=42")
        return finding("EDITABLE-TEXT", "FAIL", "Missing editable-text settings", missing)

    has_svg = bool(re.search(r"(?:svglite::)?svglite\s*\(", source))
    has_pdf = bool(re.search(r"(?:grDevices::)?cairo_pdf\s*\(", source))
    if has_svg and has_pdf:
        return finding(
            "EDITABLE-TEXT", "PASS", "svglite and cairo_pdf editable-text devices are configured"
        )
    missing = []
    if not has_svg:
        missing.append("svglite")
    if not has_pdf:
        missing.append("cairo_pdf")
    return finding("EDITABLE-TEXT", "FAIL", "Missing preferred editable-vector devices", missing)


def check_vector_exports(source: str, _backend: str) -> Finding:
    has_svg = bool(re.search(r"\.svg\b|svglite\s*\(", source, re.IGNORECASE)) or (
        "svg" in _export_hints(source).formats
    )
    has_pdf = bool(re.search(r"\.pdf\b|cairo_pdf\s*\(|\bpdf\s*\(", source, re.IGNORECASE)) or (
        "pdf" in _export_hints(source).formats
    )
    if has_svg and has_pdf:
        return finding("EXPORT-VECTOR", "PASS", "Both SVG and PDF exports are present")
    missing = [name for name, present in (("SVG", has_svg), ("PDF", has_pdf)) if not present]
    return finding("EXPORT-VECTOR", "FAIL", f"Missing required vector export: {', '.join(missing)}")


def check_raster_exports(source: str, _backend: str) -> Finding:
    hints = _export_hints(source).formats
    has_tiff = bool(
        re.search(r"\.tiff?\b|agg_tiff\s*\(|\btiff\s*\(", source, re.IGNORECASE)
    ) or bool({"tif", "tiff"} & hints)
    has_png = bool(re.search(r"\.png\b|agg_png\s*\(|\bpng\s*\(", source, re.IGNORECASE)) or (
        "png" in hints
    )
    if has_tiff:
        return finding("EXPORT-RASTER", "PASS", "TIFF raster export is present")
    if has_png:
        return finding(
            "EXPORT-RASTER",
            "WARN",
            "PNG preview is present but no TIFF submission raster was found",
        )
    return finding("EXPORT-RASTER", "FAIL", "No TIFF or PNG raster export found")


def check_resolution(source: str, _backend: str) -> Finding:
    values = [
        int(value) for value in re.findall(r"(?:dpi|res)\s*[:=]\s*(\d+)", source, re.IGNORECASE)
    ]
    values.extend(_export_hints(source).dpi_values)
    if not values:
        return finding("RASTER-DPI", "WARN", "No explicit raster DPI/resolution found")
    below_minimum = sorted({value for value in values if value < 300})
    if below_minimum:
        return finding(
            "RASTER-DPI", "FAIL", "Raster resolution below 300 dpi", [str(v) for v in below_minimum]
        )
    if max(values) < 600:
        return finding(
            "RASTER-DPI",
            "WARN",
            "Raster export meets the 300 dpi floor but not the 600 dpi default",
            [str(max(values))],
        )
    return finding(
        "RASTER-DPI",
        "PASS",
        "A raster export of at least 600 dpi is configured",
        [str(max(values))],
    )


def candidate_widths_mm(source: str, backend: str) -> list[float]:
    widths: list[float] = []
    for value in re.findall(r"(?:fig_)?width_mm\s*[:=]\s*(\d+(?:\.\d+)?)", source, re.IGNORECASE):
        widths.append(float(value))
    # 本包的 mm 建图入口：mm_figsize(183, 128) 的第一个位置参数就是物理宽度
    widths.extend(float(value) for value in re.findall(r"mm_figsize\(\s*(\d+(?:\.\d+)?)", source))
    if backend == "python":
        for value in re.findall(r"figsize\s*=\s*\(\s*(\d+(?:\.\d+)?)", source, re.IGNORECASE):
            widths.append(float(value) * 25.4)
    else:
        mm_calls = re.findall(
            r"(?:ggsave|agg_tiff|svglite|cairo_pdf)\s*\([^)]*?width\s*=\s*(\d+(?:\.\d+)?)[^)]*?units\s*=\s*['\"]mm['\"]",
            source,
            re.IGNORECASE | re.DOTALL,
        )
        widths.extend(float(value) for value in mm_calls)
    return widths


def check_dimensions(source: str, backend: str) -> Finding:
    widths = candidate_widths_mm(source, backend)
    if not widths:
        return finding(
            "FINAL-WIDTH",
            "WARN",
            "No static final width detected; verify the target journal's current specification",
        )
    width = widths[0]
    if abs(width - 89) <= 4 or abs(width - 183) <= 6:
        return finding(
            "FINAL-WIDTH",
            "PASS",
            f"Detected width {width:.1f} mm matches a common journal column width",
        )
    return finding(
        "FINAL-WIDTH",
        "WARN",
        f"Detected width {width:.1f} mm is not near the common 89/183 mm defaults; verify the target journal",
    )


def check_sampling(source: str, _backend: str) -> Finding:
    hits = regex_hits(
        [
            r"np\.random\.choice\s*\(",
            r"\.sample\s*\(",
            r"\bsample_n\s*\(",
            r"\bsample_frac\s*\(",
            r"\bslice_sample\s*\(",
        ],
        source,
    )
    if not hits:
        return finding(
            "DATA-SAMPLING", "PASS", "No high-confidence row-sampling operation detected"
        )
    documented = bool(
        re.search(
            r"sampling_(?:reason|rationale)|sampling\s+rationale|sample_size|random_state|set\.seed",
            source,
            re.IGNORECASE,
        )
    )
    if documented:
        return finding(
            "DATA-SAMPLING",
            "WARN",
            "Sampling is present; confirm it is user-requested or scientifically justified and report its effect",
            hits,
        )
    return finding(
        "DATA-SAMPLING",
        "WARN",
        "Potential silent sampling detected; do not reduce data for rendering convenience",
        hits,
    )


def check_exclusions(source: str, _backend: str) -> Finding:
    hits = regex_hits(
        [r"\.dropna\s*\(", r"\bna\.omit\s*\(", r"\bcomplete\.cases\s*\(", r"drop_na\s*\("],
        source,
    )
    if not hits:
        return finding(
            "DATA-EXCLUSION", "PASS", "No high-confidence missing-data exclusion detected"
        )
    reported = bool(
        re.search(
            r"n_before|n_after|before_count|after_count|excluded_count|dropped_count",
            source,
            re.IGNORECASE,
        )
    )
    if reported:
        return finding(
            "DATA-EXCLUSION", "PASS", "Missing-data exclusion includes count-tracking markers", hits
        )
    return finding(
        "DATA-EXCLUSION",
        "WARN",
        "Missing-data exclusion found without explicit before/after count tracking",
        hits,
    )


def check_demo_data(source: str, _backend: str) -> Finding:
    hits = regex_hits(
        [
            r"np\.random\.(?:normal|uniform|rand|randn|poisson)\s*\(",
            r"(?:np\.random\.)?default_rng\s*\(",
            r"\brng\.(?:normal|uniform|poisson|choice)\s*\(",
            r"\b(?:rnorm|runif|rpois)\s*\(",
            r"make_(?:classification|regression|blobs)\s*\(",
        ],
        source,
    )
    if not hits:
        return finding("DEMO-DATA", "PASS", "No obvious simulated-data generator detected")
    isolated = bool(
        re.search(r"--demo|demo_mode|if\s*\([^)]*demo|if\s+.*demo", source, re.IGNORECASE)
    )
    if isolated:
        return finding(
            "DEMO-DATA",
            "WARN",
            "Simulated data is present behind an apparent demo path; keep it out of production runs",
            hits,
        )
    return finding(
        "DEMO-DATA",
        "WARN",
        "Simulated data appears in the plotting source without an explicit demo boundary",
        hits,
    )


def check_log_guards(source: str, _backend: str) -> Finding:
    log_hits = regex_hits(
        [
            r"\bnp\.log(?:2|10)?\s*\(",
            r"\blog(?:2|10)?\s*\(",
            r"set_[xy]scale\s*\(\s*['\"]log",
            r"scale_[xy]_log10\s*\(",
        ],
        source,
    )
    if not log_hits:
        return finding("LOG-GUARD", "PASS", "No logarithmic transform or axis detected")
    guards = regex_hits(
        [
            r"clip\s*\([^)]*lower\s*=",
            r"pmax\s*\(",
            r"not\s+0\s*<[^\n]{0,80}",
            r"\bnp\.any\s*\([^)]*<=\s*0",
            # R 侧常见写法：any(x <= 0) 守卫 / stopifnot(...) 断言
            r"\bany\s*\([^)]*<=\s*0",
            r"stopifnot\s*\(",
            r"(?:padj|pval|p_value|pvalue)[^\n]{0,50}<=\s*0",
            r"non.?positive",
            r"strictly\s+positive|pseudocount|epsilon|eps\b",
        ],
        source,
    )
    if guards:
        return finding(
            "LOG-GUARD",
            "PASS",
            "A logarithmic transform/axis and a positivity or pseudocount guard were both detected",
            guards,
        )
    return finding(
        "LOG-GUARD",
        "WARN",
        "Logarithmic operation found without an obvious positivity/pseudocount guard",
        log_hits,
    )


def check_backend_exclusivity(source: str, backend: str) -> Finding:
    if backend == "python":
        hits = regex_hits(
            [r"\bRscript\b", r"\brpy2\b", r"ggplot2|ComplexHeatmap|patchwork"], source
        )
    else:
        hits = regex_hits([r"matplotlib|seaborn|plotly|reticulate::py_run"], source)
    if hits:
        return finding(
            "BACKEND-EXCLUSIVE",
            "WARN",
            f"Possible cross-backend plotting reference found in {backend} source",
            hits,
        )
    return finding(
        "BACKEND-EXCLUSIVE",
        "PASS",
        f"No obvious cross-backend plotting reference found for {backend}",
    )


CHECKS: tuple[Callable[[str, str], Finding], ...] = (
    check_syntax,
    check_font_family,
    check_font_sizes,
    check_mathtext_glyph_floor,
    check_mathtext_escapes,
    check_legend_label_case,
    check_colormaps,
    check_editable_text,
    check_vector_exports,
    check_raster_exports,
    check_resolution,
    check_dimensions,
    check_sampling,
    check_exclusions,
    check_demo_data,
    check_log_guards,
    check_interpolation_monotonicity,
    check_uncertainty_encoding,
    check_rotation_anchor,
    check_annotation_workarounds,
    check_backend_exclusivity,
)


def validate_source(source: str, backend: str) -> list[Finding]:
    return [check(source, backend) for check in CHECKS]


def summarize(findings: Iterable[Finding], strict: bool = False) -> dict[str, object]:
    rows = list(findings)
    counts = {level: sum(row.level == level for row in rows) for level in ("PASS", "WARN", "FAIL")}
    ready = counts["FAIL"] == 0 and (not strict or counts["WARN"] == 0)
    return {"ready": ready, "strict": strict, "counts": counts}


def render_text(path: Path, backend: str, findings: list[Finding], strict: bool) -> str:
    summary = summarize(findings, strict)
    lines = [
        "fig4sci 源码预检（check）",
        f"source: {path}",
        f"backend: {backend}",
        "",
    ]
    for row in findings:
        lines.append(f"[{row.level}] {row.check_id}: {row.message}")
        for item in row.evidence:
            lines.append(f"  - {item}")
    counts = summary["counts"]
    lines.extend(
        [
            "",
            f"summary: {counts['PASS']} pass, {counts['WARN']} warn, {counts['FAIL']} fail",
            f"verdict: {'READY FOR VISUAL QA' if summary['ready'] else 'FIX BEFORE DELIVERY'}",
            "note: static preflight does not validate statistics, source-data truth, or rendered appearance",
        ]
    )
    return "\n".join(lines)


def run_self_tests() -> None:
    good_python = """
import matplotlib as mpl
import matplotlib.pyplot as plt
mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica"],
    "font.size": 7,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
})
width_mm = 183
values = values[values > 0]
fig, ax = plt.subplots(figsize=(width_mm / 25.4, 120 / 25.4))
ax.set_yscale("log")
fig.savefig("figure.svg", bbox_inches="tight")
fig.savefig("figure.pdf", bbox_inches="tight")
fig.savefig("figure.tiff", dpi=600, bbox_inches="tight")
"""
    good_r = """
library(ggplot2)
width_mm <- 183
p <- ggplot(df, aes(x, y)) + theme_classic(base_size = 7, base_family = "Arial")
svglite::svglite("figure.svg", width = width_mm / 25.4, height = 4)
print(p)
dev.off()
grDevices::cairo_pdf("figure.pdf", width = width_mm / 25.4, height = 4, family = "Arial")
print(p)
dev.off()
ragg::agg_tiff("figure.tiff", width = width_mm / 25.4, height = 4, units = "in", res = 600)
print(p)
dev.off()
"""
    bad_python = """
import numpy as np
import matplotlib.pyplot as plt
x = np.random.normal(size=100)
x = np.random.choice(x, 12)
fig, ax = plt.subplots(figsize=(4, 3))
ax.scatter(x, np.log(x), c=x, cmap="jet")
ax.tick_params(labelsize=4)
fig.savefig("figure.png", dpi=72)
"""
    risky_rendered_python = (
        good_python
        + """
seed_values = np.median(seed_scores, axis=0)
equivalent_n = np.interp(target_error, errors_decreasing, sample_counts)
ax.plot(x, seed_values, label="+ semantic guidance")
ax.text(0.5, 0.5, "$R^2$", fontsize=7, rotation=45,
        bbox=dict(facecolor="white", edgecolor="none"))
LABEL_Y = 96.4
"""
    )

    good_py_findings = validate_source(good_python, "python")
    good_py_failures = [row for row in good_py_findings if row.level == "FAIL"]
    assert not good_py_failures, good_py_failures

    good_r_findings = validate_source(good_r, "r")
    good_r_failures = [row for row in good_r_findings if row.level == "FAIL"]
    assert not good_r_failures, good_r_failures

    bad = {row.check_id: row for row in validate_source(bad_python, "python")}
    for check_id in (
        "FONT-FAMILY",
        "FONT-SIZE",
        "COLOR-MAP",
        "EDITABLE-TEXT",
        "EXPORT-VECTOR",
        "RASTER-DPI",
    ):
        assert bad[check_id].level == "FAIL", (check_id, bad[check_id])
    for check_id in ("DATA-SAMPLING", "DEMO-DATA", "LOG-GUARD"):
        assert bad[check_id].level == "WARN", (check_id, bad[check_id])

    risky = {row.check_id: row for row in validate_source(risky_rendered_python, "python")}
    for check_id in (
        "FONT-GLYPH-FLOOR",
        "LEGEND-LABEL-CASE",
        "INTERP-MONOTONIC",
        "UNCERTAINTY-ENCODING",
        "ROTATION-ANCHOR",
        "ANNOTATION-WORKAROUND",
    ):
        assert risky[check_id].level == "WARN", (check_id, risky[check_id])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, help="Python or R plotting source")
    parser.add_argument("--backend", choices=("auto", "python", "r"), default="auto")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument("--strict", action="store_true", help="treat warnings as not ready")
    parser.add_argument(
        "--self-test", action="store_true", help="run dependency-free validator tests"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        run_self_tests()
        print("fig4sci check --self-test: PASS")
        return 0
    if args.source is None:
        build_parser().error("source is required unless --self-test is used")
    if not args.source.is_file():
        print(f"error: source file not found: {args.source}", file=sys.stderr)
        return 2
    try:
        backend = detect_backend(args.source, args.backend)
        source = args.source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    findings = validate_source(source, backend)
    summary = summarize(findings, args.strict)
    if args.json:
        payload = {
            "source": str(args.source),
            "backend": backend,
            "summary": summary,
            "findings": [asdict(row) for row in findings],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(render_text(args.source, backend, findings, args.strict))
    return 0 if summary["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
