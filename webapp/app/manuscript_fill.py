# -*- coding: utf-8 -*-
"""把已跑分析的真实数值填进稿件骨架。

与 :mod:`backfill` 的分工：

* ``backfill`` 回答「跑出了哪些数」，只读、只列、不改稿件；
* 本模块回答「这些数各自落到稿件的哪一格」，并给每个数打**溯源标记**。

三条硬规则（都有测试守着）：

1. **位置不能唯一确定就不填。** 列的主题从表头文本识别；识别不出、或需要
   「按顺序猜组别」（表头写「确诊组 / 非确诊组」，产物只给 ``0 / 1``）的，
   一律留 ``【待填】`` 并进未填清单——**猜错方向的组间数值比空白危险得多**，
   它会让一张表看起来完整却把两组对调了。
2. **sha256 与登记值不符的条目不填。** 产物可能被手改过，写进稿件等于拿结论冒险；
   这类条目只在清单里出现，不进正文。
3. **只转录产物里的字符串**，不做计算、不四舍五入、不做单位换算、不合并单元格。

标记格式 ``⟨Mn⟩``，附录给「标记 → 数值 → 产物 → run → sha256」的对照表。
"""
from __future__ import annotations

import re
from typing import Any

from . import backfill, manuscript

PH = manuscript.PH


# ---------------------------------------------------------------------------
# 一、列主题识别
# ---------------------------------------------------------------------------
_LABEL_KEYS = ("变量", "指标", "项目", "终点", "特征")

#: 列可能同时具备多个主题（如「总体（n = 【待填】）」既是总体列、表头又含 n 位）。
def col_flags(col: str) -> set[str]:
    """从表头文本判定这一列的用途。识别不出的列一律空着。"""
    c = str(col).replace(" ", "").replace("　", "")
    low = c.lower()
    f: set[str] = set()
    if any(k in c for k in _LABEL_KEYS):
        f.add("label")
    if "n=" in low or "n＝" in c:
        f.add("has_n")
    if "总体" in c or "全部" in c or "合计" in c:
        f.add("overall")
    if low.startswith("p") or "p值" in low or "p<" in low or "p=" in low:
        f.add("p")
    if "未校正" in c or "单因素" in c or "crude" in low or "unadjust" in low:
        f.add("unadj")
    if any(k in c for k in ("hr", "HR", "OR", "RR")) or "效应量" in c:
        f.add("estimate")
    if "auc" in low:
        f.add("auc")
    if "敏感度" in c or "灵敏度" in c or "sensitivity" in low:
        f.add("se")
    if "特异度" in c or "specificity" in low:
        f.add("sp")
    if "截断值" in c or "阈值" in c or "cutoff" in low or "cut-off" in low:
        f.add("cut")
    return f


# ---------------------------------------------------------------------------
# 二、溯源标记
# ---------------------------------------------------------------------------
class _Marks:
    """按出现顺序编号 ``M1…Mn``，同时累积附录所需的行。"""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self._n = 0
        self._by_key: dict[tuple[str, str], str] = {}
        self._where: dict[str, list[str]] = {}
        self.slots: set[str] = set()

    def tag(self, item: dict[str, Any], where: str) -> str:
        """同一来源（slot + run）只发一个编号，多处出现复用同一标记。

        去重不是为了省行数：同一个数在表格与结果段各出现一次，若给两个编号，
        核对时要分别确认两遍，等于凭噪声制造工作量。
        """
        src = item.get("source", {})
        self.slots.add(str(item.get("slot", "")))
        key = (str(item.get("slot", "")), str(src.get("run_id", "")))
        mid = self._by_key.get(key)
        if mid is None:
            self._n += 1
            mid = f"M{self._n}"
            self._by_key[key] = mid
            self.rows.append({
                "mark": f"⟨{mid}⟩",
                "label": item.get("label", ""),
                "value": item.get("display", ""),
                "where": where,
                "artifact": src.get("artifact", ""),
                "sheet": src.get("sheet", ""),
                "run_id": src.get("run_id", ""),
                "task_id": src.get("task_id", ""),
                "sha256": (src.get("sha256") or "")[:12],
            })
            self._where[mid] = [where]
        else:
            arr = self._where.setdefault(mid, [])
            if where not in arr:
                arr.append(where)
        return f"⟨{mid}⟩"

    def where_of(self, mid: str) -> list[str]:
        return self._where.get(mid, [])


# ---------------------------------------------------------------------------
# 三、按 slot 建索引
# ---------------------------------------------------------------------------
_SLOT_GROUP = re.compile(r"^t1g_(.+)_([^_]+)$")
_SLOT_T1 = re.compile(r"^t1_(.+)$")
_SLOT_T1P = re.compile(r"^t1_(.+)_p$")
_SLOT_COX = re.compile(r"^cox_(.+)_(hr|p)$")
_SLOT_LOGIT = re.compile(r"^logit_(uni|multi)_(.+?)(_p)?$")

_EVAL_COLS = ("sensitivity", "specificity", "threshold", "ppv", "npv",
              "f1", "accuracy", "auc")


def _index(items: list[dict[str, Any]]) -> dict[str, Any]:
    idx: dict[str, Any] = {
        "slot": {it["slot"]: it for it in items},
        "desc": {}, "t1": {}, "t1_p": {}, "t1_grp": {},
        "cox": {}, "logit_uni": {}, "logit_multi": {}, "eval": {},
        "n_total": None,
    }
    for it in items:
        s = it["slot"]
        if s == "n_total":
            idx["n_total"] = it
            continue
        if s.startswith("desc_"):
            idx["desc"][s[5:]] = it
            continue
        m = _SLOT_GROUP.match(s)
        if m:
            idx["t1_grp"].setdefault(m.group(1), {})[m.group(2)] = it
            continue
        m = _SLOT_T1P.match(s)
        if m:
            idx["t1_p"][m.group(1)] = it
            continue
        m = _SLOT_T1.match(s)
        if m:
            idx["t1"][m.group(1)] = it
            continue
        m = _SLOT_COX.match(s)
        if m:
            idx["cox"].setdefault(m.group(1), {})[m.group(2)] = it
            continue
        m = _SLOT_LOGIT.match(s)
        if m and m.group(2):
            key = "logit_uni" if m.group(1) == "uni" else "logit_multi"
            idx[key].setdefault(m.group(2), {})["p" if m.group(3) else "est"] = it
            continue
        if s.startswith("eval_"):
            rest = s[5:]
            for c in _EVAL_COLS:
                if rest.startswith(c + "_"):
                    idx["eval"].setdefault(rest[len(c) + 1:], {})[c] = it
                    break
    return idx


# ---------------------------------------------------------------------------
# 四、表格行
# ---------------------------------------------------------------------------
def _cell(value: str | None, item: dict[str, Any] | None, where: str,
          mk: _Marks) -> str:
    """把一个值渲染成单元格。没有值就留占位符。"""
    if item is None or not str(value or "").strip():
        return PH
    if not item.get("source", {}).get("trusted"):
        return PH          # 校验未通过：不填，只在清单里出现
    return f"{value} {mk.tag(item, where)}"


def _rows_baseline(idx: dict[str, Any], cols: list[str], mk: _Marks,
                   title: str) -> tuple[list[list[str]], list[str]]:
    """表 1：变量 / 总体 / 组间 P。分组列（含 n 位但非总体）不填。"""
    flags = [col_flags(c) for c in cols]
    order: list[str] = []
    for v in list(idx["desc"]) + list(idx["t1_p"]) + list(idx["t1"]):
        if v not in order:
            order.append(v)
    if not order:
        return [], []

    warns: list[str] = []
    group_cols = [i for i, f in enumerate(flags)
                  if "has_n" in f and "overall" not in f]
    if group_cols:
        warns.append(
            f"「{title}」的表头按分组拆成了 {len(group_cols)} 列，"
            "但产物只给「组0 vs 组1」的合并字符串，无法安全拆分方向，这几列留空。"
            "需要填时请打开 table1.xlsx 按分组列取值。")

    rows: list[list[str]] = []
    for v in order:
        row: list[str] = []
        for i, f in enumerate(flags):
            if "label" in f:
                row.append(v)
            elif "overall" in f:
                row.append(_cell((idx["desc"].get(v) or {}).get("display"),
                                 idx["desc"].get(v), f"{title}·{v}", mk))
            elif "p" in f:
                it = idx["t1_p"].get(v)
                row.append(_cell(it.get("display") if it else None, it,
                                 f"{title}·{v}", mk))
            else:
                row.append(PH)
        rows.append(row)
    return rows, warns


def _binary_as_continuous(idx: dict[str, Any]) -> list[str]:
    """二元变量被按「中位数 [IQR]」描述时提醒——表 1 里这么写会被审稿人要求改 n(%)。

    判据只用产物自身：描述统计出现 ``[0.00-1.00]`` 或 ``[0-1]`` 这类区间，
    说明该变量取值只有 0/1，用中位数描述是选错了统计量。
    """
    bad = []
    for v, it in idx["desc"].items():
        disp = str(it.get("display") or "")
        if "[0.00-1.00]" in disp or "[0-1]" in disp or "[0.00 - 1.00]" in disp:
            bad.append(v)
    if not bad:
        return []
    return ["下列变量取值只有 0/1，但描述统计给的是中位数 [IQR]："
            + "、".join(bad[:8])
            + "。表 1 里二元变量应写 n(%)，请回原始数据重算这一行——"
              "系统只转录产物，不改统计量。"]


def _rows_cox(idx: dict[str, Any], cols: list[str], mk: _Marks,
              title: str) -> tuple[list[list[str]], list[str]]:
    """表 2（预后/干预）：按模型分行。产物本身就是 Model1/2/3，首列填模型名。"""
    if not idx["cox"]:
        return [], []
    flags = [col_flags(c) for c in cols]
    rows: list[list[str]] = []
    for model, d in idx["cox"].items():
        hr, pv = d.get("hr"), d.get("p")
        label = (hr or pv or {}).get("label", model).split(" 的 ")[0]
        row: list[str] = []
        for f in flags:
            if "label" in f:
                # 模型名不是转录来的数字，不挂标记——标记只标在数值上，
                # 否则一行里出现两个同样的编号，读者会以为填了两处
                row.append(label)
            elif "estimate" in f:
                row.append(_cell(hr.get("display") if hr else None, hr,
                                 f"{title}·{label}", mk))
            elif "p" in f:
                row.append(_cell(pv.get("display") if pv else None, pv,
                                 f"{title}·{label}", mk))
            else:
                row.append(PH)
        rows.append(row)
    warns = ["「{}」的产物按**模型**分行（Model1/2/3 分别对应不同校正集），"
             "首列填的是模型名，不是暴露变量名；投稿前请改成「模型 1（校正 X）」。".format(title)]
    return rows, warns


def _rows_ml_eval(idx: dict[str, Any], cols: list[str], mk: _Marks,
                  title: str) -> tuple[list[list[str]], list[str]]:
    """表 2（诊断）：按模型分行，填截断值 / 敏感度 / 特异度 / AUC。"""
    if not idx["eval"]:
        return [], []
    flags = [col_flags(c) for c in cols]
    rows: list[list[str]] = []
    for model, d in idx["eval"].items():
        row: list[str] = []
        for f in flags:
            if "label" in f:
                row.append(model)
            elif "cut" in f:
                row.append(_cell((d.get("threshold") or {}).get("display"),
                                 d.get("threshold"), f"{title}·{model}", mk))
            elif "se" in f:
                row.append(_cell((d.get("sensitivity") or {}).get("display"),
                                 d.get("sensitivity"), f"{title}·{model}", mk))
            elif "sp" in f:
                row.append(_cell((d.get("specificity") or {}).get("display"),
                                 d.get("specificity"), f"{title}·{model}", mk))
            elif "auc" in f:
                row.append(_cell((d.get("auc") or {}).get("display"),
                                 d.get("auc"), f"{title}·{model}", mk))
            else:
                row.append(PH)
        rows.append(row)
    warns = ["「{}」的 AUC 取自模型评估产物；**似然比（LR+/LR−）需按敏感度/特异度与患病率"
             "另行计算**，系统不代算，故那两列留空。".format(title)]
    return rows, warns


def _rows_logit_uni(idx: dict[str, Any], cols: list[str], mk: _Marks,
                    title: str) -> tuple[list[list[str]], list[str]]:
    """表 2（横断面）：只填「未校正 OR」列——多因素模型无法拆成模型 1/2/3。"""
    if not idx["logit_uni"]:
        return [], []
    flags = [col_flags(c) for c in cols]
    rows: list[list[str]] = []
    for var, d in idx["logit_uni"].items():
        est, pv = d.get("est"), d.get("p")
        row: list[str] = []
        for f in flags:
            if "label" in f:
                row.append(var)
            elif "estimate" in f and "unadj" in f:
                row.append(_cell(est.get("display") if est else None, est,
                                 f"{title}·{var}", mk))
            elif "p" in f and "unadj" in f:
                row.append(_cell(pv.get("display") if pv else None, pv,
                                 f"{title}·{var}", mk))
            else:
                row.append(PH)
        rows.append(row)
    warns = ["「{}」只填了「未校正 OR」列。产物的多因素结果是**一个**模型，"
             "模板要的模型 1/2/3 是三个不同校正集，无法对应；"
             "如需逐级校正，请按不同协变量组合分别运行 logistic。".format(title)]
    return rows, warns


#: plan_id → 表 2 用哪个行构造器
_T2_BUILDER = {
    "prognosis": "cox",
    "intervention": "cox",
    "diagnosis": "ml_eval",
    "association": "logit_uni",
}


# ---------------------------------------------------------------------------
# 五、结果段（自动生成，只转录不造句）
# ---------------------------------------------------------------------------
def _baseline_prose(idx: dict[str, Any], mk: _Marks, limit: int = 12) -> list[str]:
    """表 1 的紧凑叙述：「年龄：0 = 58.0，1 = 59.2（P=0.83）」。

    这里**保留产物原样的组标签（0 / 1）**，不翻译成「确诊组 / 非确诊组」——
    组标签与临床组名的对应关系只有作者知道，替它翻译就是制造错误。
    """
    L: list[str] = []
    vars_ = list(idx["t1_grp"])
    for v in vars_[:limit]:
        gd = idx["t1_grp"][v]
        usable = {g: it for g, it in gd.items() if it.get("source", {}).get("trusted")}
        if not usable:
            continue
        parts = [f"组 {g} = {usable[g]['display']} {mk.tag(usable[g], '结果段·表1分组数值')}"
                 for g in sorted(usable)]
        pitem = idx["t1_p"].get(v)
        pstr = ""
        if pitem and pitem.get("source", {}).get("trusted"):
            pstr = f"（P = {pitem['display']} {mk.tag(pitem, '结果段·表1组间 P')}）"
        L.append(f"- {v}：{'，'.join(parts)}{pstr}")
    if len(vars_) > limit:
        L.append(f"- （另有 {len(vars_) - limit} 个变量未列出，见上表 1）")
    if L:
        L.append("")
        L.append("> 组标签（0 / 1）保留产物原样，**未替作者翻译成临床组名**——"
                 "标签与「确诊组 / 非确诊组」的对应关系请自行确认后改写。")
        L.append("")
    return L


def _results_block(items: list[dict[str, Any]], mk: _Marks,
                   filled_baseline: int, skipped_groups: list[str],
                   idx: dict[str, Any] | None = None) -> list[str]:
    L: list[str] = ["\n## 三之二、结果（依据已跑分析自动填入）\n"]
    if not items:
        L.append("> 该数据尚未跑过分析，本节暂无内容。跑完分析后重新生成即可。\n")
        return L
    L.append("> 本节数值由系统从 `var/analysis/` 的真实产物**逐字转录**，每项带 ``⟨Mn⟩`` "
             "溯源标记（见文末附录）。**句子结构需作者按叙事需要改写**；"
             "若发现数值与产物不符，说明产物已变更，请重新生成而非手改数字。\n")

    non_groups = {"表 1 组间比较", "描述统计（表 1 素材）"}
    by: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        if it["group"] in non_groups:
            continue
        if not it.get("source", {}).get("trusted"):
            continue
        by.setdefault(it["group"], []).append(it)

    if filled_baseline:
        L.append(f"**表 1**：已填入 {filled_baseline} 个变量的组间比较（见上表）。\n")
    if idx is not None:
        L.extend(_baseline_prose(idx, mk))

    # 表 1 里 P<0.05 的变量：这是审稿人第一时间看的东西，值得单列
    sig = [it for it in items
           if it["slot"].startswith("t1_") and it["slot"].endswith("_p")
           and isinstance(it.get("value"), float) and it["value"] < 0.05
           and it.get("source", {}).get("trusted")]
    if sig:
        L.append("组间差异有统计学意义（P<0.05）的变量："
                 + "、".join(f"{it['label'].split(' 的 ')[0]}（P={it['display']}"
                             + mk.tag(it, "结果段·组间显著变量") + "）"
                            for it in sig[:10])
                 + "。\n")
    elif filled_baseline:
        L.append("组间比较中没有任何变量达到 P<0.05——若原假设是「两组存在差异」，"
                 "这本身就是结果，不要在讨论里绕开。\n")

    for g, arr in by.items():
        L.append(f"**{g}**\n")
        for it in arr:
            note = f"（{it['note']}）" if it.get("note") else ""
            L.append(f"- {it['label']}：**{it['display']}**"
                     f"{mk.tag(it, '结果段·' + g)}{note}")
        L.append("")

    if skipped_groups:
        L.append("> 以下分组因产物校验未通过而未出现在本节："
                 + "、".join(skipped_groups) + "。请先查明产物是否被改动。\n")
    return L


def _pending_lines(bf: dict[str, Any]) -> list[str]:
    """产物存在但未接入提取器的任务——明说，避免「跑过了就有」。"""
    miss = bf.get("missing", [])
    if not miss:
        return []
    L: list[str] = []
    # 「一次分析都没跑」与「跑了但取不到数」是两种完全不同的处境：
    # 前者要告诉用户去哪儿跑，后者要告诉用户缺哪一步。混成一句话就没法照做。
    no_run = [m for m in miss if m.get("reason") == "no_run"]
    if no_run:
        L.append("**这份数据还没有跑过任何分析**，因此本稿全部数值仍为 `" + PH + "`。\n")
        L.append("- 建议顺序：`descriptive` → `table1` → 用时/事件选 `cox`/`km`，"
                 "做诊断模型选 `ml_evaluate`；跑完回到这里点「填入真实数值」。")
        L.append("")
    pend = [m for m in miss if m.get("reason") in ("pending", "artifact_absent")]
    if pend:
        L.append("**尚未覆盖的分析**（跑了但本系统还不会取数，需手工从产物抄）：\n")
        for m in pend:
            L.append(f"- {m.get('message', '')}")
        L.append("")
    return L


# ---------------------------------------------------------------------------
# 六、附录：溯源图例 + AI 使用声明
# ---------------------------------------------------------------------------
def _appendix(mk: _Marks, stats: dict[str, Any]) -> list[str]:
    L: list[str] = ["\n## 九、数值溯源表\n"]
    if mk.rows:
        L.append("| 标记 | 项目 | 数值 | 出现位置 | 产物 | run | sha256（前 12 位） |")
        L.append("|---|---|---|---|---|---|---|")
        for r in mk.rows:
            sheet = f" / {r['sheet']}" if r["sheet"] else ""
            where = "；".join(mk.where_of(r["mark"][1:-1])[:3])
            L.append(f"| {r['mark']} | {r['label']} | {r['value']} | {where} "
                     f"| `{r['artifact']}{sheet}` | `{r['run_id']}` | `{r['sha256']}` |")
        L.append("")
        L.append("> 拿任一行的 `run_id` + `artifact` + `sha256` 可在 "
                 "`var/analysis/<run_id>/` 下核对该数值的原始单元格。\n")
    else:
        L.append("本次没有任何数值被填入（没有可用的分析产物，或产物校验未通过）。\n")

    L.append("## 十、AI 使用声明（可直接用于 Declarations / 投稿信）\n")
    if stats["filled"]:
        L.append(
            f"本研究的统计分析由作者在 kunai 平台完成。稿件中的 {stats['filled']} 项数值"
            f"（来自 {stats['runs_used']} 次分析运行）由系统从分析产物**机械转录**"
            "至表格与结果段，未做任何计算、修约或单位换算；"
            "每项数值附溯源标记（见上表），可回原始产物逐项核对。\n")
    else:
        L.append(
            "本研究的统计分析由作者在 kunai 平台完成。**本次未由系统填入任何数值**"
            "（该数据尚未跑过分析，或产物校验未通过），稿件中所有数字位均为人工填写。\n")
    L.append(
        "系统未参与研究设计、变量选择、统计方法决策、结果解释与结论撰写，"
        "未生成任何文献引用，也未生成表格与结果段之外的正文。\n")
    L.append("全部转录数值已由作者逐条复核（复核人：「" + PH + "」；日期：「" + PH + "」；"
             "复核方式：「逐项对照产物 / 与原始数据重跑比对」）。\n")

    L.append("## 十一、投稿前必做\n")
    for line in (
        ("逐条核对上表每一行的数值与 `var/analysis/` 下的产物一致（标记只保证转录正确，"
         "不保证分析本身正确）" if stats["filled"]
         else "先跑分析：本稿没有任何数值被填入，`【待填】` 全部需要人工填写"),
        "补齐正文中全部 `" + PH + "`——共 " + str(stats["remaining_placeholders"])
        + " 处" + (f"（其中 {stats['split_placeholders']} 处在训练集/验证集列，"
                   "需先拆分数据）" if stats.get("split_placeholders") else ""),
        "训练集 / 验证集列如要填，需先做数据拆分并重跑分析，系统不会替你分",
        "把结果段里的组标签（0 / 1）改写为临床组名——系统不替你翻译，因为只有你知道对应关系",
        "删除「数值溯源表」与正文中的 `⟨Mn⟩` 标记；AI 使用声明段落按目标期刊要求保留或改写",
        "复核结果段的文字表述——**数值是转录的，句子是你写的**，两者责任不同",
    ):
        L.append(f"- [ ] {line}")
    L.append("")
    L.append("> **不要直接投稿。** 标记齐全只说明「转录没出错」，"
             "不说明「分析设计正确」。后者只能由作者负责。\n")
    return L


# ---------------------------------------------------------------------------
# 七、主入口
# ---------------------------------------------------------------------------
# 七、主入口
# ---------------------------------------------------------------------------
def fill(file_id: str, plan_id: str, *,
         profile: dict[str, Any] | None = None,
         plan_label: str = "") -> dict[str, Any]:
    """把该文件已跑分析的真实数值填进指定路线的稿件骨架。

    返回 ``markdown``（填好的稿）、``fills``（逐项溯源）、``skipped``（拒填原因）、
    ``warnings``（方向/口径提示）与 ``stats``。
    """
    sc_out = manuscript.scaffold(plan_id, profile)
    if sc_out is None:
        return {"ok": False, "reason": f"没有这条论文路线：{plan_id}"}
    sc = sc_out["scaffold"]
    bf = backfill.collect(file_id)
    items = bf.get("items", [])
    idx = _index(items)

    skipped: list[dict[str, str]] = []
    for it in items:
        if not it.get("source", {}).get("trusted"):
            skipped.append({"slot": it["slot"], "label": it["label"],
                            "reason": "sha256 与登记值不符：产物可能被改动，不填入正文"})
    warnings: list[str] = []
    if skipped:
        warnings.append(f"有 {len(skipped)} 项因 sha256 校验未通过而未填入正文，"
                        "请先查明对应产物是否被改动。")

    mk = _Marks()                      # 全程共用一个编号器，附录才对得上
    tables = sc["tables"]
    rows_map: dict[int, list[list[str]]] = {}
    cols_map: dict[int, list[str]] = {}
    unfilled: list[dict[str, str]] = []

    # ---- 表 1（所有路线都有，且都在第 0 位）----
    if tables:
        t0 = tables[0]
        # 先填表头再填行：标记编号按文档顺序递增，附录才对得上阅读顺序
        cols = _fill_n_header(list(t0["columns"]), idx["n_total"], mk,
                              warnings, t0["title"])
        rows, w = _rows_baseline(idx, t0["columns"], mk, t0["title"])
        warnings += w
        warnings += _binary_as_continuous(idx)
        if rows:
            rows_map[0], cols_map[0] = rows, cols
        else:
            unfilled.append({"table": t0["title"],
                             "why": "没有任何变量级结果可填（缺 descriptive / table1 分析）"})

    # ---- 表 2（按路线选构造器）----
    if len(tables) > 1:
        t1 = tables[1]
        kind = _T2_BUILDER.get(plan_id)
        builder = {"cox": _rows_cox, "ml_eval": _rows_ml_eval,
                   "logit_uni": _rows_logit_uni}.get(kind or "")
        rows, cols, w = [], None, []
        if builder is not None:
            rows, w = builder(idx, t1["columns"], mk, t1["title"])
            warnings += w
        if rows:
            rows_map[1] = rows
        else:
            # 没有构造器 → 这类表本来就取不到数，按表名说具体原因；
            # 有构造器但没取到 → 是「跑过的分析对不上列」，另说
            why = _why_no_t2(plan_id, idx) if builder is not None else _why_no_t3(1, t1["title"])
            unfilled.append({"table": t1["title"], "why": why})

    # ---- 表 3 及以后：一律留占位并说明 ----
    for i, t in enumerate(tables[2:], start=2):
        unfilled.append({"table": t["title"],
                         "why": _why_no_t3(i, t["title"])})

    # ---- 结果段 ----
    # 这里要说的是「有几个变量进了表 1」，不是「填了几个单元格」——后者会把
    # 总体列与 P 值列算两遍，报出一个看着很大却没意义的数
    filled_baseline = len(rows_map.get(0, []))
    bad_groups = sorted({it["group"] for it in items
                         if not it.get("source", {}).get("trusted")})
    results = _results_block(items, mk, filled_baseline, bad_groups, idx=idx)
    pend = _pending_lines(bf)

    # ---- 统计 ----
    base_md_ph = sc["markdown"].count(PH)
    split_ph = _split_placeholders(tables, rows_map)
    stats = {
        "filled": len(mk.rows),
        "cells_filled": sum(1 for rs in rows_map.values() for r in rs for c in r if c != PH),
        "tables_filled": len(rows_map),
        "tables_total": len(tables),
        "runs_used": bf.get("stats", {}).get("runs_used", 0),
        "items_available": len(items),
        "items_untrusted": len(skipped),
        "placeholders_before": base_md_ph,
        "split_placeholders": split_ph,
    }

    # 先渲染一次算剩余占位，再回填附录里的数字（附录自身也含占位符，必须两遍）
    def render(ph: int) -> str:
        return manuscript._to_markdown(
            sc, table_rows=rows_map, table_columns=cols_map,
            pre_figure_lines=results + (["\n## 三之三、分析与产物状态\n"] + pend if pend else []),
            appendix_lines=_appendix(mk, {**stats, "remaining_placeholders": ph}),
        )

    md = render(0)
    remaining = md.count(PH)
    md = render(remaining)
    stats["remaining_placeholders"] = md.count(PH)

    def _unused_why(slot: str) -> str:
        if slot.startswith("t1_") and not slot.endswith("_p"):
            return ("这是「组A vs 组B」的合并字符串；结果段已改用逐组数值（t1g_），"
                    "避免按顺序填组列时把两组对调")
        return "没有能唯一对应的稿件位置（表头认不出用途），未填入"

    unused = [{"slot": it["slot"], "label": it["label"], "value": it["display"],
               "why": _unused_why(it["slot"])}
              for it in items
              if it.get("source", {}).get("trusted") and it["slot"] not in mk.slots]

    return {
        "ok": True,
        "file_id": file_id,
        "plan": {"id": plan_id, "label": sc["label"],
                 "guideline": sc["guideline"],
                 "fit_pct": (sc_out.get("plan") or {}).get("fit_pct")},
        "filename": _filename(sc["label"], plan_label),
        "markdown": md,
        "fills": mk.rows,
        "skipped": skipped,
        "unfilled": unfilled,
        "unused": unused,
        "warnings": warnings,
        "stats": stats,
        "disclaimer": _DISCLAIMER,
    }


_DISCLAIMER = (
    "填入的数值**逐字转录自分析产物**，未做任何计算或修约；每一项都带 ⟨Mn⟩ 标记，"
    "可在附录查到 run_id 与 sha256。标记齐全只说明「转录没错」，"
    "不说明「分析设计正确」。**投稿前必须由作者逐条复核并承担署名责任。**"
)


def _split_placeholders(tables: list[dict[str, Any]],
                        rows_map: dict[int, list[list[str]]]) -> int:
    """统计「因缺数据拆分而留空」的单元格，让剩余占位数的构成说得清。"""
    if not tables:
        return 0
    cols = tables[0]["columns"]
    idxs = [i for i, c in enumerate(cols)
            if any(k in str(c) for k in ("训练集", "验证集", "测试集",
                                         "干预组匹配", "对照组匹配", "SMD"))]
    return sum(1 for r in rows_map.get(0, []) for i in idxs
               if i < len(r) and r[i] == PH)


def _fill_n_header(cols: list[str], n_item: dict[str, Any] | None, mk: _Marks,
                  warnings: list[str], title: str) -> list[str]:
    """把表头里唯一的 ``n = 【待填】`` 换成真实 n；有两个以上则都不填。"""
    if not n_item:
        return cols
    idxs = [i for i, c in enumerate(cols) if "has_n" in col_flags(c)]
    if not idxs:
        return cols
    if len(idxs) > 1:
        warnings.append(
            f"「{title}」表头有 {len(idxs)} 个 `n = 【待填】`（按分组各一个），"
            "系统只掌握总体 n，不拆分组 n，这几处留空以免填错组。")
        return cols
    if not n_item.get("source", {}).get("trusted"):
        return cols
    i = idxs[0]
    cols = list(cols)
    cols[i] = re.sub(r"n\s*[=＝]\s*" + re.escape(PH), f"n = {n_item['display']} "
                     + mk.tag(n_item, f"{title}·表头 n"), cols[i])
    return cols


def _why_no_t2(plan_id: str, idx: dict[str, Any]) -> str:
    have = []
    if idx["cox"]:
        have.append("Cox")
    if idx["logit_multi"]:
        have.append("多因素 logistic")
    if idx["logit_uni"]:
        have.append("单因素 logistic")
    if idx["eval"]:
        have.append("模型评估")
    if not have:
        return ("没有跑出可用于本表的分析。本表需要回归或模型评估结果，"
                "请先在「临床统计」跑一次 cox / logistic / ml_evaluate。")
    return ("已跑的分析（" + "、".join(have) + "）与本表的列结构对不上，"
            "系统不猜映射。请按表头列名手工填，或联系我们补这个映射。")


def _why_no_t3(i: int, title: str) -> str:
    if "列联表" in title:
        return "2×2 列联表需金标准与判读结果，跑 ml_evaluate 后可从混淆矩阵取数，暂未接入"
    if "不良事件" in title:
        return "不良事件表需按事件类型逐个统计，统计模块没有该任务，需从原始数据制表"
    if "差异特征" in title:
        return "差异特征表需逐特征的 log2FC 与 q 值，组学差异分析的产物尚未接入提取器"
    if "一致性" in title:
        return "证候一致性表请用 POST /api/syndrome/latent 生成，本模块不重复实现"
    if "关联" in title:
        return "客观指标与证候的关联需逐指标建模，尚未接入"
    if "终点" in title:
        return "主要/次要终点表需按终点逐个做组间比较，当前产物不含该结构"
    return "该表的列结构暂无可对应的产物，留空并说明，不猜"


def _filename(plan_label: str, extra: str = "") -> str:
    from datetime import datetime
    day = datetime.now().strftime("%Y%m%d")
    safe = re.sub(r"[\\/]", "-", f"{plan_label}{extra}").strip() or "稿件"
    return f"稿件_已填入_{safe}_{day}.md"
