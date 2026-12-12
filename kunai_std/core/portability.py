"""可移植性审计：把「只能在 Windows/CUDA 上跑」的写法在提交前扫出来。

为什么需要它
------------
迁到昇腾/Linux 踩的坑几乎都是同一批模式：硬编码 ``cuda``、``float64``、
昇腾不支持的算子、``pin_memory``、依赖 cwd 的相对路径、缺 ``map_location`` 的
``torch.load``。人工 review 会漏，写成规则扫一遍只要 1 秒。

用法::

    python -m kunai_std.core.portability            # 扫 G1–G13 相关文件
    python -m kunai_std.core.portability --all      # 扫整个 kunai_std
    kunai-std gap env                               # 命令行里看审计摘要

判定口径
--------
* **high**：在昇腾上必然报错/静默降级，必须改；
* **mid**：能跑但结果不可比或性能差，建议改；
* **low**：风格问题，可接受但要有解释。
"""
from __future__ import annotations

import argparse
import ast
import re
from pathlib import Path

import pandas as pd

#: G1–G13 新增/改动的文件（审计默认只扫这些，避免历史代码干扰）
GAP_FILES = [
    "kunai_std/core/gaputil.py",
    "kunai_std/core/nputil.py",
    "kunai_std/core/synth.py",
    "kunai_std/gaps.py",
    "kunai_std/cli_gaps.py",
    "kunai_std/dl/pretrain.py",
    "kunai_std/dl/seg_nnunet.py",
    "kunai_std/dl/distributed.py",
    "kunai_std/vl/finetune.py",
    "kunai_std/gen/train.py",
    "kunai_std/gnn/train.py",
    "kunai_std/fed/run.py",
    "kunai_std/omics/deconv.py",
    "kunai_std/drug/graph.py",
    "kunai_std/agent/train.py",
    "kunai_std/tcm/syndrome_bench.py",
    "kunai_std/tcm/tongue_fusion.py",
    "kunai_std/stats/rct_plan.py",
]

#: (规则名, 正则, 级别, 说明)
RULES: list[tuple[str, str, str, str]] = [
    ("hardcode_cuda", r"\.cuda\(\)|device\s*=\s*[\"']cuda", "high",
     "写死 cuda：改 device 参数或 core.device.resolve"),
    ("float64_tensor", r"dtype=torch\.float64|\.double\(\)", "high",
     "NPU 不支持 fp64：入口统一 astype(np.float32)"),
    ("pin_memory", r"pin_memory\s*=\s*True", "high",
     "NPU 不支持锁页内存：置 False 或走 npu_compat"),
    ("index_reduce", r"\.index_reduce\(", "mid",
     "昇腾部分版本不支持 amax 归约：用 nputil.segment_max 兜底"),
    ("reduce_avg", r"ReduceOp\.AVG", "high",
     "gloo/hccl 都不支持 AVG：SUM 后除以 world_size"),
    ("cwd_relative", r"Path\(\s*[\"']_?data/", "mid",
     "相对路径依赖 cwd：改用 core.config.load().data_dir"),
    ("torch_load_no_map", r"torch\.load\((?![^)]*map_location)", "mid",
     "NPU 上加载 ckpt 要 map_location（npu_compat 会改写 cuda→npu）"),
    ("windows_only", r"os\.startfile|winreg|pywin32|import win32", "high",
     "Windows 专有 API：Linux 上不存在"),
    ("backslash_path", r"[\"'][A-Za-z]:\\\\", "high",
     "盘符绝对路径：Linux 上无效"),
    ("fork_assumed", r"multiprocessing\.get_context\(\s*[\"']fork", "mid",
     "容器里 fork 常被禁：显式用 spawn 或传参"),
    ("amp_fp16_npu", r"torch\.float16", "low",
     "910B 首选 bfloat16，fp16 有算子会回落"),
]

_EXEC_HINT = re.compile(r"^\s*(#|\"\"\")")   # 注释与 docstring 里提到规则名不算违规
_RULE_DEF = re.compile(r"^\s*\(")            # 规则表自身的那几行
_SKIP_FILES = {"portability.py"}               # 审计器自己不算违规


def _docstring_lines(text: str) -> set[int]:
    """模块/函数/类的 docstring 行号：说明性文字里提到规则名不算违规。"""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    skip: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", [])
        if not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                and isinstance(first.value.value, str):
            for ln in range(first.lineno, (first.end_lineno or first.lineno) + 1):
                skip.add(ln)
    return skip


def _iter_files(all_files: bool) -> list[Path]:
    if all_files:
        return sorted(Path("kunai_std").rglob("*.py"))
    return [Path(f) for f in GAP_FILES if Path(f).exists()]


def audit(all_files: bool = False) -> pd.DataFrame:
    """返回违规表：文件 / 行号 / 规则 / 级别 / 代码 / 说明。"""
    rows = []
    for path in _iter_files(all_files):
        try:
            text = path.read_text(encoding="utf-8")
            lines = text.splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        if path.name in _SKIP_FILES:
            continue
        docs = _docstring_lines(text)
        for i, line in enumerate(lines, 1):
            if i in docs or _EXEC_HINT.match(line) or _RULE_DEF.match(line):
                continue
            for name, pattern, level, hint in RULES:
                if name == "amp_fp16_npu" and ("npu" in line.lower() or "bfloat16" in line):
                    continue   # 已经区分了 npu→bf16，就不算问题
                if re.search(pattern, line):
                    rows.append({"文件": str(path), "行号": i, "规则": name, "级别": level,
                                 "代码": line.strip()[:90], "说明": hint})
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["文件", "行号", "规则", "级别", "代码", "说明"])
    order = {"high": 0, "mid": 1, "low": 2}
    df["_o"] = df["级别"].map(order)
    return df.sort_values(["_o", "文件", "行号"]).drop(columns="_o").reset_index(drop=True)


def summary(df: pd.DataFrame) -> str:
    if df.empty:
        return "可移植性审计：未发现违规写法（high/mid/low 全 0）。"
    counts = df["级别"].value_counts().to_dict()
    head = ", ".join(f"{k} {counts.get(k, 0)}" for k in ("high", "mid", "low"))
    return f"可移植性审计：{head}（共 {len(df)} 条）"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="扫描 NPU/Linux 不兼容写法")
    ap.add_argument("--all", action="store_true", help="扫整个 kunai_std（默认只扫 G1–G13 文件）")
    ap.add_argument("--strict", action="store_true", help="有 high 就以非零码退出（CI 用）")
    args = ap.parse_args(argv)
    df = audit(all_files=args.all)
    print(summary(df))
    if not df.empty:
        with pd.option_context("display.width", 200, "display.max_colwidth", 60):
            print(df.to_string(index=False))
    if args.strict and (df["级别"] == "high").any():
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
