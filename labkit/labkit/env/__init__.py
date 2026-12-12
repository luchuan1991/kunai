"""labkit.env —— 统一执行环境."""

from .executor import (  # noqa: F401
    CmdResult,
    Executor,
    ToolStatus,
    detect_environment,
    make_executor,
)
