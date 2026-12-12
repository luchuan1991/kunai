"""特征表：把"每例一个 CSV/一行"汇总成可建模的宽表。

对应 HuangSir 的 step2（feature table）+ 通道/多序列拼接
------------------------------------------------------
产物：

* ``features.csv``：第一列 ``ID``，其余为特征列；多序列用 ``channel__`` 前缀
  （与 medradiomics 的 ``feature_family_key`` 约定一致）
* ``feature_table.csv``：``features.csv`` 左连接临床表（按 ID）
* ``manifest.json``：每例的影像/掩膜路径、区域、引擎、耗时——审计用

为什么强调 ID 对齐：影像组学最常见的事故是"特征与临床对错人"。本模块强制
ID 来自文件名（去扩展名），并在合并后报告丢弃/未匹配的 ID。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result

ID_PATTERNS = [r"^(?P<id>.+?)_image$", r"^(?P<id>.+?)_img$", r"^(?P<id>.+?)\.nii(\.gz)?$"]


def case_id_from_name(name: str) -> str:
    """从文件名推 ID：去掉 ``_image``/``_mask`` 后缀与扩展名。"""
    base = Path(name).name
    base = re.sub(r"(_image|_img|_mask|_seg|_label)(?=\.|$)", "", base, flags=re.I)
    for pat in ID_PATTERNS:
        m = re.match(pat, base, flags=re.I)
        if m:
            return m.group("id")
    return Path(base).stem.replace(".nii", "")


def collect_feature_csvs(rows: list[dict] | pd.DataFrame, channel_col: str = "channel") -> pd.DataFrame:
    """把 ``[{ID, channel, features...}]`` 汇总为宽表（多通道加前缀）。"""
    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("没有可汇总的特征行")
    if "ID" not in df.columns:
        raise KeyError("特征行必须含 ID 列")

    feat_cols = [c for c in df.columns if c not in {"ID", channel_col}]
    if channel_col not in df.columns:
        return df[["ID"] + feat_cols].reset_index(drop=True)

    frames = []
    for ch, sub in df.groupby(channel_col, dropna=False):
        prefix = "" if len(df[channel_col].dropna().unique()) <= 1 else f"{ch}__"
        part = sub[["ID"] + feat_cols].rename(columns={c: f"{prefix}{c}" for c in feat_cols})
        frames.append(part)
    out = frames[0]
    for nxt in frames[1:]:
        out = out.merge(nxt, on="ID", how="outer")
    return out.sort_values("ID").reset_index(drop=True)


def merge_clinical(features: pd.DataFrame, clinical_path: str | Path | None,
                   id_col_candidates: tuple[str, ...] = ("ID", "id", "患者编号", "病例号")) -> tuple[pd.DataFrame, dict]:
    """左连接临床表，返回 (合并表, 对齐报告)。"""
    if not clinical_path:
        return features, {"clinical": None}
    path = Path(clinical_path)
    if not path.is_file():
        raise FileNotFoundError(f"临床表不存在：{path}")
    clin = pd.read_csv(path, encoding="utf-8-sig")
    id_col = next((c for c in id_col_candidates if c in clin.columns), None)
    if id_col is None:
        raise KeyError(f"临床表缺少 ID 列（尝试过 {id_col_candidates}，现有：{list(clin.columns)[:10]}）")
    clin = clin.rename(columns={id_col: "ID"})
    clin["ID"] = clin["ID"].astype(str).str.strip()

    feat_ids = set(features["ID"].astype(str))
    clin_ids = set(clin["ID"])
    merged = features.assign(ID=features["ID"].astype(str)).merge(clin, on="ID", how="left")
    report = {
        "clinical": str(path),
        "n_features_ids": len(feat_ids),
        "n_clinical_ids": len(clin_ids),
        "matched": len(feat_ids & clin_ids),
        "only_features": sorted(feat_ids - clin_ids)[:10],
        "only_clinical": sorted(clin_ids - feat_ids)[:10],
        "missing_ratio": round(1 - len(feat_ids & clin_ids) / max(len(feat_ids), 1), 4),
    }
    return merged, report


def build_feature_table(
    rows: list[dict] | pd.DataFrame,
    clinical: str | Path | None = None,
    run: RunContext | None = None,
    save: bool = True,
) -> Result:
    """对外主函数：汇总 + 合并 + 落盘。"""
    wide = collect_feature_csvs(rows)
    merged, report = merge_clinical(wide, clinical)

    res = Result.create("影像组学特征表", run, n_cases=len(wide),
                        n_features=len([c for c in wide.columns if c != "ID"]))
    res.add_table("features", wide)
    if clinical:
        res.add_table("feature_table", merged)
    res.add_metric("alignment", report)
    if report.get("clinical") and report["missing_ratio"] > 0:
        res.warn(f"特征与临床 ID 未完全匹配：缺失 {report['missing_ratio']:.1%}"
                 f"（示例 {report['only_features'][:3]}）")

    if save:
        (res.run.dir / "manifest.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    res.add_text(
        f"{len(wide)} 例 × {len(wide.columns)-1} 维特征；"
        + (f"临床匹配 {report['matched']} 例。" if clinical else "未提供临床表。")
    )
    res.save()
    return res
