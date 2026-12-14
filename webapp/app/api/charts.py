"""科研作图 API：图库目录 + 单条模板（含可填字段的最终类型）。

与 ``/api/caps`` 的分工
-----------------------
* caps：任意命令的原始参数表单（185 条，工程视角）；
* charts：把其中「能出图」的挑出来，按图的用途重新组织，字段只留 2–4 个（医生视角）。

图库任务复用 caps，独立的表格分析直接返回数值结果和图表。
"""
from __future__ import annotations

import csv
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import ability_catalog, cap_catalog, chart_catalog, hidden_items

router = APIRouter(prefix="/api/charts", tags=["charts"])


class AnalysisInput(BaseModel):
    text: str


@router.get("/analysis/{method}/example")
def analysis_example(method: str):
    from ..fig_analysis import METHODS, example
    if method not in METHODS:
        raise HTTPException(404, "未知分析方法")
    return {"ok": True, "text": example(method)}


@router.post("/analysis/{method}")
def run_analysis(method: str, payload: AnalysisInput):
    from ..fig_analysis import analyze
    try:
        return analyze(method, payload.text)
    except KeyError as exc:
        message = f"缺少必需字段 {exc}，请对照示例表头"
    except (ValueError, TypeError, ArithmeticError, csv.Error) as exc:
        message = f"请检查输入数据。{exc}"
    except ImportError as exc:
        message = f"本地计算环境缺少依赖 {exc.name}"
    return JSONResponse({"ok": False, "error": message}, status_code=422)


def _enrich(chart: dict, caps: dict) -> dict:
    """把模板字段与真实签名对齐：类型、枚举、默认值都以后端命令为准。

    这样模板只声明「要一个分组列」，至于它是 ``column`` 还是 ``columns``、
    下拉里有哪几个选项，全部由命令签名决定，不会出现模板与实现两套说法。
    """
    cap = caps.get(chart["entry"]) if chart.get("entry") else None
    if cap is None:
        return {**chart, "params": {}, "needs": []}
    by_name = {p["name"]: p for p in cap["params"]}
    fields = []
    for f in chart["fields"]:
        meta = by_name.get(f["name"], {})
        item = {**f}
        # 控件形态由模板的 role 决定，签名只补 枚举/默认值：
        # 饼图的 value 在签名里只是普通字符串参数，但医生要选的是"哪一列"，
        # 按签名渲染成文本框就会逼人手动敲列名。
        role = f.get("role") or "text"
        if f.get("type"):
            item["type"] = f["type"]
        elif meta.get("type") == "select" and role != "column":
            item["type"] = "select"
        elif role in ("data", "column", "columns"):
            item["type"] = role
        else:
            item["type"] = meta.get("type") or "text"
        item["choices"] = meta.get("choices") or []
        item["default"] = meta.get("default")
        # 模板可以覆盖签名里的"可选"：gallery 的签名为了一个入口画 28 张图，
        # 所有列参数都带默认值，但一张图的主字段其实是必填的。
        if f.get("required") is not None:
            item["required"] = bool(f["required"])
        else:
            item["required"] = bool(meta.get("required", True))
        item.setdefault("hint", "")
        fields.append(item)
    return {**chart, "fields": fields, "cap_desc": cap.get("desc", ""),
            "needs": cap.get("needs", []), "error": cap.get("error")}


@router.get("/catalog")
def catalog():
    data = chart_catalog.catalog()
    caps = {c["entry"]: c for c in cap_catalog.catalog()["caps"]}
    # 管理员隐藏的图表不进图库，分类计数与总数按剩余条目重算
    visible = hidden_items.drop("figures", data["charts"])
    counts: dict[str, int] = {}
    for c in visible:
        counts[c["cat"]] = counts.get(c["cat"], 0) + 1
    charts = [_enrich(c, caps) for c in visible]
    return {"ok": True, **{**data, "charts": charts, "n_total": len(visible),
                           "n_ready": sum(1 for c in visible if c["ready"]),
                           "cats": [{**k, "count": counts.get(k["id"], 0)} for k in data["cats"]]}}


@router.get("/abilities")
def abilities():
    """能力清单：按「能力」而不是命令组织，每条给出 ready / data / planned。

    必须注册在 ``/{cid}`` 之前：FastAPI 按声明顺序匹配，否则 ``/abilities``
    会被当成一个 chart id，回 404。
    """
    data = ability_catalog.catalog()
    charts = {c["id"] for c in chart_catalog.CHARTS}
    # ready 的条目必须指向真实模板，避免清单里出现死链接
    for a in data["abilities"]:
        if a["status"] == "ready" and a.get("chart") and a["chart"] not in charts:
            a["status"] = "planned"
            a["note"] = (a.get("note") or "") + "（模板缺失，已降级为待接入）"
    return {"ok": True, **data}


@router.get("/{cid}")
def detail(cid: str):
    chart = chart_catalog.find(cid)
    if chart is None:
        raise HTTPException(404, f"没有这张图：{cid}")
    caps = {c["entry"]: c for c in cap_catalog.catalog()["caps"]}
    return {"ok": True, "chart": _enrich(chart, caps)}


@router.get("/-/selfcheck")
def selfcheck():
    """模板与命令签名的一致性自检（新增命令后最容易忘的一步）。"""
    problems = chart_catalog.validate()
    return {"ok": not problems, "problems": problems,
            "n_charts": len(chart_catalog.CHARTS)}
