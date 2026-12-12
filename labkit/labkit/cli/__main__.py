"""让 python -m labkit.cli 直接可用."""

from __future__ import annotations

import sys

from . import main

if __name__ == "__main__":
    sys.exit(main())
