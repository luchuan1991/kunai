"""研究方案包：把前面各层的结果组合成一份可交付文档。

为什么要单独做「包」
--------------------
散落在界面上的四样东西——数据画像、路线推荐、缺口路径、稿件骨架——单独看都有用，
但**拿不走**。研究生真正需要的是能发给导师、能附在标书后面、能存档的一份东西。

本模块只做**组合**，不新增任何判断：

    画像（advisor）+ 处理记录（audit_log）+ 路线（paper_plan）+ 缺口（gap_fix）
        + 骨架（manuscript）+ 溯源（wb_trace）→ 一份 Markdown

因此它不可能引入新的错误声明——所有内容在前面的模块里都已经过测试。

为什么把审计流水也拼进来
------------------------
Methods 的「数据处理」段是唯一一个**作者只能凭记忆写、审稿人却一定追问**的段落。
上一轮做的审计流水本来就在回答这个问题，但它躺在「合规卡片」里，导出时容易漏。
方案包是存档件，把流水放在数据画像后面，作者写 Methods 时不必再去翻别的页面。

这里有一条与 ``audit_log.export_markdown`` 对齐的底线：**没记录的事不能写成做过**。
流水里没有 ``deidentify`` 事件时，本节显式写出「不能声称已去标识化」，
而不是给一段通用的「本数据已脱敏」模板——后者正是最容易被写进论文的假陈述。

为什么默认 Markdown 而不是 Word
-------------------------------
Markdown 是纯文本：可以进 git、可以直接被导师批注、粘到 Word/Overleaf 都不丢结构。
真要做 .docx 需要引入 python-docx 并处理样式，收益远小于维护成本——
用户粘一次就够，而版本控制在长期更重要。

诚实边界（与 manuscript 一致）
------------------------------
方案包里**不含任何数据、结论或参考文献**。所有数字位是【待填】。
读者拿到的是"该做什么、缺什么、怎么补、往哪写"，不是"结果是什么"。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import audit_log, manuscript, paper_plan, wb_trace


def _fmt_profile(profile: dict[str, Any]) -> list[str]:
    """数据画像一节：只列检测到的事实。"""
    p = profile or {}
    rows: list[tuple[str, str]] = [
        ("样本行数", str(p.get("rows", "—")) if p.get("rows") else "—"),
        ("列数", str(p.get("n_cols", "—")) if p.get("n_cols") else "—"),
        ("数值列", str(p.get("n_numeric", "—")) if p.get("n_numeric") is not None else "—"),
        ("类别列", str(p.get("n_categorical", "—")) if p.get("n_categorical") is not None else "—"),
    ]
    flags = [
        ("随访时间列", p.get("has_duration")),
        ("结局事件列", p.get("has_event")),
        ("分组标记", p.get("has_group")),
        ("二分类结局", p.get("has_binary_label")),
        ("多分类结局", p.get("has_multiclass_label")),
        ("日期列", p.get("has_date")),
        ("文本列", p.get("has_text_col")),
        ("影像引用", p.get("has_image_ref")),
    ]
    out = ["| 项 | 值 |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in rows]
    detected = [k for k, v in flags if v]
    out.append(f"| 检出的关键结构 | {'、'.join(detected) if detected else '无'} |")
    if p.get("n_missing_cols"):
        out.append(f"| 有缺失的列数 | {p['n_missing_cols']} |")
    if p.get("modality"):
        out.append(f"| 模态 | {p['modality']} |")
    return out


def _audit_facts(file_id: str) -> dict[str, Any]:
    """数一遍这份数据的审计事件，供摘要与统计复用（不渲染）。"""
    if not file_id:
        return {"linked": False, "events": 0, "deidentified": 0}
    got = audit_log.list_events(file_id, limit=1000)
    ev = got.get("events") or []
    return {
        "linked": True,
        "events": len(ev),
        "deidentified": sum(1 for e in ev if e.get("event") == "deidentify"),
        "first": min((e.get("ts", "") for e in ev), default=""),
        "last": max((e.get("ts", "") for e in ev), default=""),
    }


def _audit_summary(f: dict[str, Any]) -> str:
    """一页纸里那一行。三种状态必须互斥且难混淆，不能让"没记录"读成"已处理"。"""
    if not f["linked"]:
        return "未关联（本次未传 `file_id`）"
    if not f["events"]:
        return "该文件暂无审计记录（可能在上传时审计尚未启用）"
    if not f["deidentified"]:
        return f"{f['events']} 条事件，**其中 0 次去标识化**——不能声称已做"
    return f"{f['events']} 条事件，含 {f['deidentified']} 次去标识化"


def _fmt_audit(file_id: str, facts: dict[str, Any]) -> list[str]:
    """数据处理记录一节：直接搬审计流水，并写清它能证明什么。

    三处不能省：

    * 没有 ``file_id`` 时**不猜**是哪份数据，也不调 ``list_events(None)``
      ——那会返回全部文件的事件，等于把别人的处理记录挂到这份数据上。
    * 流水为空时说明「没有记录」，而不是渲染一张空表让人以为是「没有动作」。
    * 有事件但无 ``deidentify`` 时给红色提示。这一段是给作者看的：
      Methods 里写「已去标识化」必须有流水兜底，否则是编造。
    """
    if not facts["linked"]:
        return [
            "> 本次没有传入 `file_id`，无法把审计流水关联到这份数据。",
            ">",
            "> 这不代表「不需要处理」。若 Methods 要写数据脱敏，请先在上传环节走一遍",
            "> 合规扫描，再从「处理记录」导出——**不要凭印象写**。",
        ]

    out: list[str] = []
    if not facts["events"]:
        out.append("> 该 `file_id` 在审计流水里没有任何事件。可能是在启用审计之前上传的；")
        out.append("> 这种情况下**无法证明**做过什么处理，Methods 只能写流程，不能写结果。")
        out.append("")
    elif not facts["deidentified"]:
        out.append(f"> **注意：{facts['events']} 条事件里没有去标识化动作。**")
        out.append("> 这不等同于「数据不需要处理」——只说明系统没做过这件事。")
        out.append("> Methods 里不要写「已去标识化」，否则与流水对不上；")
        out.append("> 需要这项表述时，先做一次去标识化后重新上传。")
        out.append("")

    body = audit_log.export_markdown(file_id)["markdown"]
    lines = body.splitlines()
    # export_markdown 自带一级标题「数据处理记录：file_id」，本节标题已表达同一件事，
    # 去掉以免同一页出现两次同名标题；file_id 由上方的方案包表头承担。
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    while lines and not lines[0].strip():
        lines.pop(0)
    # 余下的「## 数据处理说明」必须降级，否则方案包会多出一个二级标题，
    # 与本节并列，读者分不清哪层是包的结构、哪层是记录内部的结构。
    out.extend(_demote("\n".join(lines), 2).splitlines())
    if out and out[-1].strip():
        out.append("")
    return out


def _fmt_plans(plans: list[dict[str, Any]]) -> list[str]:
    """路线候选：按匹配度降序，每条给设计、规范、期刊、理由、缺口摘要。"""
    if not plans:
        return ["> 没有原型达到可执行阈值。通常是缺「结局列」或「分组列」——",
                "> 指定哪一列是结局后可重新生成。"]
    out: list[str] = []
    for i, p in enumerate(plans, 1):
        mark = "（推荐）" if i == 1 else ""
        out.append(f"### {i}. {p['label']}{mark} · 匹配 {p['fit_pct']}%")
        out.append("")
        out.append(f"- **研究设计**：{p['design']}")
        out.append(f"- **报告规范**：{'、'.join(p['guidelines'])}")
        out.append(f"- **目标期刊**：{'、'.join(p['journals'])}")
        out.append(f"- **产出规模**：{p['figure_count']} 张必需图表 · {p['step_count']} 步工作流")
        if p.get("why"):
            out.append(f"- **匹配依据**：{'；'.join(p['why'])}")
        if p.get("gaps_detail"):
            blk = p.get("blockers", 0)
            out.append(f"- **缺口**：{len(p['gaps_detail'])} 条"
                       + (f"，其中 **{blk} 条不补必被拒**" if blk else ""))
        out.append("")
        out.append("**必需图表**：" + "、".join(f"`{f['chart']}`" for f in p["figures"]))
        out.append("")
    return out


def _fmt_gaps(plan: dict[str, Any] | None) -> list[str]:
    """缺口与补齐路径：这是方案包里最能让用户动手的一节。"""
    if not plan or not plan.get("gaps_detail"):
        return ["本路线暂无记录缺口。"]
    out: list[str] = []
    for g in plan["gaps_detail"]:
        out.append(f"### [{g['severity_label']}] {g['label']}")
        out.append("")
        out.append(f"> {g['text']}")
        out.append("")
        out.append(f"**为什么是硬伤**：{g['why']}")
        if g.get("threshold"):
            out.append("")
            out.append(f"**判定门槛**：{g['threshold']}")
        out.append("")
        out.append("| 路径 | 做法 | 工作量 | 周期 | 可行性 |")
        out.append("|---|---|---|---|---|")
        kind_cn = {"public-data": "公开数据", "consortium": "多中心协作",
                   "prospective": "前瞻补采", "design-change": "改设计"}
        for r in g["routes"]:
            certain = "（待验证）" if r.get("certainty") == "待验证" else ""
            out.append(
                f"| {kind_cn.get(r['kind'], r['kind'])}{certain} | {r['action']} "
                f"| {r.get('effort') or '—'} | {r.get('lead_time') or '—'} "
                f"| {r.get('availability') or '—'} |"
            )
        notes = [r["note"] for r in g["routes"] if r.get("note")]
        if notes:
            out.append("")
            out.append("注意：" + "；".join(notes))
        out.append("")
    return out


def _demote(md: str, levels: int = 2) -> str:
    """把 Markdown 标题整体降级，避免嵌套时层级冲突。

    稿件骨架自己带 ``## 一、摘要`` 这样的编号；直接嵌入方案包会与外层
    ``## 四、稿件骨架`` 撞车，读者看到两套"一、二、三"。降两级后层级清晰。
    """
    out = []
    for ln in md.splitlines():
        if ln.startswith("#"):
            out.append("#" * levels + ln)
        else:
            out.append(ln)
    return "\n".join(out)


def _fmt_trace(trace: dict[str, Any]) -> list[str]:
    """思维链路：证明"这个推荐凭什么"，每条给 source。"""
    out: list[str] = []
    st = trace.get("stats", {})
    out.append(f"共 {st.get('steps', 0)} 条：{st.get('analyses', 0)} 个分析 · "
               f"{st.get('figures', 0)} 张图 · {st.get('skills', 0)} 个技能 · "
               f"{st.get('writes', 0)} 步写作。")
    out.append("")
    cur = None
    for s in trace.get("steps", []):
        if s["stage"] != cur:
            cur = s["stage"]
            out.append(f"**{cur}**")
            out.append("")
        line = f"- {s['label']}"
        if s.get("detail"):
            line += f" — {s['detail']}"
        out.append(line)
        out.append(f"  - 来源：`{s.get('source', '')}`")
    out.append("")
    return out


def build(profile: dict[str, Any], plan_id: str | None = None,
          *, data_name: str = "", file_id: str = "") -> dict[str, Any]:
    """合成研究方案包。``plan_id`` 为空时取匹配度最高的路线。"""
    plans = paper_plan.plans(profile)
    if not plans:
        return {
            "ok": False,
            "reason": "no_plan",
            "message": "这批数据还没有匹配到可执行的论文路线。通常是缺「结局列」或「分组列」——"
                       "请指定哪一列是结局后重试。",
        }

    plan = next((p for p in plans if p["id"] == plan_id), plans[0])
    sc = manuscript.scaffold(plan["id"], profile)
    trace = wb_trace.build(profile, plan["id"])
    summary = paper_plan.summary(profile)
    audit = _audit_facts(file_id)

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    L: list[str] = []
    L.append(f"# 研究方案包 · {plan['label']}")
    L.append("")
    L.append(f"> 生成时间：{now}　|　数据：{data_name or '（未提供文件名）'}"
             + (f"　|　file_id：`{file_id}`" if file_id else ""))
    L.append(">")
    L.append("> **本方案包不含任何数据、结论或参考文献。** 所有 `【待填】` 位必须由研究者")
    L.append("> 依据真实数据填写。把 AI 生成的文字不经核对就投稿属学术不端。")
    L.append("")

    # ---- 一页纸摘要 ----
    L.append("## 〇、一页纸摘要")
    L.append("")
    L.append(f"- **数据能做什么**：{summary.get('note', '')}")
    L.append(f"- **推荐路线**：{plan['label']}（匹配 {plan['fit_pct']}%）")
    L.append(f"- **研究设计**：{plan['design']}")
    L.append(f"- **报告规范**：{'、'.join(plan['guidelines'])}")
    blk = plan.get("blockers", 0)
    L.append(f"- **主要缺口**：{len(plan.get('gaps_detail') or [])} 条"
             + (f"，**{blk} 条不补必被拒**" if blk else ""))
    L.append(f"- **预计产出**：{plan['figure_count']} 张必需图表 · {plan['step_count']} 步工作流")
    L.append(f"- **数据处理记录**：{_audit_summary(audit)}")
    L.append(f"- **候选路线**：{len(plans)} 条（详见第三节，可替换）")
    L.append("")

    # ---- 数据画像 ----
    L.append("## 一、数据画像")
    L.append("")
    L.append("> 推荐的全部依据来自这一步。改口径（例如指定哪列是结局）会改变后续全部结论。")
    L.append("")
    L.extend(_fmt_profile(profile))
    L.append("")

    # ---- 数据处理记录 ----
    L.append("## 二、数据处理记录（审计留痕）")
    L.append("")
    L.append("> 这一节回答「这份数据被处理过什么」，是 Methods 里「数据处理」段的唯一凭据。")
    L.append("> 流水**只含列名、动作、行数与哈希前缀**，不含任何原始值；它证明系统做了什么，")
    L.append("> 不能替代伦理批件与知情同意。")
    L.append("")
    L.extend(_fmt_audit(file_id, audit))

    # ---- 路线候选 ----
    L.append("## 三、路线候选（按匹配度降序）")
    L.append("")
    L.append("> 匹配度是**规则打分**，不是模型预测；同一份数据两次生成结果完全一致。")
    L.append("")
    L.extend(_fmt_plans(plans))

    # ---- 缺口 ----
    L.append(f"## 四、缺口与补齐路径（{plan['label']}）")
    L.append("")
    L.append("> 缺口不是待办清单，是**投稿会被拒的理由**。每条都给出三类出路与代价。")
    L.append("")
    L.extend(_fmt_gaps(plan))

    # ---- 稿件骨架 ----
    L.append("## 五、稿件骨架")
    L.append("")
    L.append("> 以下按报告规范组织，所有数字位为 `【待填】`。")
    L.append("")
    if sc:
        # 骨架自带 # / ## 层级，整体降两级嵌入
        L.append(_demote(sc["scaffold"]["markdown"], 2).lstrip("\n"))
    L.append("")

    # ---- 思维链路 ----
    L.append("## 六、思维链路（可核验溯源）")
    L.append("")
    L.append("> 这是**确定性溯源**，不是大模型的隐式推理。每条 source 都指向真实文件或接口，可逐项核对。")
    L.append("")
    L.extend(_fmt_trace(trace))

    # ---- 使用说明 ----
    L.append("## 七、使用说明")
    L.append("")
    L.append("1. **先补缺口**。第三节的候选路线可以换；但任何一条路线都有必补项，")
    L.append("   尤其「外部验证队列」与「证候判定一致性」——这两项不解决，写完也投不出去。")
    L.append("2. **再填骨架**。第五节的 `【待填】` 按顺序填：先 Methods（研究设计、纳排、统计），")
    L.append("   再 Results（数字从分析产物里抄），最后 Discussion。")
    L.append("3. **写数据处理段只照第二节写**。流水里没有的动作不要写；"
             "写了却对不上，审稿人一索要记录就穿。")
    L.append("4. **最后自查**。骨架里的「投稿检查表」逐项打勾；")
    L.append("   「常见拒稿点」逐条确认自己没踩。")
    L.append("")
    L.append("---")
    L.append("")
    L.append("*本方案包由 kunai 依据数据画像与确定性规则生成，用于规划与写作辅助，"
             "不构成研究结论或临床建议。*")
    L.append("")

    md = "\n".join(L)
    return {
        "ok": True,
        "markdown": md,
        "plan": {"id": plan["id"], "label": plan["label"], "fit_pct": plan["fit_pct"]},
        "filename": _filename(plan["label"]),
        "stats": {
            "chars": len(md),
            "lines": md.count("\n") + 1,
            "plans": len(plans),
            "gaps": len(plan.get("gaps_detail") or []),
            "blockers": plan.get("blockers", 0),
            "figures": plan["figure_count"],
            "placeholders": md.count(manuscript.PH),
            "audit_events": audit["events"],
            "deidentified": audit["deidentified"],
        },
        "disclaimer": (
            "方案包不含数据、结论或参考文献；所有数字位为占位符。"
            "AI 生成的文字未经核对即投稿属学术不端。"
        ),
    }


def _filename(label: str) -> str:
    """产物文件名：带日期，中文标签保留（下载时不丢信息）。"""
    day = datetime.now().strftime("%Y%m%d")
    safe = label.replace("/", "-").replace("\\", "-").strip()
    return f"研究方案包_{safe}_{day}.md"
