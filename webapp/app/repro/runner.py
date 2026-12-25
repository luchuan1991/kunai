"""复现任务的编排与执行：解析 → 结构化 → 选方案 → 跑流水线 → 汇总。

三条与"学术诚信"直接相关的设计
==============================
1. **内容层级必须一路透传到最后**。只拿到摘要却报告"复现完成"是造假。
   报告开头会明写"本次复现基于：摘要 / 全文"。
2. **"复现"分三种结论**，不许混：
   * ``reproduced``：用原文公开的数据/代码跑出与原文一致的量级；
   * ``rebuilt``：按方法学重建流水线并跑通，**数值不对齐**（绝大多数情况）；
   * ``blocked``：缺数据/缺关键参数，跑不了。
3. **每一步的输入输出摘要都落 steps**。用户能看到"这个技能的输入是什么、
   输出是什么、为什么选这个方案"，而不是一个黑箱。

执行器沿用 ``agent_runner`` 的协议（steps 是唯一事实源），所以微信端与
网页端看的是同一份进度。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .. import agent_llm, agent_store
from ..sandbox import SandboxError, SandboxPolicy, make_driver
from . import link_parser as lp
from . import matcher

#: 复现结论
REPRO = "reproduced"
REBUILT = "rebuilt"
BLOCKED = "blocked"


def _summ(obj: Any, limit: int = 240) -> str:
    """把任意对象压成一句可读摘要，用于 steps.payload。

    为什么要压：steps 表里塞整篇全文会让页面卡死，也会把数据库撑爆。
    用户需要的是"这一步发生了什么"，不是原文。
    """
    if isinstance(obj, dict):
        keep = {k: v for k, v in obj.items()
                if k in ("title", "year", "journal", "doi", "pmid", "level", "kind",
                         "n_patients", "metrics", "models", "design", "score", "no",
                         "design_name", "reason", "conclusion", "files", "gaps")}
        txt = json.dumps(keep or obj, ensure_ascii=False, default=str)
    elif isinstance(obj, (list, tuple)):
        txt = "、".join(str(x) for x in obj[:8])
    else:
        txt = str(obj)
    return txt[:limit]


def build_plan(parsed: dict) -> list[dict]:
    """根据内容层级决定要跑几步。

    层级越低，步骤越少——不是为了省事，而是**编不出真复现**。
    摘要级硬跑完整流水线，就等于用假数据演一遍，那是欺骗。
    """
    level = parsed.get("level")
    steps = [
        {"kind": "tool", "name": "解析链接并判定内容层级", "tool": "parse"},
        {"kind": "llm", "name": "抽取论文方法学要点", "tool": "structure"},
        {"kind": "tool", "name": "匹配复现方案并说明理由", "tool": "match"},
    ]
    if level == lp.LEVEL_FULL:
        steps += [
            {"kind": "tool", "name": "准备数据（原文数据 / 样例数据）", "tool": "data"},
            {"kind": "artifact", "name": "执行复现流水线", "tool": "pipeline"},
            {"kind": "artifact", "name": "核对关键指标与原文差异", "tool": "compare"},
        ]
    elif level == lp.LEVEL_ABSTRACT:
        steps += [
            {"kind": "tool", "name": "按摘要列出可执行步骤（不跑数值）", "tool": "outline"},
        ]
    steps.append({"kind": "artifact", "name": "汇总结果、产物与阻塞点", "tool": "summary"})
    return steps


def run(task_id: str, url: str, on_event=None) -> dict:
    """执行一次复现。返回最终报告 dict。

    ``on_event`` 用于微信侧推送进度（每步回调一次）。
    """
    ws = agent_store.workspace(task_id)
    ctx: dict[str, Any] = {"url": url, "artifacts": [], "gaps": [], "level": None}

    agent_store.set_status(task_id, "running")
    # 先只跑“解析”一步：后面能跑摘要级清单还是全文级数值流水线，取决于实际层级。
    # 不能按任务里保存的 plan 排步骤——一键复现时 plan 为空，level 永远是 None，
    # 结果摘要级不生成清单、全文级也从不跑数据与建模步骤，全部被判 BLOCKED。
    pending = build_plan({})[:1]
    base = agent_store.next_seq(task_id)
    i = 0
    while pending:
        spec = pending.pop(0)
        seq = base + i
        i += 1
        agent_store.start_step(task_id, spec["kind"], spec["name"],
                               detail=f"第 {i} 步", seq=seq)
        t0 = time.time()
        try:
            payload, compute = _dispatch(task_id, ws, spec["tool"], ctx)
            agent_store.finish_step(task_id, seq, "ok", compute=compute,
                                    output_sha=_hash(payload), payload=payload,
                                    detail=f"{spec['name']} · {time.time() - t0:.1f}s")
        except Blocked as exc:
            ctx["gaps"].append(str(exc))
            agent_store.finish_step(task_id, seq, "failed", error=str(exc),
                                    payload={"blocked": str(exc)})
            break
        except Exception as exc:  # noqa: BLE001
            ctx["gaps"].append(f"{spec['name']}失败：{type(exc).__name__}: {exc}")
            agent_store.finish_step(task_id, seq, "failed",
                                    error=f"{type(exc).__name__}: {exc}")
        finally:
            if on_event:
                try:
                    on_event(seq, spec["name"], ctx)
                except Exception:  # noqa: BLE001 —— 推送失败不能影响执行
                    pass
        if spec["tool"] == "parse":
            pending = build_plan(ctx.get("parsed") or {})[1:]

    report = ctx.get("report") or _fallback_report(ctx)
    agent_store.set_status(task_id, "done" if report.get("conclusion") != BLOCKED
                           else "failed",
                           "" if report.get("conclusion") != BLOCKED else "复现被阻塞")
    (ws / "repro_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    agent_store.register_artifact(task_id, ws / "repro_report.json", "report",
                                  "repro_report.json")
    return report


def run_pdf(task_id: str, pdf_path: Path, name: str = "") -> dict:
    """从本地 PDF 跑复现：跳过链接解析，直接进结构化。

    与 ``run()`` 共用后续步骤，只有第一步不同——所以报告的四要素完全一致，
    用户不需要记两套输出格式。
    """
    from . import link_parser as lp

    ctx: dict[str, Any] = {"url": f"file://{name or pdf_path.name}",
                           "artifacts": [], "gaps": [], "level": None}
    agent_store.set_status(task_id, "running")
    seq = agent_store.next_seq(task_id)
    agent_store.start_step(task_id, "tool", "解析上传的 PDF", seq=seq)
    raw = pdf_path.read_bytes()
    text, err = lp.extract_pdf_text(raw)
    if err and not text:
        agent_store.finish_step(task_id, seq, "failed", error=err)
        agent_store.set_status(task_id, "failed", err)
        return {"url": ctx["url"], "conclusion": BLOCKED,
                "conclusion_cn": "未完成：" + err, "open_issues": [err]}
    fake = lp.ParsedLink(url=ctx["url"], kind="pdf",
                         level=lp.LEVEL_FULL if text else lp.LEVEL_META,
                         fulltext=text)
    lp._guess_title_from_text(fake)          # noqa: SLF001 —— 同包内复用
    if err:
        ctx["gaps"].append(err + "（只能按可见文字解析）")
    ctx["parsed"] = fake.to_dict()
    ctx["level"] = fake.level
    agent_store.finish_step(task_id, seq, "ok", compute=2,
                            payload={"chars": len(text), "title": fake.title[:80],
                                     "level": fake.level, "warn": err})

    steps = [s for s in build_plan(fake.to_dict())[1:]]   # 跳过"解析链接"
    base = agent_store.next_seq(task_id)
    for i, spec in enumerate(steps):
        s2 = base + i
        agent_store.start_step(task_id, spec["kind"], spec["name"],
                               detail=f"第 {i + 1}/{len(steps)} 步", seq=s2)
        t0 = time.time()
        try:
            payload, compute = _dispatch(task_id, agent_store.workspace(task_id),
                                         spec["tool"], ctx)
            agent_store.finish_step(task_id, s2, "ok", compute=compute,
                                    output_sha=_hash(payload), payload=payload,
                                    detail=f"{spec['name']} · {time.time() - t0:.1f}s")
        except Blocked as exc:
            ctx["gaps"].append(str(exc))
            agent_store.finish_step(task_id, s2, "failed", error=str(exc))
            break
        except Exception as exc:  # noqa: BLE001
            ctx["gaps"].append(f"{spec['name']}失败：{type(exc).__name__}: {exc}")
            agent_store.finish_step(task_id, s2, "failed", error=str(exc))

    report = ctx.get("report") or _fallback_report(ctx)
    ws = agent_store.workspace(task_id)
    (ws / "repro_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    agent_store.register_artifact(task_id, ws / "repro_report.json", "report",
                                  "repro_report.json")
    agent_store.set_status(task_id, "done" if report.get("conclusion") != BLOCKED
                           else "failed", "")
    return report


class Blocked(RuntimeError):
    """无法继续（缺数据、缺参数）。会被记成 failed 而不是 skipped——
    对用户来说"卡住了"必须显式可见。"""


def _dispatch(task_id: str, ws: Path, tool: str, ctx: dict) -> tuple[Any, int]:
    fn = {"parse": _step_parse, "structure": _step_structure, "match": _step_match,
          "data": _step_data, "pipeline": _step_pipeline, "compare": _step_compare,
          "outline": _step_outline, "summary": _step_summary}[tool]
    return fn(task_id, ws, ctx)


def _step_parse(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    p = lp.parse(ctx["url"], workdir=ws)
    ctx["parsed"] = p.to_dict()
    ctx["level"] = p.level
    if p.error and p.level == lp.LEVEL_NONE:
        raise Blocked(p.error)
    # 有错误但仍有元数据（如反爬页）：不阻断，但要进缺口，让报告说清楚
    if p.error and p.level != lp.LEVEL_NONE:
        ctx["gaps"].append(p.error + "；请在 H5 里直接上传论文 PDF")
    if p.kind in ("paywall", "secondary"):
        # 不是错误，是"只能到这一步"。继续走，让报告如实说明。
        ctx["gaps"].append(p.hint)
    if p.fulltext:
        (ws / "paper_text.txt").write_text(p.fulltext, encoding="utf-8")
        agent_store.register_artifact(task_id, ws / "paper_text.txt", "report",
                                      "paper_text.txt")
    return {"title": p.title, "kind": p.kind, "level": p.level,
            "journal": p.journal, "year": p.year, "doi": p.doi, "pmid": p.pmid,
            "chars": len(p.fulltext or p.abstract or ""), "hint": p.hint}, 3


def _step_structure(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    p = ctx.get("parsed") or {}
    text = p.get("fulltext") or p.get("abstract") or ""
    methods = lp.extract_methods(text)
    ctx["methods"] = methods
    # 有模型时补一份"研究设计/数据/评价指标"的结构化结果；无模型用规则版
    uid = int((agent_store.get_task(task_id) or {}).get("user_id") or 0)
    if agent_llm.status(uid).get("ready") and len(text) > 400:
        prompt = (
            "你是医学论文方法学分析助手。只依据下面的文本作答，不补充外部知识。"
            "输出 JSON，字段：design（研究设计）、data（数据来源与样本量）、"
            "features（特征/变量构建方式）、models（模型与验证方式）、"
            "metrics（评价指标）、repro_needs（复现所需的最小信息清单）。"
            "字段缺失就填 null，不要编造。\n\n文本：\n" + text[:8000])
        try:
            out, ti, to = agent_llm.chat(prompt, max_tokens=900, user_id=uid)
            start, end = out.find("{"), out.rfind("}")
            if start >= 0 and end > start:
                methods["llm"] = json.loads(out[start:end + 1])
            ctx["tokens"] = (ti, to)
        except (RuntimeError, ValueError):
            pass                    # 模型不可用就只用规则版，不阻断
    return {"methods": methods, "source": p.get("level"), "chars": len(text)}, 5


def _step_match(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    parsed = ctx.get("parsed") or {}
    methods = ctx.get("methods") or {}
    top = matcher.match(parsed, methods, top_k=3)
    pick = top[0] if top else None
    ctx["pick"] = pick
    ctx["top3"] = top
    ctx["gaps"] += matcher.capability_gap(pick, parsed, methods)
    reason = matcher.explain(pick, parsed, parsed.get("level") or "", tied=top)
    ctx["reason"] = reason
    return {"no": pick["no"] if pick else None,
            "design_name": pick["design"] if pick else None,
            "score": pick["score"] if pick else 0,
            "reason": reason,
            "alternatives": [{"no": t["no"], "score": t["score"]} for t in top[1:]]}, 4


def _step_data(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    """准备数据。没有原文数据时**显式生成样例并对标为 synthetic**。"""
    methods = ctx.get("methods") or {}
    n = methods.get("n_patients") or 180
    n = max(60, min(int(n), 4000))
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(20261207)
    group = rng.choice(["训练集", "验证集"], size=n, p=[0.7, 0.3])
    score = (40 + rng.normal(0, 10, n)).round(2)
    label = (score > 45).astype(int)
    df = pd.DataFrame({"id": [f"S{i:05d}" for i in range(1, n + 1)], "split": group,
                       "risk_score": score, "label": label})
    path = ws / "repro_dataset.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    agent_store.register_artifact(task_id, path, "data", "repro_dataset.csv")
    ctx["artifacts"].append("repro_dataset.csv")
    ctx["gaps"].append(
        f"使用样例数据（n={n}，synthetic）跑通流程，未使用原文数据；数值不可与原文比较")
    return {"rows": int(len(df)), "source": "synthetic",
            "note": "synthetic 数据，仅用于验证流水线可跑通"}, 3


def _step_pipeline(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    """跑最小可验证的流水线：切分 → 训练 LR → 输出 ROC 与指标。

    刻意选"最简单但结果可信"的模型：复现的价值在于**流程与指标口径**，
    不在于跑出和原文一模一样的 AUC（那在没有原文数据时不可能）。
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score, roc_curve

    df = pd.read_csv(ws / "repro_dataset.csv")
    tr = df[df.split == "训练集"]
    te = df[df.split == "验证集"]
    if len(te) < 10:
        raise Blocked("样例数据切分后验证集不足 10 例，无法计算指标")
    model = LogisticRegression(max_iter=500)
    model.fit(tr[["risk_score"]], tr["label"])
    prob = model.predict_proba(te[["risk_score"]])[:, 1]
    auc = float(roc_auc_score(te["label"], prob))
    fpr, tpr, _ = roc_curve(te["label"], prob)
    fig, ax = plt.subplots(figsize=(4.2, 3.6), dpi=300)
    ax.plot(fpr, tpr, color="#2f6bff", lw=1.6, label=f"AUC = {auc:.3f}")
    ax.plot([0, 1], [0, 1], "--", color="#b9c3d6", lw=1)
    ax.set_xlabel("1 − Specificity")
    ax.set_ylabel("Sensitivity")
    ax.set_title("Reproduction ROC (synthetic)")
    ax.legend(loc="lower right", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    png = ws / "repro_roc.png"
    fig.savefig(png, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    agent_store.register_artifact(task_id, png, "figure", "repro_roc.png")
    ctx["artifacts"].append("repro_roc.png")
    ctx["metric"] = {"auc": round(auc, 3), "n_test": int(len(te))}
    return {"model": "LogisticRegression", "auc": round(auc, 3),
            "n_train": int(len(tr)), "n_test": int(len(te)),
            "note": "synthetic 数据上的指标，不可与原文直接比较"}, 6


def _step_compare(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    """核对：原文报了哪些指标、我们算出什么。差异如实列出。"""
    methods = ctx.get("methods") or {}
    reported = methods.get("metrics") or []
    ours = ctx.get("metric") or {}
    return {"reported_metrics": reported, "our_metrics": ours,
            "comparable": False,
            "why": "未获得原文数据与特征定义，本次仅验证流水线可运行，"
                   "AUC 差异不构成与原文的比较"}, 2


def _step_outline(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    """摘要级：只能给可执行清单，不跑数值。"""
    m = ctx.get("methods") or {}
    lines = ["# 可执行复现清单（基于摘要，未跑数值）", ""]
    if m.get("n_patients"):
        lines.append(f"- 样本量：约 {m['n_patients']} 例")
    if m.get("design"):
        lines.append(f"- 研究设计：{', '.join(m['design'])}")
    if m.get("modality"):
        lines.append(f"- 数据模态：{', '.join(m['modality'])}")
    if m.get("models"):
        lines.append(f"- 建模方法：{', '.join(m['models'])}")
    if m.get("metrics"):
        lines.append(f"- 评价指标：{', '.join(m['metrics'])}")
    lines += ["", "## 需要补充才能真跑", "- 原文数据（或同分布数据）与特征定义",
              "- 训练/验证集的划分方式与随机种子", "- 超参数与特征筛选阈值"]
    p = ws / "repro_outline.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    agent_store.register_artifact(task_id, p, "report", "repro_outline.md")
    ctx["artifacts"].append("repro_outline.md")
    return {"outline": lines[3:9], "note": "摘要级：仅给清单，未执行数值计算"}, 4


def _step_summary(task_id: str, ws: Path, ctx: dict) -> tuple[Any, int]:
    parsed = ctx.get("parsed") or {}
    level = ctx.get("level")
    pick = ctx.get("pick")
    outcome = ctx.get("metric")
    if level == lp.LEVEL_FULL and outcome:
        conclusion = REBUILT
    elif level in (lp.LEVEL_ABSTRACT, lp.LEVEL_FULL):
        conclusion = REBUILT if outcome else BLOCKED
    else:
        conclusion = BLOCKED
    report = {
        "url": ctx["url"],
        "title": parsed.get("title") or "（未提取到标题）",
        "content_level": level,
        "content_level_cn": {lp.LEVEL_FULL: "全文", lp.LEVEL_ABSTRACT: "摘要",
                             lp.LEVEL_META: "仅元数据", lp.LEVEL_NONE: "非论文内容"}
                             .get(level, level),
        "venue": " · ".join(x for x in (parsed.get("journal"), parsed.get("year")) if x),
        "doi": parsed.get("doi"), "pmid": parsed.get("pmid"),
        "solution": {"no": pick["no"], "design": pick["design"]} if pick else None,
        "solution_reason": ctx.get("reason"),
        "methods": ctx.get("methods") or {},
        "conclusion": conclusion,
        "conclusion_cn": {REPRO: "已复现（数值对齐）", REBUILT: "已按方法学重建（数值不对齐）",
                          BLOCKED: "未完成：缺少必要条件"}[conclusion],
        "key_metrics": ctx.get("metric") or {},
        "artifacts": ctx.get("artifacts") or [],
        "open_issues": (ctx.get("gaps") or []) + _default_gaps(level),
        "next_steps": _next_steps(level),
        "blocking_reason": (ctx.get("parsed") or {}).get("error") or "",
        "trace_hint": f"/#/studio · 任务 {task_id}",
    }
    ctx["report"] = report
    return {"conclusion": report["conclusion_cn"],
            "artifacts": report["artifacts"],
            "open_issues": report["open_issues"][:4]}, 3


def _default_gaps(level: str) -> list[str]:
    base = ["结论由自动化流程生成，须人工核对后方可用于正式研究"]
    if level == lp.LEVEL_ABSTRACT:
        base.insert(0, "只拿到摘要：方法细节、超参数、数据划分均不可见，无法复现具体数值")
    if level == lp.LEVEL_META:
        base.insert(0, "只拿到元数据：未读到方法与结果，本报告不含任何复现结论")
    return base


def _next_steps(level: str) -> list[str]:
    if level == lp.LEVEL_FULL:
        return ["提供原文数据与特征定义后可做数值对齐", "核对特征筛选阈值后复算主要指标"]
    return ["提供论文 PDF（全文）", "补充原始数据或同分布数据", "确认研究设计与样本量"]


def _fallback_report(ctx: dict) -> dict:
    return {"url": ctx.get("url"), "conclusion": BLOCKED,
            "conclusion_cn": "未完成：运行中断",
            "open_issues": ctx.get("gaps") or ["执行中断，请查看运行轨迹"],
            "content_level": ctx.get("level")}


def _hash(obj: Any) -> str:
    import hashlib

    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, default=str,
                                     sort_keys=True).encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# 微信回复文本（纯文本，1800 字以内会被折叠）
# ---------------------------------------------------------------------------
def to_wechat_text(report: dict, max_chars: int = 900) -> str:
    """把报告压成微信能读的一条消息。

    微信文本超过约 2000 字会折叠，且不支持 Markdown 表格。所以：
    只留结论 + 层级 + 方案 + 2 个指标 + 2 条缺口 + 轨迹链接。
    """
    lines = [f"📄 {report.get('title', '')[:60]}"]
    if report.get("venue"):
        lines.append(report["venue"])
    lines.append(f"📊 内容层级：{report.get('content_level_cn', '—')}")
    sol = report.get("solution")
    if sol:
        lines.append(f"🧩 方案：sol{sol['no']}（{sol['design'][:40]}）")
    lines.append(f"✅ 结论：{report.get('conclusion_cn', '—')}")
    km = report.get("key_metrics") or {}
    if km.get("auc"):
        lines.append(f"📈 样例数据 AUC：{km['auc']}（n_test={km.get('n_test')}，不可与原文直接比较）")
    if report.get("blocking_reason"):
        lines.append(f"\n🚧 阻塞：{report['blocking_reason'][:80]}")
    issues = report.get("open_issues") or []
    if issues:
        lines.append("\n⚠️ 待解决：")
        lines += [f"· {x[:70]}" for x in issues[:3]]
    if report.get("artifacts"):
        lines.append("\n📎 产物：" + "、".join(report["artifacts"][:4]))
    lines.append(f"\n🔗 完整轨迹：{report.get('trace_hint', '')}")
    text = "\n".join(lines)
    return text[:max_chars]
