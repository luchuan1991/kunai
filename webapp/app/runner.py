"""脚本执行器：列出 / 读取 / 执行教学脚本。

执行脚本时通过 PYTHONPATH 注入平台核心库路径，使 ``scripts/`` 下的教学脚本
能直接 ``from medcausal import propensity_score`` 等复用 ``packages/`` 的正式实现。
"""

import os
import re
import shlex
import subprocess
from pathlib import Path

from .config import (
    ALLOW_SCRIPT_EXECUTION,
    MAX_OUTPUT,
    PACKAGES_DIR,
    SCRIPT_PYTHON,
    SCRIPTS_DIR,
    TIMEOUT,
    package_paths,
)

MODULE_DISPLAY = {
    "1_clinical_statistics": "临床统计",
    "2_machine_learning": "机器学习",
    "3_deep_learning": "深度学习",
    "4_llm": "大语言模型",
    "5_knowledge_graph": "知识图谱",
    "6_solutions": "完整方案",
}


def _env_with_packages() -> dict:
    """构造包含平台核心库路径的执行环境。"""
    env = os.environ.copy()
    extra = os.pathsep.join(package_paths())
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = extra + (os.pathsep + existing if existing else "")
    return env


def list_scripts() -> dict:
    """按模块列出所有 .py 教学脚本（跳过以下划线开头的辅助文件）。"""
    modules: dict = {}
    for script_path in sorted(SCRIPTS_DIR.rglob("*.py")):
        if script_path.name.startswith("_"):
            continue
        rel_parts = script_path.relative_to(SCRIPTS_DIR).parts
        module = rel_parts[0] if len(rel_parts) > 1 else "root"
        name = script_path.stem
        modules.setdefault(module, {"name": MODULE_DISPLAY.get(module, module),
                                    "path": module, "scripts": []})
        modules[module]["scripts"].append({
            "id": f"{module}/{name}",
            "name": name,
            "path": str(script_path.relative_to(SCRIPTS_DIR)).replace("\\", "/"),
            "size_kb": round(script_path.stat().st_size / 1024, 1),
        })
    result = list(modules.values())
    result.sort(key=lambda m: m["path"])
    return {"modules": result,
            "total": sum(len(m["scripts"]) for m in result)}


def resolve_script(script_id: str) -> Path:
    """把脚本 id（``module/name``）解析为绝对路径，并拦截目录穿越。

    兼容带或不带 ``.py`` 后缀的 id：无后缀时自动补 ``.py`` 再查找。
    """
    root = SCRIPTS_DIR.resolve()
    target = (SCRIPTS_DIR / script_id).resolve()
    if not str(target).startswith(str(root) + os.sep):
        raise ValueError(f"非法脚本路径: {script_id}")
    if not target.exists() and not script_id.endswith(".py"):
        candidate = (SCRIPTS_DIR / f"{script_id}.py").resolve()
        if candidate.exists():
            target = candidate
    if not target.exists():
        raise FileNotFoundError(script_id)
    return target


def read_script(script_id: str) -> dict:
    path = resolve_script(script_id)
    return {
        "source": path.read_text(encoding="utf-8"),
        "path": str(path.relative_to(SCRIPTS_DIR)).replace("\\", "/"),
    }


def run_script(script_id: str) -> dict:
    # 教学脚本可包含任意 Python。临床部署中不得把此能力暴露给网络用户。
    if not ALLOW_SCRIPT_EXECUTION:
        return {
            "status": "disabled",
            "message": "脚本执行已禁用。仅限隔离的研究环境中显式开启。",
        }
    path = resolve_script(script_id)
    try:
        proc = subprocess.run(
            [SCRIPT_PYTHON, str(path)],
            capture_output=True, text=True,
            timeout=TIMEOUT, cwd=str(path.parent),
            env=_env_with_packages(),
        )
        outputs = []
        if proc.stdout:
            outputs.append({"type": "stream", "data": proc.stdout[-MAX_OUTPUT:]})
        if proc.stderr:
            outputs.append({"type": "stream", "data": proc.stderr[-MAX_OUTPUT:]})
        return {"status": "completed" if proc.returncode == 0 else "error",
                "outputs": outputs[:20]}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "message": f"执行超时（>{TIMEOUT}s）"}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "message": str(e)}


def _radiomics_env() -> dict:
    """影像组学执行环境：PYTHONPATH 注入 packages 根 + medradiomics + medml + 标准包。

    ``python -m pipeline.run_pipeline`` 需要 packages/medradiomics 定位 pipeline 包，
    而 pipeline 内部 ``from medradiomics...`` 需要 packages 根定位 medradiomics 包。
    """
    env = os.environ.copy()
    extra = [str(PACKAGES_DIR)]
    extra.extend(package_paths())
    for name in ("medradiomics", "medml"):
        p = PACKAGES_DIR / name
        if p.exists():
            extra.append(str(p))
    extra_str = os.pathsep.join(extra)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = extra_str + (os.pathsep + existing if existing else "")
    env["MPLBACKEND"] = "Agg"
    return env


def run_radiomics_cli(cli: str) -> dict:
    """执行影像组学任务 CLI（白名单：仅允许 ``python -m pipeline.run_pipeline ...``）。

    与 run_script 一样受 ``ALLOW_SCRIPT_EXECUTION`` 开关约束；临床部署必须保持关闭。
    """
    if not ALLOW_SCRIPT_EXECUTION:
        return {
            "status": "disabled",
            "message": "脚本执行已禁用。仅限隔离的研究环境中显式开启 allow_script_execution。",
        }
    try:
        args = shlex.split(cli)
    except ValueError as e:  # noqa: BLE001
        return {"status": "error", "message": f"命令解析失败: {e}"}
    if (
        len(args) < 3
        or args[0] != "python"
        or args[1] != "-m"
        or not re.fullmatch(r"pipeline\.run_pipeline(\.[A-Za-z0-9_]+)*", args[2])
    ):
        return {"status": "error", "message": "仅允许执行 pipeline.run_pipeline 命令"}
    args[0] = SCRIPT_PYTHON
    try:
        proc = subprocess.run(
            args,
            capture_output=True, text=True,
            timeout=TIMEOUT,
            env=_radiomics_env(),
        )
        outputs = []
        if proc.stdout:
            outputs.append({"type": "stream", "data": proc.stdout[-MAX_OUTPUT:]})
        if proc.stderr:
            outputs.append({"type": "stream", "data": proc.stderr[-MAX_OUTPUT:]})
        return {"status": "completed" if proc.returncode == 0 else "error",
                "outputs": outputs[:20],
                "exit_code": proc.returncode}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "message": f"执行超时（>{TIMEOUT}s）"}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "message": str(e)}
