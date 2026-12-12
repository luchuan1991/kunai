"""三种记忆与自进化（MR）：把"每次重来"变成"越用越快"。

为什么不直接上向量库
------------------
医院内网常见情况是：没有 GPU、没有外网、装不了 sentence-transformers。BioMedAgent 用
语义相似度检索记忆，这里退一档——用 **字符 n-gram BM25F** 做检索，纯标准库实现，
零依赖、零下载、确定性（同样输入同样排序，可写进论文方法学）。中文短文本上 n-gram
并不比小模型差多少，且不会因为换 embedding 版本导致历史记忆全部失效。

三个记忆库对应 BioMedAgent 的 tool / planning / coding memory
-----------------------------------------------------------
* ``tool``：某工具在什么前提下可用、踩过什么坑、参数怎么给 → 减少工具误用；
* ``planning``：去实例化的步骤骨架（文件名、列名替成占位符）→ 减少重复规划；
* ``coding``：目标 → 代码的键值对，按目标描述匹配而不是按代码字符串匹配。

两种更新策略（论文里的 IMF / CMA）
--------------------------------
* **IMF**（insert-only）：只追加，永不改。安全，但记忆会越积越脏。
* **CMA**（consolidate）：同键合并，保留胜出者。库干净，但可能丢细节。
默认按 ``scope`` 分开：跨项目的普适经验走 ``global``（CMA），单项目的具体坑走
``project``（IMF），避免一个项目的怪癖污染另一个项目。

文献依据
--------
Bu D, et al. Nat Biomed Eng 2026. DOI:10.1038/s41551-026-01634-6
（MR 三轮迭代成功率 52%→77%；IMF 与 CMA 均可显著降低重复探索，P<1e-7）
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..core.result import Result

__all__ = [
    "MemoryRecord",
    "MemoryStore",
    "KINDS",
    "STRATEGIES",
    "default_store",
    "recall",
    "log_run",
    "extract_from_trace",
    "MEMORY_SCHEMA_DOC",
]

KINDS = ("tool", "planning", "coding")
STRATEGIES = ("IMF", "CMA")

#: 记忆库 schema 说明（写进文档，避免下次接手的人猜字段含义）
MEMORY_SCHEMA_DOC = """
记忆一条 = 一次任务里值得复用的一点经验
  kind       tool | planning | coding
  scope      global（跨项目） | project（当前项目）
  key        去实例化后的目标描述（planning/coding）或工具名（tool）
  goal       给人看的一句话
  content    planning: 步骤骨架；coding: 代码或命令；tool: 使用要点
  context    前提条件（数据形态、样本量档位、器官/病种）
  outcome    success | partial | fail
  score      0~1，成功=1，部分=0.5，失败=0（失败也记，避免重踩）
  evidence   run_id 或论文 DOI，便于回溯
  uses/tries 被检索命中次数 / 被采纳后仍成功的次数（用于 CMA 保留胜出者）
""".strip()

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+")
_CJK = re.compile(r"[\u4e00-\u9fff]")


# ---------------------------------------------------------------------------
# 分词与打分
# ---------------------------------------------------------------------------

def _tokens(text: str) -> list[str]:
    """英文按词、中文按 1~3 元字符，兼顾病历短语与代码标识符。"""
    text = text or ""
    toks: list[str] = [m.group(0).lower() for m in _WORD.finditer(text)]
    cjk = _CJK.findall(text)
    for n in (2, 3):
        toks += ["".join(cjk[i:i + n]) for i in range(len(cjk) - n + 1)]
    toks += cjk
    return toks


def _idf(df: int, n: int) -> float:
    return math.log(1 + (n - df + 0.5) / (df + 0.5))


def _bm25(query: str, doc: str, df: int, n: int, dl: float, avgdl: float,
          k1: float = 1.5, b: float = 0.75) -> float:
    q_toks = _tokens(query)
    if not q_toks:
        return 0.0
    d_toks = _tokens(doc)
    if not d_toks:
        return 0.0
    tf: dict[str, int] = {}
    for t in d_toks:
        tf[t] = tf.get(t, 0) + 1
    s = 0.0
    for t in set(q_toks):
        f = tf.get(t, 0)
        if not f:
            continue
        s += _idf(df, n) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / (avgdl or 1)))
    return s


# ---------------------------------------------------------------------------
# 存储
# ---------------------------------------------------------------------------

@dataclass
class MemoryRecord:
    kind: str
    key: str
    goal: str
    content: str
    context: str = ""
    outcome: str = "success"
    score: float = 1.0
    scope: str = "project"
    evidence: str = ""
    uses: int = 0
    tries: int = 0
    created: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S"))
    rec_id: str = ""

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"kind 必须是 {KINDS}，收到 {self.kind}")
        if not self.rec_id:
            h = hashlib.sha1(f"{self.kind}|{self.scope}|{self.key}".encode()).hexdigest()
            self.rec_id = h[:12]

    def text(self) -> str:
        """用于检索的拼接文本：目标 > 上下文 > 内容（权重靠重复实现）。"""
        return " ".join([self.goal, self.goal, self.context, self.key, self.content[:800]])


class MemoryStore:
    """JSONL 记忆库。一文件一 kind，追加写，改库整文件重写（几十 KB 量级，不必上库）。"""

    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root else default_root()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, kind: str, scope: str) -> Path:
        return self.root / f"{scope}.{kind}.jsonl"

    # -- 读 --------------------------------------------------------------
    def load(self, kind: str, scope: str = "") -> list[MemoryRecord]:
        out: list[MemoryRecord] = []
        scopes = [scope] if scope else ["global", "project"]
        for sc in scopes:
            p = self.path(kind, sc)
            if not p.exists():
                continue
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(MemoryRecord(**json.loads(line)))
                except (json.JSONDecodeError, TypeError, ValueError):
                    continue  # 坏行跳过，不让一条脏记录废掉整个库
        return out

    def count(self) -> dict[str, int]:
        return {k: len(self.load(k)) for k in KINDS}

    # -- 写 --------------------------------------------------------------
    def _rewrite(self, kind: str, scope: str, recs: list[MemoryRecord]) -> None:
        p = self.path(kind, scope)
        p.write_text("\n".join(json.dumps(asdict(r), ensure_ascii=False) for r in recs)
                     + ("\n" if recs else ""), encoding="utf-8")

    def put(self, rec: MemoryRecord, strategy: str = "IMF") -> str:
        """写入一条。返回 ``added`` / ``merged`` / ``skipped``。

        CMA 的合并规则：同 rec_id 时比较分数，高者胜；同分则累加 uses 保留内容更短的那条
        （短意味着去实例化更彻底，复用面更广）。
        """
        if strategy not in STRATEGIES:
            raise ValueError(f"strategy 必须是 {STRATEGIES}")
        recs = self.load(rec.kind, rec.scope)
        idx = next((i for i, r in enumerate(recs) if r.rec_id == rec.rec_id), None)

        if idx is None:
            recs.append(rec)
            self._rewrite(rec.kind, rec.scope, recs)
            return "added"

        if strategy == "IMF":
            recs.append(rec)
            self._rewrite(rec.kind, rec.scope, recs)
            return "added"

        old = recs[idx]
        winner, loser = (rec, old) if rec.score >= old.score else (old, rec)
        if rec.score == old.score and len(rec.content) < len(old.content):
            winner, loser = rec, old
        merged = MemoryRecord(**{**asdict(winner)})
        merged.uses = old.uses + rec.uses
        merged.tries = old.tries + rec.tries
        if merged.content != loser.content:
            merged.context = (merged.context + " | " + loser.context).strip(" |")[:300]
        recs[idx] = merged
        self._rewrite(rec.kind, rec.scope, recs)
        return "merged"

    def reinforce(self, kind: str, scope: str, rec_id: str, win: bool) -> None:
        """记忆被采纳后回报结果：命中数+1，成功则胜场+1。这是"自我进化"的量化入口。"""
        recs = self.load(kind, scope)
        for r in recs:
            if r.rec_id == rec_id:
                r.uses += 1
                if win:
                    r.tries += 1
                self._rewrite(kind, scope, recs)
                return

    # -- 检索 ------------------------------------------------------------
    def search(self, kind: str, query: str, top_k: int = 5,
               min_score: float = 0.0) -> list[dict]:
        """BM25 检索 + 成功率加成。返回带 ``rec_id`` 与 ``score`` 的字典列表。"""
        recs = [r for r in self.load(kind) if r.score > 0 or r.outcome == "fail"]
        if not recs:
            return []
        docs = [r.text() for r in recs]
        n = len(docs)
        avgdl = sum(len(_tokens(d)) for d in docs) / n
        # 文档频次：近似用"该词是否出现在 doc 中"，单库几十到几千条，O(n) 可接受
        q_toks = set(_tokens(query))
        df_map = {t: sum(1 for d in docs if t in _tokens(d)) for t in q_toks}

        scored = []
        for r, d in zip(recs, docs):
            base = sum(_bm25(t, d, df_map.get(t, 1), n, len(_tokens(d)), avgdl) for t in q_toks)
            if base <= 0:
                continue
            # 先按"这条经验本身的质量"排序，再乘一个温和的复用加成。
            # 早期版本不加 r.score，导致 90% 成功的骨架和 60% 的排在一起（分数相等），
            # 检索出来的"最佳实践"可能是失败经验——这是记忆系统最危险的失败模式。
            quality = max(0.05, float(r.score))
            win = 0.6 + 0.4 * (r.tries / r.uses if r.uses else 1.0)
            scored.append((base * quality * win, r))
        scored.sort(key=lambda x: -x[0])
        out = []
        for s, r in scored[:top_k]:
            if s < min_score:
                continue
            # 原始 score 字段是"这条记忆本身的分量"（成功=1/部分=0.5/失败=0），
            # 排名分另起名，免得调用方把检索分当成功分用。
            d = asdict(r)
            d["rank_score"] = round(s, 4)
            d["score"] = round(float(r.score), 2)
            out.append(d)
        return out


def default_root() -> Path:
    """记忆库位置：``KUNAI_MEMORY_DIR`` > ``$KUNAI_HOME/memory`` > 仓库 ``var/memory``。"""
    env = os.getenv("KUNAI_MEMORY_DIR", "").strip()
    if env:
        return Path(env)
    try:
        from ..core.config import load

        home = load().home / "memory"
        if home.parent.is_dir():
            return home
    except Exception:
        pass
    return Path(__file__).resolve().parents[2] / "var" / "memory"


def default_store(root: str | Path | None = None) -> MemoryStore:
    return MemoryStore(root)


# ---------------------------------------------------------------------------
# 高层接口：检索、日志、抽取
# ---------------------------------------------------------------------------

def recall(query: str, kind: str | None = None, top_k: int = 5,
           root: str | Path | None = None) -> Result:
    """按查询检索记忆。``kind=None`` 时三本都查，按分数合并。"""
    store = default_store(root)
    kinds = [kind] if kind else list(KINDS)
    rows = []
    for k in kinds:
        for hit in store.search(k, query, top_k=top_k):
            rows.append({"记忆类型": k, "目标": hit["goal"], "上下文": hit["context"][:60],
                         "得分": hit["rank_score"], "胜率": f"{hit['tries']}/{hit['uses']}",
                         "内容": hit["content"][:120], "rec_id": hit["rec_id"],
                         "scope": hit["scope"]})
    import pandas as pd  # 局部导入：本模块核心路径不依赖 pandas

    df = pd.DataFrame(rows).sort_values("得分", ascending=False).head(top_k) if rows \
        else pd.DataFrame(columns=["记忆类型", "目标", "内容", "得分"])
    res = Result.create("记忆检索", query=query, kind=kind or "all")
    res.add_table("memories", df)
    res.add_text(f"命中 {len(df)} 条；库容量 {store.count()}")
    res.save()
    return res


def log_run(trace_csv: str | Path, outcome: str, note: str = "",
            scope: str = "project", strategy: str = "IMF",
            root: str | Path | None = None) -> Result:
    """把一次成功（或失败）的分析写成记忆三条：工具要点 + 步骤骨架 + 代码键值。

    ``trace_csv`` 用 ``bench.trace_template`` 的字段（task_id / steps / tool_ok / ...），
    多一列 ``artifacts`` 更好（记产物文件名，用于去实例化）。
    """
    import pandas as pd

    p = Path(trace_csv)
    df = pd.read_csv(p) if p.suffix.lower() == ".csv" else pd.DataFrame(json.loads(p.read_text()))
    store = default_store(root)
    added = {"tool": 0, "planning": 0, "coding": 0}

    score_map = {"success": 1.0, "partial": 0.5, "fail": 0.0}
    base_score = score_map.get(outcome, 0.5)

    # 两种轨迹表格式都认：
    #   (a) 明细式：一行一次工具调用，有 tool/ok/error_type 列 —— run_agent 的 trace
    #   (b) 汇总式：一行一个任务，有 task_id/success/steps 列 —— bench.trace_template
    # 以前只按 (b) 写，结果 "success" 每行都有值，被判成"所有工具都成功过"，记忆全是脏的。
    detail = "tool" in df.columns

    if detail:
        ok_flags = df["ok"].astype(str).str.lower().isin(["true", "1", "yes"]) if "ok" in df else \
            pd.Series([True] * len(df))
        for tool, g in df.groupby("tool"):
            idx = g.index
            n_ok = int(ok_flags.loc[idx].sum())
            errs = g["error_type"].dropna().astype(str).unique()[:3] if "error_type" in g else []
            rec = MemoryRecord(
                kind="tool", key=str(tool), goal=f"工具 {tool} 的可用前提与坑",
                content=(f"调用 {n_ok}/{len(g)} 次成功；"
                         f"常见错误：{', '.join(map(str, errs)) or '无'}"
                         + (f"；备注：{note}" if note else "")),
                context=str(g["config"].iloc[0]) if "config" in g else "",
                outcome=outcome, score=base_score, scope=scope, evidence=p.stem,
            )
            if store.put(rec, strategy) != "skipped":
                added["tool"] += 1

        seq = [f"{r['tool']}({r.get('config', '')})" for _, r in df.head(60).iterrows()]
    else:
        if {"success", "steps"} <= set(df.columns):
            n = len(df)
            n_ok = int(df["success"].astype(str).str.lower().isin(["1", "true", "yes", "成功"]).sum())
            rate = n_ok / max(1, n)
            cfg = str(df["config"].iloc[0]) if "config" in df.columns else "default"
            rec = MemoryRecord(
                kind="planning", key=f"任务级流程 {cfg} {note}", scope=scope,
                goal=f"任务级流程骨架（{cfg}，{n} 个任务）",
                content=f"任务 {n} 个，成功 {n_ok}（{n_ok / max(1, n):.0%}）；"
                        f"平均步数 {pd.to_numeric(df.get('steps'), errors='coerce').mean():.1f}；"
                        + (f"备注：{note}" if note else ""),
                context=cfg, outcome=outcome,
                # 用组内成功率做分量，不用档位：80% 与 60% 都是 partial，
                # 但检索时必须让 80% 那条排在前面，否则"次优流程"会被当最佳实践复用。
                score=max(0.05, rate), evidence=p.stem,
            )
            if store.put(rec, strategy) != "skipped":
                added["planning"] += 1
            if "error_type" in df.columns:
                for et, c in df["error_type"].dropna().astype(str).value_counts().items():
                    rec = MemoryRecord(
                        kind="tool", key=f"错误类型:{et}", scope=scope,
                        goal=f"常见失败类型：{et}", content=f"出现 {c} 次（{cfg}）",
                        context=cfg, outcome="fail", score=0.0, evidence=p.stem,
                    )
                    if store.put(rec, strategy) != "skipped":
                        added["tool"] += 1
        seq = []

    # --- planning memory：明细式轨迹按步骤序列去实例化 ---
    if seq:
        skeleton = _deinstanceate(" → ".join(seq))
        rec = MemoryRecord(
            kind="planning", key=skeleton[:120], scope=scope,
            goal=f"分析流程骨架（{len(seq)} 步）", content=skeleton[:2000],
            outcome=outcome, score=base_score, evidence=p.stem,
        )
        if store.put(rec, strategy) != "skipped":
            added["planning"] += 1

    # --- coding memory：目标→实现 键值对（按目标+方法特征匹配，不按代码字符串匹配）---
    if {"goal", "code"} <= set(df.columns):
        for _, row in df.iterrows():
            g, c = str(row["goal"])[:200], str(row["code"])
            if not g.strip() or not c.strip():
                continue
            ctx_s = str(row.get("context", ""))
            rec = MemoryRecord(
                kind="coding", key=_goal_key(g, ctx_s), goal=g, content=c[:4000],
                context=_deinstanceate(ctx_s)[:300],
                outcome=str(row.get("success", "success")), score=base_score,
                scope=scope, evidence=p.stem,
            )
            if store.put(rec, strategy) != "skipped":
                added["coding"] += 1

    res = Result.create("记忆写入", trace=str(p), outcome=outcome, strategy=strategy)
    res.add_table("added", pd.DataFrame([{"记忆类型": k, "新增": v} for k, v in added.items()]))
    res.add_metric("total_after", json.dumps(store.count(), ensure_ascii=False))
    res.add_text(f"写入完成：{added}；库容量 {store.count()}")
    res.save()
    return res


_ID_TOKEN = re.compile(r"\bT\d{1,4}\b|\btask_?\d+\b|\brow_?\d+\b|\bid[:=]\s*\d+", re.I)
# 只在"明显是实例"的位置替换数字：文件名、路径、列名后缀、等号右侧的长数字。
# 无差别替换会把 "AUC 0.87"、"P<0.001"、"ResNet-50" 也抹成 <NUM>，骨架就失去信息量了。
# 三类：等号右侧取值、三位以上的独立数字、下划线/连字符后的编号（OS_days 保留，col_12 抹掉）。
# 不碰 "0.87"、"50" 这种小数与常见层数，否则骨架里的方法特征全没了。
_NUM_INSTANCE = re.compile(
    r"(?<=[=:])\s*\d+(?:\.\d+)?"
    r"|(?<![\d.])(?:\d{3,})(?![\d.])"
    r"|(?<=[_\-])(?:\d{2,})(?![\d.])",
    re.I
)
_FNAME = re.compile(r"[\w\-./\\]+\.(csv|xlsx|json|jsonl|png|pdf|nii|nii\.gz|h5|hdf5|xpt)", re.I)
_CTX_KEY = re.compile(r"^\s*([\w\-]+)\s*[=:]\s*(\S+)\s*$")


def _deinstanceate(text: str) -> str:
    """把**实例**换掉、保留**方法特征**，让骨架能跨项目复用（BioMedAgent planning memory 做法）。

    换掉的：文件名、任务 ID、三位以上编号、等号右侧取值。
    保留的：方法名、指标名、小数（AUC 0.87、P<0.001 是方法学信息，不是实例）。
    """
    text = _FNAME.sub("<FILE>", text)
    text = _ID_TOKEN.sub("<ID>", text)
    text = _NUM_INSTANCE.sub("<N>", text)
    return re.sub(r"\s+", " ", text).strip()


def _goal_key(goal: str, context: str = "") -> str:
    """coding 记忆的匹配键 = 去实例化的目标 + 上下文里的方法/模型特征。

    context 常常是 ``config=full; model=xgb`` 这种串，解析成键值再挑出
    带信息量的那几项，避免"换了个模型还命中旧代码"。
    """
    feats = []
    for part in re.split(r"[;；]\s*", context or ""):
        m = _CTX_KEY.match(part)
        if not m:
            continue
        k, v = m.group(1).lower(), m.group(2)
        if k in ("seed", "n_boot", "n_jobs", "device", "verbose", "random_state"):
            continue
        feats.append(f"{k}={v}")
    base = _deinstanceate(goal)
    return base + (" [" + ",".join(sorted(feats)) + "]" if feats else "")


def extract_from_trace(trace_csv: str | Path, scope: str = "project",
                       strategy: str = "IMF", root: str | Path | None = None) -> Result:
    """复盘时从轨迹表抽记忆：先判成败标签，再调 ``log_run``。

    成败判定不猜：步骤里所有工具调用都 ok 且最后有 final，记为 success；
    有失败但最终收敛记 partial；否则 fail。
    """
    import pandas as pd

    df = pd.read_csv(trace_csv)

    # 明细式（run_agent 的 trace）：一行一步，有 type 列
    if "type" in df.columns:
        has_final = bool((df["type"] == "final").any())
        n_tool = int((df["type"] == "tool").sum())
        n_fail = int(((df["type"] == "tool") & (df["ok"].astype(str).str.lower() == "false")).sum())
        outcome = "success" if has_final and n_fail == 0 else ("partial" if has_final else "fail")
        res = log_run(trace_csv, outcome=outcome, scope=scope, strategy=strategy, root=root)
        res.add_text(f"轨迹判定：{outcome}（{n_tool} 次工具调用，{n_fail} 次失败）")
        return res

    # 汇总式（bench 的轨迹表）：一行一个任务，可能混多个 config。
    # 不能整表给一个 outcome——把 30% 失败的任务记成"成功经验"是最坏的一种脏数据。
    if "success" not in df.columns:
        res = Result.create("记忆写入", trace=str(trace_csv))
        res.warn("轨迹表既没有 type 列也没有 success 列，无法判定成败，未写入")
        res.save()
        return res

    ok_col = df["success"].astype(str).str.lower().isin(["1", "true", "yes", "成功", "是"])
    total = {"tool": 0, "planning": 0, "coding": 0}
    groups = df.groupby("config") if "config" in df.columns else [("all", df)]
    for cfg, g in groups:
        sub = g.copy()
        rate = float(ok_col.loc[g.index].mean())
        # 三档：≥90% 成功 / 50-90% 部分成功 / <50% 失败。
        # 只有"成功"档 score=1.0，partial 的记忆检索时排在后面，避免半失败流程被当最佳实践复用。
        label = "success" if rate >= 0.9 else ("partial" if rate >= 0.5 else "fail")
        tmp = Path(trace_csv).with_name(f"{Path(trace_csv).stem}__{_safe(cfg)}.csv")
        sub.to_csv(tmp, index=False, encoding="utf-8-sig")
        r = log_run(tmp, outcome=label, note=f"成功率 {rate:.0%}", scope=scope,
                    strategy=strategy, root=root)
        added = r.tables.get("added")
        if added is not None:
            for _, row in added.iterrows():
                total[str(row["记忆类型"])] += int(row["新增"])
        tmp.unlink(missing_ok=True)

    res = Result.create("记忆写入", trace=str(trace_csv))
    res.add_table("added", pd.DataFrame([{"记忆类型": k, "新增": v} for k, v in total.items()]))
    res.add_text(f"按 config 分组写入：{total}；库容量 {default_store(root).count()}")
    res.save()
    return res


def _safe(text: str) -> str:
    return re.sub(r"[^\w\-]+", "_", str(text))[:40] or "cfg"
