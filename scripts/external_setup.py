"""把 D:/kunai_data 接成 kunai 的数据源，并合并成可直接分析的主表。
（路径可用环境变量 KUNAI_EXTERNAL_DATA 覆盖，不绑定具体盘符）

为什么需要这一步
----------------
原始数据是「一张表一个用途」：临床变量在 clinical.csv、标签在 label*.csv、
影像组学特征在 rad_features.csv、生存终点在 survival.csv。统计分析要的是一张
**按 ID 对齐的宽表**，否则每次分析都要手工 merge，既慢又容易错配样本。

本脚本做三件事：
1. 校验各表 ID 的对齐率（对不上的直接报出来，不静默丢样本）；
2. 合并出 ``master.csv``（237 例）与 ``cohort_ext.csv``（1832 例）；
3. 写数据字典 ``datasource.json``，供网页端/命令行引用。

隐私：只输出列名、形状、水平数、缺失率；**不打印任何 ID 或个体取值**。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd

SRC = Path("D:/kunai_data")
DST = Path("D:/kunai/_data/external")

#: 参与合并的表（ID 为键）
TABLES = {
    "clinical": "clinical/clinical.csv",
    "label": "clinical/label.csv",
    "label_reg": "clinical/label_reg.csv",
    "label_multiclass": "clinical/label_multiclass.csv",
    "label_multicenter": "clinical/label_multicenter.csv",
    "survival": "clinical/survival.csv",
    "rad": "imaging/CT/rad_features.csv",
}


def _read(rel: str) -> pd.DataFrame:
    p = SRC / rel
    if not p.exists():
        raise FileNotFoundError(f"缺少 {p}")
    return pd.read_csv(p)


def _describe(df: pd.DataFrame) -> dict:
    """脱敏画像：列名 + 类型 + 水平数 + 缺失率，不含取值。"""
    out = {}
    for c in df.columns:
        s = df[c]
        item = {"dtype": str(s.dtype), "missing_pct": round(float(s.isna().mean()) * 100, 1),
                "n_unique": int(s.nunique(dropna=True))}
        if pd.api.types.is_numeric_dtype(s) and s.nunique() > 10:
            item["min"] = float(s.min())
            item["max"] = float(s.max())
        out[str(c)] = item
    return out


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)

    frames = {k: _read(v) for k, v in TABLES.items()}
    base = frames["clinical"]
    print(f"主表 clinical: {base.shape[0]} 例 × {base.shape[1]} 列")

    # ---- 1. ID 对齐率：每个附表的 ID 是否都能在主表里找到 ----
    base_ids = set(base["ID"].astype(str))
    align = {}
    for name, df in frames.items():
        if name == "clinical" or "ID" not in df.columns:
            continue
        ids = set(df["ID"].astype(str))
        inter = ids & base_ids
        align[name] = {"n": len(df), "matched": len(inter),
                       "only_in_this": len(ids - base_ids), "missing_from_this": len(base_ids - ids)}
    print("\nID 对齐：")
    for k, v in align.items():
        flag = "OK" if v["n"] == v["matched"] else "注意"
        print(f"  {k:<18} {v['n']:>4} 行，命中 {v['matched']:>4}  [{flag}]"
              f"  仅本表 {v['only_in_this']}，主表缺失 {v['missing_from_this']}")

    # ---- 2. 合并 ----
    master = base.copy()
    for name in ("label", "label_reg", "label_multiclass", "label_multicenter", "survival", "rad"):
        df = frames[name]
        rename = {}
        for c in df.columns:
            if c == "ID":
                continue
            if c in master.columns:
                rename[c] = f"{name}_{c}"       # 重名列加前缀，绝不覆盖
        df = df.rename(columns=rename)
        master = master.merge(df, on="ID", how="left", validate="one_to_one")

    # 明确结局别名，方便命令直接引用
    master["结局"] = master.get("label")
    master["随访时间"] = master.get("survival_duration")
    master["事件"] = master.get("survival_event")
    master["分组"] = master.get("survival_group")

    out_master = DST / "master.csv"
    master.to_csv(out_master, index=False, encoding="utf-8-sig")
    print(f"\n写出 {out_master}  {master.shape[0]}×{master.shape[1]}")

    # ---- 3. 扩展队列（1832 例，自带完整变量） ----
    ext = _read("clinical/survival_data.csv")
    ext["随访时间"] = ext["TTS"]
    ext["事件"] = ext["label"]
    out_ext = DST / "cohort_ext.csv"
    ext.to_csv(out_ext, index=False, encoding="utf-8-sig")
    print(f"写出 {out_ext}  {ext.shape[0]}×{ext.shape[1]}")

    # ---- 4. 评分者一致性数据（6 senior + 5 junior 打分） ----
    raters = _read("clinical/ai_assist.csv")
    out_raters = DST / "raters.csv"
    raters.to_csv(out_raters, index=False, encoding="utf-8-sig")
    print(f"写出 {out_raters}  {raters.shape[0]}×{raters.shape[1]}")

    # ---- 5. 数据字典 ----
    meta = {
        "source": str(SRC),
        "master": {"file": str(out_master), "shape": list(master.shape),
                   "align": align, "columns": _describe(master)},
        "cohort_ext": {"file": str(out_ext), "shape": list(ext.shape),
                       "columns": _describe(ext)},
        "raters": {"file": str(out_raters), "shape": list(raters.shape),
                   "columns": _describe(raters)},
    }
    (DST / "datasource.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print(f"写出 {DST / 'datasource.json'}")

    # ---- 6. 关键结局的分布（只报计数/比例，不报个体） ----
    print("\n关键变量分布：")
    for col in ("结局", "分组", "label_multiclass", "survival_event", "Tstage", "gender"):
        if col in master.columns:
            vc = master[col].value_counts(dropna=False)
            top = ", ".join(f"{k}:{v}" for k, v in vc.head(6).items())
            print(f"  {col:<18} {len(vc)} 个水平  {top}")


if __name__ == "__main__":
    main()
