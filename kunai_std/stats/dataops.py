"""数据框操作：整形、重编码、聚合、频数表与数据概览。

对应临床数据清洗的日常动作
--------------------------
宽表 ↔ 长表（重复测量）、连续变量分箱（年龄→年龄段）、按中心/分组汇总、
行列联表看构成比、查重、标准化。这些操作本身不产生 P 值，但**做错了会让后面
所有分析失真**（例如把重复测量的宽表直接当独立样本做 t 检验）。

所有函数都返回新的 DataFrame，不修改入参；``dataops`` 汇总入口负责落盘成表。
"""
from __future__ import annotations

import json
import re

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from ..core.validate import require_columns


# ---------------------------------------------------------------- 表单值解析
# 网页/命令行把这些参数当一串字符传进来（"0,18,45"、"mean,std"、"1=男,2=女"），
# 函数内部要能吃字符串；直接 pd.cut(bins="0,18,45") 会抛 TypeError，
# 而 s.map("1=男") 更是静默返回全 NaN —— 看着像"跑通了"，结果全错。
def _as_list(value, cast=None) -> list:
    """把 "a,b,c" / ["a","b"] / None 统一成列表，可选逐项转型。"""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):                      # 允许直接粘 JSON 数组
            try:
                value = json.loads(text)
                return [cast(x) if cast else x for x in value]
            except json.JSONDecodeError:
                pass
        items = [x.strip() for x in re.split(r"[,，;；]", text) if x.strip()]
    elif isinstance(value, (list, tuple, set, pd.Index)):
        items = list(value)
    else:
        items = [value]
    if cast is None:
        return items
    out = []
    for x in items:
        try:
            out.append(cast(x))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"「{x}」转不成数字，分箱边界/数值参数请只填数字") from exc
    return out


def _as_map(value) -> dict:
    """把 "1=男,2=女" / {"1":"男"} / '{"1":"男"}' 统一成 dict。"""
    if value is None:
        return {}
    if isinstance(value, dict):
        return dict(value)
    text = str(value).strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            return dict(json.loads(text))
        except json.JSONDecodeError as exc:
            raise ValueError('重编码映射的 JSON 写错了，正确写法如 {"1":"男","2":"女"}') from exc
    out = {}
    for part in re.split(r"[,，;；]", text):
        if not part.strip():
            continue
        for sep in ("=", ":", "→", "->"):
            if sep in part:
                k, v = part.split(sep, 1)
                out[k.strip().strip("'\"")] = v.strip().strip("'\"")
                break
        else:
            raise ValueError(f"重编码映射「{part}」缺少等号，应写成 原值=新值")
    return out


def _adapt_map_keys(s: pd.Series, mapping: dict) -> dict:
    """把映射的键对齐到列的实际类型。

    CSV 读进来性别是整数 1/2，医生在表单里写 "1=男"，字符串键直接 map
    一条都命中不了，输出和输入一模一样（静默失效）。这里按 dtype 把键转回去。
    """
    if not pd.api.types.is_numeric_dtype(s):
        return {str(k): v for k, v in mapping.items()}
    out = {}
    for k, v in mapping.items():
        try:
            num = float(str(k).strip())
        except (TypeError, ValueError):
            out[k] = v
            continue
        if pd.api.types.is_integer_dtype(s) and float(num).is_integer():
            out[int(num)] = v
        else:
            out[num] = v
    return out


def reshape_long(df: pd.DataFrame, id_vars: list[str], value_vars: list[str] | None = None,
                 var_name: str = "变量", value_name: str = "值") -> pd.DataFrame:
    """宽表转长表（重复测量/多指标）。"""
    require_columns(df, id_vars, "宽转长")
    return df.melt(id_vars=id_vars, value_vars=value_vars or None,
                   var_name=var_name, value_name=value_name)


def reshape_wide(df: pd.DataFrame, id_vars: list[str], names_from: str, values_from: str,
                 aggfunc: str = "mean") -> pd.DataFrame:
    """长表转宽表（每个时点一列）。"""
    require_columns(df, [*id_vars, names_from, values_from], "长转宽")
    tab = (df.pivot_table(index=id_vars, columns=names_from, values=values_from,
                          aggfunc=aggfunc)
           .reset_index().rename_axis(columns=None))
    # 列顺序按"时点/指标在原表里首次出现的顺序"，不是字典序：
    # 长表通常是按时间录的（基线→3月→6月），字典序却排成 3月、6月、基线，
    # 交上去的表时间轴是乱的，审稿人一眼就能看出没检查过结果
    seen = [v for v in pd.unique(df[names_from]) if v in tab.columns]
    rest = [c for c in tab.columns if c not in seen]
    return tab[rest + seen] if seen else tab


def recode_column(df: pd.DataFrame, col: str, mapping: dict, new_col: str | None = None,
                  default=None) -> pd.DataFrame:
    """按映射重编码（如 1=男,2=女 → 男/女）。未命中保留原值或填 default。"""
    require_columns(df, [col], "重编码")
    mapping = _adapt_map_keys(df[col], _as_map(mapping))
    if not mapping:
        raise ValueError("重编码要给出映射，如 1=男,2=女")
    out = df.copy()
    s = out[col]
    mapped = s.map(mapping)
    out[new_col or col] = mapped.where(mapped.notna(), s if default is None else default)
    return out


def cut_column(df: pd.DataFrame, col: str, bins: list[float], labels: list[str] | None = None,
               new_col: str | None = None, right: bool = False) -> pd.DataFrame:
    """连续变量分箱（默认左闭右开，符合临床"18–44 岁"写法）。"""
    require_columns(df, [col], "分箱")
    edges = _as_list(bins, float)
    if len(edges) < 2:
        raise ValueError("分箱至少需要 2 个边界，如 0,18,45,60,200")
    if edges != sorted(edges):
        raise ValueError(f"分箱边界要从小到大排列，当前是 {edges}")
    labs = _as_list(labels) or None
    if labs and len(labs) != len(edges) - 1:
        raise ValueError(f"标签个数应为 {len(edges) - 1} 个（边界数减 1），当前给了 {len(labs)} 个")
    out = df.copy()
    out[new_col or f"{col}_分组"] = pd.cut(pd.to_numeric(out[col], errors="coerce"),
                                          bins=edges, labels=labs, right=right)
    return out


def aggregate_by(df: pd.DataFrame, by: list[str], vars: list[str],
                 funcs: tuple[str, ...] = ("mean", "std", "count")) -> pd.DataFrame:
    """分组聚合（均值/标准差/例数），输出长格式，便于做三线表。"""
    require_columns(df, [*by, *vars], "分组聚合")
    sub = df[[*by, *vars]].copy()
    for v in vars:
        sub[v] = pd.to_numeric(sub[v], errors="coerce")
    if not by:
        g = sub[vars].agg(list(funcs)).to_frame().T
        g.columns = [f"{v}_{f}" for v, f in g.columns]
        return g.reset_index(drop=True)
    g = sub.groupby(by, dropna=False)[vars].agg(list(funcs))
    g.columns = [f"{v}_{f}" for v, f in g.columns]
    return g.reset_index()


def sort_rows(df: pd.DataFrame, by: list[str] | str, ascending: bool | list[bool] = True
              ) -> pd.DataFrame:
    return df.sort_values(by, ascending=ascending, kind="mergesort").reset_index(drop=True)


def filter_rows(df: pd.DataFrame, expr: str) -> pd.DataFrame:
    """按 pandas 表达式筛选，如 ``年龄 >= 18 and 性别 == '男'``。"""
    return df.query(expr).reset_index(drop=True)


def standardize_columns(df: pd.DataFrame, cols: list[str], method: str = "z") -> pd.DataFrame:
    """标准化：z（均值 0/方差 1）、minmax（0–1）、robust（中位数/IQR）。"""
    out = df.copy()
    for c in cols:
        x = pd.to_numeric(out[c], errors="coerce").astype(float)
        if method == "minmax":
            lo, hi = x.min(), x.max()
            out[c] = (x - lo) / (hi - lo) if hi > lo else 0.0
        elif method == "robust":
            med = x.median()
            iqr = x.quantile(0.75) - x.quantile(0.25)
            out[c] = (x - med) / iqr if iqr > 0 else 0.0
        else:
            sd = x.std(ddof=1)
            out[c] = (x - x.mean()) / sd if sd and sd > 0 else 0.0
    return out


def frequency_table(df: pd.DataFrame, col: str, by: str | None = None,
                    percent: str = "column") -> pd.DataFrame:
    """频数表（可分组），给计数、列/行/总百分比。"""
    require_columns(df, [col] + ([by] if by else []), "频数表")
    if by:
        tab = pd.crosstab(df[col], df[by], dropna=False)
        total = tab.sum(axis=0) if percent == "column" else tab.sum(axis=1) if percent == "row" else tab.to_numpy().sum()
        out = tab.reset_index()
        for c in tab.columns:
            out[f"{c}_%"] = (tab[c] / (total[c] if percent == "column" else total) * 100).round(2).to_numpy()
        return out
    counts = df[col].value_counts(dropna=False)
    pct = (counts / len(df) * 100).round(2)
    out = pd.DataFrame({"取值": counts.index.astype(str), "例数": counts.to_numpy(),
                        "百分比": pct.to_numpy()})
    out.loc[len(out)] = ["合计", int(counts.sum()), 100.0]
    return out


def crosstab(df: pd.DataFrame, row: str, col: str, percent: str = "row") -> pd.DataFrame:
    """行列联表 + 构成比。"""
    require_columns(df, [row, col], "列联表")
    tab = pd.crosstab(df[row], df[col], dropna=False)
    if percent == "row":
        pct = tab.div(tab.sum(axis=1), axis=0) * 100
    elif percent == "column":
        pct = tab.div(tab.sum(axis=0), axis=1) * 100
    else:
        pct = tab / tab.to_numpy().sum() * 100
    out = tab.reset_index()
    for c in tab.columns:
        out[f"{c}(%)"] = pct[c].round(2).to_numpy()
    return out


def duplicates(df: pd.DataFrame, subset: list[str] | None = None) -> pd.DataFrame:
    """返回重复行（保留首次出现之外的记录），用于核查重复入组。"""
    m = df.duplicated(subset=subset, keep="first")
    return df.loc[m].reset_index(names="原始行号")


def data_profile(df: pd.DataFrame, vars: list[str] | None = None) -> pd.DataFrame:
    """变量概览：类型、缺失、唯一值、分布与偏度。"""
    vars = vars or list(df.columns)
    rows = []
    for c in vars:
        s = df[c]
        row = {"变量": c, "类型": str(s.dtype), "缺失率": round(float(s.isna().mean()), 4),
               "唯一值": int(s.nunique(dropna=True))}
        if pd.api.types.is_numeric_dtype(s):
            x = pd.to_numeric(s, errors="coerce")
            row.update({"均值": round(float(x.mean()), 3), "标准差": round(float(x.std(ddof=1)), 3),
                        "中位数": round(float(x.median()), 3),
                        "最小": round(float(x.min()), 3), "最大": round(float(x.max()), 3),
                        "偏度": round(float(x.skew()), 2)})
        rows.append(row)
    return pd.DataFrame(rows)


_ACTIONS = {
    "profile": "变量概览", "freq": "频数表", "crosstab": "行列联表",
    "aggregate": "分组汇总", "reshape_long": "宽转长", "reshape_wide": "长转宽",
    "recode": "重编码", "cut": "连续变量分箱", "standardize": "标准化",
    "filter": "条件筛选", "duplicates": "查重", "sort": "排序",
}

#: 表单里可能写成中文/大写，先归一化再分发（"Freq"、"频数表" 都能跑）
_ACTION_ALIAS = {cn: k for k, cn in _ACTIONS.items()}


def _norm_action(action: str) -> str:
    key = str(action or "").strip()
    if key in _ACTIONS:
        return key
    low = key.lower().replace("-", "_").replace(" ", "_")
    if low in _ACTIONS:
        return low
    if key in _ACTION_ALIAS:
        return _ACTION_ALIAS[key]
    raise ValueError(f"未知操作「{key}」。可填：" + "、".join(f"{k}（{v}）" for k, v in _ACTIONS.items()))


def dataops(
    df: pd.DataFrame, action: str, run: RunContext | None = None,
    col: str | None = None, by: str | None = None, vars: list[str] | None = None,
    id_vars: list[str] | None = None, names_from: str | None = None,
    values_from: str | None = None, percent: str = "column",
    bins: list[float] | None = None, labels: list[str] | None = None,
    method: str = "z", expr: str | None = None, mapping: dict | None = None,
    funcs: tuple[str, ...] = ("mean", "std", "count"),
) -> Result:
    """数据框操作统一入口（供 CLI / 门户调用），结果写入 run 目录。"""
    action = _norm_action(action)
    res = Result.create(f"数据操作-{action}", run, n=int(len(df)), n_cols=int(df.shape[1]))
    if action == "profile":
        tab = data_profile(df, vars)
        key = "profile"
    elif action == "freq":
        if not col:
            raise ValueError("频数表要选「目标列」（要统计哪个变量）")
        tab = frequency_table(df, col, by, percent)
        key = "frequency"
    elif action == "crosstab":
        if not (col and by):
            raise ValueError("行列联表要同时给「分组变量」（行）与「目标列」（列）")
        tab = crosstab(df, by, col, percent)
        key = "crosstab"
    elif action == "aggregate":
        if not vars:
            raise ValueError("分组汇总要选「涉及变量」（要汇总哪几列）")
        fns = tuple(_as_list(funcs)) or ("mean", "std", "count")
        tab = aggregate_by(df, [by] if by else [], vars, fns)
        key = "aggregate"
    elif action == "reshape_long":
        tab = reshape_long(df, _as_list(id_vars), vars)
        key = "long"
    elif action == "reshape_wide":
        if not (names_from and values_from):
            raise ValueError("长转宽要指定「列名来源列」与「数值来源列」")
        tab = reshape_wide(df, _as_list(id_vars), names_from, values_from)
        key = "wide"
    elif action == "recode":
        tab = recode_column(df, col or "", mapping or {})
        key = "recode"
    elif action == "cut":
        tab = cut_column(df, col or "", bins or [], labels)
        key = "cut"
    elif action == "standardize":
        if not vars:
            raise ValueError("标准化要选「涉及变量」")
        tab = standardize_columns(df, vars, method)
        key = "standardized"
    elif action == "filter":
        if not (expr or "").strip():
            raise ValueError("条件筛选要写筛选条件，如 年龄 >= 18 and 性别 == '男'")
        tab = filter_rows(df, expr)
        key = "filtered"
        res.add_metric("n_kept", int(len(tab)))
        res.add_metric("n_dropped", int(len(df) - len(tab)))
    elif action == "duplicates":
        tab = duplicates(df, vars)
        key = "duplicates"
        res.add_metric("n_duplicates", int(len(tab)))
    elif action == "sort":
        tab = sort_rows(df, (by or col or "").split(",") if (by or col) else list(df.columns))
        key = "sorted"
    else:                                             # pragma: no cover - 已被 _norm_action 拦住
        raise ValueError(f"未知操作：{action}")
    res.add_table(key, tab)
    res.save()
    return res
