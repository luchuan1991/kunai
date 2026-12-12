"""Stable product-facing model catalog.

The workspace UI may display model metadata through this adapter without
depending directly on model implementation packages.
"""

from medradiomics.models.catalog import DL_MODEL_FAMILIES, DL_MODEL_OPTIONS

__all__ = ["DL_MODEL_FAMILIES", "DL_MODEL_OPTIONS"]

