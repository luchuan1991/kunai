"""G1–G13 运行服务：任务生命周期、日志流、产物定位。

设计约束（与 webapp 现有 analysis 服务一致）
------------------------------------------
* **子进程执行**：训练可能在另一个解释器（带 torch/torch_npu）里跑，父进程只做调度；
* **不传可执行路径**：前端只能传 ``gap`` 与 ``params``，命令与解释器都在本模块决定；
* **产物按 run 目录白名单读**：只允许读 run_dir 下的 gif/png/svg/pdf/csv/json/md，
  杜绝 ``../`` 穿越；
* **重启可恢复**：每个任务落 ``var/gap_jobs/<job_id>/job.json``，服务重启后历史还在。

本模块只依赖标准库，方便被 FastAPI 路由与独立小服务同时复用。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from secrets import token_hex

WEBAPP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = WEBAPP_DIR.parent
JOBS_DIR = WEBAPP_DIR / "var" / "gap_jobs"
LOG_CHARS = 4000          # 单个任务内存里保留的最大日志字符数
# 产物下载白名单：三线表导出 docx/html、表格导出 xlsx 都要能拿走，
# 路径已限制在 run 目录内（resolve_file 里校验），这里只挡可执行文件
ALLOWED_SUFFIX = {".gif", ".png", ".svg", ".pdf", ".csv", ".json", ".md", ".txt",
                  ".docx", ".doc", ".html", ".htm", ".xlsx", ".xls"}

ENV_CACHE_FILE = JOBS_DIR.parent / "gap_env.json"
ENV_TTL = 600             # 环境探测缓存 10 分钟：每次启动都探 5 个子进程太慢

_LOCK = threading.RLock()
_JOBS: dict[str, dict] = {}
_ENV_CACHE: dict | None = None
_PROCS: dict[str, subprocess.Popen] = {}


# ---------------------------------------------------------------------------
# 解释器与环境
# ---------------------------------------------------------------------------
def gap_python() -> tuple[str, str]:
    """返回 (解释器路径, 来源说明)。优先有 torch 的虚拟环境。

    候选按「离用户安装脚本最近」排序：``scripts/setup_env.bat`` 建的是
    ``webapp/.venv``，而 NPU 机器上历史约定是项目根的 ``.venv_pnp``，
    两种都要认，否则本地装了 torch 也会被当成没装（子进程用错解释器）。
    """
    env = os.getenv("KUNAI_GAP_PYTHON") or os.getenv("KUNAI_PYTHON_EXECUTABLE")
    if env and Path(env).exists():
        return env, "环境变量 KUNAI_GAP_PYTHON / KUNAI_PYTHON_EXECUTABLE"
    candidates = (
        (REPO_ROOT / ".venv_pnp" / "Scripts" / "python.exe", ".venv_pnp/Scripts/python.exe"),
        (REPO_ROOT / ".venv_pnp" / "bin" / "python", ".venv_pnp/bin/python"),
        (WEBAPP_DIR / ".venv" / "Scripts" / "python.exe", "webapp/.venv/Scripts/python.exe"),
        (WEBAPP_DIR / ".venv" / "bin" / "python", "webapp/.venv/bin/python"),
        (REPO_ROOT / ".venv" / "Scripts" / "python.exe", ".venv/Scripts/python.exe"),
        (REPO_ROOT / ".venv" / "bin" / "python", ".venv/bin/python"),
    )
    for p, rel in candidates:
        if p.exists():
            return str(p), f"自动发现 {rel}"
    return sys.executable, "当前解释器（未发现 .venv，缺 torch 时请跑 scripts/setup_env.bat）"


def _probe(python: str, code: str, timeout: int = 25) -> str:
    try:
        out = subprocess.run([python, "-c", code], cwd=str(REPO_ROOT), capture_output=True,
                             text=True, timeout=timeout, encoding="utf-8", errors="replace")
        # 非零退出（典型是 ModuleNotFoundError）时 stdout 为空，旧写法会把整段
        # traceback 当成「版本号」返回，前端顶栏就把堆栈原样显示出来。
        # 失败时只返回最后一行错误摘要，并带上统一前缀，调用方据此判定为「未装」。
        if out.returncode != 0:
            tail = (out.stderr or "").strip().splitlines()
            return "探测失败：" + (tail[-1] if tail else f"exit {out.returncode}")
        return (out.stdout or "").strip()
    except Exception as exc:  # 超时/解释器坏了都不该让接口 500
        return f"探测失败：{type(exc).__name__}"


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _normalize_env(info: dict) -> dict:
    """设备探测失败时不回 unknown。

    探测失败几乎都是解释器里没装 torch：这时平台只能用 CPU 跑，直接报 ``cpu``，
    另给一句 ``device_note`` 说明原因；``device_raw`` 去掉终端颜色码，便于排查。
    """
    out = dict(info)
    raw = _ANSI.sub("", str(out.get("device_raw") or "")).strip()
    out["device_raw"] = raw
    dev = str(out.get("device") or "").strip()
    if dev not in ("npu", "cuda", "cpu"):
        dev = raw if raw in ("npu", "cuda", "cpu") else "cpu"
    out["device"] = dev
    if not out.get("torch"):
        out["device_note"] = "未安装 torch，深度学习训练类工具暂不可用"
    else:
        out.pop("device_note", None)
    return out


def env_info(refresh: bool = False) -> dict:
    """解释器、torch/torch_npu、设备、数据目录——前端头部那几个徽标。

    探测要起 5 个子进程（导入 torch 就要几秒），所以结果落盘缓存 10 分钟；
    换了解释器/装了新包时，前端点「重新探测」（``?refresh=1``）即可。
    """
    global _ENV_CACHE
    if _ENV_CACHE is not None and not refresh:
        return _ENV_CACHE
    if not refresh:
        try:
            cached = json.loads(ENV_CACHE_FILE.read_text(encoding="utf-8"))
            if time.time() - cached.get("_ts", 0) < ENV_TTL:
                _ENV_CACHE = _normalize_env({k: v for k, v in cached.items() if k != "_ts"})
                return _ENV_CACHE
        except (OSError, json.JSONDecodeError):
            pass
    py, src = gap_python()
    torch_ver = _probe(py, "import torch;print(torch.__version__)", timeout=40)
    npu_ver = _probe(py, "import torch_npu;print(torch_npu.__version__)", timeout=40)
    # 设备判定交给 gap_probe.py：只导入 torch（+torch_npu）。
    # 不要在这里 import kunai_std —— 包初始化会连带导入二十个子模块，一次多花 10 秒。
    probe_code = (f"import sys;sys.path.insert(0,{str(WEBAPP_DIR)!r});"
                  "from app.gap_probe import device_kind;print(device_kind())")
    kind = _probe(py, probe_code, timeout=40)
    # 数据目录与 config._default_root 同口径，但不需要导入整个包
    data_dir = os.getenv("KUNAI_DATA_DIR") or str(
        REPO_ROOT / "_data" if os.name == "nt" else Path("/data/kunai"))
    info = {
        "python": py,
        "python_source": src,
        "torch": torch_ver if torch_ver and "探测失败" not in torch_ver else None,
        "torch_npu": npu_ver if npu_ver and "探测失败" not in npu_ver and "No module" not in npu_ver else None,
        "device": kind,
        "device_raw": kind,
        "data_dir": data_dir,
        "repo_root": str(REPO_ROOT),
        "jobs_dir": str(JOBS_DIR),
    }
    info = _normalize_env(info)
    _ENV_CACHE = info
    try:
        ENV_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        ENV_CACHE_FILE.write_text(json.dumps({**info, "_ts": time.time()}, ensure_ascii=False),
                                  encoding="utf-8")
    except OSError:
        pass
    return info


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------
def _job_dir(job_id: str) -> Path:
    return JOBS_DIR / job_id


def _save(job: dict) -> None:
    try:
        d = _job_dir(job["id"])
        d.mkdir(parents=True, exist_ok=True)
        payload = {k: v for k, v in job.items() if k != "proc"}
        (d / "job.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    except OSError:
        pass


def _append_line(job: dict, kind: str, text: str, payload: dict | None = None) -> None:
    line = {"t": time.strftime("%H:%M:%S"), "kind": kind, "text": text}
    if payload:
        line["payload"] = payload
    job["lines"].append(line)
    # 内存里只留最近 600 行：长训练的日志可能上万行，全留会把服务内存吃光。
    # 完整日志始终写 log.txt，需要全文时去读文件。
    if len(job["lines"]) > 600:
        del job["lines"][:-600]
    try:
        with open(_job_dir(job["id"]) / "log.txt", "a", encoding="utf-8") as f:
            f.write(f"[{line['t']}] {text}\n")
    except OSError:
        pass


def start_job(target: str, params: dict | None = None, kind: str = "gap",
              name: str | None = None, line: str | None = None,
              style: dict | None = None) -> dict:
    """启动一个任务。``kind="gap"`` 走 G1–G13，``kind="cap"`` 走 registry 任意能力。

    两种任务共用任务表、日志协议、产物解析与前端渲染；差别只有驱动模块与 spec 字段。
    """
    params = params or {}
    manifest = None
    if kind == "gap":
        from . import gap_catalog

        gap_id = str(target).strip().lower()
        spec = gap_catalog.find(gap_id)
        if spec is None:
            raise KeyError(f"未知缺口：{target}")
        clean = gap_catalog.coerce_params(gap_id, params)
        if "seed" not in clean:
            clean["seed"] = 42
        title = spec["title"]
        code = spec["code"]
        driver_args = ["--spec"]
        spec_payload = {"gap": gap_id, "params": clean}
        job_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{gap_id}-{token_hex(2)}"
        driver_mod = "kunai_std.gaps_driver"
    else:
        from . import cap_catalog

        cap = cap_catalog.find(target)
        if cap is None:
            raise KeyError(f"未知能力：{target}")
        clean = cap_catalog.coerce(cap, params)
        title = name or cap["desc"] or cap["name"]
        code = line or cap.get("line_cn") or cap.get("line") or ""
        job_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{cap['name']}-{token_hex(2)}"
        spec_payload = {"entry": target, "name": title, "line": cap.get("line"),
                        "params": clean,
                        "data": clean.pop("__data__", None),
                        "data2": clean.pop("__data2__", None)}
        driver_mod = "kunai_std.cap_driver"

    if style:
        spec_payload["style"] = {k: v for k, v in style.items() if v not in (None, "")}

    jd = _job_dir(job_id)
    jd.mkdir(parents=True, exist_ok=True)
    spec_payload["manifest"] = str(jd / "manifest.json")
    spec_path = jd / "spec.json"
    spec_path.write_text(json.dumps(spec_payload, ensure_ascii=False, indent=2),
                         encoding="utf-8")

    py, _ = gap_python()
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env.setdefault("MPLBACKEND", "Agg")
    cmd = [py, "-u", "-m", driver_mod, "--spec", str(spec_path)]

    job = {
        "id": job_id, "kind": kind, "target": target,
        "gap": spec_payload.get("gap", target), "code": code, "title": title,
        "params": {k: v for k, v in clean.items() if not k.startswith("__")},
        "status": "running", "created": time.time(),
        "started": time.time(), "finished": None, "elapsed": 0.0,
        "returncode": None, "lines": [], "manifest": None, "error": None,
        "run_dir": None, "cmd": " ".join(cmd), "python": py,
    }
    with _LOCK:
        _JOBS[job_id] = job
        _save(job)

    try:
        proc = subprocess.Popen(cmd, cwd=str(REPO_ROOT), env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", bufsize=1)
    except Exception as exc:
        job["status"] = "failed"
        job["error"] = f"启动失败：{exc}"
        job["finished"] = time.time()
        _save(job)
        return _snapshot(job)

    _PROCS[job_id] = proc
    _append_line(job, "meta", f"解释器：{py}")
    _append_line(job, "meta", f"命令：{' '.join(cmd)}")
    _append_line(job, "meta", f"参数：{json.dumps(clean, ensure_ascii=False)}")

    def _reader() -> None:
        assert proc.stdout is not None
        for raw in proc.stdout:
            raw = raw.rstrip("\n")
            if raw.startswith("@@LOG "):
                try:
                    payload = json.loads(raw[6:])
                except json.JSONDecodeError:
                    payload = {"msg": raw[6:]}
                _append_line(job, "log", payload.get("msg", ""), payload)
            elif raw.startswith("@@RESULT "):
                try:
                    job["manifest"] = json.loads(raw[9:])
                    job["run_dir"] = job["manifest"].get("run_dir")
                except json.JSONDecodeError as exc:
                    job["error"] = f"结果解析失败：{exc}"
                _append_line(job, "ok", "运行完成")
            elif raw.startswith("@@ERROR "):
                try:
                    payload = json.loads(raw[9:])
                except json.JSONDecodeError:
                    payload = {"error": raw[9:]}
                job["error"] = payload.get("error", "未知错误")
                for tb in payload.get("traceback", []) or []:
                    _append_line(job, "err", tb)
                _append_line(job, "err", job["error"])
            elif raw.strip():
                _append_line(job, "raw", raw)
        code = proc.wait()
        job["returncode"] = code
        job["finished"] = time.time()
        job["elapsed"] = round(job["finished"] - job["started"], 2)
        if job.get("stopped"):
            job["status"] = "stopped"
        elif code == 0 and job.get("manifest"):
            job["status"] = "succeeded"
        elif code == 0:
            job["status"] = "failed"
            job["error"] = job.get("error") or "进程正常退出但没有返回结果"
        else:
            job["status"] = "failed"
            job["error"] = job.get("error") or f"退出码 {code}"
        if job["status"] == "succeeded":
            m = job["manifest"] or {}
            job["run_dir"] = m.get("run_dir")
            for w in m.get("warnings", []) or []:
                _append_line(job, "warn", w)
        _PROCS.pop(job_id, None)
        _save(job)

    threading.Thread(target=_reader, name=f"gap-{job_id}", daemon=True).start()
    return _snapshot(job)


def stop_job(job_id: str) -> dict:
    with _LOCK:
        job = _JOBS.get(job_id)
        proc = _PROCS.get(job_id)
    if job is None:
        raise KeyError(job_id)
    if proc and proc.poll() is None:
        job["stopped"] = True
        proc.terminate()
        _append_line(job, "warn", "收到停止指令，已终止进程")
        _save(job)
    return _snapshot(job)


def _snapshot(job: dict) -> dict:
    """给前端的任务视图：日志全给（已限量），manifest 单独放。"""
    with _LOCK:
        status = job["status"]
        proc = _PROCS.get(job["id"])
        if proc is not None and proc.poll() is not None and status == "running":
            status = "finishing"
        shown = job["lines"][-400:]   # 只回最近 400 行，绝对行号由 line_offset 给出
        return {
            "id": job["id"], "gap": job["gap"], "code": job.get("code"),
            "title": job.get("title"), "params": job.get("params", {}),
            "status": status, "created": job.get("created"), "started": job.get("started"),
            "finished": job.get("finished"), "elapsed": job.get("elapsed") or (
                round(time.time() - job["started"], 1) if job["started"] else 0),
            "returncode": job.get("returncode"), "error": job.get("error"),
            "run_dir": job.get("run_dir"), "lines": shown,
            "n_lines": len(job["lines"]),
            # 服务端只回最近 400 行；前端用绝对行号对齐，否则截断后新行会重复/漏掉
            "line_offset": max(0, len(job["lines"]) - len(shown)),
            "result": job.get("manifest"), "python": job.get("python"),
        }


def get_job(job_id: str) -> dict:
    with _LOCK:
        job = _JOBS.get(job_id)
    if job is None:
        job = _load_job(job_id)
    if job is None:
        raise KeyError(job_id)
    return _snapshot(job)


def _load_job(job_id: str) -> dict | None:
    """从磁盘恢复（服务重启后历史任务仍可看）。"""
    d = _job_dir(job_id)
    f = d / "job.json"
    if not f.exists():
        return None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    data.setdefault("lines", [])
    if data.get("status") == "running":
        data["status"] = "unknown"
        data["error"] = data.get("error") or "服务重启，任务状态未知（产物仍在 run 目录）"
    with _LOCK:
        _JOBS[job_id] = data
    return data


def list_jobs(limit: int = 30, kind: str | None = None) -> list[dict]:
    """内存 + 磁盘合并，按创建时间倒序。"""
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    on_disk = sorted([p.name for p in JOBS_DIR.iterdir() if p.is_dir()], reverse=True)[:limit]
    out = []
    for jid in on_disk:
        with _LOCK:
            job = _JOBS.get(jid)
        if job is None:
            job = _load_job(jid)
        if job is None:
            continue
        if kind and job.get("kind", "gap") != kind:
            continue
        out.append({
            "id": job["id"], "kind": job.get("kind", "gap"),
            "gap": job.get("gap"), "target": job.get("target", job.get("gap")),
            "title": job.get("title"),
            "status": job.get("status"), "created": job.get("created"),
            "elapsed": job.get("elapsed") or 0, "run_dir": job.get("run_dir"),
            "metrics": (job.get("manifest") or {}).get("metrics", {}),
            "code": job.get("code"),
        })
    return out


# ---------------------------------------------------------------------------
# 产物
# ---------------------------------------------------------------------------
def resolve_file(job_id: str, rel: str) -> Path:
    job = get_job(job_id)
    run_dir = job.get("run_dir")
    result = job.get("result") or {}
    if not run_dir and result.get("run_dir"):
        run_dir = result["run_dir"]
    if not run_dir:
        raise FileNotFoundError("该任务还没有产物目录")
    base = Path(run_dir).resolve()
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise PermissionError("越界路径")
    target = (base / rel).resolve()
    if not str(target).startswith(str(base)):
        raise PermissionError("越界路径")
    if target.suffix.lower() not in ALLOWED_SUFFIX:
        raise PermissionError(f"不允许的文件类型：{target.suffix}")
    if not target.exists():
        raise FileNotFoundError(rel)
    return target


def zip_job(job_id: str) -> Path:
    job = get_job(job_id)
    run_dir = job.get("run_dir")
    if not run_dir or not Path(run_dir).exists():
        raise FileNotFoundError("该任务没有产物目录")
    target = _job_dir(job_id) / "artifacts.zip"
    if target.exists() and target.stat().st_mtime > Path(run_dir).stat().st_mtime:
        return target
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(Path(run_dir).rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(run_dir))
    return target


def cleanup(days: int = 14) -> int:
    """清理过期任务目录（只删 var/gap_jobs 下的调度元数据，不碰 runs 产物）。"""
    if not JOBS_DIR.exists():
        return 0
    cut = time.time() - days * 86400
    n = 0
    for d in JOBS_DIR.iterdir():
        if not d.is_dir():
            continue
        try:
            if d.stat().st_mtime < cut:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
        except OSError:
            pass
    return n
