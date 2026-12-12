"""kunai_std 核心层：配置、结果、IO、设备、校验、能力注册。"""
from __future__ import annotations

from . import nputil, theme  # nputil: 昇腾设备/bf16/算子兜底（portability 用 -m 单独跑）
from .citation import bibtex, citation_block, cite_json, cite_text, software_info
from .config import KuaiConfig, RunContext, load, reset
from .device import DeviceInfo, amprec, resolve, torch_device
from .device import report as device_report
from .io import JOURNAL, ci_text, fmt_p, p_stars, read_table, save_fig, style
from .registry import CAPABILITIES, LINES, by_line, find, summary
from .result import Result
from .validate import coerce_binary, drop_incomplete, numeric_frame, require_columns, scan_phi

__all__ = [
    "theme", "nputil",
    "KuaiConfig", "RunContext", "load", "reset",
    "DeviceInfo", "amprec", "device_report", "resolve", "torch_device",
    "JOURNAL", "ci_text", "fmt_p", "p_stars", "read_table", "save_fig", "style",
    "CAPABILITIES", "LINES", "by_line", "find", "summary",
    "Result",
    "coerce_binary", "drop_incomplete", "numeric_frame", "require_columns", "scan_phi",
    "bibtex", "cite_text", "citation_block", "cite_json", "software_info",
]
