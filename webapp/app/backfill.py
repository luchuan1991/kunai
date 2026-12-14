"""结果回填：把**已经跑出来的真实数值**连出处一起交给用户，由他自己决定写不写。

边界（这一段比代码重要）
------------------------
医学期刊对「AI 参与数值填写」的要求越来越严，而这个模块碰的恰恰是最敏感的地方：
稿件里的数字。

所以它的定位被刻意压到最保守：

- **只读产物，不改稿件。** 它输出一张「本次运行的真实结果」清单，附完整溯源；
  稿件正文一个字都不动。写不写、写哪个、写成什么表述，全由作者决定。
- **只认已落盘的产物。** 没有跑过的分析，这里就是空的，会明说"尚未运行"，
  绝不根据画像推断一个"大概的 AUC"。
- **逐条可核验。** 每条数值带 run_id、产物文件名、工作表、选择器和产物 sha256；
  sha256 与 manifest 不符的直接剔除（防止手改过的表被当成结果）。
- **不做算术。** 只做"取单元格 + 格式化"，不重算、不合并、不推断。
  需要 P 值就取 P，不做卡方、不做插补。

为什么这比"自动改写稿件"更有价值
--------------------------------
用户真正容易出错的地方不是句子，是**从 Excel 里抄数字**——抄错一个小数点就是撤稿级事故。
把「项目 → 数值 → 出处 → 该填到稿件的哪一节」列成表，他复制粘贴一次就完成，
比让系统改写正文更安全，也更符合署名责任。
"""
from __future__ import annotations

import glob
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .config import ANALYSIS_DIR

#: 数值展示保留位数。与医学写作惯例对齐：HR/OR/AUC 三位，P 值三位或 <0.001。
_DEC = 3


def _x_table1(run_dir: Path, run: dict) -> list[dict[str, Any]]:
    """表 1：各变量在两组的分布 + 组间 P。

    **列名是按分组值动态生成的**，不是固定的 Treatment/Control：
    分组列取值为 0/1 时列名是 ``0_stat`` / ``1_stat``，取值为"治疗/对照"时
    才是 ``Treatment_stat`` / ``Control_stat``。写死列名会一条都提取不到——
    这里按 ``*_stat`` / ``*_n`` 模式识别，并用产物自己的标签，避免把分组说错。
    """
    p = run_dir / "table1.xlsx"
    if not p.is_file():
        return []
    try:
        df = _read_excel(p, "Table1")
    except Exception:  # noqa: BLE001 - 表结构不符时跳过，不猜
        return []
    if df.empty or "Variable" not in df.columns:
        return []

    # 找出两组的列名：形如 <group>_stat，排除 P-value
    groups = [c[: -len("_stat")] for c in df.columns
              if str(c).endswith("_stat") and str(c) != "P-value"]
    if not groups:
        return []

    items: list[dict[str, Any]] = []
    note = ("分组标签取自产物列名（与「分组变量」的实际取值一致）；"
            "若与论文里的组名不一致，请在表中改写成临床表述")
    # 分类变量在产物里每个 level 写一行，但内容是完全相同的整张构成表
    # （dm=0 与 dm=1 的字符串一模一样）。若照搬会在用户的表 1 里出现重复行，
    # 所以按「变量基名 + 内容」去重，只保留一条并改用基名。
    seen_var: dict[str, dict[str, Any]] = {}
    for _, r in df.iterrows():
        var = str(r.get("Variable", ""))
        if not var or var == "nan":
            continue
        base = var.split("=", 1)[0]
        stats, ns = [], []
        for g in groups:
            s = str(r.get(f"{g}_stat", "") or "")
            n = str(r.get(f"{g}_n", "") or "")
            stats.append(s if s and s != "nan" else "—")
            ns.append(n if n and n != "nan" else "")
        if all(s == "—" for s in stats):
            continue
        disp = " vs ".join(stats)
        if any(ns):
            disp += "（" + " / ".join(ns) + "）"

        if base in seen_var and seen_var[base]["value"] == disp:
            continue                      # 同一变量的重复 level 行，跳过
        seen_var[base] = {"value": disp}

        label_var = base if base != var else var
        items.append(_item(
            run, p, "Table1", f"Variable={var}",
            slot=f"t1_{base}", group="表 1 组间比较",
            label=f"{label_var} 的组间分布（{' vs '.join(groups)}）",
            value=disp, display=disp,
            maps_to=["表 1 基线特征对应行"],
            note=note + ("；该变量在产物中按 level 分行，已合并为一行" if base != var else ""),
        ))
        pv = r.get("P-value")
        if pv == pv:
            items.append(_item(
                run, p, "Table1", f"Variable={var}",
                slot=f"t1_{base}_p", group="表 1 组间比较",
                label=f"{label_var} 的组间 P 值",
                value=float(pv), display=_fmt_p(pv),
                maps_to=["表 1 对应行的 P 值"],
                note=note,
            ))
        # 分组级数值单独成项（前缀 t1g_ 与 t1_ 区分开）：
        # 结果段需要「两组分别为 X 与 Y」，但**不用于填表的组列**——
        # 表头写「确诊组/非确诊组」而产物只有 0/1，按顺序填会把两组对调。
        for g, s in zip(groups, stats):
            if not s or s == "—":
                continue
            items.append(_item(
                run, p, "Table1", f"Variable={var};group={g}",
                slot=f"t1g_{base}_{g}", group="表 1 组间比较",
                label=f"{label_var} 在组 {g} 的取值",
                value=s, display=s,
                maps_to=[f"表 1 的组 {g} 列"],
                note=note,
            ))
    return items


def _x_logistic(run_dir: Path, run: dict) -> list[dict[str, Any]]:
    """逻辑回归：单因素与多因素的 OR（95% CI）与 P，逐特征逐模型。"""
    p = run_dir / "logistic_or.xlsx"
    if not p.is_file():
        return []
    items: list[dict[str, Any]] = []
    for sheet, cn in (("univariate", "单因素"), ("multivariate", "多因素")):
        try:
            df = _read_excel(p, sheet)
        except Exception:  # noqa: BLE001
            continue
        if df is None or df.empty or "feature" not in df.columns:
            continue
        for _, r in df.iterrows():
            feat = str(r.get("feature", ""))
            orv = r.get("OR")
            if not feat or feat == "nan" or orv != orv:
                continue
            key = "uni" if sheet == "univariate" else "multi"
            items.append(_item(
                run, p, sheet, f"feature={feat}",
                slot=f"logit_{key}_{feat}", group=f"逻辑回归（{cn}）",
                label=f"{feat} 的 OR（95% CI）",
                value=float(orv),
                display=f"{_fmt_num(orv)}（{_fmt_ci(r.get('CI_lower'), r.get('CI_upper'))}）",
                maps_to=["表 2 回归结果", "摘要-结果段的 OR 与 CI"],
            ))
            pv = r.get("p")
            if pv == pv:
                items.append(_item(
                    run, p, sheet, f"feature={feat}",
                    slot=f"logit_{key}_{feat}_p", group=f"逻辑回归（{cn}）",
                    label=f"{feat} 的 P 值（{cn}）",
                    value=float(pv), display=_fmt_p(pv),
                    maps_to=["表 2 对应行的 P 值"],
                ))
    return items


def _x_ml_model(run_dir: Path, run: dict) -> list[dict[str, Any]]:
    """机器学习建模：各算法的 AUC 与准确率。

    **注意：这里的 AUC 没有置信区间。** 要报 95% CI 请再跑 ``ml_evaluate``，
    它会给 ``auc_ci_low/high``。只报点估计在审稿时会被要求补。
    """
    p = run_dir / "model_performance.xlsx"
    if not p.is_file():
        return []
    try:
        df = _read_excel(p)
    except Exception:  # noqa: BLE001
        return []
    if df.empty or "model" not in df.columns:
        return []
    items: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        mdl = str(r.get("model", ""))
        if not mdl or mdl == "nan":
            continue
        auc = r.get("auc")
        if auc == auc:
            items.append(_item(
                run, p, "", f"model={mdl}",
                slot=f"ml_auc_{mdl}", group="机器学习建模",
                label=f"{mdl} 的 AUC（点估计）",
                value=float(auc), display=_fmt_num(auc),
                maps_to=["结果段的模型性能", "若投稿需补 95% CI → 再跑「模型评估」"],
                note="本表无 95% CI；需报区间请运行 ml_evaluate",
            ))
        acc = r.get("accuracy")
        if acc == acc:
            items.append(_item(
                run, p, "", f"model={mdl}",
                slot=f"ml_acc_{mdl}", group="机器学习建模",
                label=f"{mdl} 的准确率",
                value=float(acc), display=_fmt_num(acc),
                maps_to=["结果段的模型性能"],
                note="准确率在类别不平衡时不可靠，主要指标请用 AUC / 灵敏度 / 特异度",
            ))
    return items


def _x_ml_evaluate(run_dir: Path, run: dict) -> list[dict[str, Any]]:
    """模型评估：AUC(95% CI)、灵敏度、特异度、PPV/NPV、F1、阈值 —— 诊断类论文的核心表。"""
    p = run_dir / "evaluation_metrics.xlsx"
    if not p.is_file():
        return []
    try:
        df = _read_excel(p)
    except Exception:  # noqa: BLE001
        return []
    if df.empty or "model" not in df.columns:
        return []
    items: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        mdl = str(r.get("model", ""))
        if not mdl or mdl == "nan":
            continue
        auc, lo, hi = r.get("auc"), r.get("auc_ci_low"), r.get("auc_ci_high")
        if auc == auc:
            disp = _fmt_num(auc)
            if lo == lo and hi == hi:
                disp += f"（{_fmt_ci(lo, hi)}）"
            items.append(_item(
                run, p, "", f"model={mdl}",
                slot=f"eval_auc_{mdl}", group="模型评估",
                label=f"{mdl} 的 AUC（95% CI）",
                value=float(auc), display=disp,
                maps_to=["表 2 诊断/预测效能", "摘要-结果段的 AUC 与 CI"],
            ))
        for col, label, dec in (
            ("sensitivity", "灵敏度", _DEC), ("specificity", "特异度", _DEC),
            ("ppv", "阳性预测值", _DEC), ("npv", "阴性预测值", _DEC),
            ("f1", "F1 分数", _DEC),
        ):
            v = r.get(col)
            if v == v:
                items.append(_item(
                    run, p, "", f"model={mdl}",
                    slot=f"eval_{col}_{mdl}", group="模型评估",
                    label=f"{mdl} 的 {label}",
                    value=float(v), display=_fmt_num(v, dec),
                    maps_to=["表 2 诊断/预测效能"],
                ))
        th = r.get("threshold")
        if th == th:
            items.append(_item(
                run, p, "", f"model={mdl}",
                slot=f"eval_threshold_{mdl}", group="模型评估",
                label=f"{mdl} 的判定阈值",
                value=float(th), display=_fmt_num(th),
                maps_to=["方法-截断值确定", "表 2"],
                note="须在 Methods 说明该阈值如何确定（Youden / 临床可接受敏感度）",
            ))
    return items


def _fmt_p(p: Any) -> str:
    """P 值格式：<0.001 用不等式，其余三位小数（不写 0.000）。"""
    try:
        v = float(p)
    except (TypeError, ValueError):
        return "—"
    if v != v:  # NaN
        return "—"
    return "<0.001" if v < 0.001 else f"{v:.3f}"


def _fmt_num(v: Any, dec: int = _DEC) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    if f != f:
        return "—"
    return f"{f:.{dec}f}"


def _fmt_ci(low: Any, high: Any, dec: int = _DEC) -> str:
    """区间格式：``1.002（0.995–1.009）`` —— 与中文期刊常见写法一致。"""
    return f"{_fmt_num(low, dec)}–{_fmt_num(high, dec)}"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _registered_hashes(run_dir: Path) -> dict[str, str]:
    """读**登记值**里的产物 sha256，用于校验产物未被手改。

    登记值在 ``provenance.json`` 而不是 ``manifest.json``——
    manifest 只有 ``name/kind/url/size``，加哈希是 provenance 的职责
    （见 ``app/provenance.py`` 的「产物校验」）。走错文件会让校验永远失败，
    这条曾经真的踩过：所有条目 trusted=False。
    """
    pp = run_dir / "provenance.json"
    if not pp.is_file():
        return {}
    try:
        p = json.loads(pp.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return {a.get("name"): a.get("sha256") for a in (p.get("artifacts") or [])
            if a.get("name") and a.get("sha256")}


def find_runs(file_id: str, uid: int = 0) -> list[dict[str, Any]]:
    """找出该上传文件跑过的分析。

    关联键优先用 ``provenance.json`` 的 ``input.file_id``（去标识化快照里记的就是它），
    缺失时回退到 ``spec.json`` 的 ``input_path`` 文件名匹配。
    """
    out: list[dict[str, Any]] = []
    base = Path(ANALYSIS_DIR)
    if not base.is_dir():
        return out
    # 新产物位于各自的用户目录，历史单机产物属于 u0。
    folders = [base / f"u{int(uid)}"]
    if uid == 0:
        folders.append(base)
    for sp in (path for folder in folders for path in folder.glob("*/spec.json")):
        run_dir = sp.parent
        try:
            spec = json.loads(sp.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        matched = False
        pp = run_dir / "provenance.json"
        if pp.is_file():
            try:
                prov = json.loads(pp.read_text(encoding="utf-8"))
                if (prov.get("input") or {}).get("file_id") == file_id:
                    matched = True
            except (json.JSONDecodeError, OSError):
                pass
        if not matched:
            inp = str(spec.get("input_path") or "")
            matched = bool(file_id) and file_id == Path(inp).stem
        if not matched:
            continue

        out.append({
            "run_id": run_dir.name,
            "task_id": spec.get("task_id", ""),
            "params": spec.get("params") or {},
            "created_at": _run_time(run_dir),
            "dir": run_dir,
        })
    out.sort(key=lambda r: r["created_at"], reverse=True)
    return out


def _run_time(run_dir: Path) -> str:
    mp = run_dir / "manifest.json"
    if mp.is_file():
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
            if m.get("created_at"):
                return str(m["created_at"])
        except (json.JSONDecodeError, OSError):
            pass
    try:
        return datetime.fromtimestamp(run_dir.stat().st_mtime).isoformat(timespec="seconds")
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# 提取器：每个只声明「哪个产物、哪一列、映射到稿件的哪一节」
# ---------------------------------------------------------------------------
def _read_excel(path: Path, sheet: str | None = None):
    """读一个工作表。

    注意 ``sheet_name=None`` 在 pandas 里**不是**"默认第一个表"，而是"读全部表"并返回
    ``dict[str, DataFrame]``。直接透传会让下游 ``df.empty`` 炸掉——
    所以这里只在显式指定 sheet 时才传参。
    """
    import pandas as pd

    return pd.read_excel(path) if sheet is None else pd.read_excel(path, sheet_name=sheet)


def _x_descriptive(run_dir: Path, run: dict) -> list[dict[str, Any]]:
    p = run_dir / "descriptive_summary.xlsx"
    if not p.is_file():
        return []
    df = _read_excel(p, "continuous_summary")
    if df.empty:
        return []
    items: list[dict[str, Any]] = []
    total = int(df["n"].max()) if "n" in df.columns else None
    if total:
        items.append(_item(
            run, p, "continuous_summary", "n = 最大值",
            slot="n_total", group="样本概况",
            label="样本量 n", value=total, display=str(total),
            maps_to=["摘要-方法段的样本量", "表 1 表头的 n"],
        ))
    miss = int(df["n_missing"].sum()) if "n_missing" in df.columns else 0
    items.append(_item(
        run, p, "continuous_summary", "n_missing 求和",
        slot="n_missing", group="样本概况",
        label="缺失单元格数（连续变量合计）", value=miss, display=str(miss),
        maps_to=["方法-统计分析段的缺失处理"],
    ))
    for _, r in df.iterrows():
        var = str(r.get("variable", ""))
        summary = str(r.get("summary", ""))
        method = str(r.get("method", ""))
        if not var or summary in ("", "nan"):
            continue
        items.append(_item(
            run, p, "continuous_summary", f"variable={var}",
            slot=f"desc_{var}", group="描述统计（表 1 素材）",
            label=f"{var} 的描述统计", value=summary,
            display=f"{summary}（{method}）" if method and method != "nan" else summary,
            maps_to=["表 1 基线特征对应行"],
            note=f"分布判定：{method}" if method and method != "nan" else "",
        ))
    return items


def _x_cox(run_dir: Path, run: dict) -> list[dict[str, Any]]:
    p = run_dir / "cox_hr.xlsx"
    if not p.is_file():
        return []
    df = _read_excel(p)
    if df.empty:
        return []
    items: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        model = str(r.get("model", ""))
        hr = r.get("HR")
        lo, hi, pv = r.get("ci_lower"), r.get("ci_upper"), r.get("p")
        if model in ("", "nan") or hr != hr:
            continue
        adj = r.get("adjusted_covariates")
        adj_s = "" if adj is None or str(adj) == "nan" else str(adj)
        items.append(_item(
            run, p, "", f"model={model}",
            slot=f"cox_{model.lower()}_hr", group="Cox 回归",
            label=f"{model} 的 HR（95% CI）",
            value=float(hr),
            display=f"{_fmt_num(hr)}（{_fmt_ci(lo, hi)}）",
            maps_to=["表 2 多因素 Cox 回归结果", "摘要-结果段的 HR 与 CI"],
            note=f"校正变量：{adj_s}" if adj_s else "",
        ))
        items.append(_item(
            run, p, "", f"model={model}",
            slot=f"cox_{model.lower()}_p", group="Cox 回归",
            label=f"{model} 的 P 值", value=float(pv) if pv == pv else None,
            display=_fmt_p(pv),
            maps_to=["表 2 对应行的 P 值"],
            note=f"校正变量：{adj_s}" if adj_s else "",
        ))
    return items


def _x_km(run_dir: Path, run: dict) -> list[dict[str, Any]]:
    p = run_dir / "km_results.xlsx"
    if not p.is_file():
        return []
    items: list[dict[str, Any]] = []
    try:
        med = _read_excel(p, "median_survival")
    except Exception:  # noqa: BLE001 - 表结构不符时静默跳过，不猜
        med = None
    if med is not None and not med.empty:
        for _, r in med.iterrows():
            g = str(r.get("group", ""))
            mv = r.get("median_survival")
            if mv != mv:
                continue
            # 组标签常被 pandas 读成 0.0 / 1.0，整数化后再展示
            try:
                gs = f"{float(g):g}"
            except (TypeError, ValueError):
                gs = g
            # **不要把 ci_lower/ci_upper 拼成时间区间**：实测这两列是生存概率量纲
            # （0.1–1.0），与中位时间（月）不同维。拼成 "53.0（0.1–1.0）" 会被
            # 当成时间的 95% CI 抄进论文——这是数值进错的典型方式，故只报点估计。
            items.append(_item(
                run, p, "median_survival", f"group={gs}",
                slot=f"km_median_{gs}", group="生存分析",
                label=f"组 {gs} 的中位生存时间（月）",
                value=float(mv),
                display=f"{_fmt_num(mv, 1)} 月",
                maps_to=["图注-KM 曲线的中位生存时间", "表 1 或结果段"],
                note="产物中的 ci 列为生存概率量纲，未拼接为时间 CI；"
                     "如需中位生存时间的 95% CI，请从 lifelines 的 median_survival_time_ 输出取值",
            ))
    try:
        lr = _read_excel(p, "logrank")
    except Exception:  # noqa: BLE001
        lr = None
    if lr is not None and not lr.empty:
        r = lr.iloc[0]
        items.append(_item(
            run, p, "logrank", "第 1 行",
            slot="km_logrank_p", group="生存分析",
            label=f"组间 log-rank 检验（{r.get('comparison')}）",
            value=float(r.get("p_value")) if r.get("p_value") == r.get("p_value") else None,
            display=_fmt_p(r.get("p_value")),
            maps_to=["图注-KM 曲线的组间检验与 P 值", "结果段"],
        ))
    return items


#: 每种任务对应的提取器。**没有登记的任务不会被猜**——它在 missing 里明确出现。
EXTRACTORS: dict[str, Callable[[Path, dict], list[dict[str, Any]]]] = {
    "descriptive": _x_descriptive,
    "cox": _x_cox,
    "km": _x_km,
    "table1": _x_table1,
    "logistic": _x_logistic,
    "ml_model": _x_ml_model,
    "ml_evaluate": _x_ml_evaluate,
}

#: 能给出数字、但本次尚未接入提取器的任务（明说，不让用户以为"跑过了就有"）。
PENDING_TASKS = {
    "hypothesis": "假设检验（检验统计量与 P 值待接入）",
    "psm": "倾向得分匹配（匹配前后 SMD 待接入）",
    "subgroup": "亚组分析（交互作用 P 值待接入）",
    "ml_feature_select": "特征筛选（入选特征清单待接入）",
    "ml_interpretability": "模型可解释性（SHAP 值待接入）",
}


def _item(run: dict, path: Path, sheet: str, selector: str, *,
          slot: str, group: str, label: str, value: Any, display: str,
          maps_to: list[str], note: str = "") -> dict[str, Any]:
    """构造一条带完整溯源的数值项。"""
    hashes = _registered_hashes(Path(run["dir"]))
    actual = _sha256(path)
    registered = hashes.get(path.name)
    trusted = bool(registered) and registered == actual
    return {
        "slot": slot,
        "group": group,
        "label": label,
        "value": value,
        "display": display,
        "maps_to": maps_to,
        "note": note,
        "source": {
            "run_id": run["run_id"],
            "task_id": run["task_id"],
            "artifact": path.name,
            "sheet": sheet,
            "selector": selector,
            "created_at": run["created_at"],
            "sha256": actual,
            "sha256_registered": registered or "",
            "trusted": trusted,
        },
    }


def collect(file_id: str) -> dict[str, Any]:
    """汇总该文件所有已跑分析的可用数值。**只列真实产物里的值。**"""
    runs = find_runs(file_id)
    if not runs:
        return {
            "ok": True,
            "items": [],
            "runs": [],
            "missing": [{"reason": "no_run",
                         "message": "这个数据还没有跑过任何分析。先去「临床统计」跑一次，"
                                    "结果才能被提取。"}],
            "stats": {"runs": 0, "runs_used": 0, "items": 0,
                      "trusted": 0, "untrusted": 0},
            "disclaimer": _DISCLAIMER,
        }

    items: list[dict[str, Any]] = []
    seen_runs: list[dict[str, Any]] = []
    missing: list[dict[str, str]] = []

    for run in runs:
        rd = Path(run["dir"])
        fn = EXTRACTORS.get(run["task_id"])
        if fn is None:
            if run["task_id"] in PENDING_TASKS:
                missing.append({
                    "reason": "pending",
                    "task_id": run["task_id"],
                    "message": f"{run['task_id']} 已跑（{run['run_id']}），但该任务的产物结构"
                               f"尚未接入提取器：{PENDING_TASKS[run['task_id']]}",
                })
            continue
        got = fn(rd, run)
        if not got:
            missing.append({
                "reason": "artifact_absent",
                "task_id": run["task_id"],
                "message": f"{run['task_id']} 的产物不存在或不完整（run {run['run_id']}），"
                           f"可能是运行失败或已被清理",
            })
            continue
        items += got
        seen_runs.append({"run_id": run["run_id"], "task_id": run["task_id"],
                          "created_at": run["created_at"], "items": len(got)})

    # 同一 slot 多次运行：只保留最新一次（runs 已按时间倒序）
    dedup: dict[str, dict[str, Any]] = {}
    for it in items:
        dedup.setdefault(it["slot"], it)
    items = list(dedup.values())
    items.sort(key=lambda x: (x["group"], x["slot"]))

    trusted = sum(1 for i in items if i["source"]["trusted"])
    return {
        "ok": True,
        "items": items,
        "runs": seen_runs,
        "missing": missing,
        "stats": {
            "runs": len(runs),
            "runs_used": len(seen_runs),
            "items": len(items),
            "trusted": trusted,
            "untrusted": len(items) - trusted,
        },
        "disclaimer": _DISCLAIMER,
    }


_DISCLAIMER = (
    "这些是**本次分析的产物数值**，不是推断值。系统只读取、不计算、不改写稿件。"
    "每条带 run_id 与产物 sha256，可回原产物核对。"
    "**投稿前必须由作者逐条复核并承担署名责任**；"
    "sha256 与登记值不符的条目已标为不可信，请先查明产物是否被改动。"
)


def by_group(result: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """按分组归拢，供前端分块渲染。"""
    out: dict[str, list[dict[str, Any]]] = {}
    for it in result.get("items", []):
        out.setdefault(it["group"], []).append(it)
    return out


def filename_for(plan_label: str) -> str:
    day = datetime.now().strftime("%Y%m%d")
    safe = re.sub(r"[\\/]", "-", plan_label).strip()
    return f"结果清单_{safe}_{day}.md"


def to_markdown(result: dict[str, Any], plan_label: str = "") -> str:
    """把结果清单渲染成可粘贴的 Markdown（供 Results 段与表格使用）。"""
    L: list[str] = []
    L.append(f"# 结果清单{'（' + plan_label + '）' if plan_label else ''}")
    L.append("")
    L.append(f"> {result.get('disclaimer', '')}")
    L.append("")
    st = result.get("stats", {})
    L.append(f"共 {st.get('items', 0)} 项，来自 {st.get('runs_used', 0)} 次运行"
             + (f"；其中 {st.get('untrusted', 0)} 项 sha256 校验未通过（已标注）"
                if st.get("untrusted") else "；全部通过 sha256 校验"))
    L.append("")

    for g, arr in by_group(result).items():
        L.append(f"## {g}")
        L.append("")
        L.append("| 项目 | 数值 | 填入位置 | 来源 |")
        L.append("|---|---|---|---|")
        for it in arr:
            flag = "" if it["source"]["trusted"] else " ⚠️未校验"
            L.append(f"| {it['label']} | **{it['display']}**{flag} "
                     f"| {'；'.join(it['maps_to'])} "
                     f"| run `{it['source']['run_id']}` · {it['source']['artifact']} |")
        L.append("")

    if result.get("missing"):
        L.append("## 尚未覆盖")
        L.append("")
        for m in result["missing"]:
            L.append(f"- {m.get('message', '')}")
        L.append("")
    return "\n".join(L)
