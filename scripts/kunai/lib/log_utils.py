"""轻量彩色日志工具（零依赖，基于标准库 logging）。"""
from __future__ import annotations

import logging
import sys

_LEVEL_COLORS = {
    "DEBUG": "\033[36m",
    "INFO": "\033[32m",
    "WARNING": "\033[33m",
    "ERROR": "\033[31m",
    "CRITICAL": "\033[31;1m",
}
_RESET = "\033[0m"

_LOGGER_NAME = "kunai.scripts"


class _ColorFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = super().format(record)
        if sys.stderr.isatty():  # 仅在交互终端上着色
            color = _LEVEL_COLORS.get(record.levelname, "")
            return f"{color}{msg}{_RESET}"
        return msg


def setup_logging(verbose: bool = False) -> logging.Logger:
    """配置并返回 kunai.scripts 日志器（幂等：重复调用只更新级别）。"""
    logger = logging.getLogger(_LOGGER_NAME)
    level = logging.DEBUG if verbose else logging.INFO
    logger.setLevel(level)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(_ColorFormatter("%(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.propagate = False

    for handler in logger.handlers:
        handler.setLevel(level)
    return logger
