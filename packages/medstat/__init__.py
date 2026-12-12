"""medstat —— 临床统计 18 个专题（Zstats 菜单的代码化版本）。

为什么要有这个 ``__init__``
--------------------------
18 个专题原先各自是一个独立目录（``01_descriptive_normality/`` …），每个目录里有自己的
``src/`` 与 ``run_analysis.py``，**没有包入口**：``import medstat`` 拿到的是一个空命名空间，
既不能列任务也不能调用。这里补一层薄封装，做三件事：

1. ``TASKS``：编号 → 标题 / 目录 / 入口脚本（自动发现，不写死文件名）；
2. ``list_tasks()``：给门户/前端用的清单（含脚本是否存在）；
3. ``run_task()``：子进程跑对应专题（隔离依赖与工作目录，失败带回 stderr 尾部）。

设计取向：**不重写算法**。这些专题脚本已在本地跑通过（见 ``MEDSTAT_跑通报告.md``），
重写只会引入分叉；封装层只负责「找得到、调得动、错得明白」。

用法::

    import medstat
    medstat.list_tasks()                     # DataFrame: 编号/标题/入口/可用
    medstat.run_task("10", ["--help"])       # CompletedProcess
    medstat.run_task("10_survival_analysis") # 编号或目录名都认
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

__version__ = "0.1.0"

PKG_DIR = Path(__file__).resolve().parent

#: 编号 → 中文标题（与目录前缀一致；新增专题只改这里）
TITLES: dict[str, str] = {
    "01": "描述统计与正态性检验",
    "02": "三线表生成",
    "03": "定量资料差异比较",
    "04": "假设检验",
    "05": "临床试验差值分析",
    "06": "相关与回归",
    "07": "线性回归与混杂控制",
    "08": "Logistic 回归",
    "09": "Logistic 混杂控制",
    "10": "生存分析",
    "11": "Cox 混杂控制",
    "12": "倾向性评分匹配",
    "13": "临床预测模型",
    "14": "亚组分析与森林图",
    "15": "线性趋势与限制性立方样条",
    "16": "阈值效应分析",
    "17": "中介分析",
    "18": "样本量计算",
}

#: 可能的入口文件名（按优先级）
ENTRY_CANDIDATES = ("run_analysis.py", "main.py", "solve.py", "enhanced_analysis.py",
                    "enhanced_sample_size_calculator.py")


def _discover() -> dict[str, dict]:
    tasks: dict[str, dict] = {}
    for d in sorted(p for p in PKG_DIR.iterdir() if p.is_dir() and p.name[:2].isdigit()):
        code = d.name[:2]
        entry = next((d / name for name in ENTRY_CANDIDATES if (d / name).exists()), None)
        tasks[code] = {
            "code": code,
            "name": d.name,
            "title": TITLES.get(code, d.name),
            "dir": d,
            "entry": entry,
            "available": entry is not None,
        }
    return tasks


#: 编号 → 任务信息（导入时发现一次；目录变动请重载模块）
TASKS: dict[str, dict] = _discover()


def list_tasks():
    """返回任务清单（DataFrame），供门户与前端渲染。"""
    import pandas as pd

    rows = [{"编号": t["code"], "标题": t["title"], "目录": t["name"],
             "入口": t["entry"].name if t["entry"] else "—",
             "可用": t["available"]} for t in TASKS.values()]
    return pd.DataFrame(rows)


def get_task(code: str) -> dict:
    """按编号（``10``）或目录名（``10_survival_analysis``）取任务。"""
    key = str(code)[:2]
    if key not in TASKS:
        raise KeyError(f"没有这个专题：{code}（可用：{sorted(TASKS)}）")
    task = TASKS[key]
    if not task["available"]:
        raise FileNotFoundError(f"{task['name']} 下没有入口脚本")
    return task


def task_dir(code: str) -> Path:
    return get_task(code)["dir"]


def run_task(code: str, args: list[str] | None = None, timeout: int = 900,
             python: str | None = None) -> subprocess.CompletedProcess:
    """在专题目录里执行入口脚本。返回 CompletedProcess（stdout/stderr 已解码）。"""
    task = get_task(code)
    cmd = [python or sys.executable, str(task["entry"])] + list(args or [])
    return subprocess.run(cmd, cwd=str(task["dir"]), capture_output=True, text=True,
                          timeout=timeout, encoding="utf-8", errors="replace")


def describe(code: str) -> dict:
    task = get_task(code)
    readme = task["dir"] / "README.md"
    return {
        "code": task["code"], "title": task["title"], "dir": str(task["dir"]),
        "entry": str(task["entry"]),
        "readme": readme.read_text(encoding="utf-8", errors="replace")[:2000]
        if readme.exists() else "",
    }


__all__ = ["TASKS", "TITLES", "describe", "get_task", "list_tasks", "run_task",
           "task_dir", "__version__"]
