"""方案工作台：多方案并列管理、参数网格队列、指标汇总、论文生成。

为什么单独一层
--------------
``solutions/`` 里 19 个方案各自是独立工程（config.yaml + main.py + train.py），
它们回答「一个研究怎么做」；工作台回答另一组问题：

* 现在有哪些方案、各自的配置与备注是什么（注册表）；
* 一个方案要扫多少组参数、每组跑到哪一步（网格 + 队列）；
* 跨参数组合/跨模型怎么合并指标、选哪个当主模型（汇总）；
* 结果怎么变成可编辑的论文草稿（出稿）。

状态一律写 ``_data/solutions/``，**不改原方案目录** —— 原目录是模板，改坏了下一次
同步就丢。这一点与 ``tools/sync_to_kunai.py`` 的单向同步约定一致。
"""
from __future__ import annotations

import csv
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOLUTIONS = ROOT / "solutions"
# 状态目录默认在仓库内 _data/solutions。部署到只读代码目录时（例如 systemd 下
# 仓库属 root、运行用户无写权限），用 KUNAI_SOLUTIONS_STATE 指到数据盘，
# 否则 workspace.list_projects() 一进来就 PermissionError，整个「研究路径」页 500。
STATE = Path(os.environ.get("KUNAI_SOLUTIONS_STATE") or ROOT / "_data" / "solutions")
EXAMPLE_FILE = "示例结果.json"
EXAMPLE_DRAFT = "示例初稿.md"


def _projects_root() -> Path:
    """新建方案落盘目录，必须在可写数据区。

    ``solutions/`` 随代码分发（服务器上是 root 所有、服务以 kunai 运行），
    往里面建目录会 PermissionError；状态目录 ``STATE`` 一定可写。
    每次调用时再拼路径，测试替换 ``workspace.STATE`` 后立即生效。
    """
    return STATE / "projects"


def _project_roots() -> list[Path]:
    """方案查找顺序：新建方案目录在前，随包模板在后，同名时新建方案优先。"""
    roots: list[Path] = []
    for root in (_projects_root(), SOLUTIONS):
        resolved = root.resolve()
        if resolved not in roots:
            roots.append(resolved)
    return roots
_registry_lock = threading.Lock()
_output_lock = threading.Lock()

#: 允许在界面上扫网格的参数（其余按方案原配置固定，避免把路径也扫进去）
TUNABLE = {
    "batch_size": {"label": "批大小", "type": "int"},
    "epochs": {"label": "训练轮数", "type": "int"},
    "lr": {"label": "学习率", "type": "float"},
    "weight_decay": {"label": "权重衰减", "type": "float"},
    "seed": {"label": "随机种子", "type": "int"},
    "mrmr_sel_feature_num": {"label": "mRMR 特征数", "type": "int"},
    "mask_id": {"label": "ROI 标签", "type": "int"},
    "use_smote": {"label": "SMOTE 采样", "type": "bool"},
    "n_folds": {"label": "交叉验证折数", "type": "int"},
    "val_ratio": {"label": "验证集比例", "type": "float"},
    "deep": {"label": "深度学习", "type": "tag"},   # 方案层面开关，不参与笛卡尔积
}


# ---------------------------------------------------------------------------
# 方案注册表
# ---------------------------------------------------------------------------
def _state_file() -> Path:
    STATE.mkdir(parents=True, exist_ok=True)
    return STATE / "registry.json"


def _load_registry() -> dict:
    f = _state_file()
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _write_json(path: Path, data: dict) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        pending = Path(tmp.name)
    try:
        pending.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=1),
                           encoding="utf-8")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def _save_registry(reg: dict) -> None:
    _write_json(_state_file(), reg)


def _read_yaml(path: Path) -> dict:
    try:
        import yaml

        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def _project_dir(pid: str) -> Path:
    """方案 ID 只允许字母数字与 . _ -，防止路径穿越。"""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", pid):
        raise ValueError(f"非法方案 ID：{pid}")
    for root in _project_roots():
        p = (root / pid).resolve()
        if not p.is_relative_to(root):
            raise ValueError("路径越界")
        if p.is_dir():
            return p
    # 不存在时返回新建方案目录下的路径，调用方据 is_dir() 判断并报 KeyError。
    return (_projects_root() / pid).resolve()


def list_projects() -> list[dict]:
    """扫描新建方案目录与随包 solutions/，合并注册表里的备注与运行统计。"""
    reg = _load_registry()
    out = []
    seen: set[str] = set()
    for root in _project_roots():
        if not root.exists():
            continue
        for d in sorted(root.iterdir()):
            if not d.is_dir() or d.name.startswith(("_", ".")) or d.name in seen:
                continue
            seen.add(d.name)
            cfg_path = d / "config.yaml"
            cfg = _read_yaml(cfg_path) if cfg_path.exists() else {}
            meta = reg.get(d.name, {})
            runs = _run_records(d.name)
            out.append({
                "id": d.name,
                "name": meta.get("name") or d.name.split(".", 1)[-1].replace("-", " "),
                "note": meta.get("note", ""),
                "path": str(d),
                "created": meta.get("created") or time.strftime(
                    "%Y-%m-%d %H:%M:%S", time.localtime(d.stat().st_ctime)),
                "task": cfg.get("task_column") or cfg.get("label_col") or "",
                "modes": _modes(d),
                "has_example": (d / EXAMPLE_FILE).is_file(),
                "tunable": _tunable_params(cfg),
                "n_runs": len(runs),
                "n_done": sum(1 for r in runs if r.get("status") == "done"),
                "last_run": runs[-1]["id"] if runs else "",
            })
    return out


def _modes(p: Path) -> list[str]:
    """从 main.py 的 --mode choices 里读出可用阶段，不写死。"""
    main = p / "main.py"
    if not main.exists():
        return []
    try:
        txt = main.read_text(encoding="utf-8", errors="ignore")[:4000]
        m = re.search(r"--mode[^)]*choices=\[([^\]]+)\]", txt)
        if m:
            return re.findall(r"['\"](\w+)['\"]", m.group(1))
    except OSError:
        pass
    return ["data", "train", "eval"]


def _tunable_params(cfg: dict) -> list[dict]:
    """列出该方案实际存在、且在白名单里的可调参数。"""
    items = []
    for key, meta in TUNABLE.items():
        if key == "deep":
            continue
        if key in cfg:
            items.append({"key": key, "label": meta["label"], "type": meta["type"],
                          "default": cfg[key]})
    # 常见但不在 config 里的参数也给出来（方案代码可能读命令行）
    for key in ("batch_size", "epochs", "lr", "seed"):
        if key in cfg:
            continue
        items.append({"key": key, "label": TUNABLE[key]["label"],
                      "type": TUNABLE[key]["type"], "default": None})
    return items


def _read_example(pid: str) -> dict | None:
    path = _project_dir(pid) / EXAMPLE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and data.get("id") == pid.rpartition("_")[0]:
        return data
    return None


def _publish_files(staged: Path, names: list[str]) -> None:
    """在同一目录内替换整批输出，任一文件被占用时恢复已发布的文件。"""
    previous = staged / "previous"
    previous.mkdir()
    changed = []
    try:
        for name in names:
            target = staged.parent / name
            if target.exists():
                shutil.copyfile(target, previous / name)
            if (staged / name).exists():
                (staged / name).replace(target)
            else:
                target.unlink(missing_ok=True)
            changed.append(name)
    except OSError:
        for name in reversed(changed):
            target = staged.parent / name
            if (previous / name).exists():
                (previous / name).replace(target)
            else:
                target.unlink(missing_ok=True)
        raise


def save_example(pid: str, example: dict, *, draft: str | None = None) -> None:
    """只更新模板方案的本地演示结果，目录评估和队列统计各自独立。"""
    if not example.get("id") or example["id"] != pid.rpartition("_")[0]:
        raise ValueError("示例与方案模板不匹配")
    project = _project_dir(pid)
    if not project.is_dir():
        raise KeyError(f"没有方案 {pid}")
    with _output_lock:
        if draft is None:
            _write_json(project / EXAMPLE_FILE, example)
            return
        with tempfile.TemporaryDirectory(dir=project) as temp:
            staged = Path(temp)
            (staged / EXAMPLE_FILE).write_text(
                json.dumps(example, ensure_ascii=False, allow_nan=False, indent=1), encoding="utf-8")
            (staged / EXAMPLE_DRAFT).write_bytes(draft.encode("utf-8"))
            # 初稿可在本地编辑，保留替换前的版本。
            existing = project / EXAMPLE_DRAFT
            if existing.is_file() and existing.read_bytes() != (staged / EXAMPLE_DRAFT).read_bytes():
                history = STATE / pid / "drafts"
                history.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(existing, history / f"{time.time_ns()}.md")
            _publish_files(staged, [EXAMPLE_DRAFT, EXAMPLE_FILE])


def get_project(pid: str) -> dict:
    for p in list_projects():
        if p["id"] == pid:
            p["config"] = _read_yaml(_project_dir(pid) / "config.yaml")
            p["example"] = _read_example(pid) if p["has_example"] else None
            return p
    raise KeyError(f"没有方案 {pid}")


def _check_files(files: dict | None) -> list[tuple[str, str]]:
    """先校验文件名，再动磁盘：名字不合法时不该留下半个方案目录。"""
    out: list[tuple[str, str]] = []
    if not files:
        return out
    for raw_name, content in dict(files).items():
        name = str(raw_name or "").strip()
        if not name.endswith(".md") or "/" in name or "\\" in name or name.startswith("."):
            raise ValueError(f"只允许写入 .md 说明文件，且不能带路径：{raw_name}")
        if not isinstance(content, str):
            raise ValueError(f"文件内容必须是字符串：{name}")
        out.append((name, content))
    return out


def _write_text_files(dst, files: dict | None) -> list[str]:
    """把方案说明之类的文本文件写进方案目录。

    只接受「.md 结尾 + 不含路径分隔符」的文件名：这是本地单人环境，
    但也没必要为省两行代码留一个可以往上写文件的口子。
    """
    if not files:
        return []
    written = []
    for raw_name, content in dict(files).items():
        name = str(raw_name or "").strip()
        if not name.endswith(".md") or "/" in name or "\\" in name or name.startswith("."):
            raise ValueError(f"只允许写入 .md 说明文件，且不能带路径：{raw_name}")
        if not isinstance(content, str):
            raise ValueError(f"文件内容必须是字符串：{name}")
        (dst / name).write_text(content, encoding="utf-8")
        written.append(name)
    return written


def create_project(name: str, template: str | None = None, note: str = "",
                   files: dict | None = None, example: dict | None = None) -> dict:
    """新建方案：复制模板目录到 solutions/<新 id>，并登记备注。

    复制而不是软链：方案里会有缓存与结果文件，软链会让两个方案互相污染。
    ``files`` 用来把「方案说明.md」这类文本文档一起写进去（模板创建的方案
    光有目录、没有阶段说明，等于把文档丢了）。
    """
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise ValueError("方案名只能用字母、数字、点、下划线、短横线")
    _check_files(files)                      # 名字先过校验，再创建目录
    dst = _projects_root() / name
    if dst.exists() or (SOLUTIONS / name).exists():
        raise FileExistsError(f"方案已存在：{name}")
    if template:
        src = _project_dir(template)
        if not src.is_dir():
            raise KeyError(f"没有模板 {template}")
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "runs", "_outputs", "outputs", EXAMPLE_FILE, EXAMPLE_DRAFT))
    else:
        dst.mkdir(parents=True)
    try:
        if not template:
            (dst / "config.yaml").write_text(
                "task_column: label\ndataset_column: group\nmask_id: 1\n", encoding="utf-8")
        written = _write_text_files(dst, files)
        if example is not None:
            save_example(name, example)
        with _registry_lock:
            reg = _load_registry()
            reg[name] = {"name": name, "note": note, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                         "template": template or "", "docs": written}
            _save_registry(reg)
    except Exception:
        shutil.rmtree(dst)
        raise
    return get_project(name)


def update_project(pid: str, note: str | None = None, name: str | None = None,
                   config: dict | None = None) -> dict:
    if config:
        import yaml

        cfg_path = _project_dir(pid) / "config.yaml"
        cur = _read_yaml(cfg_path) if cfg_path.exists() else {}
        cur.update({k: v for k, v in config.items() if k in TUNABLE or k in cur})
        cfg_path.write_text(yaml.safe_dump(cur, allow_unicode=True, sort_keys=False),
                            encoding="utf-8")
    with _registry_lock:
        reg = _load_registry()
        item = reg.setdefault(pid, {})
        if note is not None:
            item["note"] = note
        if name is not None:
            item["name"] = name
        _save_registry(reg)
    return get_project(pid)


# ---------------------------------------------------------------------------
# 参数网格
# ---------------------------------------------------------------------------
def expand_grid(space: dict[str, list], max_combos: int = 200) -> list[dict]:
    """把 {key: [v1, v2]} 展开成组合列表；单值也会变成一维。"""
    keys = [k for k in space if k in TUNABLE]
    if not keys:
        return [{}]
    vals = []
    for k in keys:
        v = space[k]
        vals.append(v if isinstance(v, (list, tuple)) else [v])
    combos = []
    for prod in itertools.product(*vals):
        combos.append(dict(zip(keys, prod)))
        if len(combos) >= max_combos:
            break
    return combos


def grid_preview(pid: str, space: dict[str, list]) -> dict:
    proj = get_project(pid)
    combos = expand_grid(space)
    return {"project": pid, "n_combos": len(combos),
            "combos": combos[:100],
            "truncated": len(combos) > 100,
            "params": proj["tunable"]}


# ---------------------------------------------------------------------------
# 队列执行
# ---------------------------------------------------------------------------
def _run_dir(pid: str, run_id: str) -> Path:
    d = STATE / pid / "runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _run_records(pid: str) -> list[dict]:
    root = STATE / pid / "runs"
    if not root.exists():
        return []
    out = []
    for d in sorted(root.iterdir()):
        f = d / "run.json"
        if f.exists():
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                continue
    return out


def _write_run(pid: str, rec: dict) -> None:
    _run_dir(pid, rec["id"]).joinpath("run.json").write_text(
        json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")


def start_queue(pid: str, space: dict[str, list], mode: str = "train",
                python: str | None = None) -> dict:
    """把参数网格变成队列：每个组合一次运行，串行执行（GPU 上并行只会互相抢显存）。

    立刻返回队列描述，执行在后台线程；进度通过 ``run.json`` 的 status 字段暴露。
    """

    proj = get_project(pid)
    combos = expand_grid(space)
    if not combos:
        raise ValueError("参数网格为空")

    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{mode}"
    rec = {"id": run_id, "project": pid, "mode": mode, "status": "running",
           "started": time.time(), "finished": None,
           "n_total": len(combos), "n_done": 0, "n_fail": 0,
           "combos": [{"i": i, "params": c, "status": "pending", "sec": 0,
                       "error": "", "log": ""} for i, c in enumerate(combos)]}
    _write_run(pid, rec)

    exe = python or sys.executable
    workdir = _project_dir(pid)

    def _worker() -> None:
        for item in rec["combos"]:
            item["status"] = "running"
            _write_run(pid, rec)
            t0 = time.time()
            log_path = _run_dir(pid, run_id) / f"combo{item['i']}.log"
            try:
                # 用临时配置文件承载本组参数，不动原 config.yaml
                import yaml

                cfg_path = workdir / "config.yaml"
                cfg = _read_yaml(cfg_path) if cfg_path.exists() else {}
                cfg.update({k: v for k, v in item["params"].items() if k in TUNABLE})
                tmp = _run_dir(pid, run_id) / f"combo{item['i']}_config.yaml"
                tmp.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False),
                               encoding="utf-8")
                cmd = [exe, "main.py", "--mode", mode, "--config", str(tmp)]
                proc = subprocess.run(cmd, cwd=str(workdir), capture_output=True,
                                      text=True, timeout=3600, encoding="utf-8",
                                      errors="replace")
                log = (proc.stdout or "") + (proc.stderr or "")
                log_path.write_text(log, encoding="utf-8")
                if proc.returncode == 0:
                    item["status"] = "done"
                    rec["n_done"] += 1
                else:
                    item["status"] = "fail"
                    rec["n_fail"] += 1
                    item["error"] = log.strip().splitlines()[-1][:300] if log.strip() else \
                        f"退出码 {proc.returncode}"
            except subprocess.TimeoutExpired:
                item["status"] = "fail"
                rec["n_fail"] += 1
                item["error"] = "超时（>1 小时）"
            except Exception as exc:  # noqa: BLE001
                item["status"] = "fail"
                rec["n_fail"] += 1
                item["error"] = f"{type(exc).__name__}: {exc}"[:300]
            item["sec"] = round(time.time() - t0, 1)
            _write_run(pid, rec)
        rec["status"] = "done" if rec["n_fail"] == 0 else "partial"
        rec["finished"] = time.time()
        _write_run(pid, rec)

    threading.Thread(target=_worker, daemon=True).start()
    return {"run": rec, "project": proj["id"], "workdir": str(workdir)}


def queue_status(pid: str, run_id: str, tail: int = 40) -> dict:
    rec = next((r for r in _run_records(pid) if r["id"] == run_id), None)
    if rec is None:
        raise KeyError(f"没有运行 {run_id}")
    # 附带最近一次组合的日志尾部，前端「运行输出」直接显示
    last_log = ""
    for item in reversed(rec["combos"]):
        if item["status"] in ("done", "fail"):
            f = _run_dir(pid, run_id) / f"combo{item['i']}.log"
            if f.exists():
                last_log = "\n".join(f.read_text(encoding="utf-8",
                                                 errors="replace").splitlines()[-tail:])
            break
    return {"run": rec, "log_tail": last_log,
            "progress": round(rec["n_done"] / max(rec["n_total"], 1) * 100, 1)}


# ---------------------------------------------------------------------------
# 指标汇总
# ---------------------------------------------------------------------------
def collect_metrics(pid: str) -> pd.DataFrame:
    """扫方案目录与运行记录里的指标文件，合并成一张表。

    方案自己的 eval 会写 ``metrics.json`` / ``*_metrics.csv``；工作台的队列运行
    也可能产出指标。两处都扫，缺哪边都不会让汇总表变空。
    """
    proj = _project_dir(pid)
    rows = []

    for f in proj.rglob("metrics.json"):
        try:
            blob = json.loads(f.read_text(encoding="utf-8"))
            met = blob.get("metrics", blob) if isinstance(blob, dict) else {}
            row = {"来源": str(f.relative_to(proj)), "类型": "metrics.json"}
            row.update({k: v for k, v in met.items()
                        if isinstance(v, (int, float, str))})
            rows.append(row)
        except (json.JSONDecodeError, OSError):
            continue

    for f in proj.rglob("*metrics*.csv"):
        try:
            df = pd.read_csv(f)
            if df.empty:
                continue
            num = df.select_dtypes("number")
            row = {"来源": str(f.relative_to(proj)), "类型": "csv"}
            for c in num.columns:
                row[f"{c}_mean"] = round(float(num[c].mean()), 4)
                row[f"{c}_max"] = round(float(num[c].max()), 4)
            rows.append(row)
        except (pd.errors.ParserError, OSError):
            continue

    for rec in _run_records(pid):
        if rec["id"].endswith("-split"):
            continue
        for item in rec["combos"]:
            if item["status"] != "done":
                continue
            row = {"来源": f"{rec['id']}/combo{item['i']}", "类型": "queue",
                   "参数": json.dumps(item["params"], ensure_ascii=False),
                   "耗时秒": item["sec"]}
            rows.append(row)

    out = pd.DataFrame(rows)
    if not out.empty and "AUC" in out.columns:
        out = out.sort_values("AUC", ascending=False)
    return out


def summarize(pid: str) -> dict:
    df = collect_metrics(pid)
    best = {}
    if not df.empty:
        for col in ("AUC", "auc", "C_index", "c_index", "F1", "f1"):
            if col in df.columns:
                i = df[col].idxmax()
                best = {"指标": col, "值": float(df.loc[i, col]),
                        "来源": df.loc[i, "来源"]}
                break
    preview = df.head(200).astype(object)
    return {"project": pid, "n_rows": len(df), "example": _read_example(pid),
            "columns": list(df.columns), "best": best,
            "table": preview.where(preview.notna(), None).to_dict("records")}


# ---------------------------------------------------------------------------
# 数据分发：Label CSV 划分
# ---------------------------------------------------------------------------
def _previous_partition(out: Path, group: str) -> bool:
    """只清理与上次总表完全相符的分表，保留同名的独立数据。"""
    part = out / f"{group}.csv"
    combined = out / "labels_split.csv"
    if not part.is_file() or not combined.is_file():
        return False
    try:
        with combined.open(encoding="utf-8-sig", newline="") as src, \
                part.open(encoding="utf-8-sig", newline="") as subset:
            all_rows = csv.DictReader(src)
            rows = csv.DictReader(subset)
            if not all_rows.fieldnames or all_rows.fieldnames != rows.fieldnames:
                return False
            for row in all_rows:
                if row.get("split") == group and next(rows, None) != row:
                    return False
            return next(rows, None) is None
    except (UnicodeError, csv.Error):
        return False


def split_labels(pid: str, label_csv: str, out_dir: str, val_ratio: float = 0.2,
                 test_ratio: float = 0.0, center_col: str = "", seed: int = 42,
                 id_col: str = "ID", label_col: str = "label") -> dict:
    """按比例划分并写回方案目录，供 train 阶段读取。

    与 ``tools/imaging/generate.py:split_dataset`` 同一套规则（多中心分中心划分），
    这里额外把划分结果登记到 run 记录，界面上能追溯到「这份划分是谁生成的」。
    """
    started = time.time()
    if not (0 <= val_ratio < 1 and 0 <= test_ratio < 1 and val_ratio + test_ratio < 1):
        raise ValueError("验证集与测试集比例需为非负数，且总和小于 1")
    src = Path(label_csv)
    if not src.is_file():
        raise FileNotFoundError(f"找不到 {label_csv}")
    df = pd.read_csv(src, dtype={id_col: str})
    if df.empty:
        raise ValueError("输入表没有可划分的记录")
    for col in (id_col, label_col, *([center_col] if center_col else [])):
        if col not in df.columns:
            raise KeyError(f"{label_csv} 缺少列 {col}；实际列 {list(df.columns)[:10]}")
        if df[col].isna().any():
            raise ValueError(f"{col} 列存在空值，请补齐后再划分")

    out = Path(out_dir)
    if src.resolve().parent == out.resolve() and src.name.lower() in {
            "train.csv", "val.csv", "test.csv", "labels_split.csv"}:
        raise ValueError("输出文件与输入表重名，请更换输出目录")
    import numpy as np

    rng = np.random.default_rng(int(seed))
    split = pd.Series(index=df.index, dtype=object)

    def _assign(idx) -> None:
        idx = np.array(idx)
        rng.shuffle(idx)
        n = len(idx)
        n_va = min(round(n * val_ratio), n - 1)
        n_te = min(round(n * test_ratio), n - 1 - n_va)
        n_tr = n - n_va - n_te
        split.iloc[np.isin(df.index, idx[:n_tr])] = "train"
        split.iloc[np.isin(df.index, idx[n_tr:n_tr + n_va])] = "val"
        split.iloc[np.isin(df.index, idx[n_tr + n_va:])] = "test"

    if center_col:
        groups = df.groupby([df[center_col].astype(str), df[label_col].astype(str)])
        for _, g in groups:
            _assign(g.index)
    else:
        for _, g in df.groupby(df[label_col].astype(str)):
            _assign(g.index)

    res = df.copy()
    res["split"] = split.fillna("train").values
    dst = out / "labels_split.csv"
    counts = res["split"].value_counts().to_dict()
    if (val_ratio and not counts.get("val")) or (test_ratio and not counts.get("test")):
        raise ValueError("分层后的样本量不足，请调整划分比例或减少分层")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        staged = Path(temp)
        res.to_csv(staged / dst.name, index=False, encoding="utf-8-sig")
        names = []
        for group in counts:
            filename = f"{group}.csv"
            names.append(filename)
            res.loc[res["split"] == group].to_csv(staged / filename, index=False, encoding="utf-8-sig")
        with _output_lock:
            for group in ("val", "test"):
                if group not in counts and _previous_partition(out, group):
                    names.append(f"{group}.csv")
            _publish_files(staged, [*names, dst.name])

    rec = {"id": f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns()}-split", "project": pid,
           "mode": "data", "status": "done", "started": started,
           "finished": time.time(), "n_total": 1, "n_done": 1, "n_fail": 0,
           "combos": [{"i": 0, "params": {"val_ratio": val_ratio,
                                          "test_ratio": test_ratio},
                       "status": "done", "sec": 0, "error": "",
                       "log": f"train/val/test = {counts}"}]}
    _write_run(pid, rec)
    return {"out": str(dst), "counts": counts, "n": len(res)}


# ---------------------------------------------------------------------------
# 论文生成
# ---------------------------------------------------------------------------
def generate_paper(pid: str, out_dir: str | None = None, title: str = "",
                   template: str = "", decimals: int = 3) -> dict:
    """调用工具层的 gen_paper，把方案目录的配置、表、图拼成 Paper.md。"""
    from ..tools.imaging.misc import gen_paper

    proj = _project_dir(pid)
    out = Path(out_dir) if out_dir else (proj / "paper")
    res = gen_paper(project_dir=str(proj), output_dir=str(out), title=title or pid,
                    journal=template)
    path = out / "Paper.md"
    return {"path": str(path), "exists": path.exists(),
            "metrics": res.metrics, "decimals": decimals}
