"""一键环境自检服务。

检测项（**只检测 + 提示，不自动安装**）：
- Python 版本 ≥3.10、解释器路径；
- 核心依赖（fastapi/uvicorn/pandas/numpy/openpyxl/XlsxWriter）是否已装及版本；
- 可选依赖组 stat(scipy)/ml(sklearn·xgboost)/dl(torch)/llm(transformers) 是否已装；
- GPU（torch.cuda.is_available() / nvidia-smi）；
- 端口占用（app.config.PORT 是否被绑定）；
- 数据目录（var/packages/scripts/static 存在性与可写、config.yaml 可解析）；
- 运行时兼容（复用 medradiomics.runtime_compat.prepare_windows_runtime()）；
- 执行开关（ALLOW_SCRIPT_EXECUTION，临床环境应为 false）。

输出形态：``run_env_check()`` 返回结构化 dict（供 ``GET /api/env/check``），
``python -m app.env_check --console`` 打印人类可读清单。所有检测 best-effort，
任何单项异常都不会让整份体检崩溃。
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .config import (
    ALLOW_SCRIPT_EXECUTION,
    BASE_DIR,
    CONFIG,
    PACKAGES_DIR,
    PORT,
    SCRIPTS_DIR,
    STATIC_DIR,
    VAR_DIR,
)

# 核心依赖：模块名 -> 检测目标（import 名），版本从 importlib.metadata 读取。
_CORE_DEPS = {
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "pandas": "pandas",
    "numpy": "numpy",
    "openpyxl": "openpyxl",
    "XlsxWriter": "xlsxwriter",
}

# 可选依赖组：组名 -> 模块名列表（find_spec 探测是否可 import）。
_OPTIONAL_GROUPS = {
    "stat": ["scipy", "statsmodels", "lifelines"],
    "ml": ["sklearn", "xgboost", "lightgbm"],
    "dl": ["torch", "torchvision"],
    "llm": ["transformers"],
}

_GROUP_LABELS = {
    "stat": "统计（stat）",
    "ml": "机器学习（ml）",
    "dl": "深度学习（dl）",
    "llm": "大语言模型（llm）",
}


def _item(name: str, status: str, detail: str, suggestion: str = "") -> dict[str, str]:
    return {"name": name, "status": status, "detail": detail, "suggestion": suggestion}


def _pkg_version(dist_name: str) -> Optional[str]:
    """best-effort 读取已安装发行版版本号。"""
    try:
        import importlib.metadata as md
        return md.version(dist_name)
    except Exception:  # noqa: BLE001
        return None


def _check_python() -> dict[str, str]:
    info = sys.version_info
    ok = info >= (3, 10)
    detail = f"Python {info.major}.{info.minor}.{info.micro} · {sys.executable}"
    suggestion = "" if ok else "请升级到 Python ≥3.10（建议 3.11+）"
    return _item("python", "ok" if ok else "error", detail, suggestion)


def _check_core_deps() -> dict[str, str]:
    missing: list[str] = []
    versions: list[str] = []
    for dist, _mod in _CORE_DEPS.items():
        ver = _pkg_version(dist)
        if ver:
            versions.append(f"{dist}={ver}")
        else:
            missing.append(dist)
    if missing:
        return _item("core_deps", "error",
                     f"缺失核心依赖：{'、'.join(missing)}",
                     f"pip install {' '.join(missing)}")
    return _item("core_deps", "ok", "，".join(versions))


def _check_optional_groups() -> dict[str, str]:
    rows: list[str] = []
    any_missing = False
    for group, modules in _OPTIONAL_GROUPS.items():
        found = [m for m in modules if importlib.util.find_spec(m) is not None]
        if len(found) == len(modules):
            rows.append(f"{_GROUP_LABELS[group]}：已装")
        elif found:
            any_missing = True
            rows.append(f"{_GROUP_LABELS[group]}：部分（{', '.join(found)}）")
        else:
            rows.append(f"{_GROUP_LABELS[group]}：未装")
    status = "ok" if not any_missing else "warn"
    suggestion = ("可选依赖组不完整不影响核心功能；按需安装："
                  "stat=`pip install scipy statsmodels lifelines matplotlib`、"
                  "ml=`pip install scikit-learn xgboost lightgbm`、"
                  "dl=`pip install torch torchvision`、llm=`pip install transformers`")
    return _item("optional_deps", status, "；".join(rows), suggestion)


def _check_gpu() -> dict[str, str]:
    detail = "未安装 torch，跳过 GPU 探测"
    status = "warn"
    suggestion = ""
    try:
        if importlib.util.find_spec("torch") is not None:
            import torch  # noqa: PLC0415

            available = bool(torch.cuda.is_available())
            if available:
                detail = f"CUDA 可用 · {torch.cuda.get_device_name(0)}"
                status = "ok"
            else:
                detail = "CUDA 不可用（CPU 运行）"
                status = "warn"
                suggestion = "如需 GPU，请确认 CUDA 版 torch 与驱动匹配"
        else:
            import shutil  # noqa: PLC0415
            nvidia_smi = shutil.which("nvidia-smi")
            if nvidia_smi:
                detail = f"检测到 nvidia-smi（{nvidia_smi}），但未安装 torch"
                status = "warn"
            else:
                detail = "未检测到 GPU 运行时（无 torch / nvidia-smi）"
    except Exception as exc:  # noqa: BLE001
        detail = f"GPU 探测失败：{exc}"
        status = "warn"
    return _item("gpu", status, detail, suggestion)


def _check_port() -> dict[str, str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", PORT))
        free = True
    except OSError:
        free = False
    finally:
        sock.close()
    if free:
        return _item("port", "ok", f"端口 {PORT} 空闲")
    return _item("port", "error", f"端口 {PORT} 已被占用",
                 f"请关闭占用进程或修改 config.yaml 的 app.port")


def _check_dirs() -> dict[str, str]:
    checks: dict[str, Path] = {
        "var": VAR_DIR,
        "packages": PACKAGES_DIR,
        "scripts": SCRIPTS_DIR,
        "static": STATIC_DIR,
    }
    problems: list[str] = []
    for label, path in checks.items():
        if not path.exists():
            problems.append(f"{label} 目录不存在（{path}）")
        elif not path.is_dir():
            problems.append(f"{label} 不是目录（{path}）")
        elif not os.access(path, os.W_OK):
            problems.append(f"{label} 目录不可写（{path}）")

    cfg = BASE_DIR / "config.yaml"
    if not cfg.exists():
        problems.append("config.yaml 不存在")
    elif not CONFIG:
        problems.append("config.yaml 无法解析")

    if problems:
        return _item("dirs", "error", "；".join(problems))
    return _item("dirs", "ok", "数据目录与配置完整、可写")


def _check_runtime_compat() -> dict[str, str]:
    try:
        if str(PACKAGES_DIR) not in sys.path:
            sys.path.insert(0, str(PACKAGES_DIR))
        from medradiomics.application.runtime_compat import prepare_windows_runtime  # noqa: PLC0415

        result = prepare_windows_runtime()
        if result.get("prepared") is True:
            loaded = result.get("loaded") or []
            detail = f"平台 {result.get('platform')} 运行时就绪" + (
                f" · 已预载 {', '.join(loaded)}" if loaded else "")
            return _item("runtime_compat", "ok", detail)
        return _item("runtime_compat", "warn",
                     f"运行时兼容准备未完成：{result.get('error', '未知')}")
    except Exception as exc:  # noqa: BLE001
        return _item("runtime_compat", "warn",
                     f"运行时兼容检查不可用：{exc}",
                     "可忽略（仅影响 Windows 拷贝环境的 DLL/SQLite 兼容）")


def _check_execution_switch() -> dict[str, str]:
    if ALLOW_SCRIPT_EXECUTION:
        return _item("execution_switch", "warn",
                     "脚本执行已开启（研究环境）",
                     "临床部署请将 allow_script_execution 改为 false")
    return _item("execution_switch", "ok", "脚本执行已关闭（安全默认）")



#: R 侧核心包（缺任何一个都会让对应的统计入口回退 Python）
_R_PACKAGES = ("survey", "mice", "cmprsk", "WeightIt", "lavaan", "lme4",
               "lmerTest", "glmnet", "metafor", "dcurves")


def _check_r() -> dict[str, str]:
    """R 引擎：版本、Rscript 路径、核心包是否齐全。"""
    try:
        import sys as _sys
        from pathlib import Path as _P

        root = _P(__file__).resolve().parents[2]
        if str(root) not in _sys.path:
            _sys.path.insert(0, str(root))
        from kunai_std.rbridge import doctor_report

        rep = doctor_report()
    except Exception as exc:  # noqa: BLE001 - 探测失败按缺失处理
        return _item("R 引擎", "warn", f"无法探测：{type(exc).__name__}: {exc}",
                     "检查 kunai_std 是否可导入；R 只影响统计口径，不影响平台启动")
    if not rep.get("available"):
        return _item("R 引擎", "warn", "未找到 Rscript（统计将回退 Python 实现）",
                     "装 R 后把 bin 加入 PATH，或设 KUNAI_RSCRIPT 指向 Rscript.exe")
    pk = rep.get("packages") or {}
    missing = [p for p in _R_PACKAGES if not pk.get(p)]
    ver = (rep.get("version") or "R").replace("R version ", "R ")
    path = rep.get("rscript") or "-"
    if missing:
        return _item("R 引擎", "warn",
                     f"{ver} · {path} · 缺包：{', '.join(missing)}",
                     "install.packages(c(" + ", ".join(f"'{p}'" for p in missing) + "))")
    return _item("R 引擎", "ok", f"{ver} · {path} · 核心包齐全（{len(_R_PACKAGES)} 个）")


def run_env_check() -> dict[str, Any]:
    """执行全量环境体检，返回结构化报告。"""
    items: list[dict[str, str]] = []
    for check in (
        _check_python, _check_core_deps, _check_optional_groups, _check_gpu,
        _check_port, _check_dirs, _check_runtime_compat, _check_execution_switch,
        _check_r,
    ):
        try:
            items.append(check())
        except Exception as exc:  # noqa: BLE001 - 单项失败不阻断整份体检
            items.append(_item("unknown", "error", f"检测异常：{exc}"))

    n_ok = sum(1 for i in items if i["status"] == "ok")
    n_warn = sum(1 for i in items if i["status"] == "warn")
    n_error = sum(1 for i in items if i["status"] == "error")
    ok = n_error == 0
    return {
        "ok": ok,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {"ok": n_ok, "warn": n_warn, "error": n_error},
        "items": items,
    }


def _console_report(report: dict[str, Any]) -> str:
    lines = ["==== kunai 环境体检报告 ====",
             f"生成时间：{report['generated_at']}",
             f"结论：{'通过' if report['ok'] else '存在问题'} "
             f"（正常 {report['summary']['ok']} / 警告 {report['summary']['warn']} "
             f"/ 异常 {report['summary']['error']}）", ""]
    mark = {"ok": "[ OK ]", "warn": "[WARN]", "error": "[ERR ]"}
    for item in report["items"]:
        lines.append(f"{mark.get(item['status'], '[ ? ]')} {item['name']}：{item['detail']}")
        if item.get("suggestion"):
            lines.append(f"       建议：{item['suggestion']}")
    lines.append("")
    lines.append("说明：本工具只检测与提示，不自动安装任何依赖。")
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="kunai 环境自检")
    parser.add_argument("--console", action="store_true", help="输出人类可读清单")
    args = parser.parse_args(argv)
    report = run_env_check()
    if args.console:
        print(_console_report(report))
    else:
        import json
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
