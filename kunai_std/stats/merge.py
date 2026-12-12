"""数据集合并：多中心/多批次数据拼表，先对齐再合并，不留"沉默的错行"。

临床最常见的三种合并
--------------------
1. **纵向追加**（多中心、多批次）：行拼在一起，列取并集，缺的列留空
2. **按键连接**（血常规 + 生化 + 随访）：按患者 ID 左连接/内连接
3. **去重**：同一患者重复录入，按 ID 保留首条或末条

为什么要单独一个模块
--------------------
`pd.concat` 与 `pd.merge` 本身没错，错在**没人报告合并过程中丢了什么**：

* 列名不一致（``性别`` vs ``sex``）→ 拼完一列全空
* ID 类型不一致（``001`` vs ``1``）→ 连接后 0 行匹配
* 同一 ID 多条记录 → 连接后行数翻倍，样本量悄悄变大

本模块强制输出：列对齐表、匹配率、丢行数、重复 ID 数。这些数字要能直接写进论文流程图。
"""
from __future__ import annotations

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result

_MERGE_HOWS = {"concat", "left", "inner", "outer", "right"}


def merge_datasets(
    frames: list[pd.DataFrame] | dict[str, pd.DataFrame],
    on: list[str] | str | None = None,
    how: str = "concat",
    run: RunContext | None = None,
    dedup_on: list[str] | str | None = None,
    keep: str = "first",
    source_col: str = "_来源",
) -> Result:
    """合并多个数据框并报告对齐/匹配/去重结果。

    参数
    ----
    frames
        DataFrame 列表，或 ``{"中心A": df1, "中心B": df2}`` 这种带来源名的字典。
    on
        按键连接时的键列（单个列名或列名列表）；``how="concat"`` 时忽略。
    how
        ``concat``（纵向追加）/ ``left`` / ``inner`` / ``outer`` / ``right``。
    dedup_on
        按这些列去重（通常是患者 ID）；``None`` 表示不去重。
    keep
        去重保留 ``first`` 或 ``last``（例如保留最后一次随访）。

    示例
    ----
    >>> merge_datasets([df_a, df_b])                      # 多中心纵向追加
    >>> merge_datasets({"基线": df1, "随访": df2}, on="患者编号", how="left")
    """
    if how not in _MERGE_HOWS:
        raise ValueError(f"how 只能是 {sorted(_MERGE_HOWS)}")
    if isinstance(frames, dict):
        named = list(frames.items())
    else:
        named = [(f"表{i + 1}", f) for i, f in enumerate(frames)]
    if len(named) < 2:
        raise ValueError("至少需要两个数据框才能合并")
    for name, f in named:
        if not isinstance(f, pd.DataFrame):
            raise TypeError(f"{name} 不是 DataFrame")

    res = Result.create("数据集合并", run, how=how, n_inputs=len(named))

    # ---- 1. 列对齐报告（合并前） ----
    all_cols: list[str] = []
    for _, f in named:
        for c in f.columns:
            if c not in all_cols:
                all_cols.append(c)
    align_rows = []
    for c in all_cols:
        present = [name for name, f in named if c in f.columns]
        dtypes = {str(f[c].dtype) for _, f in named if c in f.columns}
        align_rows.append({
            "列": c, "出现于": "、".join(present), "出现数": len(present),
            "缺失于": "、".join(n for n, _ in named if n not in present) or "-",
            "类型是否一致": "是" if len(dtypes) == 1 else "否：" + "/".join(sorted(dtypes)),
        })
    align = pd.DataFrame(align_rows)
    res.add_table("column_alignment", align)

    only_some = align.loc[align["出现数"] < len(named), "列"].tolist()
    if only_some and how != "concat":
        res.warn(f"以下列并非所有数据集都有，连接后会大量缺失：{only_some[:8]}")

    # ---- 2. 合并 ----
    if how == "concat":
        parts = []
        for name, f in named:
            g = f.copy()
            g[source_col] = name
            parts.append(g)
        out = pd.concat(parts, axis=0, ignore_index=True, sort=False)
        res.add_metric("n_rows_input", {name: int(len(f)) for name, f in named})
        res.add_metric("n_rows_output", int(len(out)))
        if only_some:
            res.add_text(
                "列名不一致的列已按并集保留，缺失处为空；"
                f"共 {len(only_some)} 列并非所有来源都提供。"
            )
    else:
        keys = [on] if isinstance(on, str) else list(on or [])
        if not keys:
            raise ValueError("按键连接必须给出 on（键列）")
        for name, f in named:
            missing = [k for k in keys if k not in f.columns]
            if missing:
                raise KeyError(f"{name} 缺少键列 {missing}，可用列：{list(f.columns)[:15]}")
        # 键类型统一为字符串，避免 001 与 1 匹配不上
        normalized = []
        for name, f in named:
            g = f.copy()
            for k in keys:
                g[k] = g[k].astype("string").str.strip()
            normalized.append((name, g))

        out = normalized[0][1]
        match_rows = []
        for name, f in normalized[1:]:
            before = len(out)
            out = out.merge(f, on=keys, how=how, suffixes=("", f"_{name}"), sort=False)
            matched = int(out[keys].drop_duplicates().shape[0])
            match_rows.append({
                "右表": name, "左表行数": before, "右表行数": len(f),
                "合并后行数": len(out), "右表键数": int(f[keys].drop_duplicates().shape[0]),
                "匹配键数": matched,
            })
        res.add_table("match_report", pd.DataFrame(match_rows))
        res.add_metric("n_rows_output", int(len(out)))
        res.add_metric("n_keys", int(out[keys].drop_duplicates().shape[0]))

        n_keys_right = sum(r["右表键数"] for r in match_rows)
        n_keys_match = sum(r["匹配键数"] for r in match_rows)
        if n_keys_right and n_keys_match / n_keys_right < 0.9:
            res.warn(
                f"仅 {n_keys_match}/{n_keys_right}（{n_keys_match / n_keys_right:.0%}）的键匹配成功，"
                "检查 ID 编码（前导零、大小写、空格）"
            )

    # ---- 3. 去重 ----
    if dedup_on:
        dk = [dedup_on] if isinstance(dedup_on, str) else list(dedup_on)
        missing = [k for k in dk if k not in out.columns]
        if missing:
            raise KeyError(f"去重列不存在：{missing}")
        dup = int(out.duplicated(subset=dk).sum())
        if dup:
            out = out.drop_duplicates(subset=dk, keep=keep).reset_index(drop=True)
        res.add_metric("n_duplicates_removed", dup)
        if dup:
            res.add_text(f"按 {'+'.join(dk)} 去重，删除重复记录 {dup} 条（保留 {keep}）。")

    # ---- 4. 输出 ----
    res.add_table("merged", out)
    res.add_metric("n_columns_output", int(out.shape[1]))
    res.add_metric("n_missing_cells", int(out.isna().sum().sum()))
    res.add_text(
        f"合并方式 {how}，输入 {len(named)} 个数据集，"
        f"输出 {len(out)} 行 × {out.shape[1]} 列。"
    )
    res.save()
    return res
