from __future__ import annotations

import runpy
import sys
from pathlib import Path

from .registry import validate_project_layout


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_ENTRY = PROJECT_ROOT / "frontend" / "streamlit_app.py"


def run() -> None:
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    issues = validate_project_layout(PROJECT_ROOT)
    if issues:
        raise RuntimeError("Project structure is incomplete: " + "; ".join(issues))
    runpy.run_path(str(FRONTEND_ENTRY), run_name="__main__")
