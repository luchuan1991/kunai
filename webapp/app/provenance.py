"""分析可追溯复现（provenance）与数据流图。

每次 ``run_analysis`` 成功后固化一份去标识化快照到
``var/analysis/<run_id>/provenance.json``（schema ``kunai.analysis.provenance.v1``）：

- **数据指纹**：``sha256(列名 + 列类型 + shape + 文件 sha256)``，单向、不可逆，
  只存列名/shape/哈希，**绝不存原始单元格值或文件字节**（对齐 CLINICAL_PLATFORM 去标识化）；
- **产物校验**：为 manifest 每个产物补 SHA-256 与字节大小（可复现复核）；
- **运行时**：Python 版本 + 关键库版本（best-effort ``importlib.metadata``）。

复用先例：``medradiomics/pipeline/core/precomputed_provenance.py`` 的分块 SHA-256 与
「指纹绑定资产」思想，但独立轻量实现，不 import 其影像侧专用依赖。
"""

from __future__ import annotations

import hashlib
import importlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from .analysis_registry import ADAPTERS, get_task
from .config import PROVENANCE_FILENAME, PROVENANCE_SCHEMA

# 运行时想记录版本的库（best-effort，缺了不报错）。
_LIBS_TO_RECORD = ["pandas", "numpy", "scipy", "scikit-learn", "xgboost",
                   "lightgbm", "matplotlib", "statsmodels", "lifelines"]


def sha256_file(path: str | Path) -> str:
    """分块 SHA-256（复用 precomputed_provenance 的分块模式，独立实现）。"""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def data_fingerprint(path: str | Path, df: pd.DataFrame) -> str:
    """计算去标识化数据指纹：sha256(列名 + 列类型 + shape + 文件 sha256)。"""
    file_sha256 = sha256_file(path)
    payload = {
        "columns": [str(c) for c in df.columns],
        "dtypes": [str(df[c].dtype) for c in df.columns],
        "shape": [int(len(df)), int(len(df.columns))],
        "file_sha256": file_sha256,
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _lib_versions() -> dict[str, str]:
    """采集关键库版本（best-effort，importlib.metadata 读不到则跳过）。"""
    versions: dict[str, str] = {}
    for dist in _LIBS_TO_RECORD:
        try:
            versions[dist] = importlib.metadata.version(dist)
        except Exception:  # noqa: BLE001
            continue
    return versions


def _artifact_hashes(out_dir: Path, artifacts: list[dict]) -> list[dict[str, Any]]:
    """为 manifest 产物补 sha256 与 size（文件不存在则留空）。"""
    enriched: list[dict[str, Any]] = []
    for a in artifacts:
        name = str(a.get("name", ""))
        p = out_dir / name
        digest, size = "", int(a.get("size") or 0)
        if name and p.is_file():
            try:
                digest = sha256_file(p)
                size = p.stat().st_size
            except OSError:  # noqa: BLE001
                pass
        enriched.append({"name": name, "kind": a.get("kind", ""),
                         "sha256": digest, "size": size})
    return enriched


def build_provenance(spec: dict[str, Any], manifest: dict[str, Any],
                     df: Optional[pd.DataFrame] = None) -> dict[str, Any]:
    """由 spec + manifest（+ 可选 df）构建 provenance 快照 dict（纯函数，不落盘）。"""
    task_id = str(spec.get("task_id") or "")
    task = get_task(task_id) or {}
    task_label = str(task.get("label") or task_id)
    adapter = ADAPTERS.get(task_id, "")

    input_path = Path(str(spec.get("input_path") or ""))
    out_dir = Path(str(spec.get("out_dir") or ""))
    actor = str(spec.get("actor") or "local")

    filename = input_path.name
    file_id = input_path.stem
    file_sha256 = ""
    fingerprint = ""
    rows = 0
    columns: list[str] = []

    try:
        if input_path.is_file():
            file_sha256 = sha256_file(input_path)
        if df is None and input_path.is_file():
            df = _load_df_for_provenance(input_path)
        if df is not None:
            rows = int(len(df))
            columns = [str(c) for c in df.columns]
            fingerprint = data_fingerprint(input_path, df)
        elif file_sha256:
            # 无 df 时退化为「列名/shape 未知，仅绑定文件哈希」
            fingerprint = hashlib.sha256(
                json.dumps({"file_sha256": file_sha256}, sort_keys=True).encode("utf-8")
            ).hexdigest()
    except Exception:  # noqa: BLE001 - 指纹计算失败不阻断分析结果返回
        fingerprint = ""

    return {
        "schema": PROVENANCE_SCHEMA,
        "run_id": out_dir.name,
        "task_id": task_id,
        "task_label": task_label,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "actor": actor,
        "input": {
            "file_id": file_id,
            "filename": filename,
            "sha256": file_sha256,
            "rows": rows,
            "columns": columns,
            "fingerprint": fingerprint,
        },
        "method": {"adapter": adapter, "params": dict(spec.get("params") or {})},
        "runtime": {
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "libs": _lib_versions(),
        },
        "artifacts": _artifact_hashes(out_dir, manifest.get("artifacts") or []),
        "status": manifest.get("status", "completed"),
    }


def write_provenance(provenance: dict[str, Any], out_dir: str | Path) -> Path:
    """把 provenance 快照写入 ``<out_dir>/provenance.json``，返回写入路径。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / PROVENANCE_FILENAME
    path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_provenance(run_id: str) -> Optional[dict[str, Any]]:
    """读取某次运行的 provenance 快照（不存在/损坏返回 None）。"""
    from .analysis_artifacts import _safe_run_dir  # 局部 import 避免循环

    try:
        out_dir = _safe_run_dir(run_id)
    except ValueError:
        return None
    path = out_dir / PROVENANCE_FILENAME
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def build_flow_graph(provenance: dict[str, Any]) -> dict[str, Any]:
    """由 provenance 构建「输入 → 任务/方法 → 参数 → 产物」数据流图（nodes/links）。

    参照 ``app/knowledge.py::_build_graph`` 的 add_node/add_link 模式；节点按 kind 配色，
    产物节点携带下载 url（前端点击跳转）。
    """
    nodes: list[dict[str, Any]] = []
    links: list[dict[str, str]] = []
    node_ids: set[str] = set()

    def add_node(nid: str, name: str, category: str, extra: Optional[dict] = None) -> None:
        if nid in node_ids:
            return
        node_ids.add(nid)
        node = {"id": nid, "name": name, "category": category}
        if extra:
            node.update(extra)
        nodes.append(node)

    def add_link(source: str, target: str) -> None:
        links.append({"source": source, "target": target})

    run_id = str(provenance.get("run_id") or "")
    inp = provenance.get("input") or {}
    method = provenance.get("method") or {}
    artifacts = provenance.get("artifacts") or []

    add_node("input", str(inp.get("filename") or "输入数据"), "input",
             {"rows": inp.get("rows", 0), "fingerprint": inp.get("fingerprint", "")})
    add_node("task", str(provenance.get("task_label") or provenance.get("task_id") or "任务"),
             "task", {"task_id": provenance.get("task_id", "")})
    add_link("input", "task")

    for key, value in (method.get("params") or {}).items():
        pid = f"param:{key}"
        add_node(pid, f"{key}={_fmt_param(value)}", "param")
        add_link("task", pid)

    for a in artifacts:
        name = str(a.get("name", ""))
        aid = f"artifact:{name}"
        url = f"/api/workbench/artifact/{run_id}/{name}" if run_id and name else None
        add_node(aid, name, "artifact", {"kind": a.get("kind", ""), "url": url})
        add_link("task", aid)

    return {"nodes": nodes, "links": links}


def _fmt_param(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return "[" + "、".join(str(v) for v in value) + "]"
    return str(value)


def _load_df_for_provenance(path: Path) -> pd.DataFrame:
    """读上传表（csv/xlsx），编码容错。"""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(path)
    raise ValueError(f"不支持的文件类型: {suffix}")
