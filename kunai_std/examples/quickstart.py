"""六线端到端演示：一条命令验证这个库在**当前机器**上能做什么。

用法::

    python -m kunai_std.examples.quickstart          # 用自带演示数据
    python -m kunai_std.examples.quickstart --data 我的数据.csv --outcome 结局

设计原则：**每一线失败都不影响其他线**，最后给一张汇总表。这样装机后一条命令就能
知道"这台机器缺什么"，不用逐个模块试。
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import kunai_std as ks

HERE = Path(__file__).parent


def _try(name: str, fn):
    t0 = time.time()
    try:
        res = fn()
        detail = ""
        if hasattr(res, "metrics"):
            key = next((k for k in ("test_auc", "pooled", "cronbach_alpha", "logrank_p",
                                    "n_paths", "n", "triples") if k in res.metrics), None)
            if key:
                detail = f"{key}={res.metrics[key]}"
        return ("OK", name, detail, round(time.time() - t0, 1))
    except Exception as exc:
        return ("FAIL", name, f"{type(exc).__name__}: {exc}", round(time.time() - t0, 1))


def main() -> int:
    ap = argparse.ArgumentParser(description="kunai_std 六线演示")
    ap.add_argument("--data", default=str(HERE / "clinical_demo.csv"))
    ap.add_argument("--outcome", default="结局")
    ap.add_argument("--survival-time", default="随访月")
    ap.add_argument("--survival-event", default="结局")
    ap.add_argument("--skip-llm", action="store_true")
    args = ap.parse_args()

    cfg = ks.load()
    print(f"kunai_std {ks.__version__}  输出目录：{cfg.out_dir}")
    df = ks.read_table(args.data)
    print(f"数据：{Path(args.data).name}  {df.shape[0]} 行 × {df.shape[1]} 列\n")

    rows = []
    by = "分组" if "分组" in df.columns else None
    feats = [c for c in ["年龄", "性别", "CRP", "评分", "糖尿病"] if c in df.columns]

    # 1 临床统计
    rows.append(_try("统计 · 基线表", lambda: ks.stats.table1(df, by=by)))
    rows.append(_try("统计 · 组间比较", lambda: ks.stats.compare_groups(df, by=by)))
    if by and feats:
        rows.append(_try("统计 · Logistic", lambda: ks.stats.logit(
            df, y=args.outcome, xs=[c for c in feats if c != "评分"][:3])))
    if args.survival_time in df.columns:
        rows.append(_try("统计 · 生存分析", lambda: ks.stats.survival_analysis(
            df, time=args.survival_time, event=args.survival_event, group=by)))

    # 2 机器学习
    if feats:
        rows.append(_try("机器学习 · 训练", lambda: ks.ml.train_classifier(
            df, outcome=args.outcome, features=feats, model="logit_np", cv=3)))
        rows.append(_try("机器学习 · 可解释", lambda: ks.ml.explain_model(
            df, outcome=args.outcome, features=feats, n_repeats=3)))

    # 3 深度学习（无 torch 或未指定目录时跳过，不算失败）
    try:
        import torch  # noqa: F401

        rows.append(("SKIP", "深度学习", "torch 已装；训练需 --data-dir（按 README §5.3）", 0.0))
    except ImportError:
        rows.append(("SKIP", "深度学习", "未安装 torch（统计/ML 不受影响）", 0.0))

    # 4 大模型
    if args.skip_llm:
        rows.append(("SKIP", "大模型", "--skip-llm", 0.0))
    else:
        def _llm():
            from kunai_std.llm import LLMClient

            c = LLMClient.from_env()
            return c.health()

        rows.append(_try("大模型 · 端点", _llm))

    # 5 知识图谱
    tri = HERE / "triples_demo.csv"
    if tri.is_file():
        def _kg():
            r = ks.kg.build_graph(tri)
            g = ks.kg.Graph.load(r.metrics["graph_path"])
            return ks.kg.paths(g, "四君子汤", "脾胃气虚证")

        rows.append(_try("知识图谱 · 建图+路径", _kg))

    # 6 智能体
    rows.append(_try("智能体 · 工具注册", lambda: ks.agent.run_agent(
        "比较两组并发症", dry_run=True)))

    print(f"{'状态':<6}{'项目':<20}{'说明':<48}{'秒'}")
    print("-" * 82)
    for status, name, detail, sec in rows:
        print(f"{status:<6}{name:<20}{detail[:46]:<48}{sec}")
    print("-" * 82)
    fails = [r for r in rows if r[0] == "FAIL"]
    print(f"完成 {len(rows) - len(fails)}/{len(rows)}，失败 {len(fails)}")
    if fails:
        print("\n失败项排查：README §8；或单独跑 kunai-std <线> <动作> --help")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
