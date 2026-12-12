#!/usr/bin/env python3
"""kunai-npu 六线自检。

用途：在一台刚装好的昇腾服务器上，10 秒内回答一个问题——
"这台机器到底能跑 kunai 的哪几条能力线？"

用法::

    python verify_npu.py                # 全量检查
    python verify_npu.py --offline      # 跳过 LLM/Neo4j 等外部服务探测
    KUNAI_HOME=/opt/kunai python verify_npu.py

输出约定
--------
``OK``   该线可运行；``SKIP`` 外部服务未启动（不算失败）；``FAIL`` 需处理。
退出码：存在 FAIL 返回 1，否则 0。可直接用于部署流水线门禁。
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

OK, SKIP, FAIL, WARN = "OK  ", "SKIP", "FAIL", "WARN"

#: 六条能力线到"能否运行"的最小依赖
LINES = [
    ("统计线 medstat", ["lifelines", "statsmodels", "scipy"]),
    ("机器学习 medml", ["sklearn", "xgboost", "lightgbm"]),
    ("深度学习 meddl", ["torch", "torchvision"]),
    ("大模型 medllm", ["transformers"]),
    ("知识图谱 medkg", ["networkx"]),
    ("智能体 skills", []),
]

results: list[tuple[str, str, str]] = []


def _row(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"[{status}] {name:<22} {detail}")


def _ver(mod: str) -> str:
    try:
        return metadata.version({"sklearn": "scikit-learn"}.get(mod, mod))
    except Exception:
        try:
            return getattr(importlib.import_module(mod), "__version__", "?")
        except Exception:
            return "-"


def _repo_root() -> Path:
    env = os.getenv("KUNAI_HOME", "").strip()
    if env and (Path(env) / "packages").is_dir():
        return Path(env).resolve()
    for cand in (Path("/opt/kunai"), Path(__file__).resolve().parent.parent / "kunai"):
        if (cand / "packages").is_dir():
            return cand
    return Path("/opt/kunai")


# ---------------------------------------------------------------------------
# 环境类检查
# ---------------------------------------------------------------------------
def check_system() -> None:
    arch = platform.machine()
    expect = "aarch64" if "aarch" in arch.lower() or "arm" in arch.lower() else "x86_64"
    _row(OK, "系统/架构", f"{platform.system()} {platform.release()} {arch}（wheel 需匹配 {expect}）")
    if platform.system() != "Linux":
        results[-1] = (WARN, results[-1][1], results[-1][2] + " ← 非 Linux，torch_npu 不可用")


def check_npu_device(offline: bool) -> bool:
    """优先用 npu-smi 看硬件，再看 torch.npu 是否认到。"""
    smi = shutil.which("npu-smi")
    if smi:
        try:
            out = subprocess.run([smi, "info"], capture_output=True, text=True, timeout=15).stdout
            ok = "OK" in out.upper()
            cnt = out.upper().count("ASCEND")
            _row(OK if ok else FAIL, "NPU 设备",
                 f"npu-smi 可见 {cnt or '?'} 片，Health {'OK' if ok else '异常'}")
            return ok
        except Exception as exc:
            _row(FAIL, "NPU 设备", f"npu-smi 执行失败：{type(exc).__name__}")
            return False
    _row(SKIP, "NPU 设备", "未找到 npu-smi（统计/机器学习线仍可用）")
    return False


def check_torch() -> bool:
    try:
        import torch  # noqa: F401
    except Exception as exc:
        _row(FAIL, "torch", f"导入失败：{type(exc).__name__}: {exc}（见 README §4.3）")
        return False
    tn_ver = "-"
    try:
        import torch_npu

        tn_ver = getattr(torch_npu, "__version__", "?")
    except Exception as exc:
        _row(FAIL, "torch_npu", f"导入失败：{type(exc).__name__}（版本不匹配或未装）")
        return False
    expect = "2.7.1"
    got = torch.__version__
    status = OK if got.startswith(expect) else WARN
    _row(status, "torch/torch_npu", f"{got} / {tn_ver}"
         + ("" if status == OK else f"（建议 {expect}，见 README §4.3 矩阵）"))
    return True


def check_npu_ready() -> bool:
    try:
        import torch
        import torch_npu  # noqa: F401

        avail = torch.npu.is_available()
        cnt = torch.npu.device_count() if avail else 0
        if not avail:
            _row(FAIL, "NPU 可用", "torch.npu.is_available()=False（检查 /dev/davinci* 与 set_env.sh）")
            return False
        free, total = torch.npu.mem_get_info(0)
        _row(OK, "NPU 可用", f"True，{cnt} 片；npu:0 空闲 {free/2**30:.1f}/{total/2**30:.1f} GB")
        return True
    except Exception as exc:
        _row(FAIL, "NPU 可用", f"{type(exc).__name__}: {exc}")
        return False


def check_npu_compute() -> bool:
    """真跑一次 matmul + 反向，确认 kernel 能落地。"""
    try:
        import torch

        dev = "npu:0"
        a = torch.randn(512, 512, device=dev)
        b = torch.randn(512, 512, device=dev, requires_grad=True)
        t0 = time.perf_counter()
        (a @ b).sum().backward()
        torch.npu.synchronize()
        ms = (time.perf_counter() - t0) * 1000
        grad_ok = b.grad is not None and torch.isfinite(b.grad).all().item()
        _row(OK if grad_ok else FAIL, "NPU 计算",
             f"前向+反向 {ms:.0f} ms，梯度{'正常' if grad_ok else '异常'}")
        return grad_ok
    except Exception as exc:
        _row(FAIL, "NPU 计算", f"{type(exc).__name__}: {exc}")
        return False


# ---------------------------------------------------------------------------
# 能力线检查
# ---------------------------------------------------------------------------
def _bootstrap_paths(root: Path) -> None:
    """把 packages 注入 sys.path，复用 kunai 自己的引导逻辑。"""
    try:
        sys.path.insert(0, str(root))
        import kunai_runtime

        kunai_runtime.enable_all(include_medstat=False)
        return
    except Exception:
        pass
    for pkg in sorted((root / "packages").glob("med*")):
        if pkg.is_dir():
            sys.path.insert(0, str(pkg))


def check_lines(root: Path, offline: bool) -> None:
    _bootstrap_paths(root)

    # 1 统计
    missing = [m for m in LINES[0][1] if importlib.util.find_spec(m) is None]
    mods = sorted((root / "packages/medstat").glob("[0-9][0-9]_*"))
    detail = f"{len(mods)} 个模块，依赖缺失：{', '.join(missing) or '无'}"
    _row(FAIL if missing else OK, "统计线 medstat", detail)

    # 2 机器学习
    missing = [m for m in LINES[1][1] if importlib.util.find_spec(m) is None]
    _row(FAIL if missing else OK, "机器学习 medml",
         f"sklearn {_ver('sklearn')} / xgboost {_ver('xgboost')}"
         + (f"，缺失：{', '.join(missing)}" if missing else ""))

    # 3 深度学习
    try:
        import torch

        ok = importlib.util.find_spec("meddl") is not None
        _row(OK if ok else FAIL, "深度学习 meddl",
             f"包{'可导入' if ok else '缺失'}，torch {torch.__version__}")
    except Exception as exc:
        _row(FAIL, "深度学习 meddl", f"{type(exc).__name__}: {exc}")

    # 4 大模型
    missing = [m for m in LINES[3][1] if importlib.util.find_spec(m) is None]
    url = os.getenv("KUNAI_LLM_BASE_URL", "").strip()
    if missing:
        _row(FAIL, "大模型 medllm", f"缺依赖：{', '.join(missing)}")
    elif not url:
        _row(SKIP, "大模型 medllm", "包就绪；未设置 KUNAI_LLM_BASE_URL（见 README §4.9）")
    else:
        _row(*_probe_http(offline, url))

    # 5 知识图谱
    ok = importlib.util.find_spec("medkg") is not None
    neo = _probe_port(7687) if not offline else False
    _row(OK if ok else FAIL, "知识图谱 medkg",
         f"包{'可导入' if ok else '缺失'}；Neo4j {'连通' if neo else '未连接（SKIP）'}")

    # 6 智能体
    skills = root / "skills"
    cnt = len([d for d in skills.iterdir() if d.is_dir()]) if skills.is_dir() else 0
    ok = importlib.util.find_spec("medllm") is not None
    _row(OK if (ok and cnt) else (FAIL if not ok else SKIP), "智能体 skills",
         f"medllm {'可导入' if ok else '缺失'}，发现 {cnt} 个技能目录")


def _probe_http(offline: bool, url: str) -> tuple[str, str, str]:
    if offline:
        return SKIP, "大模型 medllm", "离线模式，跳过端点探测"
    target = url.rstrip("/") + "/models"
    try:
        from urllib.request import urlopen

        with urlopen(target, timeout=5) as resp:  # noqa: S310 - 内网已知地址
            body = resp.read(400).decode("utf-8", "ignore")
        return OK, "大模型 medllm", f"端点连通 {target}；返回片段 {body[:60]}…"
    except Exception as exc:
        return SKIP, "大模型 medllm", f"端点未连通 {target}（{type(exc).__name__}，见 README §4.9）"


def _probe_port(port: int, host: str = "127.0.0.1", timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description="kunai-npu 六线自检")
    ap.add_argument("--offline", action="store_true", help="跳过外部服务探测")
    args = ap.parse_args()

    root = _repo_root()
    print(f"kunai-npu 自检  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"仓库：{root}")
    print("=" * 78)

    check_system()
    check_npu_device(args.offline)
    has_torch = check_torch()
    if has_torch:
        if check_npu_ready():
            check_npu_compute()
        else:
            _row(SKIP, "NPU 计算", "设备不可用，跳过")
    else:
        _row(SKIP, "NPU 可用", "torch 未就绪，跳过")
        _row(SKIP, "NPU 计算", "torch 未就绪，跳过")

    check_lines(root, args.offline)

    print("=" * 78)
    fail = sum(1 for s, _, _ in results if s == FAIL)
    warn = sum(1 for s, _, _ in results if s == WARN)
    skip = sum(1 for s, _, _ in results if s == SKIP)
    ok = sum(1 for s, _, _ in results if s == OK)
    lines_ok = sum(1 for s, n, _ in results if n.startswith(("统计", "机器", "深度", "大模型", "知识", "智能")) and s in (OK, SKIP))
    print(f"结论：{lines_ok}/6 条能力线可运行（OK {ok} / SKIP {skip} / WARN {warn} / FAIL {fail}）")
    if fail:
        print("存在 FAIL，请按 README §8 故障排查逐项处理后再部署。")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
