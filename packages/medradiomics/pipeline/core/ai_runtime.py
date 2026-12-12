from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from .queue_match import PipelineInputError


ROOT = Path(__file__).resolve().parents[2]
AI_ENV_NAME = "radiomics_ai"


def ai_environment_path() -> Path:
    override = str(os.environ.get("HUANGSIR_AI_ENV", "") or "").strip()
    if override:
        return Path(override)
    return ROOT / ".mamba" / "envs" / AI_ENV_NAME


def ai_python_path() -> Path:
    env_path = ai_environment_path()
    windows = env_path / "python.exe"
    if windows.exists():
        return windows
    return env_path / "bin" / "python"


def ai_environment_status() -> Dict[str, object]:
    python_path = ai_python_path()
    status_path = ROOT / "env" / "ai_env_status.json"
    status = {}
    if status_path.exists():
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            status = {}
    return {
        "ready": bool(python_path.exists() and status.get("ok", False)),
        "pythonPath": str(python_path),
        "environmentPath": str(ai_environment_path()),
        "statusPath": str(status_path),
        "status": status,
    }


def _runtime_environment() -> Dict[str, str]:
    env = dict(os.environ)
    ai_env = ai_environment_path()
    path_items = [
        str(ai_env),
        str(ai_env / "Scripts"),
        str(ai_env / "Library" / "bin"),
        str(ai_env / "Library" / "usr" / "bin"),
    ]
    env["PATH"] = os.pathsep.join(path_items + [env.get("PATH", "")])
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT), existing_pythonpath]) if existing_pythonpath else str(ROOT)
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
    env.setdefault("TORCH_HOME", str(ROOT / "models" / "torch"))
    env.setdefault("MPLCONFIGDIR", str(ROOT / "tmp" / "matplotlib_ai"))
    return env


def run_ai_action(
    action: str,
    request: Dict[str, object],
    output_dir: object,
    *,
    timeout_seconds: int = 7200,
    request_name: Optional[str] = None,
) -> Dict[str, object]:
    python_path = ai_python_path()
    if not python_path.exists():
        raise PipelineInputError(
            "当前方案需要现代 AI 环境 radiomics_ai，但尚未部署。请重新双击 一键部署环境.bat，"
            "部署完成后再运行该方案。"
        )
    output = Path(str(output_dir))
    request_dir = output / "ai_requests"
    request_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_action = "".join(character if character.isalnum() or character in "_-" else "_" for character in action)
    stem = request_name or f"{safe_action}_{stamp}"
    request_path = request_dir / f"{stem}.request.json"
    response_path = request_dir / f"{stem}.response.json"
    log_path = request_dir / f"{stem}.log.txt"
    payload = {
        "schema": "huangsir.radiomics.ai_request.v1",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "action": action,
        "projectRoot": str(ROOT),
        "outputDir": str(output),
        "payload": request,
    }
    request_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    command = [
        str(python_path),
        "-u",
        "-m",
        "pipeline.ai_worker",
        "--request",
        str(request_path),
        "--response",
        str(response_path),
    ]
    try:
        result = subprocess.run(
            command,
            cwd=str(ROOT),
            env=_runtime_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            timeout=max(60, int(timeout_seconds)),
        )
    except subprocess.TimeoutExpired as exc:
        log_path.write_text(str(exc.stdout or "") + "\nAI action timed out.\n", encoding="utf-8")
        raise PipelineInputError(f"AI 专项引擎运行超过 {timeout_seconds} 秒，日志：{log_path}") from exc
    log_path.write_text(str(result.stdout or ""), encoding="utf-8")
    response = {}
    if response_path.exists():
        try:
            response = json.loads(response_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            response = {}
    if result.returncode != 0 or not response.get("ok", False):
        message = str(response.get("message", "") or "AI 专项引擎没有返回成功状态。")
        raise PipelineInputError(f"{message} 日志：{log_path}")
    result_payload = response.get("result", {})
    if not isinstance(result_payload, dict):
        raise PipelineInputError(f"AI 专项引擎返回格式错误，日志：{log_path}")
    result_payload["aiRequestPath"] = str(request_path)
    result_payload["aiResponsePath"] = str(response_path)
    result_payload["aiLogPath"] = str(log_path)
    return result_payload

