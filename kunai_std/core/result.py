"""统一结果对象：任何分析都返回同一个 Result，产物落到同一个 run 目录。

为什么必须统一
--------------
临床医生要的是"一张表 + 一张图 + 一句结论"，不是 DataFrame。把
表/图/指标/文字/溯源信息打包成一个对象，才能做到：

* 命令行一次调用 → 目录里自动出齐 ``tables/ figures/ metrics.json summary.md``
* 门户/网页端只需消费 ``metrics.json`` 与 ``summary.md``，不必理解每个算法
* 论文方法学可直接引用 ``run_id`` 与数据指纹（``meta``）
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from .config import RunContext, load


# 目标 165 mm：savefig 走 bbox_inches='tight'，每边再加 0.1 inch（共 5 mm）才落到 170 mm 以内
MAX_W_IN = 6.3
MAX_H_IN = 10.6


def _fit_page(fig) -> None:
    """把画布收到期刊正文尺寸内。

    超过 170 mm 的图放进 Word 一定会被缩——缩的是整幅矢量，9 pt 的字会掉到 6 pt。
    这里在保存前重设 figsize，让 matplotlib 按新画布重排：字号保持 pt 不变，
    只是可用空间变小（标签可能变挤，但至少不会小到看不清）。
    只缩不放，原本就窄的图不受影响。
    """
    try:
        w, h = fig.get_size_inches()
        k = min(1.0, MAX_W_IN / w, MAX_H_IN / h)
        if k < 0.999:
            fig.set_size_inches(w * k, h * k)
    except Exception:
        pass


@dataclass
class Result:
    """一次分析的完整产出。"""

    name: str
    run: RunContext
    metrics: dict[str, Any] = field(default_factory=dict)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    figures: list[Path] = field(default_factory=list)
    text: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # -- 构建 -------------------------------------------------------------
    @classmethod
    def create(cls, name: str, run: RunContext | None = None, **meta) -> Result:
        cfg = load()
        run = run or cfg.new_run(name, **meta)
        return cls(name=name, run=run, metrics=dict(meta))

    # -- 追加 -------------------------------------------------------------
    def add_table(self, key: str, df: pd.DataFrame, save: bool = True) -> Result:
        self.tables[key] = df
        if save:
            try:
                df.to_csv(self.run.table_path(key), index=False, encoding="utf-8-sig")
            except Exception as exc:  # 保存失败不应让分析整体失败
                self.warnings.append(f"表 {key} 保存失败：{type(exc).__name__}")
        return self

    def add_figure(self, fig, key: str, save: bool = True, dpi: int = 300) -> Result:
        if save:
            _fit_page(fig)
            try:
                # 英文投稿：落盘前把整图文字改成英文（术语走 core.i18n 词表）
                from .fonts import get_language

                if get_language() == "en":
                    from .i18n import translate_figure

                    try:
                        # 刻度/图例的文本在 draw 之前是空的，先绘制一次再翻译
                        fig.canvas.draw()
                    except Exception:
                        pass
                    left = translate_figure(fig)
                    if left and not self.metrics.get("_i18n_warned"):
                        self.metrics["_i18n_warned"] = True
                        self.warn(
                            f"英文图里仍有 {len(left)} 处中文，多为数据列名：{left[:3]}。"
                            "请用英文列名，或 ks.set_column_labels({'中文列名': 'English'}) 登记映射"
                        )
                path = self.run.figure_path(key)
                fig.savefig(path, dpi=dpi, bbox_inches="tight")
                # 同时落一份矢量：图库卡片的「导出 SVG/PDF/TIFF」靠它，
                # 只有 PNG 的话前端顶多能下载位图，做不到和工具页一样的四格式
                try:
                    fig.savefig(path.with_suffix(".svg"), bbox_inches="tight")
                except Exception:
                    pass
                self.figures.append(path)
            except Exception as exc:
                self.warnings.append(f"图 {key} 保存失败：{type(exc).__name__}")
        return self

    def add_metric(self, key: str, value: Any) -> Result:
        self.metrics[key] = value
        return self

    def add_text(self, line: str) -> Result:
        self.text.append(line)
        return self

    def warn(self, msg: str) -> Result:
        self.warnings.append(msg)
        return self

    # -- 输出 -------------------------------------------------------------
    def summary(self) -> str:
        """人类可读的结论文本（中文，供医生直接看）。"""
        lines = [f"# {self.name}", "", f"run_id：`{self.run.run_id}`", ""]
        if self.metrics:
            lines += ["## 关键指标", ""]
            for k, v in self.metrics.items():
                if isinstance(v, float):
                    lines.append(f"- **{k}**：{v:.4g}")
                elif isinstance(v, (dict, list)):
                    # default=str：指标里混入 numpy 标量（int64/float32）时，
                    # 不加这一条会在写 summary.md 时整份报告崩掉，且报错位置离源头很远
                    lines.append(
                        f"- **{k}**：{json.dumps(v, ensure_ascii=False, default=str)[:300]}")
                else:
                    lines.append(f"- **{k}**：{v}")
            lines.append("")
        if self.tables:
            lines += ["## 表", ""]
            for k, df in self.tables.items():
                lines.append(f"### {k}（{df.shape[0]} 行 × {df.shape[1]} 列）")
                lines.append(_md_table(df.head(12)))
                lines.append("")
        if self.figures:
            lines += ["## 图", ""] + [f"- `{p.name}`" for p in self.figures] + [""]
        if self.text:
            lines += ["## 解读", ""] + [f"- {t}" for t in self.text] + [""]
        if self.warnings:
            lines += ["## 提示", ""] + [f"- {w}" for w in self.warnings] + [""]
        return "\n".join(lines)

    def save(self) -> Path:
        """写 ``metrics.json`` 与 ``summary.md``，返回 run 目录。"""
        payload = {
            "run_id": self.run.run_id,
            "name": self.name,
            "seed": self.run.seed,
            "metrics": _jsonable(self.metrics),
            "tables": {k: list(v.columns) for k, v in self.tables.items()},
            "figures": [p.name for p in self.figures],
            "warnings": self.warnings,
            "meta": _jsonable(self.run.meta),
        }
        try:
            from .citation import citation_block, cite_text

            payload["citation"] = cite_text("en", "full", self.run.run_id)
            cite_md = citation_block(self.run.run_id,
                                     modules=_module_hint(self.name))
        except Exception:  # 引用生成失败不影响分析产物
            cite_md = None
        (self.run.dir / "metrics.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (self.run.dir / "summary.md").write_text(self.summary(), encoding="utf-8")
        if cite_md:
            (self.run.dir / "citation.md").write_text(cite_md, encoding="utf-8")
        return self.run.dir

    def __str__(self) -> str:  # 命令行直接 print 时给要点，不刷屏
        head = f"{self.name}（{self.run.run_id}）"
        kv = ", ".join(
            f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}"
            for k, v in list(self.metrics.items())[:6]
        )
        tail = f"  → {self.run.dir}" if self.run.dir else ""
        return f"{head}\n  {kv}{tail}"


def _md_table(df: pd.DataFrame) -> str:
    """手写 Markdown 表格，避免依赖 tabulate。"""
    cols = [str(c) for c in df.columns]
    head = "| " + " | ".join(cols) + " |"
    sep = "|" + "|".join(["---"] * len(cols)) + "|"
    rows = []
    for _, row in df.iterrows():
        cells = []
        for v in row.tolist():
            if isinstance(v, float):
                cells.append(f"{v:.4g}")
            else:
                cells.append(str(v).replace("|", "\\|"))
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join([head, sep, *rows])


def _jsonable(obj: Any) -> Any:
    """把 numpy/Path 等转成可 JSON 序列化的类型。"""
    import numpy as np

    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, pd.DataFrame):
        return f"<DataFrame {obj.shape}>"
    return obj


def _module_hint(name: str) -> str:
    """从结果名称推断"论文里该写哪个模块"，避免写出"基线表 Table 1模块"这种句子。"""
    n = str(name)
    table = [
        (("影像", "radiomics", "组学"), "影像组学"),
        (("深度", "CNN", "训练", "Grad"), "深度学习"),
        (("大模型", "LLM", "RAG", "问答"), "大语言模型"),
        (("知识图谱", "图谱", "GraphRAG"), "知识图谱"),
        (("机器学习", "特征筛选", "建模对比"), "机器学习"),
        (("量表", "信效度", "EFA", "CFA", "因子"), "量表信效度"),
    ]
    for keys, label in table:
        if any(k in n for k in keys):
            return label
    return "临床统计"
