"""工具注册表：把六条能力线的函数包装成"智能体可调用"的工具。

一个工具 = 名字 + 说明 + 参数 schema + 可调用对象。
schema 用极简 JSON Schema（只有 type/description/required），因为本地 7B–14B 模型
对复杂 schema 的遵循能力有限，越简单越稳。

安全边界
--------
* 工具只能调用**白名单函数**，不接受任意代码、路径表达式或 shell 命令。
* 每个工具自己负责参数校验；注册表只做类型与必填检查。
* 所有调用记入 ``trace``，可回溯"智能体到底做了什么"。
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import pandas as pd


@dataclass
class Tool:
    name: str
    desc: str
    func: Callable
    params: dict[str, dict]
    returns: str = "文字摘要"

    def schema_text(self) -> str:
        """给大模型看的紧凑签名。"""
        parts = []
        for p, spec in self.params.items():
            req = "必填" if spec.get("required") else "可选"
            parts.append(f"{p}:{spec.get('type', 'string')}({req},{spec.get('description', '')})")
        return f"- {self.name}({'; '.join(parts)})：{self.desc} → 返回{self.returns}"


@dataclass
class ToolRegistry:
    tools: dict[str, Tool] = field(default_factory=dict)
    trace: list[dict] = field(default_factory=list)

    def add(self, tool: Tool) -> None:
        if tool.name in self.tools:
            raise ValueError(f"工具名重复：{tool.name}")
        self.tools[tool.name] = tool

    def register(
        self, name: str, desc: str, params: dict[str, dict], returns: str = "文字摘要"
    ):
        """装饰器用法：``@reg.register("x", "说明", {...})``。"""
        def deco(fn: Callable):
            self.add(Tool(name=name, desc=desc, func=fn, params=params, returns=returns))
            return fn
        return deco

    def schemas(self) -> str:
        return "\n".join(t.schema_text() for t in self.tools.values())

    def names(self) -> list[str]:
        return sorted(self.tools)

    def call(self, name: str, args: dict[str, Any] | None = None) -> dict:
        """调用工具，捕获异常并写 trace（失败不中断智能体，交给它自己纠错）。"""
        args = args or {}
        if name not in self.tools:
            return {"ok": False, "error": f"未知工具 {name}，可用：{self.names()}"}
        tool = self.tools[name]
        missing = [p for p, s in tool.params.items() if s.get("required") and p not in args]
        if missing:
            return {"ok": False, "error": f"缺少必填参数：{missing}"}

        clean = {k: v for k, v in args.items() if k in tool.params}
        try:
            out = tool.func(**clean)
            if not isinstance(out, dict):
                out = {"ok": True, "summary": str(out)}
            out.setdefault("ok", True)
        except Exception as exc:
            out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        self.trace.append({"tool": name, "args": clean, "ok": out.get("ok"),
                           "summary": str(out.get("summary", ""))[:200]})
        return out


def _read(path: str) -> pd.DataFrame:
    from ..core.io import read_table

    return read_table(path)


def _as_gene_rows(df: pd.DataFrame) -> pd.DataFrame:
    """把"首列是基因名"的表还原成 行=基因、列=样本。

    平台从 csv 读进来的表全是 RangeIndex，首列基因还是普通列；不还原就会出现
    "把基因名当样本、把样本编号当基因"的静默错算——这种错能跑完、能出数、
    结论全错，是组学分析里最贵的一类 bug。
    """
    if isinstance(df.index, pd.RangeIndex):
        first = str(df.columns[0])
        if first.lower() in ("gene", "gene_id", "symbol", "ensembl", "基因", "unnamed: 0"):
            df = df.set_index(df.columns[0])
        elif df.shape[1] > 1 and df.iloc[:, 0].dtype == object:
            df = df.set_index(df.columns[0])
    df = df.copy()
    df.columns = [str(c) for c in df.columns]
    try:
        return df.apply(pd.to_numeric, errors="raise")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"表达矩阵存在非数值列（{exc}），请去掉分组/注释列后重试") from exc


def builtin_registry() -> ToolRegistry:
    """六线内置工具集（数据用路径传入，便于智能体与命令行共用）。"""
    reg = ToolRegistry()

    # ---------------- 临床统计 ----------------
    @reg.register(
        "stats_table1",
        "生成基线表（Table 1），自动选择 t/秩和/卡方并给 P 值",
        {
            "data": {"type": "string", "required": True, "description": "CSV/Excel 路径"},
            "by": {"type": "string", "required": False, "description": "分组列名"},
        },
    )
    def _table1(data: str, by: str | None = None) -> dict:
        from ..stats.table1 import table1

        df = _read(data)
        r = table1(df, by=by)
        return {"ok": True, "summary": f"基线表已生成：{r.run.dir}", "run_dir": str(r.run.dir),
                "n": r.metrics.get("n_total"), "groups": r.metrics.get("group_sizes")}

    @reg.register(
        "stats_compare",
        "按分组比较连续/分类变量，自动选检验方法",
        {
            "data": {"type": "string", "required": True, "description": "CSV/Excel 路径"},
            "by": {"type": "string", "required": True, "description": "分组列名"},
            "vars": {"type": "array", "required": False, "description": "要比较的列名列表"},
        },
    )
    def _compare(data: str, by: str, vars: list | None = None) -> dict:
        from ..stats.compare import compare_groups

        r = compare_groups(_read(data), by=by, vars=vars)
        sig = r.metrics.get("n_significant")
        return {"ok": True, "summary": f"比较 {r.metrics.get('n_tested')} 个变量，{sig} 个 P<0.05",
                "run_dir": str(r.run.dir)}

    @reg.register(
        "stats_survival",
        "生存分析：KM 曲线 + Log-rank + Cox（HR）",
        {
            "data": {"type": "string", "required": True, "description": "CSV 路径"},
            "time": {"type": "string", "required": True, "description": "随访时间列"},
            "event": {"type": "string", "required": True, "description": "事件列（1=事件）"},
            "group": {"type": "string", "required": False, "description": "分组列"},
        },
    )
    def _survival(data: str, time: str, event: str, group: str | None = None) -> dict:
        from ..stats.survival import survival_analysis

        r = survival_analysis(_read(data), time=time, event=event, group=group)
        return {"ok": True, "summary": f"事件 {r.metrics.get('events')} 例；"
                                      f"Log-rank P={r.metrics.get('logrank_p', 'NA')}",
                "run_dir": str(r.run.dir)}

    @reg.register(
        "stats_logistic",
        "Logistic 回归，输出 OR 与 95%CI",
        {
            "data": {"type": "string", "required": True, "description": "CSV 路径"},
            "y": {"type": "string", "required": True, "description": "结局列（0/1）"},
            "xs": {"type": "array", "required": True, "description": "自变量列名列表"},
        },
    )
    def _logit(data: str, y: str, xs: list) -> dict:
        from ..stats.logistic import logit

        r = logit(_read(data), y=y, xs=list(xs))
        return {"ok": True, "summary": f"AUC={r.metrics.get('auc'):.3f}，"
                                      f"HL P={r.metrics.get('hosmer_lemeshow_p')}",
                "run_dir": str(r.run.dir)}

    # ---------------- 机器学习 ----------------
    @reg.register(
        "ml_train",
        "训练二分类模型并给测试集 AUC（默认零依赖 logistic）",
        {
            "data": {"type": "string", "required": True, "description": "CSV 路径"},
            "outcome": {"type": "string", "required": True, "description": "结局列"},
            "features": {"type": "array", "required": True, "description": "特征列名列表"},
            "model": {"type": "string", "required": False,
                      "description": "logit_np/logistic/rf/et/xgb/lgbm"},
        },
    )
    def _ml_train(data: str, outcome: str, features: list, model: str = "logit_np") -> dict:
        from ..ml.train import train_classifier

        r = train_classifier(_read(data), outcome=outcome, features=list(features),
                             model=model, plot=False, save_model=False)
        return {"ok": True, "summary": f"测试 AUC={r.metrics.get('test_auc')}"
                                      f"（{r.metrics.get('test_auc_ci')}）",
                "run_dir": str(r.run.dir)}

    # ---------------- 知识图谱 ----------------
    @reg.register(
        "kg_query",
        "在知识图谱里查实体邻居或 k 跳子图",
        {
            "graph": {"type": "string", "required": True, "description": "graph.jsonl 路径"},
            "entity": {"type": "string", "required": True, "description": "实体名"},
            "hops": {"type": "integer", "required": False, "description": "跳数，默认 1"},
        },
    )
    def _kg_query(graph: str, entity: str, hops: int = 1) -> dict:
        from ..kg.query import query

        r = query(graph, entity=entity, hops=int(hops))
        rows = len(r.tables.get("edges", [])) if "edges" in r.tables else len(r.tables.get("paths", []))
        return {"ok": True, "summary": f"「{entity}」返回 {rows} 条关系", "run_dir": str(r.run.dir)}

    # ---------------- 大模型 ----------------
    @reg.register(
        "llm_ask",
        "调用本地大模型回答一个通用问题（不访问网络，仅内网端点）",
        {"question": {"type": "string", "required": True, "description": "问题"}},
    )
    def _llm_ask(question: str) -> dict:
        from ..llm.client import ask

        text = ask(question)
        return {"ok": True, "summary": text[:400]}

    # ---------------- 数据探查 ----------------
    @reg.register(
        "data_profile",
        "查看数据文件的列名、类型、缺失与基础分布，回答前先摸清数据",
        {"data": {"type": "string", "required": True, "description": "CSV/Excel 路径"}},
    )
    def _profile(data: str) -> dict:
        df = _read(data)
        cols = ", ".join(f"{c}({df[c].dtype})" for c in list(df.columns)[:20])
        return {"ok": True, "summary": f"{df.shape[0]} 行 × {df.shape[1]} 列；列：{cols}",
                "columns": list(df.columns)}

    # ---------------- 研究闭环（论文解读 → 复现 → 方案 → 验证） ----------------
    @reg.register(
        "paper_claims",
        "从论文正文抽带原文定位的论断清单，判断哪些可验证",
        {"source": {"type": "string", "required": True, "description": "论文 txt/md/pdf 路径"},
         "max_claims": {"type": "integer", "required": False, "description": "最多抽多少条，默认 40"}},
    )
    def _paper_claims(source: str, max_claims: int = 40) -> dict:
        from .research import paper_claims

        r = paper_claims(source, max_claims=int(max_claims))
        return {"ok": True, "summary": f"抽出 {r.metrics.get('n_claims')} 条论断，"
                                      f"可验证 {r.metrics.get('n_verifiable')} 条",
                "run_dir": str(r.run.dir)}

    @reg.register(
        "paper_trace",
        "把论文方法段映射到 kunai 方案号与工具，并列出缺口（含 CTC 草案）",
        {"source": {"type": "string", "required": True, "description": "论文正文路径"}},
    )
    def _paper_trace(source: str) -> dict:
        from .research import paper_trace

        r = paper_trace(source)
        return {"ok": True, "summary": f"命中 {r.metrics.get('n_hits')} 个方法族，"
                                      f"缺口 {r.metrics.get('n_gaps')} 处",
                "run_dir": str(r.run.dir)}

    @reg.register(
        "design_experiment",
        "生成实验方案三件套（主分析/消融/外部验证）与样本量下界",
        {"target_auc": {"type": "number", "required": False, "description": "目标 AUC，默认 0.80"},
         "baseline_auc": {"type": "number", "required": False, "description": "对照 AUC，默认 0.70"},
         "n_features": {"type": "integer", "required": False, "description": "自变量个数，默认 10"},
         "n_centers": {"type": "integer", "required": False, "description": "中心数，默认 1"}},
    )
    def _design(target_auc: float = 0.80, baseline_auc: float = 0.70,
                n_features: int = 10, n_centers: int = 1) -> dict:
        from .research import design_experiment

        r = design_experiment(float(target_auc), float(baseline_auc),
                              int(n_features), int(n_centers))
        return {"ok": True, "summary": f"需入组 ≥{r.metrics.get('n_required')} 例；"
                                      f"四臂方案已生成", "run_dir": str(r.run.dir)}

    @reg.register(
        "verify_results",
        "验证轨迹表：成功率 CI + 配对消融 + 越界检查，给出能否写进论文的判决",
        {"trace": {"type": "string", "required": True, "description": "轨迹表 CSV 路径"},
         "baseline": {"type": "string", "required": False, "description": "对照配置名"},
         "variant": {"type": "string", "required": False, "description": "变体配置名"}},
    )
    def _verify(trace: str, baseline: str = "", variant: str = "") -> dict:
        from .research import verify_results

        r = verify_results(trace, baseline=baseline, variant=variant)
        return {"ok": True, "summary": f"{len(r.tables.get('tests', []))} 项检验，"
                                      f"{r.metrics.get('n_flags')} 条风险标记",
                "run_dir": str(r.run.dir)}

    @reg.register(
        "mem_recall",
        "检索历史经验（tool/planning/coding 三本记忆），复用以前跑通的流程",
        {"query": {"type": "string", "required": True, "description": "要做什么，自然语言"},
         "kind": {"type": "string", "required": False, "description": "tool/planning/coding，留空查全部"},
         "top_k": {"type": "integer", "required": False, "description": "返回条数，默认 5"}},
    )
    def _mem_recall(query: str, kind: str | None = None, top_k: int = 5) -> dict:
        from .memory import recall

        r = recall(query, kind=kind or None, top_k=int(top_k))
        rows = r.tables.get("memories")
        return {"ok": True, "summary": f"命中 {len(rows) if rows is not None else 0} 条历史经验",
                "top": rows.head(3).to_dict("records") if rows is not None and len(rows) else [],
                "run_dir": str(r.run.dir)}

    # ---------------- 影像 / 组学（R5 执行臂） ----------------
    # 这一组工具的共同约定：**先查前置依赖，缺了就明确失败并给安装提示**，
    # 不静默降级、不返回"看起来跑过了"的假结果。智能体据此决定是否转 CTC 草案。
    @reg.register(
        "radiomics_extract",
        "影像组学特征提取与建模（目录需含 images/ 与 masks/，NIfTI）",
        {"root": {"type": "string", "required": True, "description": "病例根目录（含 images/ masks/）"},
         "clinical": {"type": "string", "required": False, "description": "临床表 CSV 路径"},
         "outcome": {"type": "string", "required": False, "description": "结局列名（二分类）"},
         "time": {"type": "string", "required": False, "description": "生存时间列名"},
         "event": {"type": "string", "required": False, "description": "事件列名（1=事件）"},
         "engine": {"type": "string", "required": False, "description": "auto/builtin/pyradiomics"}},
    )
    def _radiomics_extract(root: str, clinical: str | None = None, outcome: str | None = None,
                           time: str | None = None, event: str | None = None,
                           engine: str = "auto") -> dict:
        from ..radiomics import RadiomicsConfig, run_pipeline

        cfg = RadiomicsConfig(
            root=root, clinical=clinical or None, outcome=outcome or None,
            time=time or None, event=event or None, engine=engine or "auto",
        )
        r = run_pipeline(cfg)
        return {"ok": True,
                "summary": f"{r.metrics.get('n_cases')} 例，{r.metrics.get('n_features')} 维特征，"
                           f"引擎 {r.metrics.get('engine')}"
                           + (f"，测试 AUC {r.metrics['test_auc']}" if r.metrics.get("test_auc") else ""),
                "run_dir": str(r.run.dir)}

    @reg.register(
        "dl_train",
        "深度学习图像分类训练（目录按 classA/classB 分文件夹；无 torch 时明确报错）",
        {"data_dir": {"type": "string", "required": True, "description": "训练集目录"},
         "val_dir": {"type": "string", "required": False, "description": "验证集目录，留空按 8:2 划"},
         "epochs": {"type": "integer", "required": False, "description": "训练轮数，默认 10"},
         "backbone": {"type": "string", "required": False, "description": "resnet18/resnet50/vit_b_16 等"}},
    )
    def _dl_train(data_dir: str, val_dir: str | None = None, epochs: int = 10,
                  backbone: str = "resnet18") -> dict:
        from ..core.gaputil import has_torch

        if not has_torch():
            return {"ok": False,
                    "error": "本机未安装 torch，无法训练。安装：pip install torch torchvision"
                             "（NPU 另装 torch_npu）"}
        from ..dl import TrainConfig, train_image_classifier

        cfg = TrainConfig(epochs=int(epochs), backbone=backbone or "resnet18")
        r = train_image_classifier(data_dir, val_dir=val_dir or None, cfg=cfg)
        return {"ok": True,
                "summary": f"{backbone} 训练 {int(epochs)} 轮，最佳验证 AUC "
                           f"{r.metrics.get('best_val_auc')}（epoch "
                           f"{r.metrics.get('best_epoch')}）",
                "run_dir": str(r.run.dir)}

    @reg.register(
        "omics_cluster",
        "组学无监督探索：共表达模块（WGCNA 精简）+ ssGSEA 通路打分。输入 CSV 首列为基因名，其余为样本",
        {"expr": {"type": "string", "required": True, "description": "表达矩阵 CSV 路径"},
         "gene_sets": {"type": "string", "required": False,
                       "description": "ssGSEA 基因集库名（kegg/go_bp/hallmark/reactome），默认 kegg"},
         "power": {"type": "integer", "required": False, "description": "WGCNA 软阈值幂，默认 6"}},
    )
    def _omics_cluster(expr: str, gene_sets: str = "kegg", power: int = 6) -> dict:
        # 这里刻意**不做**差异表达：deg 的 group 必须与矩阵**列名**对齐，
        # 而 CSV 里的分组列属于"行方向"的样本属性，把行标签当列选择器会直接 KeyError。
        # 差异表达留给 omics_enrich 之后的人工步骤，或 CLI 的 omics deg。
        from ..omics import ssgsea_lite, wgcna_lite

        df = _read(expr)
        df = _as_gene_rows(df)
        if df.shape[0] < 20:
            return {"ok": False, "error": f"基因数 {df.shape[0]} 太少，共表达模块至少需要 20 个基因"}
        out = wgcna_lite(df, power=int(power))
        mods = out["modules"].drop(labels=["grey"], errors="ignore")
        scores = ssgsea_lite(df, gene_sets or "kegg")
        top = (scores.mean().sort_values(ascending=False).head(3).round(3).to_dict()
               if not scores.empty else {})
        return {"ok": True,
                "summary": f"共表达聚类：{out['n_genes']} 基因 / {len(set(mods))} 模块"
                           f"（power={out['power']}）；ssGSEA 打分 {scores.shape[1]} 条通路",
                "modules": mods.value_counts().head(5).to_dict(),
                "top_pathways": top}

    @reg.register(
        "omics_enrich",
        "通路富集：ORA（超几何）或预排序 GSEA",
        {"genes": {"type": "string", "required": False,
                   "description": "ORA 用：基因列表文件（每行一个，或逗号分隔）"},
         "ranks": {"type": "string", "required": False,
                   "description": "GSEA 用：两列 CSV（基因,排序值），至少 100 个基因"},
         "method": {"type": "string", "required": False, "description": "ora/gsea，默认 ora"},
         "gene_sets": {"type": "string", "required": False,
                       "description": "kegg/go_bp/go_mf/go_cc/reactome/hallmark 或 GMT 路径"}},
    )
    def _omics_enrich(genes: str | None = None, ranks: str | None = None,
                      method: str = "ora", gene_sets: str = "kegg") -> dict:
        from ..omics.enrich import gsea_preranked, ora

        gs = gene_sets or "kegg"
        if (method or "ora").lower() == "gsea":
            if not ranks:
                return {"ok": False, "error": "GSEA 需要 ranks 参数（两列 CSV：基因,排序值）"}
            rk = _read(ranks)
            if rk.shape[1] < 2:
                return {"ok": False, "error": "ranks 需要两列：基因、排序值"}
            rk = rk.set_index(rk.columns[0]).iloc[:, 0]
            if len(rk) < 100:
                return {"ok": False,
                        "error": f"排序基因只有 {len(rk)} 个，GSEA 至少需要 100 个"
                                 "（基因集置换的零分布不稳定，少于 100 个 p 值无意义）"}
            res = gsea_preranked(rk, gs)
        else:
            if not genes:
                return {"ok": False, "error": "ORA 需要 genes 参数（基因列表文件）"}
            path = Path(genes)
            if not path.exists():
                return {"ok": False, "error": f"基因列表文件不存在：{genes}"}
            g_list = [g.strip() for g in
                      path.read_text(encoding="utf-8").replace(",", "\n").splitlines()
                      if g.strip()]
            if not g_list:
                return {"ok": False, "error": f"基因列表为空：{genes}"}
            res = ora(g_list, gs)
        hit = res[res["padj"] < 0.05] if "padj" in res else res.head(0)
        return {"ok": True,
                "summary": f"{gs} 富集（{method}）：检出 {len(res)} 个条目，padj<0.05 共 {len(hit)} 个",
                "top": res.head(5).to_dict("records")}

    return reg


def tool_signature(fn: Callable) -> dict[str, dict]:
    """从函数签名推断 schema（给自定义工具用）。"""
    out = {}
    for name, p in inspect.signature(fn).parameters.items():
        typ = "string"
        if p.annotation in (int, "int"):
            typ = "integer"
        elif p.annotation in (float, "float"):
            typ = "number"
        elif p.annotation in (list, "list"):
            typ = "array"
        out[name] = {"type": typ, "required": p.default is inspect._empty}
    return out
