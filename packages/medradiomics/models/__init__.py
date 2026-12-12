"""Model catalog, locked training presets, implementations, and local assets.

Submodules are intentionally not imported here. AI workers can load one engine
without eagerly importing every model family or the statistical pipeline.
"""

from medradiomics.application.runtime_compat import prepare_windows_runtime

prepare_windows_runtime()
