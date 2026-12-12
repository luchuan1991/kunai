"""Solution library: 19 unique study designs distilled from 42 original plans (sol1–42).

What is in here
---------------
Not a copy of 421 notebook cells, but **the study design and execution path of each solution**:

* :func:`list_solutions` — 19 designs with task, modality, centres, coverage, provenance
* :func:`recipe` — how this design is executed here: which function, what input, runnable or not
* :func:`build` — turn it into an executable :class:`~.spec.SolutionSpec`
* :func:`code` — a copy-pasteable Python snippet (including steps that need tensors/GPU)

Deduplication rule
------------------
"Single-centre" vs "multi-centre" is **not** two solutions; it is the ``centers`` field of one.
At run time set ``center_col`` to switch: empty = single-centre split, a column name = hold out
one centre for external validation. All 42 original plans are covered exactly once, and
``merged_from`` keeps the provenance so nothing is lost.

Coverage is deliberately conservative:

| level | meaning | examples |
|---|---|---|
| ``full`` | pure CPU, runs end to end given data | radiomics binary/survival, tabular, text, habitat |
| ``partial`` | main path runs, some steps need torch / weights / slide labels | deep, segmentation, MIL |
| ``blocked`` | core step has no open implementation | ZkeyNet, whole-slide pathology |

Naming follows **Zkey** (ZkeyNet / ZkeyWeb), matching the plan tree in the
repository's ``solutions/`` directory. No vendor prefix is used in code.
"""
from __future__ import annotations

import inspect
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from .spec import SolutionSpec, StepSpec

DATA = Path(__file__).resolve().parent / "data" / "solutions.json"
REGISTRY = Path(__file__).resolve().parent / "data" / "registry.json"
PLANS = Path(__file__).resolve().parent / "plans"
_ORDER = {"full": 2, "partial": 1, "blocked": 0}


@dataclass
class Step:
    """One step of a recipe. ``exec=False`` means it needs arrays / GPU, not just a CSV."""

    id: str
    call: str
    what: str
    params: dict[str, Any] = field(default_factory=dict)
    needs: str = "table"
    exec: bool = True
    why_not: str = ""
    requires_center: bool = False   # 只有给了 center_col 才有意义，单中心时跳过

    def to_step_spec(self) -> StepSpec:
        return StepSpec(id=self.id, call=self.call, params=self.params, desc=self.what)


# ---------------------------------------------------------------------------
# Recipes: 11 study designs
# ---------------------------------------------------------------------------
def _baseline(task: str) -> Step:
    if task == "survival":
        return Step("baseline", "kunai_std.stats.table1", "Baseline table (overall)", {})
    return Step("baseline", "kunai_std.stats.table1", "Baseline table by outcome",
                {"by": "{outcome}"})


_RECIPES: dict[str, list[Step]] = {
    "radiomics_binary": [
        _baseline("binary"),
        Step("pipeline", "kunai_std.radiomics.run_pipeline",
             "Radiomics pipeline: extract -> select -> model -> evaluate -> report",
             {"_as_object": "kunai_std.radiomics.RadiomicsConfig", "root": "{root}",
              "clinical": "{clinical}", "outcome": "{outcome}", "task": "binary"},
             needs="images/ + masks/ folders"),
        Step("model", "kunai_std.ml.train_classifier",
             "Model on the extracted feature table (multi-centre aware)",
             {"outcome": "{outcome}", "features": "{features}"}, needs="feature table"),
        Step("nomogram", "kunai_std.stats.nomogram_ex",
             "Nomogram rebuilt on the feature table",
             {"y": "{outcome}", "xs": "{features}"}, needs="feature table"),
    ],
    "radiomics_survival": [
        _baseline("survival"),
        Step("pipeline", "kunai_std.radiomics.run_pipeline",
             "Radiomics pipeline (survival): Cox + C-index + median-split KM",
             {"_as_object": "kunai_std.radiomics.RadiomicsConfig", "root": "{root}",
              "clinical": "{clinical}", "time": "{time}", "event": "{event}",
              "task": "survival"},
             needs="images/ + masks/ + time/event columns"),
        Step("model", "kunai_std.radiomics.train_survival",
             "Survival model on the feature table (Cox + C-index)",
             {"time": "{time}", "event": "{event}", "features": "{features}"},
             needs="feature table"),
        Step("ph", "kunai_std.stats.cox_zph", "Proportional hazards assumption check",
             {"time": "{time}", "event": "{event}", "xs": "{features}"}, needs="feature table"),
        Step("stratified", "kunai_std.stats.cox_stratified",
             "Stratified Cox with centre as stratum (multi-centre external validation)",
             {"time": "{time}", "event": "{event}", "xs": "{features}",
              "strata": "{center_col}"}, needs="centre column", requires_center=True),
    ],
    "radiomics_multiclass": [
        _baseline("multiclass"),
        Step("pipeline", "kunai_std.radiomics.run_pipeline",
             "Radiomics pipeline (multiclass), reported one-vs-rest",
             {"_as_object": "kunai_std.radiomics.RadiomicsConfig", "root": "{root}",
              "clinical": "{clinical}", "outcome": "{outcome}", "task": "multiclass"},
             needs="images/ + masks/ folders"),
    ],
    "deep_binary": [
        _baseline("binary"),
        Step("dl_train", "kunai_std.dl.train_image_classifier",
             "Transfer-learning classifier (2D / 2.5D / 3D)",
             {"data_dir": "{data_dir}", "epochs": 20}, needs="class-folder images",
             exec=False, why_not="requires torch (not installed here)"),
        Step("dl_feat", "kunai_std.dl.extract_features",
             "Deep feature extraction for fusion",
             {"data_dir": "{data_dir}", "backbone": "resnet18"}, needs="class-folder images",
             exec=False, why_not="requires torch"),
        Step("model", "kunai_std.ml.train_classifier",
             "Fusion model on deep + radiomics + clinical features",
             {"outcome": "{outcome}", "features": "{features}"}, needs="fused feature table"),
        Step("explain", "kunai_std.ml.explain_model", "Permutation importance and coefficients",
             {"outcome": "{outcome}", "features": "{features}"}, needs="fused feature table"),
    ],
    "habitat": [
        _baseline("binary"),
        Step("habitat", "kunai_std.radiomics.habitat_partition",
             "Habitat partitioning inside the ROI (k-means sub-regions)", {"k": 3},
             needs="image + mask arrays", exec=False,
             why_not="needs imaging arrays, cannot run from a CSV"),
        Step("ith", "kunai_std.radiomics.ith_score",
             "Unsupervised intratumoral heterogeneity score", {"k": 3},
             needs="image + mask arrays", exec=False, why_not="same as above"),
        Step("model", "kunai_std.ml.train_classifier", "Model on habitat features + clinical",
             {"outcome": "{outcome}", "features": "{features}"}, needs="habitat feature table"),
    ],
    "segmentation": [
        Step("prepare", "kunai_std.dl.prepare_cases",
             "Check image/mask pairing, empty labels and sizes", {},
             needs="images/ + masks/ folders"),
        Step("train", "kunai_std.dl.train_segmenter", "2D U-Net training (Dice + BCE)",
             {"epochs": 20}, needs="torch", exec=False, why_not="requires torch"),
        Step("predict", "kunai_std.dl.segment_folder", "Batch delineation -> NIfTI", {},
             needs="torch + checkpoint", exec=False, why_not="requires torch"),
    ],
    "tabular": [
        _baseline("binary"),
        Step("model", "kunai_std.ml.train_classifier", "Model and evaluation",
             {"outcome": "{outcome}", "features": "{features}"}),
        Step("tune", "kunai_std.ml.grid_search", "Grid search with cross-validation",
             {"outcome": "{outcome}", "features": "{features}", "grid": {}},
             needs="parameter grid"),
        Step("explain", "kunai_std.ml.explain_model", "Interpretability",
             {"outcome": "{outcome}", "features": "{features}"}),
    ],
    "tabular_survival": [
        _baseline("survival"),
        Step("survival", "kunai_std.stats.survival_analysis", "KM + log-rank + Cox",
             {"time": "{time}", "event": "{event}", "covariates": "{features}"}),
        Step("ph", "kunai_std.stats.cox_zph", "Proportional hazards assumption check",
             {"time": "{time}", "event": "{event}", "xs": "{features}"}),
    ],
    "text": [
        Step("text_feat", "kunai_std.ml.add_text_features",
             "Text -> structural indicators + TF-IDF", {"text_col": "{text_col}"},
             needs="CSV with a free-text column"),
        Step("model", "kunai_std.ml.train_classifier", "Text features + clinical model",
             {"outcome": "{outcome}", "features": "{features}"}, needs="text feature table"),
    ],
    "pathology": [
        _baseline("binary"),
        Step("wsi", "", "Whole-slide pipeline: tissue mask -> patches -> weakly supervised / MIL",
             {}, needs="openslide + GPU", exec=False,
             why_not="WSI pipeline not migrated: needs openslide, scanned slides and a GPU"),
    ],
    "proprietary": [
        _baseline("binary"),
        Step("net", "", "ZkeyNet family (multi-input, multi-output)", {},
             needs="architecture + weights", exec=False,
             why_not="structure and weights are closed-source; use dl.pnp with a custom backbone"),
    ],
    "mechanism": [
        _baseline("binary"),
        Step("qc", "kunai_std.omics.qc_metrics",
             "QC: library size, detected genes, sample correlation, outliers", {},
             needs="gene x sample matrix", exec=False,
             why_not="needs a group column; run explore_report() which takes it directly"),
        Step("de", "kunai_std.omics.de_adjusted",
             "Covariate-adjusted differential expression on logCPM", {}, needs="matrix + covariates",
             exec=False, why_not="needs group/covariate columns; see code() snippet"),
        Step("enrich", "kunai_std.omics.ora",
             "Over-representation of the significant genes", {}, needs="gene list + gene sets",
             exec=False, why_not="depends on the DE result; run inside explore_report()"),
        Step("report", "kunai_std.omics.explore_report",
             "One call: 7 sections, figures, tables, four-part interpretation, HTML", {},
             needs="matrix + group (+ covariates) + gene sets", exec=False,
             why_not="needs group as a Series; use the generated code() snippet"),
    ],
}


# ---------------------------------------------------------------------------
# Registry access
# ---------------------------------------------------------------------------
def _load(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"missing {path}; run python kunai_std/tools/build_solutions.py")
    return json.loads(path.read_text(encoding="utf-8"))["solutions"]


def load_solutions() -> list[dict]:
    """19 unique designs."""
    return _load(DATA)


def load_original() -> list[dict]:
    """42 original plans (provenance ledger)."""
    return _load(REGISTRY) if REGISTRY.exists() else []


def _mapping_items() -> list[dict]:
    """``solutions/_mapping.json`` 的条目（合并重编号后的新编号 → 设计）。"""
    mp = Path(__file__).resolve().parents[2] / "solutions" / "_mapping.json"
    if not mp.exists():
        return []
    try:
        return json.loads(mp.read_text(encoding="utf-8")).get("items", [])
    except json.JSONDecodeError:
        return []


def _norm_name(text: str) -> str:
    """目录名/设计名归一：去 ``solN.`` 前缀，``_``/``.``/``-`` 视为同一种分隔符，转小写。

    同一批方案在三个地方有名字：磁盘目录（``sol14.radiomics-single_multi_center-
    survival_analysis-clinical``）、映射表的 ``design``（``radiomics-single_center-
    clinical``）、设计库的 ``id``（``dedeep`` 风格的短名）。三套命名规则各写一条
    正则去猜，迟早出错；统一归一后直接字符串比对，错了也看得见。
    """
    t = re.sub(r"^sol\d+\.?", "", str(text).strip().lower())
    return re.sub(r"[\s_.\-]+", "-", t).strip("-")


def _mapping_dir_for(no: int, root: Path | None = None) -> str | None:
    """``solN`` 在**磁盘上真实存在**的目录名。没有就返回 None。

    这一步是必需的：``solutions/_mapping.json`` 的 ``dir`` 字段记录的是 2026-11-29
    那轮编号，之后目录被重新整理过（``_meta`` 里写明"改编号要三处同改"），两者
    已经不一致。以磁盘为准可以保证 ``get('sol9')`` 返回的是"你点开 sol9 那个文件夹
    看到的东西"，而不是映射表里一个不存在的设计名。
    """
    base = root or (Path(__file__).resolve().parents[2] / "solutions")
    if not base.is_dir():
        return None
    for d in base.iterdir():
        if d.is_dir() and re.match(rf"^sol{no}(?:[.\-]|$)", d.name, re.I):
            return d.name
    return None


def get(solution_id: str) -> dict:
    """Look up a design by directory number (``sol9``), design id, or original plan.

    解析优先级（从"最具体"到"最笼统"）：

    1. **磁盘目录**：``sol9`` → 实际存在的 ``sol9.<目录名>``，再按目录名归一后匹配设计 id；
    2. **设计 id**：``rad_survival`` 直接命中；
    3. **原方案编号**：``sol14`` 落在某条设计的 ``merged_from`` 里（只有 1、2 都没命中时才走）。
    4. **映射表兜底**：目录缺失（只发了库、没发方案目录）时用 ``_mapping.json`` 的
       ``design``，再按归一化名字匹配。

    返回值带 ``_resolved_by``，说明这次是怎么命中的——排查"同一条方案查出两个结果"时
    第一眼看它。
    """
    key = solution_id.strip()
    low = key.lower()
    designs = load_solutions()
    by_norm = {_norm_name(r["id"]): r for r in designs}

    m = re.fullmatch(r"sol(\d+)", low)
    if m:
        no = int(m.group(1))
        dirname = _mapping_dir_for(no)
        if dirname:
            if dirname.lower() in by_norm:              # 目录名本身等于设计 id
                by_norm[dirname.lower()].setdefault("_resolved_by", f"dir:{dirname}")
                return by_norm[dirname.lower()]
            hit = by_norm.get(_norm_name(dirname))
            if hit:
                hit.setdefault("_resolved_by", f"dir:{dirname}")
                return hit
        for item in _mapping_items():
            if item.get("no") == no:
                hit = by_norm.get(_norm_name(item.get("design", "")))
                if hit:
                    hit.setdefault("_resolved_by", f"mapping:sol{no}")
                    return hit

    # 设计 id 一般写 snake_case，归一后是连字符，所以必须查 by_norm 而不是直接用 low。
    looked = by_norm.get(low) or by_norm.get(_norm_name(key))
    if looked:
        looked.setdefault("_resolved_by", "id")
        return looked

    for r in designs:
        if low in [m.lower() for m in r["merged_from"]]:
            r.setdefault("_resolved_by", f"merged_from:{low}")
            return r
    raise KeyError(f"unknown solution {solution_id!r}; see list_solutions()")


def list_solutions(task: str | None = None, coverage: str | None = None,
                   recipe: str | None = None, modality: str | None = None,
                   centers: str | None = None) -> pd.DataFrame:
    """Table of the 19 designs, filterable by task / coverage / recipe / modality / centres."""
    rows = []
    for r in load_solutions():
        if task and r["task"] != task:
            continue
        if coverage and r["coverage"] != coverage:
            continue
        if recipe and r["recipe"] != recipe:
            continue
        if modality and modality not in r["tags"]:
            continue
        if centers and centers not in r["centers"]:
            continue
        rows.append({
            "id": r["id"], "name": r["name"], "task": r["task"],
            "centers": ",".join(r["centers"]) or "-",
            "merged_from": ",".join(r["merged_from"]),
            "original_steps": r["original_steps"],
            "coverage": r["coverage"], "recipe": r["recipe"],
        })
    return pd.DataFrame(rows)


def coverage_summary() -> dict:
    """How much of this library a clinician can run unaided (full coverage rate)."""
    reg = load_solutions()
    out: dict[str, Any] = {"designs": len(reg),
                           "original_plans": len(load_original())}
    for key in ("coverage", "task", "recipe"):
        counts: dict[str, int] = {}
        for r in reg:
            counts[r[key]] = counts.get(r[key], 0) + 1
        out[key] = counts
    out["full_rate"] = round(sum(1 for r in reg if r["coverage"] == "full") / len(reg), 3)
    out["centres"] = {
        "multi": sum(1 for r in reg if "multi" in r["centers"]),
        "single_only": sum(1 for r in reg if r["centers"] == ["single"]),
        "not_applicable": sum(1 for r in reg if not r["centers"]),
    }
    return out


def recipe(solution_id: str) -> pd.DataFrame:
    """Execution path of one design: step, function, input, runnable, reason."""
    r = get(solution_id)
    rows = []
    for i, s in enumerate(_RECIPES.get(r["recipe"], []), 1):
        rows.append({
            "step": i, "id": s.id, "what": s.what,
            "call": s.call or "- (no open implementation)",
            "input": s.needs, "runnable": "yes" if s.exec else "no",
            "why_not": s.why_not,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Build spec / code
# ---------------------------------------------------------------------------

def _plan_palette(solution_id: str) -> str | list | None:
    """读源方案目录 ``config.yaml`` 里的 ``display.colors``（原平台习惯）。

    不引 PyYAML：只取这一个键，用行级正则即可，避免为一个配置项增加依赖。
    值可能是 hex 列表、本库主题名，或 matplotlib colormap 名（如 ``Set1``/``gist_yarg``）。
    """
    import re

    rec = next((r for r in load_solutions() if r["id"] == solution_id), None)
    if not rec:
        return None
    root = Path(__file__).resolve().parents[2] / "solutions"

    def read_colors(cfg: Path) -> str | None:
        text = cfg.read_text(encoding="utf-8", errors="replace")
        found = re.search(r"^\s*display\.colors\s*:\s*(.+?)\s*$", text, re.M)
        return found.group(1).strip() if found else None

    # 合并重编号后目录名变了，先用 solutions/_mapping.json 的新目录名
    mp = root / "_mapping.json"
    if mp.exists():
        try:
            for item in json.loads(mp.read_text(encoding="utf-8")).get("items", []):
                if item.get("design") == solution_id:
                    cfg = root / item["dir"] / "config.yaml"
                    if cfg.exists():
                        hit = read_colors(cfg)
                        if hit:
                            return hit
        except (json.JSONDecodeError, KeyError):
            pass

    origin = {r["id"]: r for r in load_original()}
    for pid in rec.get("merged_from", []):
        dirname = (origin.get(pid, {}).get("sources") or {}).get("kunai")
        if not dirname:
            continue
        cfg = root / dirname / "config.yaml"
        if not cfg.exists():
            continue
        hit = read_colors(cfg)
        if hit:
            return hit
    return None


def build(solution_id: str, data: str | None = None, as_id: str | None = None,
          palette: str | list | None = None, **variables) -> SolutionSpec:
    """Turn a design into an executable spec (only ``exec=True`` steps).

    ``center_col`` switches single- vs multi-centre: leave it empty for a random split,
    pass a column name to hold one centre out for external validation.
    Provenance (``merged_from``), coverage and skipped steps are kept in ``meta``.
    """
    r = get(solution_id)
    steps = _RECIPES.get(r["recipe"], [])
    base_vars: dict[str, Any] = {
        "outcome": "label", "features": ["age", "crp"], "root": "data/case",
        "clinical": "", "time": "duration", "event": "event", "text_col": "note",
        "data_dir": "data/case", "center_col": "", "test_center": "",
    }
    base_vars.update(variables)

    runnable = [s.to_step_spec() for s in steps
                if s.exec and s.call and not (s.requires_center and not base_vars.get("center_col"))]
    skipped = [{"step": s.id, "what": s.what or s.call, "why": s.why_not or "not implemented"}
               for s in steps if not s.exec or not s.call]
    for s in steps:
        if s.requires_center and not base_vars.get("center_col"):
            skipped.append({"step": s.id, "what": s.what,
                            "why": "requires center_col (multi-centre only)"})

    # multi-centre support: only the tabular model has by_center; inject it when a column is given
    center_col = base_vars.get("center_col") or ""
    mc_note = ""
    if center_col:
        test_center = str(base_vars.get("test_center") or "")
        if not test_center and data:
            # train_classifier 要求 by_center 与 test_center 配对；没指定就从数据里取
            # 字母序最后一个中心做外部验证集，避免"只给中心列就报错"
            try:
                col = pd.read_csv(data, usecols=[center_col])[center_col].dropna().unique()
                if len(col) >= 2:
                    test_center = sorted(map(str, col))[-1]
                    base_vars["test_center"] = test_center
                else:
                    mc_note = (f"列 {center_col} 只有 {len(col)} 个中心，"
                               f"无法留出外部验证，按单中心处理")
            except Exception as exc:
                mc_note = f"读取 {data} 的 {center_col} 失败（{type(exc).__name__}），按单中心处理"
        if test_center:
            for st in runnable:
                if st.call.endswith("train_classifier"):
                    st.params["by_center"] = "{center_col}"
                    st.params["test_center"] = "{test_center}"
            mc_note = f"按中心留出验证：test_center={test_center}"

    task_map = {"binary": "binary", "multiclass": "multiclass", "regression": "regression",
                "survival": "survival", "unsupervised": "descriptive",
                "longitudinal": "descriptive", "mechanism": "descriptive"}
    spec = SolutionSpec(
        id=as_id or r["id"],
        name=r["name"],
        steps=runnable,
        task=task_map.get(r["task"], "descriptive"),
        data=data,
        vars=base_vars,
        meta={
            "merged_from": r["merged_from"],
            "centers": r["centers"],
            "multi_center": {
                "supported": "multi" in r["centers"],
                "active": bool(center_col and base_vars.get("test_center")),
                "switch": ("center_col empty = single-centre random split; "
                           "set it to a column name to hold one centre out for external validation"),
                "note": mc_note,
            },
            "parameters": r.get("parameters", {}),
            "coverage": r["coverage"],
            "gaps": r.get("gaps", []),
            "recipe": r["recipe"],
            "palette": palette or _plan_palette(r["id"]),
            "original_steps": r["original_steps"],
            "skipped": skipped,
            "note": (f"{len(r['merged_from'])} original plans merged into this design; "
                     f"{len(runnable)} runnable steps, {len(skipped)} not included"),
        },
    )
    return spec


def code(solution_id: str, data: str = "data/features.csv", **variables) -> str:
    """Copy-pasteable snippet; steps that need arrays/GPU appear as TODO comments."""
    r = get(solution_id)
    steps = _RECIPES.get(r["recipe"], [])
    v = {"outcome": "label", "features": ["age", "crp"], "root": "data/case",
         "clinical": "data/clinical.csv", "time": "duration", "event": "event",
         "text_col": "note", "data_dir": "data/case", "center_col": ""}
    v.update(variables)

    if r["recipe"] == "mechanism":
        # 机制分析整条链依赖"矩阵 + 分组 Series + 协变量表"，拼不进声明式规格，
        # 但一次 explore_report 就能跑完七个板块，所以这里直接给可运行片段
        expr_path = variables.get("expr") or "data/expression.csv"
        meta_path = variables.get("meta") or "data/metadata.csv"
        return "\n".join([
            f"# {r['name']}  [{r['task']} | coverage={r['coverage']} | "
            f"merged from {', '.join(r['merged_from'])}]",
            "import pandas as pd",
            "import kunai_std as ks",
            "",
            f"expr = pd.read_csv({expr_path!r}, index_col=0)",
            f"meta = pd.read_csv({meta_path!r}, index_col=0)",
            "# 若表是 样本×基因（第一列 ID），explore_report 会按 group 的索引自动转置",
            "group = meta['label']",
            "covariates = meta[[c for c in ('batch', 'age', 'sex') if c in meta.columns]]",
            "",
            "res = ks.omics.explore_report(",
            "    expr, group, covariates=covariates,",
            "    gene_sets='KEGG',            # 也可传 .gmt 路径或字典",
            "    traits=meta[['label', 'age']],  # 共表达模块关联用",
            ")",
            "print(res.tables['differential_expression'].head(10))",
            "print(res.tables['enrichment'].head(10) if 'enrichment' in res.tables else '无富集结果')",
            "print('HTML:', res.run.dir / 'report.html')",
            "",
            "# 只想要 DE 表时：",
            "# de = ks.omics.de_adjusted(ks.omics.logcpm(expr.T), group, covariates=covariates)",
            "# 注释热图（基因 × 样本，带分组色条）：",
            "# fig = ks.viz.annotated_heatmap(lc.loc[top_genes], col_annot=meta[['label', 'batch']])",
        ])

    lines = [
        f"# {r['name']}  [{r['task']} | coverage={r['coverage']} | "
        f"merged from {', '.join(r['merged_from'])}]",
        f"# centres supported: {', '.join(r['centers']) or 'n/a'}",
        "import pandas as pd",
        "import kunai_std as ks",
        "",
        f"df = pd.read_csv({data!r})",
        "",
    ]
    for s in steps:
        head = f"# {s.what}" if s.what else f"# {s.id}"
        if not s.exec or not s.call:
            lines.append(f"{head}\n#   TODO not migrated: {s.why_not or 'not implemented'}"
                         f" (needs {s.needs})")
            lines.append("")
            continue
        args = []
        for k, val in s.params.items():
            if k == "_as_object":
                continue
            if isinstance(val, str) and val.startswith("{") and val.endswith("}"):
                args.append(f"{k}={v.get(val[1:-1])!r}")
            else:
                args.append(f"{k}={val!r}")
        if s.call.endswith("radiomics.run_pipeline"):
            extra = (f", time={v['time']!r}, event={v['event']!r}, task='survival'"
                     if r["task"] == "survival" else "")
            expr = ("ks.radiomics.run_pipeline(ks.radiomics.RadiomicsConfig("
                    f"root={v['root']!r}, clinical={v['clinical']!r}, "
                    f"outcome={v['outcome']!r}{extra}))")
        else:
            head_arg = ""
            try:
                from .runner import _resolve

                first = next(iter(inspect.signature(_resolve(s.call)).parameters.values()))
                if first.name in ("df", "data", "frame", "table"):
                    head_arg = "df"
            except Exception:
                pass
            parts = [p for p in [head_arg, *args] if p]
            expr = "ks." + s.call[len("kunai_std."):] + f"({', '.join(parts)})"
        lines.append(f"{head}\n{expr}")
        lines.append("")
    lines.append("# TODO-marked steps need imaging arrays / GPU / commercial weights;")
    lines.append("# prepare their inputs as described in recipe() and run them separately.")
    return "\n".join(lines)


def save_spec(solution_id: str, out: str | Path, data: str | None = None,
              **variables) -> Path:
    """Write the executable spec to disk so it can be edited by hand."""
    return build(solution_id, data=data, **variables).save(out)


def export_plans(directory: str | Path | None = None) -> list[Path]:
    """Materialise the 19 designs as one file each, plus an index ``README.md``.

    The library is stored in a single JSON so it can be diffed and shipped as data,
    but a single 660-line file is hard to browse. This writes
    ``plans/<id>.plan.json`` (one per design) and ``plans/README.md`` (table of 19),
    so the designs are visible in the file tree and can be edited individually.
    """
    out = Path(directory) if directory else PLANS
    out.mkdir(parents=True, exist_ok=True)

    paths: list[Path] = []
    rows: list[list[str]] = []
    for r in load_solutions():
        payload = {
            "id": r["id"], "name": r["name"], "task": r["task"], "recipe": r["recipe"],
            "centers": r["centers"], "merged_from": r["merged_from"],
            "parameters": r.get("parameters", {}), "desc": r["desc"],
            "coverage": r["coverage"], "gaps": r.get("gaps", []),
            "original_steps": r["original_steps"],
            "provenance": "data/registry.json (42 original plans)",
            "how_to_run": {
                "python": (f'library.build("{r["id"]}", data="data.csv", '
                           f'outcome="label", features=[...])'),
                "cli": f"kunai-std solutions run --solution {r['id']} --data data.csv",
                "multi_center": ('add center_col="center" (python) or '
                                 '--center-col center (cli)'),
            },
        }
        path = out / f"{r['id']}.plan.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        paths.append(path)
        rows.append([f"[`{r['id']}`]({r['id']}.plan.json)", r["name"], r["task"],
                     "/".join(r["centers"]) or "-", ", ".join(r["merged_from"]),
                     r["coverage"]])

    index = [
        "# Plans (19 designs, 42 original plans deduplicated)",
        "",
        "Generated by `python kunai_std/tools/build_solutions.py` + `library.export_plans()`.",
        "Single- vs multi-centre is the `centers` field, switched at run time with `center_col`.",
        "",
        "| plan | name | task | centres | merged from | coverage |",
        "|---|---|---|---|---|---|",
    ]
    index += ["| " + " | ".join(row) + " |" for row in rows]
    index += ["", "Coverage: `full` = runs end to end on CPU; `partial` = some steps need "
                  "torch / weights; `blocked` = core step has no open implementation.", ""]
    (out / "README.md").write_text("\n".join(index), encoding="utf-8")
    return paths
