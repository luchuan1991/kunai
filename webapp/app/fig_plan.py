"""论文配图方案：把「路线里列的图」落到「真能跑的引擎 + 真能绑的列」。

为什么需要这一层
----------------
``paper_plan`` 只回答「这篇论文需要哪几张图」，回答不了「你手上这份数据能不能出」。
在科研作图页里，用户得自己做三件事：找到那张卡、选对数据、把 6 个字段一个个点出来。
这层的唯一职责就是把这三件事替用户做完，并且**在他做不到时明确说清缺什么**。

两个关键概念，容易混淆，这里分开：

* **图（figure）**：论文里的一张贴图。如「ROC 曲线」。
* **卡片（card）**：``chart_catalog`` 里的一种画法。如 ``roc`` 卡。

二者不是一一对应。最典型的例子：``calibration`` 卡是前端工具页（``tool=calcurve``），
但后端一次 ``prediction_model`` 调用会同时落 ``roc.png`` / ``calibration.png`` /
``dca.png`` 三张图。如果按卡片去判断「这张图能不能出」，会把本来一次就能出的
校准曲线误判成「工具页，需手点」。所以这里先按**图**找引擎（``FAMILIES``），
找不到引擎才退回按卡片绑定（``prefill``）。

四种状态，含义必须严格区分（宁可说「不能」，也不给假希望）：

====================  ================================================
``auto``              有专用引擎，输入齐了，**一键出图**
``blocked``           有引擎但输入不齐（通常是还没跑分析），说清缺什么
``prefill``           没有专用引擎，但列能绑上 → 跳到科研作图页并预填
``manual``            卡片是工具页 / 需要矩阵文件 → 只能人工，给出入口
====================  ================================================
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from . import advisor, chart_catalog, paper_plan
from .analysis_service import UPLOADS_DIR, inspect_file
from .backfill import find_runs

# ---------------------------------------------------------------------------
# 一、专用引擎：一次调用产出一组图
# ---------------------------------------------------------------------------
# 每项都写清 ``provides``——**只声明实测确认过的产物**。多写一张图不会报错，
# 但会让用户点了「一键出图」却少一张，然后回来问为什么。
FAMILIES: dict[str, dict[str, Any]] = {
    "pred_eval": {
        "label": "预测模型评价",
        "entry": "kunai_std.stats.prediction:prediction_model",
        "provides": ("roc", "calibration", "dca"),
        "outs": ("figures/roc.png", "figures/calibration.png", "figures/dca.png"),
        "need_text": "结局列（0/1）+ 预测概率列",
        "why": "一次调用同时出 ROC、校准曲线、DCA 三张，是三张图里最省事的来源",
    },
    "roc_multi": {
        "label": "多模型 ROC",
        "entry": "kunai_std.viz.advanced:advanced",
        "preset": {"kind": "roc_multi"},
        "provides": ("roc_multi",),
        "outs": ("figures/roc_multi.png",),
        "need_text": "结局列（0/1）+ ≥2 列预测概率",
        "why": "把多个模型的概率列画在同一张 ROC 上，配 DeLong 检验",
    },
    "survival": {
        "label": "生存分析（KM+Cox）",
        "entry": "kunai_std.stats.survival:survival_analysis",
        "preset": {"plot": True},
        "provides": ("km",),
        "outs": ("figures/km_curve.png",),
        "need_text": "随访时间 + 结局事件（+ 可选分组列）",
        "why": "KM 曲线与 Cox 的 HR 一起给，结果段一次拿全",
    },
}

#: 图 id → 引擎。**只登记实测产出过的图**；没登记的走卡片绑定。
CHART_FAMILY: dict[str, str] = {
    "roc": "pred_eval",
    "calibration": "pred_eval",
    "dca": "pred_eval",
    "roc_multi": "roc_multi",
    "km": "survival",
}

#: 字段名 → 角色。名字沿用各卡片自己的字段名（与后端命令参数名一致）。
ROLE_OF_FIELD: dict[str, str] = {
    "y": "outcome",
    "outcome": "outcome",
    "event": "event",
    "status": "event",
    "label": "group",
    "by": "group",
    "x": "group",
    "group": "group",
    "exposure": "group",
    "time": "time",
    "duration": "time",
    "prob": "prob",
    "cols": "numeric_multi",
    "vars": "numeric_multi",
    "features": "numeric_multi",
    "covariates": "numeric_multi",
    "xs": "numeric_multi",
    "candidates": "numeric_multi",
    "items": "numeric_multi",
    "subgroups": "categorical_multi",
    "data": "matrix",
    "rows": "rows",
    "expr": "matrix",
}

#: 可以不填的字段：不填不影响「能不能出图」，只影响图的样式。
OPTIONAL_FIELDS = {"covariates", "subgroups", "rule", "top", "method", "title",
                   "fmt", "n_bins", "size", "k", "value", "alt"}

#: 参数里出现这些列名时一定是错的（把时间当指标画进箱线图这类）。
_NEVER_METRIC = {"id", "time", "duration", "event", "status"}

_DISCLAIMER = (
    "配图方案只做「能不能出、缺什么」的判断与字段预填；"
    "图上的数字全部来自你自己的数据，平台不生成任何数值，也不改写图注。"
)


# ---------------------------------------------------------------------------
# 二、预测产物：ROC/校准/DCA 的概率列从哪来
# ---------------------------------------------------------------------------
def collect_prob(file_id: str) -> dict[str, Any] | None:
    """找这份数据跑出来的预测概率（``predictions.xlsx``）。

    概率列只存在于分析产物里——这是 ROC / 校准 / DCA 的硬前置。
    没有它就不该说「可以出图」，所以要明确返回 ``None`` 让上游标 ``blocked``。
    """
    for run in find_runs(file_id):
        p = Path(run["dir"]) / "predictions.xlsx"
        if not p.is_file():
            continue
        try:
            import pandas as pd

            df = pd.read_excel(p)
        except Exception:  # noqa: BLE001 - 产物损坏时当作没有，不猜列
            continue
        cols = [str(c) for c in df.columns]
        probs = [c for c in cols if c.lower().endswith("_prob")]
        if not probs:
            continue
        y = next((c for c in cols if c.lower() in ("true_label", "y", "label", "outcome")), None)
        if y is None:
            continue
        return {
            "run_id": run["run_id"],
            "task_id": run["task_id"],
            "path": p,
            "y": y,
            "probs": probs,
            "rows": int(df.shape[0]),
        }
    return None


# ---------------------------------------------------------------------------
# 三、列绑定：字段 → 真实列名
# ---------------------------------------------------------------------------
def _first_binary(columns: list[dict], exclude: set[str]) -> str | None:
    for c in columns:
        n = str(c["name"])
        if n in exclude:
            continue
        if int(c.get("n_unique") or 0) == 2 and c.get("dtype") in ("numeric", "categorical"):
            return n
    return None


def _first_numeric_metric(columns: list[dict], exclude: set[str]) -> str | None:
    """挑一个「像指标」的连续列：排除 id / 时间 / 事件，优先高基数的。"""
    cands = [c for c in columns
             if str(c["name"]) not in exclude
             and c.get("dtype") == "numeric"
             and int(c.get("n_unique") or 0) > 10
             and not advisor._match(str(c["name"]), advisor.LEXICON["time"])]
    if not cands:
        return None
    cands.sort(key=lambda c: -int(c.get("n_unique") or 0))
    return str(cands[0]["name"])


def _metrics(columns: list[dict], ident: dict, limit: int = 8) -> list[str]:
    """可用于建模/作图的连续指标列（排除 id、时间、事件、结局）。"""
    drop = {ident.get("id_col"), ident.get("duration_col"),
            ident.get("event_col"), ident.get("outcome_col"), ident.get("label_col")}
    out = [str(c["name"]) for c in columns
           if c.get("dtype") == "numeric"
           and int(c.get("n_unique") or 0) > 2
           and str(c["name"]) not in drop
           and not advisor._match(str(c["name"]), advisor.LEXICON["id"])]
    return out[:limit]


def _resolve_role(role: str, columns: list[dict], ident: dict,
                  prob: dict[str, Any] | None) -> tuple[Any, str]:
    """返回 ``(绑定值, 说明)``；绑定失败时值为 ``None`` 并说明原因。"""
    if role == "outcome":
        for key in ("outcome_col", "event_col"):
            v = ident.get(key)
            if v:
                return v, f"取 {key} 识别出的「{v}」"
        v = _first_binary(columns, {ident.get("id_col"), ident.get("duration_col")})
        return (v, f"取唯一二分类列「{v}」") if v else (None, "没有二分类结局列（0/1）")
    if role == "event":
        v = ident.get("event_col")
        if v:
            return v, f"结局事件列「{v}」"
        v = _first_binary(columns, {ident.get("id_col"), ident.get("duration_col")})
        return (v, f"取唯一二分类列「{v}」") if v else (None, "没有 0/1 事件列")
    if role == "time":
        v = ident.get("duration_col")
        return (v, f"随访时间列「{v}」") if v else (None, "没有识别到随访时间列")
    if role == "group":
        v = ident.get("group_col") or ident.get("exposure_col")
        if v:
            return v, f"分组列「{v}」"
        for c in columns:
            n = str(c["name"])
            if 2 <= int(c.get("n_unique") or 0) <= 6 and n not in (
                    ident.get("event_col"), ident.get("duration_col"), ident.get("id_col")):
                return n, f"取低基数列「{n}」"
        return None, "没有可作分组的分类列"
    if role == "prob":
        if not prob:
            return None, "还没有预测概率列——先跑一次「机器学习建模」或「预测建模」"
        return prob["probs"][0], f"用 {prob['task_id']} 产出的「{prob['probs'][0]}」"
    if role == "numeric_multi":
        v = _metrics(columns, ident)
        return (v, f"{len(v)} 个连续指标") if v else (None, "没有连续指标列")
    if role == "numeric_one":
        v = _first_numeric_metric(columns, set())
        return (v, f"连续列「{v}」") if v else (None, "没有连续列")
    if role == "categorical_multi":
        drop = {ident.get("event_col"), ident.get("duration_col"), ident.get("id_col")}
        v = [str(c["name"]) for c in columns
             if 2 <= int(c.get("n_unique") or 0) <= 6 and str(c["name"]) not in drop][:3]
        return (v, f"{len(v)} 个分类变量") if v else ([], "没有可作亚组的分类列")
    return None, "这类参数需要专门的数据文件，不是普通临床表"


def bind_fields(fields: Iterable[dict], columns: list[dict], ident: dict,
                prob: dict[str, Any] | None) -> tuple[dict, list[dict]]:
    """把卡片字段映射成真实列名。返回 ``(fills, unbound)``。"""
    fills: dict[str, Any] = {}
    unbound: list[dict] = []
    for f in fields:
        name = str(f.get("name") or "")
        if not name:
            continue
        role = ROLE_OF_FIELD.get(name)
        if role is None:
            if name not in OPTIONAL_FIELDS:
                unbound.append({"field": name, "label": f.get("label") or name,
                                "reason": "未知字段，无法自动绑定"})
            continue
        val, why = _resolve_role(role, columns, ident, prob)
        if val is None or (isinstance(val, list) and not val):
            if name in OPTIONAL_FIELDS:
                continue
            unbound.append({"field": name, "label": f.get("label") or name, "reason": why})
            continue
        fills[name] = val
    return fills, unbound


# ---------------------------------------------------------------------------
# 四、主流程
# ---------------------------------------------------------------------------
def _upload_relpath(file_id: str) -> str | None:
    """上传文件的仓库相对路径（caps 的 ``data`` 参数吃这种写法）。"""
    hits = sorted(UPLOADS_DIR.glob(f"{file_id}.*"))
    if not hits:
        return None
    try:
        root = Path(__file__).resolve().parents[2]
        return hits[0].relative_to(root).as_posix()
    except ValueError:
        return None


def _artifact_relpath(p: Path) -> str | None:
    try:
        root = Path(__file__).resolve().parents[2]
        return p.relative_to(root).as_posix()
    except ValueError:
        return None


def _figure_entry(chart_id: str, columns: list[dict], ident: dict,
                  prob: dict[str, Any] | None, up_ref: str | None) -> dict[str, Any]:
    """单张图的判定。"""
    card = chart_catalog.find(chart_id)
    if card is None:
        return {"chart": chart_id, "name": chart_id, "status": "blocked",
                "status_label": "图库里没有这张图", "hint": "路线配置里引用了不存在的图 id"}

    base = {"chart": chart_id, "name": card["name"], "cat": card.get("cat"),
            "need": card.get("need") or ""}

    # -- 1) 有专用引擎：只看输入齐不齐
    fam_id = CHART_FAMILY.get(chart_id)
    if fam_id:
        fam = FAMILIES[fam_id]
        if fam_id == "pred_eval" or fam_id == "roc_multi":
            need_prob = 2 if fam_id == "roc_multi" else 1
            if not prob:
                return {**base, "family": fam_id, "status": "blocked",
                        "status_label": "需要先跑预测建模",
                        "hint": f"这张图要用预测概率。先跑一次「机器学习建模」，"
                                f"产出 predictions.xlsx 后这里就能一键出图。",
                        "action": {"kind": "run_analysis", "task": "ml_model"},
                        "engine": fam["entry"]}
            if len(prob["probs"]) < need_prob:
                return {**base, "family": fam_id, "status": "blocked",
                        "status_label": f"概率列不足（{len(prob['probs'])}/{need_prob}）",
                        "hint": "多模型 ROC 至少需要两个模型；换一个多模型任务再跑。",
                        "engine": fam["entry"]}
            ref = _artifact_relpath(prob["path"])
            if not ref:
                return {**base, "family": fam_id, "status": "blocked",
                        "status_label": "产物不在仓库内",
                        "hint": "预测产物不在仓库目录内，科研作图引擎读不到。",
                        "engine": fam["entry"]}
            params = {"y": prob["y"], "prob": prob["probs"][0]}
            if fam_id == "roc_multi":
                params = {"y": prob["y"], "cols": prob["probs"][:6],
                          "kind": "roc_multi"}
                params.update(fam.get("preset") or {})
            params = {**{k: v for k, v in (fam.get("preset") or {}).items()}, **params}
            return {**base, "family": fam_id, "status": "auto",
                    "status_label": f"可一键出图（{len(fam['provides'])} 张）",
                    "hint": fam["why"], "engine": fam["entry"],
                    "data": ref, "fills": params, "produces": list(fam["provides"]),
                    "outs": list(fam["outs"]),
                    "source": f"分析产物 {prob['run_id']} · {prob['path'].name}"}

        if fam_id == "survival":
            t, tw = _resolve_role("time", columns, ident, prob)
            e, ew = _resolve_role("event", columns, ident, prob)
            if not t or not e:
                miss = "、".join(x for x, y in ((tw, t), (ew, e)) if not y)
                return {**base, "family": fam_id, "status": "blocked",
                        "status_label": "缺生存分析所需的列",
                        "hint": f"{miss}。KM 曲线必须有随访时间与 0/1 事件列，"
                                f"缺任何一列都做不出删失曲线。",
                        "engine": fam["entry"]}
            g, _ = _resolve_role("group", columns, ident, prob)
            params = {"time": t, "event": e, **({"group": g} if g else {})}
            params = {**(fam.get("preset") or {}), **params}
            return {**base, "family": fam_id, "status": "auto",
                    "status_label": "可一键出图（KM + Cox）",
                    "hint": fam["why"], "engine": fam["entry"],
                    "data": up_ref, "fills": params, "produces": list(fam["provides"]),
                    "outs": list(fam["outs"]), "source": "上传的原始数据"}

    # -- 2) 没有专用引擎：看卡片能不能绑列
    if card.get("tool"):
        return {**base, "status": "manual", "status_label": "工具页内手工出图",
                "hint": f"这张卡由「{card['name']}」工具页接管，页内选列后出图。",
                "action": {"kind": "open_card", "chart": chart_id}}

    if card.get("entry"):
        fills, unbound = bind_fields(card.get("fields") or [], columns, ident, prob)
        if unbound:
            return {**base, "status": "blocked", "status_label": "有字段绑不上",
                    "hint": "、".join(f"{u['label']}：{u['reason']}" for u in unbound),
                    "unbound": unbound, "fills": fills,
                    "action": {"kind": "open_card", "chart": chart_id}}
        if not up_ref:
            return {**base, "status": "manual", "status_label": "数据文件不可用",
                    "hint": "上传文件已不在 var/uploads 里，请重新上传。",
                    "action": {"kind": "open_card", "chart": chart_id}}
        return {**base, "status": "prefill", "status_label": "可带数据去作图",
                "hint": "字段已按你的列名预填，进页面确认后点运行。",
                "card": chart_id, "data": up_ref, "fills": fills,
                "engine": card["entry"]}

    return {**base, "status": "blocked", "status_label": "平台暂无此图的引擎",
            "hint": card.get("alt") or "这张卡只登记了需求，尚未接入可执行命令。"}


def build(file_id: str, plan_id: str | None = None,
          overrides: dict | None = None) -> dict[str, Any]:
    """生成配图方案。``plan_id`` 为空时取匹配度最高的路线。"""
    preview = inspect_file(file_id)
    columns = preview["columns"]
    rows = int(preview["rows"])
    ident = advisor.detect_columns(columns, rows)
    profile = advisor.build_profile(columns, rows, overrides or {})

    plans = paper_plan.plans(profile)
    if not plans:
        return {"ok": False, "reason": "这份数据没有匹配到任何论文路线，先看「论文路线」的候选",
                "stats": {"total": 0}}
    plan = next((p for p in plans if p["id"] == plan_id), None) if plan_id else plans[0]
    if plan is None:
        raise KeyError(f"没有这条路线：{plan_id}")

    prob = collect_prob(file_id)
    up_ref = _upload_relpath(file_id)

    figs = [_figure_entry(f["chart"], columns, ident, prob, up_ref)
            for f in plan["figures"]]
    # 同一张图可能被两条路线各列一次；按 chart 去重，保留第一次判定
    seen, uniq = set(), []
    for f in figs:
        if f["chart"] in seen:
            continue
        seen.add(f["chart"])
        uniq.append(f)

    by = {"auto": 0, "prefill": 0, "manual": 0, "blocked": 0}
    for f in uniq:
        by[f["status"]] = by.get(f["status"], 0) + 1

    return {
        "ok": True,
        "file_id": file_id,
        # 列名与行数一起返回：前端拿它做「带数据去作图」的 handoff，
        # 少了列名，跳转过去的页面字段选择器是空的，预填也落不下去。
        "columns": [str(c["name"]) for c in columns],
        "rows": rows,
        "plan": {"id": plan["id"], "label": plan["label"],
                 "fit_pct": plan["fit_pct"]},
        "figures": uniq,
        "stats": {
            "total": len(uniq),
            "auto": by["auto"], "prefill": by["prefill"],
            "manual": by["manual"], "blocked": by["blocked"],
            "ready": by["auto"] + by["prefill"],
            "has_prob": bool(prob),
        },
        "artifact": ({"run_id": prob["run_id"], "task": prob["task_id"],
                      "probs": prob["probs"], "rows": prob["rows"]} if prob else None),
        "disclaimer": _DISCLAIMER,
    }


def runnable(report: dict[str, Any]) -> list[dict[str, Any]]:
    """从方案里挑出「能一键出图」的条目，按引擎去重。

    同一引擎产多张图时只跑一次（ROC/校准/DCA 常来自同一次调用）——
    跑三次不仅慢，还会在「运行记录」里留下三条看起来重复的任务。
    """
    out: dict[str, dict[str, Any]] = {}
    for f in report.get("figures") or []:
        if f.get("status") != "auto":
            continue
        fam = f.get("family")
        if fam in out:
            out[fam]["charts"].append(f["chart"])
            continue
        out[fam] = {"family": fam, "entry": f["engine"], "data": f.get("data"),
                    "fills": dict(f.get("fills") or {}), "charts": [f["chart"]],
                    "outs": list(f.get("outs") or [])}
    return list(out.values())
