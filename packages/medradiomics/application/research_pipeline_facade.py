"""Stable product-facing access to the shared scientific application layer.

Product workspaces import this module instead of depending on concrete
``pipeline`` or ``models`` packages.  Scientific implementations remain
single-source behind ``application.services``.
"""

from .services import *  # noqa: F401,F403

