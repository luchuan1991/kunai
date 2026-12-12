"""研究闭环工具线：从论文解读到验证判定的可执行件。

为什么单独一条线
--------------
``stats/`` ``ml/`` 解决"数据怎么算"，``agent/bench.py`` 解决"跑完怎么评"，中间还缺一段：
**从一篇论文的论断，走到一份能跑的实验方案，再走到一个敢写进论文的判决**。
这一段以前靠人写，现在把它做成确定性函数 + 可调用工具，让智能体的每一格都踩在硬地上。

四个函数对应四格
--------------
| 函数 | regime | 干什么 | 不干什么 |
|---|---|---|---|
| ``paper_claims`` | R1 | 切章节、抽带定位的论断 | 不生成论文里没有的结论 |
| ``paper_trace`` | R1/R3 | 方法 → 步骤 → 方案号 → 缺什么 | 不猜参数，缺就写"待验证" |
| ``design_experiment`` | R4 | 主分析 + 消融 + 外部验证三件套 | 不替人定业务阈值 |
| ``verify_results`` | R6 | 配对检验 + CI + 校准 + 越界检查 | 不把 P<0.05 当有效 |

设计原则：**每个产出都带"证据来源"**。论断带原文定位，复现规格带数据指纹，
实验方案带判否阈值，验证判决带检验方法名。这四样齐了，一份研究才算可审。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.result import Result

__all__ = [
    "Claim",
    "paper_claims",
    "paper_trace",
    "design_experiment",
    "verify_results",
    "SOLAR_MAP",
]

# ---------------------------------------------------------------------------
# R1 论文解读
# ---------------------------------------------------------------------------

#: 章节切分：Nature 系期刊的常见标题。允许 "1. Introduction"、"## Methods"、
#: "Abstract" 等写法；匹配不到就整篇当一个 section，不假装切开了。
_SECTION = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\d+\.?\s*)?"
    r"(Abstract|Introduction|Results|Discussion|Methods|Online Methods|Conclusion|"
    r"Limitations|Star\s*\*?\s*Methods|摘要|引言|方法|结果|讨论|结论|局限性)"
    r"\s*[:：]?\s*$", re.I | re.M
)
#: 论断触发词：数字结论、比较结论、因果/关联词。宁可多抽，人工删除比人工补全便宜。
_CLAIM_CUE = re.compile(
    r"(显著|提高|降低|优于|超过|相关|促进|抑制|导致|预测|达到|提升|下降|"
    r"significant|outperform|improve|increase|decrease|associated|predict|achiev)", re.I
)
#: 在句子里抓定位线索：图表号、P 值、样本量
_LOCATOR = re.compile(
    r"(Fig(?:ure)?\.?\s*\d+[a-z]?|Table\s*\d+|Extended Data Fig\.\s*\d+|"
    r"[Pp]\s*[=<>]\s*[\d.×x\s\-*e^]+|\bn\s*=\s*[\d,]+)", re.I
)


#: 规范章节名：论文正文里章节写法五花八门（"3. Results"、"RESULTS AND DISCUSSION"），
#: 统一成这几种，下游按章节筛论断时才不用写一堆别名。
_CANON = ["Abstract", "Introduction", "Methods", "Results", "Discussion",
          "Conclusion", "Limitations", "摘要", "引言", "方法", "结果", "讨论", "结论"]


@dataclass
class Claim:
    """一条可执行论断。``locator`` 是它能不能进论文的命门。"""

    id: str
    text: str
    section: str
    locator: str
    claim_type: str        # performance | comparison | mechanism | scope
    verifiable: bool       # 有数字 + 有定位 = 可复现验证
    evidence: list[str]

    def to_row(self) -> dict:
        return {
            "id": self.id, "章节": self.section, "论断": self.text[:160],
            "定位": self.locator, "类型": self.claim_type,
            "可验证": "是" if self.verifiable else "否",
            "证据": ";".join(self.evidence)[:80],
        }


_MD_HEAD = re.compile(r"^\s*#{1,6}\s*(.+?)\s*$", re.M)


def _split_sections(text: str) -> list[tuple[str, str, int]]:
    """返回 ``[(章节名, 正文, 起始行号)]``。行号用于无图表号时的兜底定位。

    两条路：先认 Markdown 井号标题（转换过的 md 最可靠），认不到再退回关键词标题。
    两者都不做"猜测式切分"——切错了会让论断挂到错误章节，比不切更糟。
    """
    # 逐行扫描：行首是 Markdown 井号标题就开新节，否则累积正文。
    # 比"按位置切片再抠标题行"少一处偏移错误——后者出过整个标题被吞进正文的问题。
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks: list[list] = []
    buf: list[str] = []
    cur_name: str | None = None
    cur_line = 1
    for lineno, line in enumerate(text.split("\n"), start=1):
        m = _MD_HEAD.match(line)
        if m:
            if cur_name is not None or buf:
                blocks.append([cur_name, "\n".join(buf), cur_line])
            cur_name, buf, cur_line = m.group(1).strip(), [], lineno + 1
        else:
            buf.append(line)
    if cur_name is not None or buf:
        blocks.append([cur_name, "\n".join(buf), cur_line])

    # 一个井号标题都没认到 → 退回关键词标题；再不行就整篇当正文，不硬切
    if not any(b[0] for b in blocks):
        kw = [(m.group(1), text[:m.start()].count("\n") + 1) for m in _SECTION.finditer(text)]
        if kw:
            blocks = []
            for i, (name, line) in enumerate(kw):
                seg = text.split("\n")
                s = line
                e = (kw[i + 1][1] - 1) if i + 1 < len(kw) else len(seg)
                blocks.append([name, "\n".join(seg[s:e]), line + 1])
        else:
            return [("正文", text, 1)]

    out: list[tuple[str, str, int]] = []
    for name, body, line in blocks:
        if name is None:  # 首个标题之前的带头信息，不进论断抽取
            continue
        key = re.sub(r"^[\d.\s]+", "", name).strip().lower()
        canon = next((c for c in _CANON if key.startswith(c.lower())), name)
        out.append((canon, body, line))
    return out or [("正文", text, 1)]


def _paragraphs(body: str, max_len: int = 1200) -> list[str]:
    """按空行切段；过长的段落再按句号切，避免一段里只取第一句就停。

    PDF 正文抽出来经常是"一行一句"，空行切会得到一堆碎句；反过来纯文本论文
    一段上千字，不切会把后面的论断一起吞掉。两头都切一刀，取中间。
    """
    out: list[str] = []
    for block in re.split(r"\n\s*\n", body):
        block = " ".join(line.strip() for line in block.splitlines() if line.strip())
        if not block:
            continue
        if len(block) <= max_len:
            out.append(block)
            continue
        buf = ""
        for sent in re.split(r"(?<=[。！？.!?])\s*", block):
            if len(buf) + len(sent) > max_len and buf:
                out.append(buf)
                buf = sent
            else:
                buf += sent
        if buf:
            out.append(buf)
    return out


def paper_claims(
    source: str | Path,
    max_claims: int = 40,
    run: RunContext | None = None,
) -> Result:
    """从论文全文/摘要里抽论断，每条挂定位。

    ``source`` 支持：``.txt``/``.md`` 直读；``.pdf`` 需系统已装 ``pymupdf``（未装时明确报缺，
    不用 OCR 假装读到了）。抽取规则是**规则 + 线索**，不调大模型：
    模型抽取不可复现，而"论断清单"是要给审稿人看的。

    返回表 ``claims``，列含 id/章节/论断/定位/类型/可验证。
    """
    p = Path(source)
    if not p.exists():
        raise FileNotFoundError(f"找不到论文文件：{p}")
    if p.suffix.lower() == ".pdf":
        try:
            import fitz  # pymupdf
        except ImportError as exc:
            raise RuntimeError(
                "读 PDF 需要 pymupdf：pip install pymupdf；或先用 ima/知网导出正文 txt 再跑"
            ) from exc
        with fitz.open(p) as doc:
            text = "\n\n".join(page.get_text() for page in doc)
    else:
        text = p.read_text(encoding="utf-8", errors="ignore")

    claims: list[Claim] = []
    for sec_name, body, base_line in _split_sections(text):
        # 先按空行切段、段内再拼行：PDF 抽出来的正文常常一行一断，
        # 只按行判长度会把一句完整论断切碎，导致整篇只能抽到两三条。
        for para in _paragraphs(body):
            if len(para) < 25 or not _CLAIM_CUE.search(para):
                continue
            for sent in re.split(r"(?<=[。！？.!?])\s+", para):
                sent = sent.strip()
                if len(sent) < 25 or not _CLAIM_CUE.search(sent):
                    continue
                locs = [m.group(0).strip() for m in _LOCATOR.finditer(sent)]
                has_num = bool(re.search(r"\d", sent))
                ctype = (
                    "performance" if re.search(r"AUC|准确率|成功率|%|F1|灵敏度|特异度", sent)
                    else "comparison" if re.search(r"优于|超过|相比|vs\.?|outperform", sent, re.I)
                    else "mechanism" if re.search(r"促进|抑制|调控|通路|靶点|作用于", sent)
                    else "scope"
                )
                claims.append(Claim(
                    id=f"C{len(claims) + 1:03d}",
                    text=sent[:400],
                    section=sec_name,
                    locator=", ".join(dict.fromkeys(locs)) or f"L{base_line}",
                    claim_type=ctype,
                    verifiable=bool(locs) and has_num,
                    evidence=locs,
                ))
                # 这里的 break 只跳句子层；条数上限由外层两处统一判断
                if len(claims) >= max_claims:
                    break
            if len(claims) >= max_claims:
                break
        if len(claims) >= max_claims:
            break

    res = Result.create("论文论断抽取", run, source=p.name, n_claims=len(claims))
    df = pd.DataFrame([c.to_row() for c in claims])
    res.add_table("claims", df)
    n_ver = int(sum(c.verifiable for c in claims))
    res.add_metric("n_verifiable", n_ver)
    res.add_metric("verifiable_ratio", round(n_ver / len(claims), 3) if claims else 0.0)
    res.add_text(
        f"抽出 {len(claims)} 条论断，其中 {n_ver} 条带数字+定位可直接验证；"
        f"占比 {res.metrics['verifiable_ratio']:.0%}。"
        "带定位的论断才能进复现清单，其余标‘待验证’。"
    )
    if claims and n_ver / len(claims) < 0.3:
        res.warn("可验证论断不足三成：先确认输入是正文而非仅摘要")
    res.save()
    return res


#: 方法关键词 → kunai 方案号 / 可用工具。缺的那个就是"要补的缺口"。
SOLAR_MAP: dict[str, dict] = {
    "radiomics": {"signal": ["radiomics", "影像组学", "纹理特征", "pyradiomics"],
                  "sol": "sol1", "tool": "radiomics_extract"},
    "deep_learning": {"signal": ["CNN", "Transformer", "ResNet", "深度学习", "迁移学习"],
                      "sol": "sol4", "tool": "dl_train"},
    "survival": {"signal": ["生存分析", "Cox", "Kaplan", "风险比", "HR"],
                 "sol": "sol9", "tool": "stats_survival"},
    "clustering": {"signal": ["聚类", "分型", "亚型", "UMAP", "单细胞"],
                   "sol": "sol7", "tool": "omics_cluster"},
    "enrichment": {"signal": ["富集", "通路", "GO", "KEGG", "GSEA"],
                   "sol": "sol5", "tool": "omics_enrich"},
    "multimodal": {"signal": ["多模态", "融合", "影像+临床", "病理+组学"],
                   "sol": "sol6", "tool": "ml_train"},
    "segmentation": {"signal": ["分割", "勾画", "U-Net", "Dice"],
                     "sol": "sol12", "tool": "dl_train"},
    "tabular_ml": {"signal": ["XGBoost", "随机森林", "预测模型", "列线图", "LASSO"],
                   "sol": "sol16", "tool": "ml_train"},
}


def paper_trace(source: str | Path, run: RunContext | None = None) -> Result:
    """把论文方法段映射成 kunai 可执行步骤，并点明缺口。

    产出三样：**步骤链**（人看得懂）、**方案号**（能直接跑）、**缺口清单**（要补什么）。
    缺工具时给「CTC 草案」：说明需要新写哪个工具、输入输出是什么，交人工审后入库。
    """
    from .memory import MemoryStore

    p = Path(source)
    text = p.read_text(encoding="utf-8", errors="ignore") if p.suffix.lower() != ".pdf" \
        else paper_claims(p, run=run).tables["claims"].to_string()

    hits: list[dict] = []
    low = text.lower()
    for key, spec in SOLAR_MAP.items():
        sig = [s for s in spec["signal"] if s.lower() in low]
        if sig:
            hits.append({"方法族": key, "命中信号": "/".join(sig[:4]),
                         "对应方案": spec["sol"], "对应工具": spec["tool"], "覆盖": "已覆盖"})

    # 论文提到但 kunai 没有典型工具族的（如流式、空间转录组、冷冻电镜）→ 缺口
    uncovered_cues = {
        "空间转录组": "空间转录组", "流式细胞": "flow cytometry", "冷冻电镜": "cryo-EM",
        "蛋白质结构预测": "AlphaFold", "代谢通路通量": "flux balance",
    }
    gaps = [{"缺口": cn, "线索": en, "处理": "CTC 草案：先按文档写薄封装，人工审后入白名单"}
            for cn, en in uncovered_cues.items() if en.lower() in low]

    steps = [f"{i + 1}. [{h['方法族']}] 用 {h['对应工具']} 跑 {h['对应方案']}（依据：{h['命中信号']}）"
             for i, h in enumerate(hits)]
    steps.append(f"{len(steps) + 1}. 汇总为轨迹表 → 交给 R6 验证（配对消融 + CI）")

    # 检索同类历史骨架：有就用，没有就从零
    mem = MemoryStore()
    prior = mem.search("planning", " ".join(h["方法族"] for h in hits) or text[:200], top_k=3)
    if prior:
        steps.insert(0, f"0. 参考历史骨架（rec_id={prior[0]['rec_id']}，胜率 "
                        f"{prior[0]['tries']}/{prior[0]['uses']}）：{prior[0]['content'][:120]}")

    res = Result.create("方法复现映射", run, source=p.name, n_hits=len(hits), n_gaps=len(gaps))
    res.add_table("plan", pd.DataFrame(hits) if hits else
                  pd.DataFrame(columns=["方法族", "命中信号", "对应方案", "对应工具", "覆盖"]))
    if gaps:
        res.add_table("gaps", pd.DataFrame(gaps))
    res.add_text("复现步骤：\n" + "\n".join(steps))
    res.add_metric("coverage", f"{len(hits)}/{len(hits) + len(gaps)}")
    if not hits:
        res.warn("未识别到任何方法族：检查输入是否为方法段全文")
    res.save()
    return res


# ---------------------------------------------------------------------------
# R4 实验方案
# ---------------------------------------------------------------------------

def _n_for_auc(auc: float, ratio: float = 0.5, alpha: float = 0.05,
               power: float = 0.8) -> tuple[int, int]:
    """二分类 AUC 的样本量（Hanley-McNeil 近似）。

    两组方差近似同构，先用等方差公式得到总量 n，再按 ratio 拆：

        n_total = (z_{1-α/2} + z_{1-β})² * (Q1 + Q2 + 2A²) / (A - 0.5)²
        Q1 = A / (2 - A),  Q2 = 2A² / (1 + A)

    这给的是**下界**。实际还要受 EPV（每个自变量 10 个事件）与脱落率约束，
    三者取大由调用方决定——这不是保守，是审稿人必问的三条。
    """
    a = float(auc)
    if not 0.5 < a < 1.0:
        raise ValueError("AUC 需在 (0.5, 1) 区间，等于 0.5 时样本量无有限解")
    za = 1.959963984540054 if abs(alpha - 0.05) < 1e-9 else abs(_norm_ppf(alpha / 2))
    zb = 0.8416212335729143 if abs(power - 0.8) < 1e-9 else abs(_norm_ppf(1 - power))
    q1 = a / (2 - a)
    q2 = 2 * a ** 2 / (1 + a)
    n_total = (za + zb) ** 2 * (q1 + q2 + 2 * a * a) / (a - 0.5) ** 2
    n1 = int(math.ceil(n_total * (1 - ratio)))
    n0 = int(math.ceil(n_total * ratio))
    return max(2, n1), max(2, n0)


def _norm_ppf(p: float) -> float:
    """标准正态分位数（Acklam 有理逼近，误差 <1.15e-9）。只为免依赖 scipy。"""
    p = float(p)
    if not 0.0 < p < 1.0:
        raise ValueError("p 需在 (0,1)")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - pl:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def design_experiment(
    target_auc: float = 0.80,
    baseline_auc: float = 0.70,
    n_features: int = 10,
    n_centers: int = 1,
    run: RunContext | None = None,
) -> Result:
    """生成实验方案三件套：主分析 / 消融 / 外部验证，含样本量与判否阈值。

    参数都是**临床前设**（可先验论证的量），不是从结果反推的。这一点决定了
    方案能不能写进 Protocol——事后调阈值是审稿人最常打的点。
    """
    n1, n0 = _n_for_auc(target_auc)
    events_min = n_features * 10  # EPV 经验下限
    n_required = max(n1 + n0, events_min * 2)

    arms = [
        {"臂": "A1 主分析", "目的": "验证主假设", "设计": "训练/内部验证 7:3 分层",
         "指标": f"AUC ≥ {target_auc}（Lowe CI 下限 > {baseline_auc}）",
         "判否": f"若 CI 下限 ≤ {baseline_auc}，主假设不成立"},
        {"臂": "A2 消融", "目的": "证明每个模态都有增量", "设计": "同批任务、同划分、逐一去掉模态",
         "指标": "ΔAUC 的配对 Bootstrap 95% CI", "判否": "CI 跨 0 即该模态无增量，需删"},
        {"臂": "A3 外部验证", "目的": "证明可迁移", "设计": f"{max(1, n_centers - 1)} 个外中心独立验证",
         "指标": "外部 AUC/校准斜率", "判否": "外部 AUC 掉 >0.10 或校准斜率偏离 1 过多"},
        {"臂": "A4 临床可用性", "目的": "决策曲线净收益", "设计": "DCA 阈值 0.1–0.9",
         "指标": "净收益高于 treat-all / treat-none", "判否": "全程低于两条极端策略"},
    ]
    res = Result.create("实验方案", run, target_auc=target_auc, baseline_auc=baseline_auc,
                        n_features=n_features, n_centers=n_centers)
    res.add_table("arms", pd.DataFrame(arms))
    res.add_metric("n_case", n1)
    res.add_metric("n_control", n0)
    res.add_metric("n_required", n_required)
    res.add_text(
        f"样本量下界：{n_required}（病例 {n1} / 对照 {n0}，按 AUC {target_auc} vs "
        f"{baseline_auc} 的 Hanley-McNeil 近似；另受 EPV≥10 约束：{n_features} 个自变量需 "
        f"≥{events_min} 事件）。实际入组按 15% 脱落上调至 {int(n_required / 0.85)}。"
    )
    res.warn("样本量为统计下界，多中心还需按各中心病例构成做分层配额")
    res.save()
    return res


# ---------------------------------------------------------------------------
# R6 验证
# ---------------------------------------------------------------------------

def _wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def verify_results(
    trace: str | Path,
    baseline: str = "",
    variant: str = "",
    n_boot: int = 2000,
    run: RunContext | None = None,
) -> Result:
    """验证一次实验：成功率 CI、配对消融（McNemar + Bootstrap）、失败类型、成本。

    复用 ``bench`` 的三件套，但**加了越界检查**：成功率 >1、CI 宽于 0.4、配对任务不足
    30 例时直接标红——这三种情况下任何"显著"都不可信，而论文里最常见的就是
    拿着小样本的显著差异下结论。
    """
    from . import bench

    p = Path(trace)
    df = pd.read_csv(p) if p.suffix.lower() == ".csv" else pd.DataFrame(
        pd.read_json(p).to_dict(orient="records"))

    ev = bench.eval_traces(df, run=run)
    res = Result.create("结果验证", run, trace=p.name, n=len(df))
    for k, v in ev.tables.items():
        res.add_table(k, v)
    for k, v in ev.metrics.items():
        res.add_metric(k, v)

    verdict: dict = {"trace": p.name, "tests": [], "flags": []}
    succ_col = "success" if "success" in df.columns else None
    if succ_col:
        ok = df[succ_col].astype(str).str.lower().isin(["1", "true", "yes", "成功", "是"])
        k, n = int(ok.sum()), len(ok)
        lo, hi = _wilson(k, n)
        verdict["tests"].append({
            "item": "总体成功率", "method": "Wilson 95%CI（二项）",
            "value": f"{k}/{n}={k / n:.3f}", "ci": f"[{lo:.3f}, {hi:.3f}]",
            "note": "CI 宽 >0.40 视为样本不足" if hi - lo > 0.40 else "样本量可接受",
        })

    if baseline and variant and {"config"} <= set(df.columns):
        ab = bench.ablate_test(df, baseline=baseline, variant=variant, n_boot=n_boot, run=run)
        for k, v in ab.metrics.items():
            verdict["tests"].append({"item": f"消融 {baseline} vs {variant}", "method": "McNemar 精确 + 配对 Bootstrap",
                                     "value": str(v), "ci": "", "note": ""})
        for k, v in ab.tables.items():
            res.add_table(f"ablate_{k}", v)

    # 越界检查
    if succ_col:
        rate = float(ok.mean())
        if not 0.0 <= rate <= 1.0:
            verdict["flags"].append(f"成功率越界：{rate}")
        if len(df) < 30:
            verdict["flags"].append(f"轨迹仅 {len(df)} 条，任何显著性结论都不可靠")
    if "steps" in df.columns and pd.to_numeric(df["steps"], errors="coerce").gt(15).any():
        verdict["flags"].append("存在 >15 步的长流程任务（论文报告的主要失败场景）")

    res.add_text(
        f"检验 {len(verdict['tests'])} 项，风险标记 {len(verdict['flags'])} 条。"
        + ("\n" + "\n".join(f"- {f}" for f in verdict["flags"]) if verdict["flags"] else "")
    )
    res.add_metric("n_flags", len(verdict["flags"]))
    # 越界项同时进 warn：CLI 只打印 warnings，不进 warn 等于人看不见
    for flag in verdict["flags"]:
        res.warn(flag)
    res.save()
    verdict["verdict_file"] = str(res.run.dir / "summary.md")
    return res


def bootstrap_delta(y: np.ndarray, p_a: np.ndarray, p_b: np.ndarray,
                    metric: str = "auc", n_boot: int = 2000, seed: int = 42) -> dict:
    """两种预测的配对 Bootstrap 差值 CI（内置，不依赖 sklearn）。

    ``metric='auc'`` 用秩和法算 AUC，免得为了一个指标把 sklearn 拖进来。
    """
    y = np.asarray(y).astype(int)
    a = np.asarray(p_a, dtype=float)
    b = np.asarray(p_b, dtype=float)
    if not (len(y) == len(a) == len(b)):
        raise ValueError("y/p_a/p_b 长度不一致")

    def _auc(y_, p_):
        pos, neg = p_[y_ == 1], p_[y_ == 0]
        if len(pos) == 0 or len(neg) == 0:
            return float("nan")
        order = np.argsort(np.concatenate([pos, neg]))
        ranks = np.empty_like(order, dtype=float)
        ranks[order] = np.arange(1, len(order) + 1)
        r_pos = ranks[:len(pos)].sum()
        return (r_pos - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))

    rng = np.random.default_rng(seed)
    base = _auc(y, a) - _auc(y, b) if metric == "auc" else float("nan")
    deltas = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        d = _auc(y[idx], a[idx]) - _auc(y[idx], b[idx])
        if not np.isnan(d):
            deltas.append(d)
    lo, hi = (float(np.percentile(deltas, 2.5)), float(np.percentile(deltas, 97.5))) \
        if deltas else (float("nan"), float("nan"))
    return {"delta": round(float(base), 4), "ci95": [round(lo, 4), round(hi, 4)],
            "crosses_zero": bool(lo <= 0 <= hi), "n_boot": n_boot}
