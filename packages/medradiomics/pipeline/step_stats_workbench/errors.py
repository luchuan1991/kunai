"""Errors raised by the statistics workbench.

The workbench is written to be droppable into ``pipeline/`` without editing the
existing pipeline modules. It therefore defines its own error type and, when the
host project is importable, makes that error a subclass of the pipeline's own
``PipelineInputError`` so existing ``except PipelineInputError`` handlers in the
frontend keep working unchanged.
"""

from __future__ import annotations


try:  # pragma: no cover - depends on host project availability
    from medradiomics.pipeline.core.queue_match import PipelineInputError as _HostInputError
except Exception:  # noqa: BLE001 - standalone use before integration

    class _HostInputError(Exception):
        """Fallback base used when the workbench runs outside the pipeline."""


class StatsInputError(_HostInputError):
    """Raised when a student table cannot enter the statistics workbench."""


__all__ = ["StatsInputError"]
