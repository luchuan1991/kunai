# -*- coding: utf-8 -*-
"""7 个 R 专用统计入口的回归（Cox / 加权描述 / 加权回归 / mice / Fine-Gray / IPTW / GLMM）。

服务按需在本进程起，跑完即停，不依赖常驻 8000 端口。
"""
from __future__ import annotations

import os
import runpy
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from audit_tools_pipeline import serve  # noqa: E402

ENTRIES = ("r_cox_regression,r_survey_describe,r_survey_glm,r_mice_pool,"
           "r_finegray,r_iptw,r_glmm,mixed_model,meta_analysis,meta_bias,meta_sensitivity")


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8167
    os.environ["KUNAI_AUDIT_BASE"] = f"http://127.0.0.1:{port}"
    srv = serve(port)
    try:
        sys.argv = ["audit_stats_caps.py", "--only", ENTRIES, "--conc", "2",
                    "--out", "var/stats_audit_r.csv"]
        runpy.run_path(str(HERE / "audit_stats_caps.py"), run_name="__main__")
    finally:
        srv.should_exit = True
        time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
