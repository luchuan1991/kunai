"""研究域状态机（regime）：把 BioMedAgent 的"三阶段 + IE + MR"搬到科研流程上。

为什么不是把 loop.py 换掉
------------------------
``loop.py`` 是 ReAct 极简版：一步一个动作，适合"给数据、问一个分析问题"。而本模块管的是
**跨会话的科研对象**——一篇论文从读到可交付要经过解读→假设→复现→实验→工具→验证→迭代，
每一格的产出是下一格的输入，天然不适合压进一次几步的循环里。

因此这里不改动 ``run_agent`` 的语义，而是在它外层加一层：
* 每次只激活 regime 允许调用的工具（等价 BioMedAgent 的 Planning 阶段选工具）；
* 每格的产出落成 ``RunContext`` 里的固定文件，形成可回查的交接（等价 shared resource pool）；
* 复盘时抽取三本记忆（tool/planning/coding）与快照，交给 ``memory.py`` 检索复用。

文献依据
--------
Bu D, et al. Empowering AI data scientists using a multi-agent LLM framework with
self-evolving capabilities for autonomous, tool-aware biomedical data analyses.
Nat Biomed Eng 2026. DOI:10.1038/s41551-026-01634-6
（三阶段 planning/coding/execution；IE 提升 60.8% 原失败任务；MR 使成功率 52%→77%）

设计边界（不做什么）
------------------
* 不执行任意代码、不起容器。CTC（自定义工具代码）在 kunai 里落成"待审草案"，
  人工过一眼后进 ``kunai_std`` 成为白名单工具，而不是运行时动态执行。
* regime 不调大模型。守卫与产物写入都是确定性的，便于复现和审计。
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result

__all__ = [
    "Guard",
    "Regime",
    "REGIMES",
    "REGIME_ORDER",
    "PHI_GUARD",
    "GUARDS",
    "get_regime",
    "next_regime",
    "check_advance",
    "write_artifact",
    "read_artifact",
    "record_handoff",
]

#: 交接文档统一文件名。放在 run 目录根，与 tables/ figures/ 并列，人一眼能看到。
HANDOFF_NAME = "handoff.md"
#: 每格产出的固定文件名（跨格契约，改名字会破坏下游读取，不要随手改）。
ARTIFACTS: dict[str, str] = {
    "R0_intake": "r0_intake.md",
    "R1_read": "r1_claim_graph.json",
    "R2_hypothesis": "r2_hypothesis.yaml",
    "R3_reproduce": "r3_repro_spec.yaml",
    "R4_design": "r4_experiment_plan.yaml",
    "R5_execute": "r5_trace.csv",
    "R6_verify": "r6_verdict.json",
    "R7_iterate": "r7_iteration_log.md",
}


# ---------------------------------------------------------------------------
# 守卫：确定性门禁
# ---------------------------------------------------------------------------

@dataclass
class Guard:
    """一条确定性门禁。

    ``fn`` 收到的是本格已落盘的产物路径，返回 ``(通过?, 说明)``。不用大模型 판断，
    因为门禁一旦靠模型，同一份产物两次跑可能一次过一次不过，可复现性就没了。
    """

    key: str
    desc: str
    fn: object
    hard: bool = True   # False = 只告警，不阻断推进

    def run(self, ctx: dict) -> dict:
        try:
            ok, msg = self.fn(ctx)
        except Exception as exc:  # 守卫自己崩了不能假装通过
            ok, msg = False, f"{type(exc).__name__}: {exc}"
        return {"guard": self.key, "desc": self.desc, "ok": bool(ok),
                "hard": self.hard, "msg": str(msg)[:300]}


#: 直接标识符只做「提示 + 脱敏」，不做硬阻断：科研数据里偶尔会出现"某某医院"这类
#: 必须保留的机构名，硬拦会让用户绕过整个流程。硬阻断留给"没有数据指纹"这种事。
_PHI_PAT = re.compile(
    r"(1[3-9]\d{9})|(\d{17}[\dXx])|(住院号\s*[:：]?\s*\w+)|(门诊号\s*[:：]?\s*\w+)"
)


def _phi_guard(ctx: dict) -> tuple[bool, str]:
    """入组材料里不得带电话/身份证/住院号。"""
    p = ctx.get("artifact")
    if not p or not Path(p).exists():
        return False, "未找到入组材料 r0_intake.md"
    text = Path(p).read_text(encoding="utf-8", errors="ignore")
    hits = [m.group(0)[:6] + "…" for m in _PHI_PAT.finditer(text)]
    if hits:
        return False, f"疑似直接标识符 {len(hits)} 处（{', '.join(hits[:3])}），请脱敏后重写"
    return True, "未检出直接标识符"


def _fingerprint_guard(ctx: dict) -> tuple[bool, str]:
    """复现规格必须带数据指纹与样本量。

    数据指纹就是 ``RunContext.meta`` 里登记的那串哈希——没有它，"复现"只能是
    复现一段代码，复现不出同一批数，方法学审稿会直接打回。
    """
    p = ctx.get("artifact")
    if not p or not Path(p).exists():
        return False, "未找到复现规格 r3_repro_spec.yaml"
    text = Path(p).read_text(encoding="utf-8", errors="ignore")
    need = {"data_fingerprint", "n_total", "entry_command"}
    miss = [k for k in need if k not in text]
    if miss:
        return False, f"复现规格缺字段：{miss}"
    return True, "指纹/样本量/入口命令齐全"


def _claims_guard(ctx: dict) -> tuple[bool, str]:
    """论断图谱的每一条都要能落到原文位置。"""
    p = ctx.get("artifact")
    if not p or not Path(p).exists():
        return False, "未找到论断图谱 r1_claim_graph.json"
    data = json.loads(Path(p).read_text(encoding="utf-8", errors="ignore") or "{}")
    claims = data.get("claims") or []
    if not claims:
        return False, "论断图谱为空：至少抽取 1 条核心论断"
    bad = [c.get("id", "?") for c in claims
           if not c.get("locator") or not str(c.get("locator")).strip()]
    if bad:
        return False, f"以下论断缺原文定位（页码/图号/段落）：{bad[:5]}"
    return True, f"{len(claims)} 条论断均有定位"


def _stats_guard(ctx: dict) -> tuple[bool, str]:
    """验证结论里的 P 值必须带方法名，否则一律视为不可核。"""
    p = ctx.get("artifact")
    if not p or not Path(p).exists():
        return False, "未找到验证判决 r6_verdict.json"
    data = json.loads(Path(p).read_text(encoding="utf-8", errors="ignore") or "{}")
    tests = data.get("tests") or []
    if not tests:
        return True, "无统计检验项，跳过"
    bad = [t.get("item", "?") for t in tests if not t.get("method")]
    if bad:
        return False, f"以下检验未标方法（检验名/单双侧/校正方式）：{bad[:5]}"
    return True, f"{len(tests)} 项检验均标注方法"


#: 守卫注册表：key -> Guard。工具侧通过 ``regimes.GUARDS[key].run(ctx)`` 复用。
GUARDS: dict[str, Guard] = {
    g.key: g for g in (
        Guard("no_phi", "入组材料无直接标识符", _phi_guard),
        Guard("fingerprint", "复现规格带数据指纹", _fingerprint_guard),
        Guard("claims_located", "论断均可回溯原文", _claims_guard),
        Guard("stats_method", "统计检验标注方法", _stats_guard, hard=False),
    )
}

#: 已在 ``__all__`` 中导出；此前只有名字没有定义，``import *`` 会抛 AttributeError。
PHI_GUARD: Guard = GUARDS["no_phi"]


# ---------------------------------------------------------------------------
# Regime 定义
# ---------------------------------------------------------------------------

@dataclass
class Regime:
    """科研流程的一格。

    ``tools`` 同时承担两个作用：
    1. 给 ``run_agent`` 做白名单（未声明的工具调不动，等价 Planning 阶段的工具选择）；
    2. 给 ``run_agent`` 拼 system prompt（只把这一格的工具塞进去，上下文更短、更准）。
    """

    key: str
    name: str
    purpose: str
    tools: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)     # 上游产物文件名
    artifact: str = ""                                   # 本格产物文件名
    guards: list[str] = field(default_factory=list)
    next: str | None = None
    mem_kinds: list[str] = field(default_factory=list)   # 本格该检索哪几本记忆

    def active_tools(self, registry) -> list[str]:
        """与注册表求交：注册表里没有的工具名不算数，避免 schema 与实际不符。"""
        if registry is None:
            return list(self.tools)
        return [t for t in self.tools if t in registry.tools]

    def run_guards(self, ctx: dict) -> list[dict]:
        out = []
        for key in self.guards:
            g = GUARDS.get(key)
            if g is None:
                out.append({"guard": key, "desc": "未注册的守卫", "ok": False,
                            "hard": True, "msg": "守卫名拼错或未注册"})
                continue
            out.append(g.run(ctx))
        return out


REGIME_ORDER: list[str] = [
    "R0_intake", "R1_read", "R2_hypothesis", "R3_reproduce",
    "R4_design", "R5_execute", "R6_verify", "R7_iterate",
]

REGIMES: dict[str, Regime] = {
    "R0_intake": Regime(
        key="R0_intake", name="入组与裁决",
        purpose="收下 PDF/数据/临床问题，判断这篇论文能不能做、缺什么",
        tools=["paper_claims", "paper_trace", "data_profile", "llm_ask"],
        inputs=[], artifact=ARTIFACTS["R0_intake"],
        guards=["no_phi"], next="R1_read", mem_kinds=["planning"],
    ),
    "R1_read": Regime(
        key="R1_read", name="论文解读",
        purpose="抽出方法要点与可执行论断，每条论断挂原文定位",
        tools=["paper_claims", "paper_trace", "llm_ask"],
        inputs=[ARTIFACTS["R0_intake"]], artifact=ARTIFACTS["R1_read"],
        guards=["claims_located"], next="R2_hypothesis", mem_kinds=["planning"],
    ),
    "R2_hypothesis": Regime(
        key="R2_hypothesis", name="假设提炼",
        purpose="把论断转成可证伪假设，写清目标效应量与判否条件",
        tools=["llm_ask", "design_experiment", "mem_recall"],
        inputs=[ARTIFACTS["R1_read"]], artifact=ARTIFACTS["R2_hypothesis"],
        guards=[], next="R3_reproduce", mem_kinds=["planning"],
    ),
    "R3_reproduce": Regime(
        key="R3_reproduce", name="方法复现",
        purpose="复现规格：数据指纹、纳排、方案号、入口命令，缺工具时出 CTC 草案",
        tools=["data_profile", "ml_train", "mem_recall", "llm_ask", "radiomics_extract"],
        inputs=[ARTIFACTS["R2_hypothesis"]], artifact=ARTIFACTS["R3_reproduce"],
        guards=["fingerprint"], next="R4_design", mem_kinds=["tool", "coding"],
    ),
    "R4_design": Regime(
        key="R4_design", name="实验方案",
        purpose="消融/分层/外部验证三件套，含样本量与判否阈值",
        tools=["design_experiment", "ml_train", "mem_recall", "llm_ask"],
        inputs=[ARTIFACTS["R3_reproduce"]], artifact=ARTIFACTS["R4_design"],
        guards=[], next="R5_execute", mem_kinds=["planning", "tool"],
    ),
    "R5_execute": Regime(
        key="R5_execute", name="工具执行",
        purpose="按方案跑分析与建模，产出轨迹表供评测",
        # 只列注册表里**真实存在**的工具（test_regime_tools_exist_in_registry 守这条）。
        # 影像/组学四条已封装：radiomics_extract / dl_train / omics_cluster / omics_enrich。
        # 统计线 2026-12 补齐到 20 个：原先只有 4 个，模型遇到"单因素多因素回归""PSM"
        # 这类高频需求只能干看着；补齐后 R5 能覆盖论文方法学段的大多数统计操作。
        # 注意：**verify_results 仍然不在这一格**（跑数据与判结果分离，见 SKILL.md）。
        tools=["data_profile", "stats_table1", "stats_compare", "stats_survival",
               "stats_logistic", "stats_describe", "stats_batch", "stats_uni_multivar",
               "stats_cox", "stats_km", "stats_psm", "stats_subgroup", "stats_rcs",
               "stats_mediation", "stats_corr", "stats_ols", "stats_three_line",
               "stats_sample_size", "stats_meta", "stats_missing", "stats_diagnostic",
               "stats_dca",
               "ml_train", "kg_query",
               "radiomics_extract", "dl_train", "omics_cluster", "omics_enrich"],
        inputs=[ARTIFACTS["R4_design"]], artifact=ARTIFACTS["R5_execute"],
        guards=[], next="R6_verify", mem_kinds=["tool", "coding"],
    ),
    "R6_verify": Regime(
        key="R6_verify", name="结果验证",
        purpose="配对消融 + 置信区间 + 校准，判这条路能不能写进论文",
        tools=["ml_train", "verify_results", "design_experiment", "llm_ask"],
        inputs=[ARTIFACTS["R5_execute"]], artifact=ARTIFACTS["R6_verify"],
        guards=["stats_method"], next="R7_iterate", mem_kinds=["tool", "coding"],
    ),
    "R7_iterate": Regime(
        key="R7_iterate", name="迭代与沉淀",
        purpose="记录修正路径，抽三本记忆，交接给论文/标书阶段",
        tools=["llm_ask", "mem_recall"],
        inputs=[ARTIFACTS["R6_verify"]], artifact=ARTIFACTS["R7_iterate"],
        guards=[], next=None, mem_kinds=["planning", "coding", "tool"],
    ),
}


def get_regime(key: str) -> Regime:
    if key not in REGIMES:
        raise KeyError(f"未知 regime {key}，可用：{REGIME_ORDER}")
    return REGIMES[key]


def next_regime(key: str) -> str | None:
    return get_regime(key).next


def check_advance(key: str, ctx: dict) -> dict:
    """本格能不能往下走。返回 ``ok`` + 每条守卫明细，供 CLI/前端展示。"""
    reg = get_regime(key)
    results = reg.run_guards(ctx)
    blocking = [r for r in results if r["hard"] and not r["ok"]]
    return {
        "regime": key,
        "name": reg.name,
        "next": reg.next,
        "can_advance": not blocking,
        "results": results,
        "blocking": [r["guard"] for r in blocking],
    }


# ---------------------------------------------------------------------------
# 产物与交接
# ---------------------------------------------------------------------------

def _artifact_path(run: RunContext, regime: str) -> Path:
    name = ARTIFACTS.get(regime, f"{regime}.md")
    return run.path(name)


def write_artifact(run: RunContext, regime: str, payload) -> Path:
    """落本格产物。``str`` 原样写；``dict/list`` 写 JSON；``DataFrame`` 写 CSV。"""
    p = _artifact_path(run, regime)
    if isinstance(payload, pd.DataFrame):
        payload.to_csv(p.with_suffix(".csv"), index=False, encoding="utf-8-sig")
        p = p.with_suffix(".csv")
    elif isinstance(payload, (dict, list)):
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        p.write_text(str(payload), encoding="utf-8")
    return p


def read_artifact(run: RunContext, regime: str):
    """读回本格产物。JSON 能解析就返回 dict，否则返回原文。"""
    p = _artifact_path(run, regime)
    if not p.exists() and p.with_suffix(".csv").exists():
        return pd.read_csv(p.with_suffix(".csv"))
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8", errors="ignore")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def record_handoff(run: RunContext, regime: str, note: str = "") -> Result:
    """把本格结果追加到 ``handoff.md``。

    交接文档只写三样：**已确定 / 待确认 / 下一步输入**。这是 kunai 现有 13 阶段
    工作台的既定约定，这里沿用，目的是让下游（论文、标书）不必追忆全部过程。
    """
    reg = get_regime(regime)
    ctx = {"artifact": str(_artifact_path(run, regime))}
    gate = check_advance(regime, ctx)
    res = Result.create(f"交接-{reg.name}", run, regime=regime)

    lines = [
        f"## {conv_time()} · {reg.key} {reg.name}",
        "",
        f"- **本格目的**：{reg.purpose}",
        f"- **产物**：`{Path(ctx['artifact']).name}`",
        f"- **门禁**：" + ("通过" if gate["can_advance"] else
                          f"未通过（{', '.join(gate['blocking'])}）"),
        f"- **下一步**：{gate['next'] or '收尾，转交接'}",
    ]
    if note:
        lines += ["", "### 人工备注", note]
    if not gate["can_advance"]:
        lines += ["", "### 未过门禁项",
                  *[f"- {r['guard']}（{r['desc']}）：{r['msg']}"
                    for r in gate["results"] if r["hard"] and not r["ok"]]]

    path = run.path(HANDOFF_NAME)
    existing = path.read_text(encoding="utf-8") if path.exists() else \
        f"# 研究交接 · {run.run_id}\n\n> 每格自动追加，只读不改上文。\n\n"
    path.write_text(existing + "\n".join(lines) + "\n", encoding="utf-8")

    res.add_text(f"交接已写入 {path}")
    res.add_metric("can_advance", gate["can_advance"])
    res.save()
    return res


def conv_time() -> str:
    return time.strftime("%Y-%m-%d %H:%M")
