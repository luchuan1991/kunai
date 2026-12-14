"""数据作图的离线分析入口。只接收表格内容，不解析用户文件路径。"""
import csv
import io
from itertools import combinations
from collections import Counter
from threading import Lock

from .examples import METHODS, CLINICAL, CAUSAL, ECOLOGY, GENOMICS, example

_render_lock = Lock()

# 固定列之外的特征列由各算法校验。
_REQUIRED = {
    **{key: "y" for key in CLINICAL},
    "nmf": "sample",
    **{key: "SNP bx sx by sy target" for key in CAUSAL},
    **{key: "SNP bx sx bx2 sx2 by sy" for key in CAUSAL if key.startswith("mv_")},
    "drug_coloc": "SNP bx sx by sy",
    "mr_mediation": "set SNP bx sx bm sm by sy",
    "mb-tangle": "tree",
    "mb-pcoa3d": "sample group",
    "mb-nmds": "sample group",
    "mb-decay": "sample lat lon",
    "mb-net-multi": "sample",
    "mb-vpa": "sample",
    "tt_tv": "sample ref alt",
    "vaf": "sample alt_count depth",
    "tb-cnv": "sample gene log2",
    "tb-signature": "sample",
    "tb-clone": "variant time alt_count depth purity copy multiplicity",
    "tb-fusion": "sample gene5 gene3 reads",
    "tb-neoantigen": "sample candidate rank_pct tpm vaf",
    "tb-pathway": "gene hit pathways",
    "genome-circos": "chrom position length",
    "bibliometrics": "id year institution keywords references",
}


def bibliography(df, ax):
    import pandas as pd
    if df.id.duplicated().any():
        raise ValueError("每条文献需要唯一编号")
    terms = Counter()
    citations = []
    for row in df.itertuples():
        keys = sorted(set(str(row.keywords).split("|")))
        if len(keys)>40:
            raise ValueError("每篇最多支持 40 个关键词")
        terms.update(combinations(keys, 2))
        for ref in str(row.references).split("|"):
            if ref and ref != "-":
                citations.append([row.id, ref])
    years = df.groupby("year").size().rename("papers").reset_index()
    institutes = df.groupby("institution").size().rename("papers").sort_values(ascending=False)
    ax.plot(years.year, years.papers, marker="o")
    ax.set(xlabel="Year", ylabel="Publications", xticks=years.year)
    return f"{len(df)} 篇文献 · {len(institutes)} 家机构 · {len(terms)} 个关键词对 · {len(citations)} 条引用", {
        "年度发文": years, "机构": institutes.reset_index(),
        "关键词共现": pd.DataFrame([(a,b,n) for (a,b),n in terms.most_common()], columns=["a","b","count"]),
        "引文网络": pd.DataFrame(citations, columns=["citing","cited"])}


def parse(key, text):
    import numpy as np
    import pandas as pd
    if key not in METHODS:
        raise ValueError("未知分析方法")
    text = text.strip().lstrip("\ufeff")
    if not text or len(text)>2_000_000:
        raise ValueError("请输入非空数据，最多 200 万字符")
    sep = "\t" if "\t" in text.splitlines()[0] else ","
    # 单列 TSV 没有分隔符，未加引号的 Newick 树内部仍可能包含逗号。
    if key == "mb-tangle" and text.splitlines()[0].strip() == "tree":
        sep = "\t"
    records = csv.reader(io.StringIO(text), delimiter=sep, strict=True)
    header = [x.strip() for x in next(records)]
    if not header or len(header)>256 or not all(header) or len(header)!=len(set(header)):
        raise ValueError("表头应非空、唯一且最多 256 列")
    required = _REQUIRED[key].split()
    missing = [field for field in required if field not in header]
    if missing:
        raise ValueError("缺少必需列 " + "、".join(missing))
    rows = []
    limit = {"ml_combo": 1500, "leave_one_out": 500, "mv_lasso_mr": 500,
             "mv_heterogeneity": 500, "tb-clone": 2500, "bibliometrics": 2000}.get(key, 10000)
    for i, row in enumerate(records, 2):
        if not row:
            continue
        if len(row)!=len(header) or not all(cell.strip() for cell in row):
            raise ValueError(f"第 {i} 行存在空值或列数与表头不一致")
        if len(rows)>=limit:
            raise ValueError(f"此分析单次最多 {limit} 行")
        rows.append([cell.strip() for cell in row])
    if not rows:
        raise ValueError("请在表头下填写记录")
    df = pd.DataFrame(rows, columns=header)
    labels = {"id","SNP","set","target","sample","candidate","variant","gene","group","tree",
              "ref","alt","gene5","gene3","chrom","pathways","institution","keywords","references"}
    for name in header:
        if name in labels and name in required:
            continue
        df[name] = pd.to_numeric(df[name], errors="coerce")
        if not np.isfinite(df[name]).all():
            raise ValueError(f"列 {name} 需要有限数值，请检查缺失值和文本")
    return df


def compute(key, df, ax):
    if key in CLINICAL:
        from . import clinical
        return clinical.run(key, df, ax)
    if key in CAUSAL:
        from . import causal
        return causal.run(key, df, ax)
    if key in ECOLOGY:
        from . import ecology
        return ecology.run(key, df, ax)
    if key in GENOMICS:
        from . import genomics
        return genomics.run(key, df, ax)
    return bibliography(df, ax)


def table_payload(frame):
    # 保留很小的 P 值，避免按固定小数位序列化导致下溢为零。
    import numpy as np
    clean = frame.replace([np.inf, -np.inf], np.nan)
    return clean.astype(object).where(clean.notna(), None).to_dict(orient="split", index=False)


def analyze(key, text):
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from threadpoolctl import threadpool_limits

    df = parse(key, text)
    # Matplotlib 样式和 BLAS 线程设置为进程级，避免两个请求互相覆盖。
    from matplotlib.font_manager import fontManager
    installed = {font.name for font in fontManager.ttflist}
    fonts = ["DejaVu Sans"] + [name for name in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei")
                               if name in installed]
    style = {"font.family": fonts, "axes.spines.top": False, "axes.spines.right": False,
             "axes.edgecolor": "#b2becd", "axes.grid": True, "axes.axisbelow": True,
             "grid.color": "#e9eef4", "text.parse_math": False, "svg.fonttype": "path",
             "axes.prop_cycle": mpl.cycler(color=["#3272ad","#d57849","#268773","#b64468","#705697"])}
    with _render_lock, threadpool_limits(limits=1), mpl.rc_context(style):
        fig = Figure(figsize=(8.4, 5.3), layout="constrained")
        try:
            summary, tables = compute(key, df, fig.subplots())
            svg = io.StringIO()
            fig.savefig(svg, format="svg", metadata={"Date": None})
        finally:
            fig.clear()
    raw = svg.getvalue()
    return {"ok": True, "summary": summary, "n": len(df), "svg": raw[raw.index("<svg"):],
            "tables": {name: table_payload(frame)
                       for name, frame in tables.items()}}
