"""在单进程内起服务再跑 91 个统计入口的回归（避免依赖常驻 8000 端口）。"""
import runpy, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
from audit_tools_pipeline import serve

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8160
os.environ["KUNAI_AUDIT_BASE"] = f"http://127.0.0.1:{port}"
srv = serve(port)
try:
    sys.argv = ["audit_stats_caps.py", "--conc", "4"]
    runpy.run_path(str(Path(__file__).with_name("audit_stats_caps.py")), run_name="__main__")
finally:
    srv.should_exit = True
    time.sleep(1)
