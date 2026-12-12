"""Compatibility helpers shared by statistical modeling modules."""

from __future__ import annotations

from .queue_match import PipelineInputError


def ensure_lifelines_formulaic_compatibility() -> None:
    """Expose ``ModelSpec`` for the Python 3.7 Formulaic build.

    Conda's Formulaic 0.3 package keeps ``ModelSpec`` in ``model_spec`` while
    lifelines 0.27 imports it from the package root.  Keep the shim in one place
    so every Cox entry point behaves the same way.
    """

    try:
        import formulaic

        if not hasattr(formulaic, "ModelSpec"):
            from formulaic.model_spec import ModelSpec

            formulaic.ModelSpec = ModelSpec
    except Exception as exc:  # noqa: BLE001
        raise PipelineInputError(
            "lifelines 的 formulaic 依赖不可用，请重新运行一键部署环境。"
        ) from exc


__all__ = ["ensure_lifelines_formulaic_compatibility"]
