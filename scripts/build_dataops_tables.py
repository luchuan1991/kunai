"""生成「数据操作」交付：三线表 docx + 汇总 xlsx + 衍生分层表。"""
from pathlib import Path

import pandas as pd

from kunai_std.stats._docx_table import write_docx_table
from kunai_std.stats._xlsx_table import write_xlsx_table

OUT = Path("_outputs/数据操作")
RAW = Path("data/dataops_demo/ckd_followup.csv")

df = pd.read_csv(RAW, encoding="utf-8-sig")
groups = {1: "试验组", 2: "对照组"}

# ---------- 表1 变量概览 ----------
prof = pd.read_csv(OUT / "profile.csv", encoding="utf-8-sig")
rows = [["变量", "类型", "缺失率", "均值", "标准差", "中位数", "偏度"]]
for _, r in prof.iterrows():
    rows.append([r["变量"], r["类型"], f"{r['缺失率']*100:.1f}%",
                 "" if pd.isna(r["均值"]) else f"{r['均值']:.1f}",
                 "" if pd.isna(r["标准差"]) else f"{r['标准差']:.1f}",
                 "" if pd.isna(r["中位数"]) else f"{r['中位数']:.0f}",
                 "" if pd.isna(r["偏度"]) else f"{r['偏度']:.2f}"])
write_docx_table(OUT / "表1_变量概览.docx", rows,
                 title="表 1  演示队列变量概览（n=123）",
                 note="注：缺失率=该变量空值占比；偏度绝对值 >1 提示明显偏态，描述宜用中位数（IQR）。")

# ---------- 表2 各中心的分组构成 ----------
ct = pd.read_csv(OUT / "crosstab.csv", encoding="utf-8-sig")
rows = [["中心", "试验组 n", "对照组 n", "试验组 %", "对照组 %", "合计"]]
for _, r in ct.iterrows():
    a, b = int(r["1"]), int(r["2"])
    rows.append([r["中心"], a, b, f"{r['1(%)']:.1f}", f"{r['2(%)']:.1f}", a + b])
tot_a, tot_b = int(ct["1"].sum()), int(ct["2"].sum())
rows.append(["合计", tot_a, tot_b, f"{tot_a/(tot_a+tot_b)*100:.1f}",
             f"{tot_b/(tot_a+tot_b)*100:.1f}", tot_a + tot_b])
write_docx_table(OUT / "表2_各中心分组构成.docx", rows,
                 title="表 2  三个中心的分组构成",
                 note="注：百分比按行计算（各中心内部构成），与网页「百分比分母=按行」一致。")

# ---------- 表3 年龄分层 × 分组 ----------
edges = [0, 45, 60, 75, 200]
labels = ["<45", "45-59", "60-74", ">=75"]
df["年龄分层"] = pd.cut(df["年龄"], bins=edges, labels=labels, right=False)
tab = pd.crosstab(df["年龄分层"], df["分组"]).reindex(labels)
rows = [["年龄（岁）", "试验组 n(%)", "对照组 n(%)", "合计"]]
for lab in labels:
    a, b = int(tab.loc[lab, 1]), int(tab.loc[lab, 2])
    rows.append([lab, f"{a}（{a/(a+b)*100:.1f}）" if a + b else "0",
                 f"{b}（{b/(a+b)*100:.1f}）" if a + b else "0", a + b])
rows.append(["合计", f"{int(tab[1].sum())}", f"{int(tab[2].sum())}", int(tab.values.sum())])
write_docx_table(OUT / "表3_年龄分层.docx", rows,
                 title="表 3  按年龄分层的研究对象分布",
                 note="注：分箱边界 0/45/60/75/200，左闭右开（0≤年龄<45 归入 <45 组）。")
tab.assign(合计=tab.sum(axis=1)).to_csv(OUT / "age_strata_by_group.csv", encoding="utf-8-sig")

# ---------- 表4 两组血压变化汇总 ----------
ag = pd.read_csv(OUT / "aggregate.csv", encoding="utf-8-sig")
n_by_group = df.groupby("分组")["收缩压_基线"].count().to_dict()
rows = [["分组", "指标", "n", "均值", "标准差", "中位数"]]
for _, r in ag.iterrows():
    g = groups.get(int(r["分组"]), str(r["分组"]))
    for var, name in (("收缩压_基线", "基线收缩压"), ("收缩压_12月", "12 个月收缩压")):
        rows.append([g, name, int(n_by_group.get(int(r["分组"]), 0)), f"{r[f'{var}_mean']:.1f}",
                     f"{r[f'{var}_std']:.1f}", f"{r[f'{var}_median']:.0f}"])
write_docx_table(OUT / "表4_两组血压汇总.docx", rows,
                 title="表 4  两组基线及 12 个月收缩压",
                 note="注：组内均值差（试验组 −15.8 vs 对照组 −6.6 mmHg）仅为描述，"
                      "组间比较需重复测量模型或协方差分析（基线校正）。")

# ---------- 变量概览 xlsx（Excel 里继续算） ----------
rows = [list(prof.columns)] + [[("" if pd.isna(v) else v) for v in r] for r in prof.itertuples(index=False)]
write_xlsx_table(OUT / "变量概览.xlsx", rows, sheet_name="变量概览")

print("done:", sorted(p.name for p in OUT.iterdir()))
