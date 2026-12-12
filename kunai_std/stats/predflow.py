"""预测模型全流程：数据集拆分 → 训练/验证可比性 → 训练集建模 → 呈现与验证。

对应 Zstats「logistic回归法预测模型」五个页签
--------------------------------------------

============ ============================================
页签          入口
============ ============================================
数据集拆分    :func:`split_dataset`
训练集和验证集的比较 :func:`compare_sets`
训练集统计分析 :func:`train_screen`
logistic回归预测模型 :func:`fit_logistic_prediction`
模型呈现、评价与验证 :func:`validate_prediction`
一键跑完      :func:`prediction_flow`
============ ============================================

三条不能省的规矩
----------------
1. **先拆分，再筛选**。单因素筛选、逐步回归都只在训练集里做。若在全样本上选变量
   再去评价，验证集的 AUC 会虚高（信息泄漏），这是预测模型投稿被拒的高频原因。
2. **可比性看 SMD，不看 P**。拆分后两组来自同一总体，P 值本就不该显著；用 P>0.05
   论证"可比"是逻辑错误。SMD<0.1 才是通行标准。
3. **验证集只用来评价，不用来调参**。阈值、变量、超参数都在训练集定好，验证集
   只报告一次结果。

拆分比例与事件数
----------------
常见 7:3 或 8:2。真正决定可行性的是**事件数**：每个候选变量至少 10 个事件（EPV≥10），
验证集也应有 ≥10 个事件，否则 AUC 的 95%CI 会很宽。本模块在拆分后会直接算 EPV 并提示。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars, style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from .common import (
    parse_exports,
    choose_cat_test,
    choose_test,
    desc_continuous,
    fmt_cat,
    fmt_continuous,
    normality,
    smd_binary,
    smd_continuous,
)
from .linear import design_matrix
from .logistic import logit_fit

_TRAIN = "训练集"
_TEST = "测试集"
_VALID = "验证集"

#: 三集的角色（写进 summary，避免"测试集""验证集"混用）
_ROLE = {
    _TRAIN: "拟合模型、筛变量",
    _TEST: "调参、选模型（可反复看结果）",
    _VALID: "最终验证，只评一次",
}

#: 导入已拆分数据时接受的标签写法（不区分大小写）。
#: ``test`` 在两集场景里常被当作验证集用，所以默认映射到验证集；
#: 只有同时出现 valid 与 test 两类时，才把 test 当"测试集"（见 _map_split_labels）。
_LABEL_ALIAS = {
    "train": _TRAIN, "training": _TRAIN, "训练": _TRAIN, "训练集": _TRAIN,
    "1": _TRAIN, "t": _TRAIN, "开发集": _TRAIN, "derivation": _TRAIN,
    "valid": _VALID, "validation": _VALID,
    "验证": _VALID, "验证集": _VALID, "0": _VALID, "v": _VALID,
    "test": _TEST, "testing": _TEST, "测试": _TEST, "测试集": _TEST, "holdout": _TEST,
}


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _map_split_labels(raw: pd.Series) -> pd.Series:
    """把各种写法的分组标签统一成「训练集 / 测试集 / 验证集」。

    只有两组时，``test`` 按**验证集**处理（临床两集习惯把 holdout 叫 test）；
    一旦同时出现 valid 与 test，则视为三集划分，test 归"测试集"。
    """
    txt = raw.astype("string").str.strip().str.lower()
    mapped = txt.map(lambda v: _LABEL_ALIAS.get(str(v)))
    if mapped.isna().any():
        bad = txt[mapped.isna()].unique().tolist()[:5]
        raise ValueError(
            f"无法识别的分组标签 {bad}；可用 训练集/测试集/验证集、train/test/valid、1/0（1=训练集）"
        )
    labels = set(mapped.dropna().unique())
    if labels == {_TRAIN, _TEST}:
        mapped = mapped.replace({_TEST: _VALID})
    return mapped.astype("string")


def _random_split(
    data: pd.DataFrame,
    ratio: float,
    seed: int,
    strata: str | list[str] | None,
    test_ratio: float = 0.0,
) -> pd.Series:
    """分层随机拆分，支持两集或三集。

    ``ratio`` 是训练集比例，``test_ratio`` 是从剩余部分里再切出的测试集比例，
    剩下的给验证集。三分时推荐 0.6 / 0.2 / 0.2；两集时 ``test_ratio=0``。

    三层各自分工：训练集拟合与筛变量，测试集调参选模型（可反复看），
    验证集只在模型定稿后评一次。把测试集当验证集反复挑模型，等于没有验证集。
    """
    n = len(data)
    if strata:
        cols = [strata] if isinstance(strata, str) else list(strata)
        require_columns(data, cols, "数据集拆分")
        key = data[cols].astype("string").fillna("缺失").agg(" | ".join, axis=1).to_numpy()
    else:
        key = np.array(["全部"] * n, dtype=object)

    three = test_ratio > 0
    rng = np.random.default_rng(seed)
    out = np.full(n, _VALID, dtype=object)
    for u in pd.unique(key):
        idx = np.flatnonzero(key == u)
        m = idx.size
        if m == 1:
            out[idx[0]] = _TRAIN if rng.random() < ratio else _VALID
            continue
        if three and m >= 3:
            n_tr = int(round(m * ratio))
            n_te = int(round(m * test_ratio))
            n_tr = min(max(n_tr, 1), m - 2)
            n_te = min(max(n_te, 1), m - n_tr - 1)
        elif three:
            # 层内不足 3 例：只能两集，按比例分配到训练/验证，测试集为空
            n_tr = min(max(int(round(m * ratio)), 1), m - 1)
            n_te = 0
        else:
            n_tr = min(max(int(round(m * ratio)), 1), m - 1)
            n_te = 0
        perm = rng.permutation(m)
        out[idx[perm[:n_tr]]] = _TRAIN
        if n_te:
            out[idx[perm[n_tr:n_tr + n_te]]] = _TEST
        out[idx[perm[n_tr + n_te:]]] = _VALID
    return pd.Series(out, index=data.index)


def check_auc_order(
    auc_train: float, auc_test: float | None = None, auc_valid: float | None = None,
    tol: float = 1e-6, label: str = "AUC",
) -> dict:
    """检查三段性能的顺序是否合理，返回诊断结论。

    规矩：**测试集不能好于训练集**。训练集是模型"看过"的数据，表观性能本应最高；
    若测试集反而更高，通常是四种情况之一：

    1. 训练集欠拟合（变量太少、正则过强、迭代没收敛）→ 调参（加变量/减弱正则/加迭代）；
    2. 划分偶然（测试集恰好容易，尤其小样本）→ 换种子重划，或做交叉验证；
    3. 特征泄漏（拆分前做了标准化/筛选/插补，测试集信息渗进训练）；
    4. 拿测试集反复挑模型，把它"记住"了。

    本函数不改数字，只把事实和处置建议写清楚；``ok=False`` 时调用方应在结论里明示。
    """
    issues: list[str] = []
    ok = True
    if auc_test is not None and np.isfinite(auc_test) and np.isfinite(auc_train):
        if auc_test > auc_train + tol:
            ok = False
            issues.append(
                f"测试集{label}={auc_test:.3f} 高于训练集={auc_train:.3f}，这在正常划分下不应出现。"
                "请按以下顺序排查：①训练集是否欠拟合（变量过少/正则过强/未收敛）→ 调参；"
                "②是否在拆分前做了标准化、缺失插补或变量筛选（信息泄漏）；"
                "③换随机种子重划，或用交叉验证代替单次划分；④确认没有用测试集反复挑模型。"
            )
    if auc_valid is not None and auc_test is not None and np.isfinite(auc_test) and np.isfinite(auc_valid):
        if auc_valid > auc_test + 0.05:
            issues.append(
                f"验证集{label}={auc_valid:.3f} 明显高于测试集={auc_test:.3f}，"
                "说明测试集偏难或划分不均衡；报告时以验证集为准，并在局限性中说明。"
            )
    if auc_test is None and auc_valid is not None and np.isfinite(auc_valid) and np.isfinite(auc_train):
        if auc_valid > auc_train + tol:
            issues.append(
                f"验证集{label}={auc_valid:.3f} 高于训练集={auc_train:.3f}；"
                "两集划分下这属于抽样波动，但同样应排查泄漏与欠拟合。"
            )
    return {"ok": ok, "issues": issues,
            "auc_train": auc_train, "auc_test": auc_test, "auc_valid": auc_valid}


def _count_events(s: pd.Series) -> tuple[int, float]:
    """返回 (事件数, 事件率)。二分类按 1/阳性 计。"""
    yv = coerce_binary(s).astype(float)
    ev = int(np.nansum(yv))
    return ev, (ev / len(yv) if len(yv) else float("nan"))


def _prepare(
    train: pd.DataFrame, valid: pd.DataFrame, y: str, xs: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """按同一批变量清洗两集，保证建模与验证用完全相同的列。"""
    cols = list(dict.fromkeys([y, *xs]))
    require_columns(train, cols, "预测模型")
    require_columns(valid, cols, "预测模型")
    tr = train[cols].dropna().copy()
    va = valid[cols].dropna().copy()
    if len(tr) < 20:
        raise ValueError(f"训练集完整样本仅 {len(tr)} 例，无法建模")
    if len(va) < 10:
        raise ValueError(f"验证集完整样本仅 {len(va)} 例，验证结果不可靠")
    return tr, va


def _clean_binary(d: pd.DataFrame, y: str, xs: list[str]) -> pd.DataFrame:
    """单表清洗：只保留建模变量、结局转 0/1、剔除缺失。"""
    cols = list(dict.fromkeys([y, *xs]))
    require_columns(d, cols, "预测模型")
    out = d[cols].dropna().copy()
    out[y] = coerce_binary(out[y], y).astype(float)
    return out


def _design_pair(
    train: pd.DataFrame, valid: pd.DataFrame, xs: list[str], categorical: list[str] | None
) -> tuple[np.ndarray, np.ndarray, list[str], dict]:
    """两集共用一套哑变量（拼接后构造再切开），避免验证集水平顺序错位。"""
    both = pd.concat([train[xs], valid[xs]], ignore_index=True)
    X, names, refs = design_matrix(both, xs, categorical)
    n_tr = len(train)
    return X[:n_tr], X[n_tr:], names, refs


def _fit_logit_model(
    train: pd.DataFrame, valid: pd.DataFrame, y: str, xs: list[str],
    categorical: list[str] | None,
) -> dict:
    """在训练集拟合，同时给出验证集预测概率与两集的设计矩阵。"""
    tr, va = _prepare(train, valid, y, xs)
    Xtr, Xva, names, refs = _design_pair(tr, va, xs, categorical)
    ytr = coerce_binary(tr[y], y).astype(float).to_numpy()
    yva = coerce_binary(va[y], y).astype(float).to_numpy()
    fit = logit_fit(Xtr, ytr)
    beta = fit["beta"]
    return {
        "fit": fit, "beta": beta, "names": names, "refs": refs,
        "X_train": Xtr, "X_valid": Xva, "y_train": ytr, "y_valid": yva,
        "p_train": 1.0 / (1.0 + np.exp(-(Xtr @ beta))),
        "p_valid": 1.0 / (1.0 + np.exp(-(Xva @ beta))),
        "n_train": len(tr), "n_valid": len(va),
        "train": tr, "valid": va,
    }


def _hosmer_lemeshow(y: np.ndarray, p: np.ndarray, g: int = 10) -> tuple[float, float, int]:
    """Hosmer-Lemeshow 拟合优度检验（按预测概率十分位分组）。"""
    g = int(min(g, max(2, len(y) // 10)))
    rank = pd.Series(p).rank(method="first").to_numpy()
    grp = pd.qcut(rank, g, labels=False)
    obs1 = np.bincount(grp, weights=y, minlength=g)
    exp1 = np.bincount(grp, weights=p, minlength=g)
    cnt = np.bincount(grp, minlength=g).astype(float)
    exp0 = cnt - exp1
    obs0 = cnt - obs1
    chi2 = float(
        np.sum((obs1 - exp1) ** 2 / np.clip(exp1, 1e-9, None))
        + np.sum((obs0 - exp0) ** 2 / np.clip(exp0, 1e-9, None))
    )
    dof = g - 2
    return chi2, float(st.chi2.sf(chi2, dof)), dof


def _bins_for(n: int, want: int = 10) -> int:
    """校准曲线的分箱数：每箱至少约 10 例，否则曲线会被单例跳变带乱。"""
    return int(np.clip(min(want, n // 10), 3, 10))


def _metrics_block(y: np.ndarray, p: np.ndarray, thr: float) -> dict:
    """一套 AUC / 校准 / 分类指标，训练集与验证集用同一口径。"""
    from .prediction import auc as _auc
    from .prediction import calibration_slope, roc_points

    a = float(_auc(y, p))
    roc = roc_points(y, p)
    slope, intercept = calibration_slope(y, p)
    pred = (p >= thr).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    sens = tp / max(tp + fn, 1)
    spec = tn / max(tn + fp, 1)
    ppv = tp / max(tp + fp, 1)
    npv = tn / max(tn + fn, 1)
    acc = (tp + tn) / max(len(y), 1)
    brier = float(np.mean((p - y) ** 2))
    return {
        "auc": a, "roc": roc, "slope": slope, "intercept": intercept,
        "sens": sens, "spec": spec, "ppv": ppv, "npv": npv, "acc": acc,
        "brier": brier, "tp": tp, "fp": fp, "tn": tn, "fn": fn,
    }


def _absorb(dst: Result, src: Result, prefix: str = "") -> Result:
    """把子步骤的产物并入总结果。

    同一 run 下子步骤已各自落盘一份不带序号的表；这里重存为「步骤_表名」，
    并清掉无序号的那份，避免目录里同名表出现两遍、读者分不清哪个是汇总口径。
    """
    for k, t in src.tables.items():
        key = f"{prefix}{k}"
        dst.tables[key] = t
        try:
            t.to_csv(dst.run.table_path(key), index=False, encoding="utf-8-sig")
        except Exception as exc:  # 保存失败不影响分析
            dst.warnings.append(f"表 {key} 保存失败：{type(exc).__name__}")
            continue
        if prefix and src.run.dir == dst.run.dir:
            old = src.run.table_path(k)
            if old.exists():
                # 清理无序号副本属于"锦上添花"：某些环境（沙箱/杀软/受管机器）会拦截
                # 批量删除并抛出非 Exception 的信号，删不掉就留着，不能让整个分析崩掉
                try:
                    old.unlink()
                except BaseException:  # noqa: BLE001 - 包括 SystemExit 类保护信号
                    pass
    for pth in src.figures:
        if pth not in dst.figures:
            dst.figures.append(pth)
    dst.text.extend(src.text)
    return dst


# ---------------------------------------------------------------------------
# 页签 1：数据集拆分
# ---------------------------------------------------------------------------
def split_dataset(
    df: pd.DataFrame,
    ratio: float = 0.7,
    seed: int = 1234,
    strata: str | list[str] | None = None,
    split_col: str | None = None,
    labels: pd.Series | list | str | None = None,
    outcome: str | None = None,
    test_ratio: float = 0.0,
    run: RunContext | None = None,
    save_files: bool = True,
) -> Result:
    """把数据拆成训练集（/测试集/）验证集（界面「数据集拆分」）。

    参数
    ----
    ``ratio``
        训练集比例，界面滑块默认 0.7。
    ``test_ratio``
        测试集比例，从训练集之外的部分再切一份。**默认 0 表示两集**（训练/验证）；
        填 0.2 且 ``ratio=0.6`` 即常见 6:2:2 三集划分。
    ``seed``
        随机种子，界面默认 1234。写论文时把种子写进方法学，别人才能复现你的划分。
    ``strata``
        分层变量。**强烈建议填结局列**（以及中心、性别等），这样各段的阳性率一致。
    ``split_col``
        生成的分组变量名，默认 ``split_value``（与界面提示一致）。
    ``labels``
        已经有拆分结果时用：可传列名（字符串）、列表或 Series。
    ``outcome``
        结局列，给了就一并报告各段的事件数与事件率。
    ``save_files``
        是否把总数据/训练集/测试集/验证集写成 csv（界面的「下载数据」）。

    三集的角色**不能混用**：训练集拟合与筛变量；测试集调参、选模型（可以反复看）；
    验证集等模型定稿后只评一次。若把测试集当验证集反复挑模型，最终那个数字就不是
    独立验证结果。详见 :func:`check_auc_order`。

    输出
    ----
    ``split_rule``：本次拆分的参数与各段角色；``distribution``：各段例数与事件率；
    ``preview_train`` / ``preview_test`` / ``preview_valid``：前 10 行预览。
    """
    if not 0.1 <= ratio <= 0.9:
        raise ValueError(
            f"训练集比例 {ratio} 不合理：超过 0.9 时其余段不足 10%，"
            "AUC 的 95%CI 会宽到没有信息量；常规取 0.6–0.8"
        )
    if not 0 <= test_ratio <= 0.5:
        raise ValueError(f"测试集比例 {test_ratio} 应在 0–0.5 之间（0 表示不切测试集）")
    if ratio + test_ratio > 0.9:
        raise ValueError(
            f"训练 {ratio} + 测试 {test_ratio} 已超过 90%，验证集不足 10%；"
            "常规用 0.6/0.2/0.2"
        )
    data = df.copy()
    # 接口默认留空（表单里不该预填一个用户数据里不存在的列名），
    # 但内部必须有一个列名来落地拆分标记
    split_col = (split_col or "").strip() or "split_value"
    n = len(data)
    if n < 20:
        raise ValueError(f"样本仅 {n} 例，拆分后各组都过小（建议 ≥50 例）")
    if split_col in data.columns:
        data = data.drop(columns=[split_col])

    if labels is not None:
        if isinstance(labels, str):
            require_columns(data, [labels], "数据集拆分")
            split = _map_split_labels(data[labels])
            method = f"导入已拆分好的数据（列 {labels}）"
        else:
            seq = labels.to_numpy() if isinstance(labels, pd.Series) else list(labels)
            if len(seq) != n:
                raise ValueError(f"标签长度 {len(seq)} 与数据行数 {n} 不一致")
            split = _map_split_labels(pd.Series(seq, index=data.index))
            method = "导入已拆分好的数据"
        strata_used: list[str] = []
    else:
        split = _random_split(data, ratio, seed, strata, test_ratio=test_ratio)
        method = "随机拆分"
        strata_used = ([strata] if isinstance(strata, str) else list(strata or []))

    data[split_col] = split.to_numpy()
    parts = {k: data[data[split_col] == k] for k in (_TRAIN, _TEST, _VALID)}
    tr, te, va = parts[_TRAIN], parts[_TEST], parts[_VALID]
    if len(tr) == 0 or len(va) == 0:
        raise ValueError("拆分后训练集或验证集为空，请检查比例或标签")
    three = len(te) > 0
    if test_ratio > 0 and not three:
        raise ValueError(
            f"指定了 test_ratio={test_ratio}，但测试集为空；样本可能太少，"
            "请加大样本量或改回两集拆分"
        )

    res = Result.create(
        "数据集拆分", run, n_total=n, method=method,
        ratio=float(len(tr) / n), seed=int(seed), split_col=split_col,
        test_ratio=float(len(te) / n), three_way=bool(three),
    )
    rows = [
        {"项目": "拆分方法", "取值": method},
        {"项目": "训练集比例", "取值": f"{len(tr) / n:.1%}" if labels is None else "-"},
        {"项目": "测试集比例", "取值": (f"{len(te) / n:.1%}" if three else "未设（两集）")},
        {"项目": "随机种子", "取值": str(seed) if labels is None else "-"},
        {"项目": "分层变量", "取值": "、".join(strata_used) if strata_used else "无（简单随机）"},
        {"项目": "生成变量名", "取值": split_col},
    ]
    for k, part in parts.items():
        if k == _TEST and not three:
            continue
        rows.append({"项目": f"{k}标签", "取值": f"{k}（{_ROLE[k]}）"})
    res.add_table("split_rule", pd.DataFrame(rows))

    dist = [{"数据集": "总数据", "n": n, "占比": "100.0%"}]
    if outcome and outcome in data.columns:
        ev_all, rate_all = _count_events(data[outcome])
        dist[0]["结局事件"] = ev_all
        dist[0]["事件率"] = f"{rate_all:.1%}" if np.isfinite(rate_all) else "-"
    for nm, part in parts.items():
        if nm == _TEST and not three:
            continue
        row = {"数据集": nm, "n": len(part), "占比": f"{len(part) / n:.1%}"}
        if outcome and outcome in data.columns:
            ev, rate = _count_events(part[outcome])
            row["结局事件"] = ev
            row["事件率"] = f"{rate:.1%}" if np.isfinite(rate) else "-"
        dist.append(row)
    res.add_table("distribution", pd.DataFrame(dist))

    preview_cols = [c for c in data.columns if c != split_col][:11] + [split_col]
    res.add_table("preview_train", tr[preview_cols].head(10), save=False)
    if three:
        res.add_table("preview_test", te[preview_cols].head(10), save=False)
    res.add_table("preview_valid", va[preview_cols].head(10), save=False)

    res.add_metric("n_train", len(tr))
    res.add_metric("n_valid", len(va))
    if three:
        res.add_metric("n_test", len(te))

    if outcome and outcome in data.columns:
        stats_ = []
        for nm, part in parts.items():
            if nm == _TEST and not three:
                continue
            ev, rate = _count_events(part[outcome])
            stats_.append((nm, len(part), ev, rate))
            res.add_metric(f"events_{ {'训练集': 'train', '测试集': 'test', '验证集': 'valid'}[nm] }", ev)
        for nm, nn, ev, rate in stats_:
            if ev < 10:
                res.warn(
                    f"{nm}仅 {ev} 个事件，AUC/C-index 的 95%CI 会很宽；"
                    "建议提高样本量、调整划分比例，或改用 bootstrap 内部验证"
                )
        res.add_text(
            "；".join(f"{nm} {nn} 例（事件 {ev}，{rate:.1%}）" for nm, nn, ev, rate in stats_) + "。"
        )
        if three:
            res.add_text(
                "三集分工：训练集拟合与筛变量，测试集调参选模型，验证集只评一次。"
                "在测试集上反复调参后，验证集才是唯一的独立证据。"
            )
    else:
        res.add_text("；".join(f"{k} {len(v)} 例" for k, v in parts.items() if len(v)))

    files: list[str] = []
    if save_files:
        outdir = res.run.dir / "data"
        outdir.mkdir(parents=True, exist_ok=True)
        targets = [("dataset_all", data), ("dataset_train", tr)]
        if three:
            targets.append(("dataset_test", te))
        targets.append(("dataset_valid", va))
        for nm, part in targets:
            fp = outdir / f"{nm}.csv"
            try:
                part.to_csv(fp, index=False, encoding="utf-8-sig")
                files.append(str(fp))
            except Exception as exc:
                res.warn(f"{nm}.csv 写出失败：{type(exc).__name__}")
        if files:
            res.add_metric("files", files)
            res.add_text("数据已写出：" + " / ".join(
                {"dataset_all": "总数据", "dataset_train": "训练集",
                 "dataset_test": "测试集", "dataset_valid": "验证集"}[Path(f).stem]
                for f in files) + "（见 data 目录）。")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 页签 2：训练集和验证集的比较
# ---------------------------------------------------------------------------
def compare_sets(
    df: pd.DataFrame,
    split_col: str = "split_value",
    vars: list[str] | None = None,
    nonnormal: list[str] | None = None,
    digits: int = 2,
    run: RunContext | None = None,
) -> Result:
    """比较训练集与验证集的基线（界面「训练集和验证集的比较」）。

    输出每个变量的两集描述、**SMD** 与 P 值。判断可比性看 SMD（<0.1 视为均衡），
    不看 P：两集来自同一总体，P 不显著是拆分成功的必然结果，不构成证据。
    """
    require_columns(df, [split_col], "训练集与验证集比较")
    vals = df[split_col].astype("string").unique().tolist()
    if not {_TRAIN, _VALID}.issubset(set(vals)):
        raise ValueError(f"{split_col} 需含「{_TRAIN}」与「{_VALID}」，当前为 {vals[:5]}")

    vars = [v for v in (vars or [c for c in df.columns if c != split_col]) if v in df.columns]
    if not vars:
        raise ValueError("没有可比较的变量")
    forced = set(nonnormal or [])
    m_tr = (df[split_col] == _TRAIN).to_numpy()
    m_va = (df[split_col] == _VALID).to_numpy()

    res = Result.create(
        "训练集与验证集的比较", run, n_train=int(m_tr.sum()), n_valid=int(m_va.sum())
    )
    rows: list[dict] = []
    smds: list[tuple[str, float]] = []

    for v in vars:
        s = df[v]
        is_cat = v in forced or not pd.api.types.is_numeric_dtype(s) or s.nunique() < 6
        if not is_cat:
            a = pd.to_numeric(s[m_tr], errors="coerce").dropna()
            b = pd.to_numeric(s[m_va], errors="coerce").dropna()
            _, p_norm = normality(pd.concat([a, b], ignore_index=True))
            use_mean = (p_norm > 0.05) if np.isfinite(p_norm) else True
            method, _, p = choose_test(a, b, normal=use_mean)
            smd = smd_continuous(a, b)
            rows.append({
                "变量": f"{v}（{'均数±标准差' if use_mean else '中位数(P25–P75)'}）",
                _TRAIN: fmt_continuous(desc_continuous(a), use_mean, digits),
                _VALID: fmt_continuous(desc_continuous(b), use_mean, digits),
                "SMD": f"{smd:.3f}",
                "P值": fmt_p(p),
                "检验方法": method,
            })
            smds.append((v, smd))
        else:
            vc = s.astype("string").fillna("缺失")
            order = sorted(vc.dropna().unique().tolist(), key=lambda x: (x == "缺失", str(x)))
            ct = pd.crosstab(vc, df[split_col].astype("string"))
            ct = ct.reindex(columns=[_TRAIN, _VALID], fill_value=0)
            method, _, p = (
                choose_cat_test(ct.to_numpy()) if ct.shape[0] >= 2 else ("单一水平", float("nan"), float("nan"))
            )
            level_smds = []
            for lev in order:
                pa = float((vc[m_tr] == lev).mean())
                pb = float((vc[m_va] == lev).mean())
                level_smds.append(smd_binary(pa, pb))
            smd = max(level_smds) if level_smds else float("nan")
            rows.append({
                "变量": f"{v}（n,%）", _TRAIN: "", _VALID: "",
                "SMD": f"{smd:.3f}", "P值": fmt_p(p), "检验方法": method,
            })
            for lev in order:
                rows.append({
                    "变量": f"  {lev}",
                    _TRAIN: fmt_cat(int((vc[m_tr] == lev).sum()), int(m_tr.sum())),
                    _VALID: fmt_cat(int((vc[m_va] == lev).sum()), int(m_va.sum())),
                    "SMD": "", "P值": "", "检验方法": "",
                })
            smds.append((v, smd))

    table = pd.DataFrame(rows)
    res.add_table("baseline", table)
    valid_smds = [(v, s) for v, s in smds if np.isfinite(s)]
    if valid_smds:
        worst = max(valid_smds, key=lambda kv: kv[1])
        unbalanced = [v for v, s in valid_smds if s >= 0.1]
        res.add_metric("max_smd", round(worst[1], 3))
        res.add_metric("n_smd_over_0.1", len(unbalanced))
        if unbalanced:
            res.add_text(
                f"有 {len(unbalanced)} 个变量 SMD≥0.1（最大 {worst[0]}，SMD={worst[1]:.3f}）。"
                "随机拆分下这通常是抽样波动，可在讨论中说明；分层拆分（按结局）能减少这种不均衡。"
            )
        else:
            res.add_text(
                f"全部变量 SMD<0.1（最大 {worst[0]}={worst[1]:.3f}），两集基线均衡，可直接比较模型表现。"
            )
    res.add_text("可比性以 SMD 判断（<0.1 为均衡），P 值仅作描述；两集来自同一总体，P 不显著不构成可比性证据。")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 页签 3：训练集统计分析
# ---------------------------------------------------------------------------
def train_screen(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    p_enter: float | None = 0.05,
    categorical: list[str] | None = None,
    forced: list[str] | None = None,
    stepwise: str = "none",
    p_step: float = 0.05,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    r_code: bool = True,
    run: RunContext | None = None,
) -> Result:
    """只在训练集里做「单因素筛选 → 多因素 logistic」（界面「训练集统计分析」）。

    ``p_enter`` 是对应的进入标准：0.05（常用）、0.10（宽松，避免漏掉混杂）、
    ``None``（不限制，全部进入）。筛选必须在训练集完成，验证集不参与。
    """
    from .uni import uni_multivar

    res = uni_multivar(
        df, y=y, candidates=xs, family="logistic", p_enter=p_enter,
        categorical=categorical, forced=forced, stepwise=stepwise,
        p_step=p_step, digits=digits, plot=plot, export=export, r_code=r_code,
        run=run, name="训练集统计分析（单因素 → 多因素）",
    )
    yv = coerce_binary(df[y], y).astype("float")
    n1, n0 = int((yv == 1).sum()), int((yv == 0).sum())
    # EPV 的分子必须是**较少的那一类**：建模受限的是少数类，
    # 用多数类（如 126 vs 29 里的 126）会把 EPV 算成 25 而实际只有 5.8，
    # 提示直接失效，等于告诉用户"模型很稳"
    n_ev = min(n1, n0)
    res.add_metric("events", n_ev)
    res.add_metric("n_class1", n1)
    res.add_metric("n_class0", n0)
    res.add_text(
        f"结局分布：{n1} 例编码为 1、{n0} 例编码为 0；"
        f"EPV 按较少的类别（{n_ev} 例）计算 —— 受限的永远是少数类。"
    )
    entered = res.metrics.get("entered") or []
    if isinstance(entered, list) and entered:
        epv = n_ev / max(len(entered), 1)
        res.add_metric("epv", round(epv, 1))
        if epv < 10:
            res.warn(
                f"EPV={epv:.1f}（每个自变量仅 {epv:.1f} 个少数类事件），模型可能过拟合；"
                "建议减少变量、用惩罚回归（penalized）或做 bootstrap 校正"
            )
    res.add_text("本步骤只在训练集内完成；验证集不参与变量筛选，否则 AUC 会虚高。")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 页签 4：logistic 回归预测模型
# ---------------------------------------------------------------------------
def fit_logistic_prediction(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    categorical: list[str] | None = None,
    digits: int = 3,
    plot: bool = True,
    r_code: bool = True,
    export: str | tuple[str, ...] | None = None,
    run: RunContext | None = None,
) -> Result:
    """在训练集上拟合 logistic 预测模型，给出系数、拟合优度、公式与森林图。

    输出
    ----
    ``coefficients``：β、SE、Wald χ²、P、OR 及 95%CI；
    ``model_fit``：n、事件数、EPV、-2LL、AIC、BIC、Nagelkerke R²、Hosmer-Lemeshow；
    ``nomogram_points``：列线图打分表（若 ``plot=True`` 另出列线图）。
    """
    require_columns(df, list(dict.fromkeys([y, *xs])), "logistic 预测模型")
    # 分类变量只保留**真正进了模型**的那几个：全流程里 categorical 是候选清单，
    # 筛选后 xs 可能只剩部分变量，未入选的分类列此时已不在 data 里。
    # nomogram 会把 categorical 中不在 xs 的变量按意图合并回去（照顾"性别只填在
    # 分类栏"的用法），于是要求 data 里有这一列 → 筛选掉任何分类变量就崩。
    dropped_cats = [c for c in (categorical or []) if c not in xs]
    categorical = [c for c in (categorical or []) if c in xs]
    data = df[list(dict.fromkeys([y, *xs]))].dropna().copy()
    data[y] = coerce_binary(data[y], y).astype(float)
    if len(data) < 20:
        raise ValueError(f"完整样本仅 {len(data)} 例，模型不稳定")

    X, names, refs = design_matrix(data, xs, categorical)
    yv = data[y].to_numpy(dtype=float)
    fit = logit_fit(X, yv)
    beta, se = fit["beta"], fit["se"]
    n, k = fit["n"], len(names)
    events = int(yv.sum())

    z = beta / np.where(se > 0, se, np.nan)
    pval = 2 * st.norm.sf(np.abs(z))
    rows = []
    for i, nm in enumerate(names):
        if i == 0:
            continue
        rows.append({
            "变量": nm,
            "β": round(float(beta[i]), digits),
            "SE": round(float(se[i]), digits),
            "Wald χ²": round(float(z[i] ** 2), digits),
            "P值": fmt_p(float(pval[i])),
            "OR": round(float(np.exp(beta[i])), digits),
            "OR 95%CI": (
                f"{np.exp(beta[i] - 1.96 * se[i]):.{digits}f}–"
                f"{np.exp(beta[i] + 1.96 * se[i]):.{digits}f}"
            ),
            "显著性": p_stars(float(pval[i])),
        })
    coef = pd.DataFrame(rows)

    # 拟合优度
    ll1 = float(fit["loglik"])
    p0 = float(np.clip(yv.mean(), 1e-9, 1 - 1e-9))
    ll0 = float(n * (p0 * np.log(p0) + (1 - p0) * np.log(1 - p0)))
    cs = 1 - np.exp(2 * (ll0 - ll1) / n)
    max_r2 = 1 - np.exp(2 * ll0 / n)
    nagel = cs / max_r2 if max_r2 > 0 else float("nan")
    hl_chi2, hl_p, hl_dof = _hosmer_lemeshow(yv, fit["p_hat"])
    from .prediction import auc as _auc

    cstat = float(_auc(yv, fit["p_hat"]))
    epv = events / max(k - 1, 1)

    fit_tbl = pd.DataFrame([
        {"指标": "样本量 n", "取值": n},
        {"指标": "事件数", "取值": events},
        {"指标": "自变量个数", "取值": k - 1},
        {"指标": "EPV", "取值": round(epv, 1)},
        {"指标": "-2 对数似然", "取值": round(-2 * ll1, 3)},
        {"指标": "AIC", "取值": round(-2 * ll1 + 2 * k, 3)},
        {"指标": "BIC", "取值": round(-2 * ll1 + k * np.log(n), 3)},
        {"指标": "Nagelkerke R²", "取值": round(float(nagel), 3)},
        {"指标": "Hosmer-Lemeshow χ²", "取值": round(hl_chi2, 3)},
        {"指标": "H-L 自由度", "取值": hl_dof},
        {"指标": "H-L P值", "取值": fmt_p(hl_p)},
        {"指标": "C 统计量（训练集 AUC）", "取值": round(cstat, 3)},
    ])

    res = Result.create(
        "logistic 回归预测模型", run, n=n, events=events, n_terms=k - 1,
        c_statistic=round(cstat, 3),
    )
    if dropped_cats:
        res.add_text(
            "分类变量 " + "、".join(dropped_cats) + " 未进入最终模型（已被变量筛选剔除），"
            "列线图与系数表里都不会出现它。若临床上认为必须保留，请把它固定进模型"
            "（改用「Logistic 回归」入口指定变量，而不是全流程自动筛选）。"
        )
    res.add_table("coefficients", coef)
    res.add_table("model_fit", fit_tbl)
    res.add_metric("auc_train_apparent", round(cstat, 3))
    res.add_metric("nagelkerke_r2", round(float(nagel), 3))
    res.add_metric("hl_p", round(hl_p, 4))
    res.add_metric("epv", round(epv, 1))

    # 公式
    terms = [f"{beta[0]:.3f}"]
    for i, nm in enumerate(names[1:], start=1):
        sign = "+" if beta[i] >= 0 else "-"
        terms.append(f" {sign} {abs(beta[i]):.3f}×{nm}")
    res.add_text("模型公式：logit(P) = " + "".join(terms) +
                 "；即 P = 1/(1+exp(-logit(P)))。")
    if refs:
        res.add_text("分类变量参考水平：" + "；".join(f"{k0}={v0}" for k0, v0 in refs.items()))
    res.add_text(
        "系数表里的 OR 是训练集内的**表观**估计；真正要报告的是验证集表现"
        "（见「模型呈现、评价与验证」）。"
    )
    if epv < 10:
        res.warn(f"EPV={epv:.1f}，低于 10，OR 与 AUC 都可能被高估，建议减少变量或做内部验证")
    if hl_p < 0.05:
        res.warn("Hosmer-Lemeshow P<0.05，提示拟合偏差；请检查是否需要非线性项（RCS）或交互项")

    if plot and len(coef):
        from .forest import forest_plot

        frows = []
        for i, r in coef.iterrows():
            lo, hi = r["OR 95%CI"].split("–")
            frows.append({"label": r["变量"], "est": float(r["OR"]),
                          "lo": float(lo), "hi": float(hi), "p": float(pval[i + 1])})
        forest_plot(frows, unit="OR", title="预测模型各变量 OR",
                    label="model_forest", res=res, xlabel="OR（对数刻度）",
                    log_scale=True, ref=1.0, digits=2)

        from .prediction import nomogram as _nomogram

        sub = _nomogram(data, y=y, xs=xs, categorical=categorical, run=res.run, plot=True)
        _absorb(res, sub, prefix="")

    _export_pred(res, export)
    res.save()
    return res


def _export_pred(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    # 全流程给表名加了步骤前缀（4_coefficients / 5_performance…），
    # 早先只认不带前缀的名字 → 一个都匹配不上，点了导出没有任何文件，也不报错
    targets = [
        (("4_coefficients", "coefficients"), "表 预测模型系数"),
        (("4_model_fit", "model_fit"), "表 模型拟合优度"),
        (("4_scorecard", "nomogram_points"), "表 列线图打分"),
        (("5_performance", "performance"), "表 模型性能（训练与验证）"),
        (("3_uni_multivar", "uni_multivar"), "表 单因素与多因素筛选"),
        (("2_baseline", "baseline"), "表 训练集与验证集基线比较"),
    ]
    files: list[str] = []
    for names, title in targets:
        key = next((n for n in names if n in res.tables), None)
        if key is None:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + t.astype(str).values.tolist(), title=title)))
    if files:
        res.add_metric("files", files)


# ---------------------------------------------------------------------------
# 页签 5：模型呈现、评价与验证
# ---------------------------------------------------------------------------
def validate_prediction(
    train: pd.DataFrame,
    valid: pd.DataFrame,
    y: str,
    xs: list[str],
    test: pd.DataFrame | None = None,
    categorical: list[str] | None = None,
    shap: bool = True,
    digits: int = 3,
    n_bins: int = 10,
    plot: bool = True,
    run: RunContext | None = None,
) -> Result:
    """用训练集拟合的模型评价训练/测试/验证三集（界面「模型呈现、评价与验证」）。

    三集的角色不同，报告口径也不同：

    * **训练集**：表观性能，只说明模型拟合能力，不是效果证据；
    * **测试集**：调参、选模型用。可以反复看，但正因为反复看，它不再独立；
    * **验证集**：模型定稿后评一次，这才是写给审稿人的数字。

    硬性检查：**测试集 AUC 不应高于训练集**。一旦高于，通常是训练集欠拟合（变量少、
    正则强、未收敛）、划分偶然、拆分前做了标准化/筛选/插补（信息泄漏），或者用测试集
    反复挑模型。此时结果会标 ``auc_order_ok=False`` 并给出调参排查顺序。
    函数不改数字，只把异常摆明。
    """
    parts: list[tuple[str, pd.DataFrame]] = [(_TRAIN, train)]
    if test is not None and len(test):
        parts.append((_TEST, test))
    parts.append((_VALID, valid))
    cleaned = [(nm, _clean_binary(d, y, xs)) for nm, d in parts]
    for nm, d in cleaned:
        if len(d) < 10:
            raise ValueError(f"{nm}完整样本仅 {len(d)} 例，评价不可靠")

    # 三段拼在一起构造哑变量再切开，保证分类变量的参考水平完全一致
    both = pd.concat([d for _, d in cleaned], ignore_index=True)
    Xall, names, refs = design_matrix(both, xs, categorical)
    bounds = np.cumsum([0] + [len(d) for _, d in cleaned])
    from .logistic import logit_fit

    Xtr = Xall[bounds[0]:bounds[1]]
    ytr = cleaned[0][1][y].to_numpy(dtype=float)
    fit = logit_fit(Xtr, ytr)
    beta = fit["beta"]

    from .diagnostic import roc_delong
    from .prediction import calibration_table, decision_curve, roc_points

    segs: list[tuple[str, np.ndarray, np.ndarray]] = []
    for i, (nm, d) in enumerate(cleaned):
        Xi = Xall[bounds[i]:bounds[i + 1]]
        segs.append((nm, d[y].to_numpy(dtype=float),
                     1.0 / (1.0 + np.exp(-(Xi @ beta)))))

    roc_tr = roc_points(segs[0][1], segs[0][2])
    youden = (roc_tr["tpr"] - roc_tr["fpr"]).to_numpy()
    thr = float(roc_tr.iloc[int(np.argmax(youden))]["threshold"])

    mets = {nm: _metrics_block(yy, pp, thr) for nm, yy, pp in segs}
    dels = {nm: roc_delong(yy, pp) for nm, yy, pp in segs}

    rows = []
    for nm, yy, pp in segs:
        met, dd = mets[nm], dels[nm]
        rows.append({
            "数据集": nm, "n": len(yy), "事件数": int(yy.sum()),
            "AUC": round(met["auc"], digits),
            "AUC 95%CI": f"{dd['ci_low']:.3f}–{dd['ci_high']:.3f}",
            "准确率": f"{met['acc']:.1%}", "敏感度": f"{met['sens']:.1%}",
            "特异度": f"{met['spec']:.1%}", "PPV": f"{met['ppv']:.1%}",
            "NPV": f"{met['npv']:.1%}",
            "校准斜率": round(met["slope"], 2), "校准截距": round(met["intercept"], 2),
            "Brier": round(met["brier"], digits),
        })
    perf = pd.DataFrame(rows)

    cm = [{"数据集": nm, "TP": mets[nm]["tp"], "FP": mets[nm]["fp"],
           "TN": mets[nm]["tn"], "FN": mets[nm]["fn"], "阈值": round(thr, 3)}
          for nm, _, _ in segs]

    order = check_auc_order(
        mets[_TRAIN]["auc"],
        mets[_TEST]["auc"] if _TEST in mets else None,
        mets[_VALID]["auc"],
    )

    res = Result.create(
        "模型呈现、评价与验证", run, n_train=int(len(segs[0][1])),
        n_valid=int(len(segs[-1][1])), threshold=round(thr, 4),
        auc_train=round(mets[_TRAIN]["auc"], 3),
        auc_valid=round(mets[_VALID]["auc"], 3),
        three_way=bool(_TEST in mets),
        auc_order_ok=bool(order["ok"]),
    )
    n_by_seg = {nm: int(len(yy)) for nm, yy, _ in segs}
    if _TEST in n_by_seg:
        res.add_metric("n_test", n_by_seg[_TEST])
    res.add_table("performance", perf)
    res.add_table("confusion", pd.DataFrame(cm))

    cmp_rows = []
    for a, b_ in ((_TRAIN, _TEST), (_TRAIN, _VALID)):
        if b_ not in mets:
            continue
        diff = mets[b_]["auc"] - mets[a]["auc"]
        se = np.sqrt(dels[a]["se"] ** 2 + dels[b_]["se"] ** 2)
        z = diff / max(se, 1e-9)
        cmp_rows.append({
            "比较": f"{b_} vs {a}", "AUC 差值": round(diff, digits),
            "z": round(float(z), 3), "P值": fmt_p(float(2 * st.norm.sf(abs(z)))),
        })
    if cmp_rows:
        res.add_table("auc_compare", pd.DataFrame(cmp_rows))

    for nm in (_TRAIN, _TEST, _VALID):
        if nm in mets:
            res.add_metric(f"auc_{ {'训练集': 'train', '测试集': 'test', '验证集': 'valid'}[nm] }",
                           round(mets[nm]["auc"], 3))

    ct = {nm: calibration_table(yy, pp, _bins_for(len(yy), n_bins)) for nm, yy, pp in segs}
    for nm, tab in ct.items():
        key = {"训练集": "calibration_train", "测试集": "calibration_test",
               "验证集": "calibration_valid"}[nm]
        res.add_table(key, tab.round(4))

    if plot:
        plt = style()
        colors = {_TRAIN: "#2f54eb", _TEST: "#fa8c16", _VALID: "#eb2f96"}
        fig, ax = plt.subplots()
        for nm, yy, pp in segs:
            ax.plot(mets[nm]["roc"]["fpr"], mets[nm]["roc"]["tpr"],
                    color=colors[nm], label=f"{nm} AUC={mets[nm]['auc']:.3f}")
        ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
        ax.set_xlabel("1 - 特异度")
        ax.set_ylabel("敏感度")
        seg_names = " / ".join(nm for nm, _, _ in segs)
        ax.set_title(f"ROC 曲线：{seg_names}")
        ax.legend(frameon=False, loc="lower right")
        res.add_figure(fig, "roc_train_valid")
        plt.close(fig)

        fig, ax = plt.subplots()
        ax.plot([0, 1], [0, 1], "--", color="grey", lw=1, label="理想校准")
        marks = {_TRAIN: "o-", _TEST: "^-", _VALID: "s-"}
        for nm, tab in ct.items():
            ax.plot(tab["predicted"], tab["observed"], marks[nm],
                    color=colors[nm], label=nm)
        ax.set_xlabel("预测概率")
        ax.set_ylabel("实际发生率")
        ax.set_title("校准曲线")
        ax.legend(frameon=False)
        res.add_figure(fig, "calibration_train_valid")
        plt.close(fig)

        fig, ax = plt.subplots()
        for nm, yy, pp in segs:
            d = decision_curve(yy, pp, np.linspace(0.01, 0.99, 99))
            ax.plot(d["threshold"], d["net_benefit_model"], color=colors[nm], label=nm)
            if nm == _TRAIN:
                ax.plot(d["threshold"], d["net_benefit_all"], "--", color="grey",
                        label="全部干预")
        ax.axhline(0, color="black", lw=0.8, label="不干预")
        ax.set_xlabel("阈值概率")
        ax.set_ylabel("净获益")
        ax.set_title("决策曲线（DCA）")
        ax.legend(frameon=False)
        res.add_figure(fig, "dca_train_valid")
        plt.close(fig)

    # ---- 结论与异常提示 ----
    nums = "，".join(f"{nm} {mets[nm]['auc']:.3f}" for nm, _, _ in segs)
    res.add_text(f"区分度（AUC）：{nums}。判定阈值取训练集约登指数={thr:.3f}，三集共用。")
    if not order["ok"]:
        for msg in order["issues"]:
            res.warn(msg)
        res.add_text(
            "⚠ 测试集 AUC 高于训练集，本次结果不作为最终模型性能报告；"
            "请先调参或重新划分，再跑一次。"
        )
    else:
        for msg in order["issues"]:
            res.add_text(msg)
        if _TEST in mets:
            res.add_text("AUC 顺序正常（训练 ≥ 测试），测试集可用于调参，验证集留作最终报告。")
    res.add_text(
        "外部验证（另一家医院/另一个时间段）比随机拆分更有说服力；"
        "随机拆分只能证明内部一致性。"
    )
    n_va = int(len(segs[-1][1]))
    if n_va < 50:
        res.warn(f"验证集仅 {n_va} 例，AUC 的 95%CI 较宽，结论宜谨慎")
    if abs(mets[_VALID]["slope"] - 1) > 0.3:
        res.warn(f"验证集校准斜率 {mets[_VALID]['slope']:.2f} 偏离 1 较多，"
                 "预测概率需要重新校准（calibration-in-the-large）")

    if shap:
        from .explain_model import shap_linear, shap_summary

        # logistic 的 beta 含截距，设计矩阵第一列也是截距，两者一起去掉
        # 传入截距：否则 base + Σφ 与线性预测子差一个截距，"合计"列整体偏移，
        # 按 logit 反推概率会系统性偏高/偏低
        sh = shap_linear(np.asarray(beta, float)[1:], Xtr[:, 1:], names[1:], refs,
                         intercept=float(np.asarray(beta, float)[0]))
        sub = shap_summary(sh, top=int(min(10, Xtr.shape[1] - 1)), plot=plot,
                           run=res.run, unit="logit")
        _absorb(res, sub, prefix="")
        res.add_text(
            "SHAP 基于训练集 logit 计算：各变量贡献之和加基线值等于该样本的 logit，"
            "取 sigmoid 即预测概率。"
        )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 一键五步
# ---------------------------------------------------------------------------
def prediction_flow(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    ratio: float = 0.7,
    test_ratio: float = 0.0,
    seed: int = 1234,
    strata: str | list[str] | None = None,
    split_col: str = "split_value",
    p_enter: float | None = 0.05,
    stepwise: str = "none",
    categorical: list[str] | None = None,
    digits: int = 3,
    n_bins: int = 10,
    export: str | tuple[str, ...] | None = None,
    run: RunContext | None = None,
) -> Result:
    """把五个页签一次跑完：拆分 → 比较 → 筛选 → 建模 → 验证。

    变量筛选在训练集完成，最终模型只使用筛选后入选的变量；若一个都没入选
    （常见于样本量小的真实数据），退回全部候选变量并明确提示，不静默改口径。
    """
    require_columns(df, list(dict.fromkeys([y, *xs])), "预测模型全流程")
    res = Result.create(
        "logistic 预测模型全流程", run, n=int(len(df)),
        ratio=float(ratio), seed=int(seed), p_enter=p_enter, stepwise=stepwise,
    )

    step1 = split_dataset(
        df, ratio=ratio, seed=seed, strata=strata if strata is not None else [y],
        split_col=split_col, outcome=y, test_ratio=test_ratio, run=res.run,
    )
    _absorb(res, step1, prefix="1_")

    # 拆分结果以落盘文件为准，避免预览行数限制
    split_csv = res.run.dir / "data" / "dataset_all.csv"
    data = pd.read_csv(split_csv, encoding="utf-8-sig") if split_csv.exists() else df.copy()
    if not split_csv.exists():
        # 关掉 save_files 时没有落盘文件，就按同一参数重算一次分组
        split = _random_split(df, ratio, seed, strata if strata is not None else [y],
                              test_ratio=test_ratio)
        data = df.copy()
        data[split_col] = split.to_numpy()
    tr = data[data[split_col] == _TRAIN].copy()
    va = data[data[split_col] == _VALID].copy()
    te = data[data[split_col] == _TEST].copy()
    if len(tr) == 0 or len(va) == 0:
        raise ValueError("拆分结果为空的训练集或验证集，请检查 ratio")

    seg_frames = [tr] + ([te] if len(te) else []) + [va]
    both = pd.concat(seg_frames, ignore_index=True)
    step2 = compare_sets(both, split_col=split_col, vars=[*xs, y], run=res.run)
    _absorb(res, step2, prefix="2_")

    step3 = train_screen(
        tr, y=y, xs=xs, p_enter=p_enter, categorical=categorical,
        stepwise=stepwise, digits=digits, plot=False, run=res.run,
    )
    _absorb(res, step3, prefix="3_")

    entered = [v for v in (step3.metrics.get("entered") or []) if v in xs]
    final_xs = entered or list(xs)
    if not entered:
        res.warn("筛选后没有变量入选，最终模型退回全部候选变量，请在方法学中说明")
    res.add_metric("final_terms", final_xs)

    step4 = fit_logistic_prediction(
        tr, y=y, xs=final_xs, categorical=categorical, digits=digits,
        plot=True, run=res.run,
    )
    _absorb(res, step4, prefix="4_")

    step5 = validate_prediction(
        tr, va, y=y, xs=final_xs, test=(te if len(te) else None),
        categorical=categorical, digits=digits, n_bins=n_bins,
        plot=True, run=res.run,
    )
    _absorb(res, step5, prefix="5_")

    res.add_metric("auc_train", step5.metrics.get("auc_train"))
    res.add_metric("auc_valid", step5.metrics.get("auc_valid"))
    res.add_metric("n_final_terms", len(final_xs))
    res.add_metric("auc_order_ok", step5.metrics.get("auc_order_ok"))
    if step5.metrics.get("auc_order_ok") is False:
        res.add_text(
            "本次三集 AUC 顺序异常（测试集高于训练集），已在上文给出排查与调参建议；"
            "调整后请重跑，不要直接使用当前数字投稿。"
        )
    res.add_text(
        "五步均已完成。写论文时的顺序：数据集拆分（含种子）→ 两集基线比较（报 SMD）→ "
        "训练集单因素/多因素筛选 → 最终模型系数与列线图 → 训练集与验证集 AUC、校准曲线、DCA。"
    )
    _export_pred(res, export)
    res.save()
    return res


# ---------------------------------------------------------------------------
# Cox 版：拆分与比较同上；建模、评价按生存结局改写
# ---------------------------------------------------------------------------
def _prepare_cox(
    train: pd.DataFrame, valid: pd.DataFrame, time: str, event: str, xs: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """按同一批变量清洗两集，时间与事件同时校验。"""
    cols = list(dict.fromkeys([time, event, *xs]))
    require_columns(train, cols, "Cox 预测模型")
    require_columns(valid, cols, "Cox 预测模型")
    out = []
    for part in (train, valid):
        d = part[cols].copy()
        d[time] = pd.to_numeric(d[time], errors="coerce")
        d[event] = coerce_binary(d[event], event).astype(float)
        d = d[np.isfinite(d[time]) & (d[time] > 0)]
        d = d.dropna(subset=xs)
        out.append(d)
    tr, va = out
    if len(tr) < 30:
        raise ValueError(f"训练集完整样本仅 {len(tr)} 例，Cox 模型不稳定（建议 ≥50）")
    if int(tr[event].sum()) < 10:
        raise ValueError(f"训练集事件仅 {int(tr[event].sum())} 例，Cox 模型不能可靠估计")
    if len(va) < 10:
        raise ValueError(f"验证集完整样本仅 {len(va)} 例，验证结果不可靠")
    return tr, va


def _clean_cox_single(
    d: pd.DataFrame, time: str, event: str, xs: list[str]
) -> pd.DataFrame:
    """单表清洗：时间转数值并剔除 ≤0/缺失，事件转 0/1。"""
    cols = list(dict.fromkeys([time, event, *xs]))
    require_columns(d, cols, "Cox 预测模型")
    out = d[cols].copy()
    out[time] = pd.to_numeric(out[time], errors="coerce")
    out[event] = coerce_binary(out[event], event).astype(int)
    out = out[np.isfinite(out[time]) & (out[time] > 0)].dropna()
    return out


def _cox_times(t: np.ndarray, times) -> tuple[tuple[float, ...], list[str]]:
    """评价时点：给了就剔除超出随访范围的，没给就取随访时间的 25/50/75 分位。"""
    warns: list[str] = []
    tmax = float(np.max(t))
    if times is None:
        q = np.percentile(t, [25, 50, 75])
        return tuple(round(float(x), 1) for x in q), warns
    keep = [float(x) for x in times if 0 < float(x) < tmax]
    dropped = [float(x) for x in times if float(x) not in keep]
    if dropped:
        warns.append(
            f"时点 {dropped} 超出随访范围（最长 {tmax:g}），已剔除；"
            "在这些时点上没有足够事件，时间 AUC 无意义"
        )
    if not keep:
        keep = [round(float(np.percentile(t, 50)), 1)]
        warns.append("所有指定时点都超出随访范围，改用随访中位数")
    return tuple(keep), warns


def _cox_null_loglik(t: np.ndarray, e: np.ndarray) -> float:
    """无协变量 Cox 的偏对数似然（Breslow），用于全局似然比检验。"""
    ll = 0.0
    for ut in np.unique(t[e == 1]):
        d = int(((t == ut) & (e == 1)).sum())
        ll -= d * float(np.log(max((t >= ut).sum(), 1e-12)))
    return ll


def _surv_from_train(
    t_tr: np.ndarray, e_tr: np.ndarray, lp_tr: np.ndarray,
    t_new: np.ndarray, lp_new: np.ndarray, times: tuple[float, ...],
) -> np.ndarray:
    """用**训练集**的基线累积风险算新数据的生存率，形状 (n, len(times))。

    验证集若自己重估基线风险，等于在验证集上又做了一次校准：
    C-index 不受影响，但校准曲线会假性完美。这是生存模型外部验证最常见的错误。
    """
    from .survpred import _breslow, _h0_at

    ev_times, H = _breslow(t_tr, e_tr, lp_tr)
    mu = float(lp_tr.mean())
    out = np.zeros((len(t_new), len(times)))
    for j, tt in enumerate(times):
        out[:, j] = np.exp(-_h0_at(ev_times, H, tt) * np.exp(lp_new - mu))
    return np.clip(out, 1e-6, 1 - 1e-6)


def _dca_from_prob(
    t: np.ndarray, e: np.ndarray, p_event: np.ndarray,
    horizon: float, thresholds: np.ndarray,
) -> pd.DataFrame:
    """生存 DCA（IPCW 净获益），概率由外部统一提供，保证两集口径一致。"""
    from .nri_idi import _km_censoring

    G = _km_censoring(t, e)
    case = (t <= horizon) & (e == 1)
    ctrl = t > horizon
    w_case = 1.0 / G(t[case])
    w_ctrl = np.full(int(ctrl.sum()), 1.0 / G(horizon))
    prev = float(w_case.sum() / max(len(t), 1))
    rows = []
    for pt in thresholds:
        treat = p_event >= pt
        tp = float(w_case[treat[case]].sum())
        fp = float(w_ctrl[treat[ctrl]].sum())
        rows.append({
            "threshold": float(pt),
            "net_benefit": tp / len(t) - fp / len(t) * pt / (1 - pt),
            "net_benefit_all": prev - (1 - prev) * pt / (1 - pt),
            "net_benefit_none": 0.0,
        })
    return pd.DataFrame(rows)


def fit_cox_prediction(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    categorical: list[str] | None = None,
    times: tuple[float, ...] | None = (12.0, 36.0, 60.0),
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    run: RunContext | None = None,
) -> Result:
    """在训练集上拟合 Cox 预测模型（界面「Cox回归预测模型」）。

    输出
    ----
    ``coefficients``：β、SE、z、P、HR 及 95%CI；
    ``model_fit``：n、事件数、EPV、-2LL、AIC、全局似然比检验、表观 C-index；
    ``nomogram_points``：列线图打分表（多时点生存率轴）。
    """
    from .survival import cox_fit
    from .survpred import c_index

    cols = list(dict.fromkeys([time, event, *xs]))
    require_columns(df, cols, "Cox 预测模型")
    data = df[cols].copy()
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data[event] = coerce_binary(data[event], event).astype(float)
    data = data[np.isfinite(data[time]) & (data[time] > 0)].dropna(subset=xs)
    if len(data) < 30:
        raise ValueError(f"完整样本仅 {len(data)} 例，Cox 模型不稳定（建议 ≥50）")
    if int(data[event].sum()) < 10:
        raise ValueError(f"事件仅 {int(data[event].sum())} 例，Cox 模型不能可靠估计")
    t = data[time].to_numpy(dtype=float)
    e = data[event].to_numpy(dtype=int)
    X, names, refs = design_matrix(data, xs, categorical)
    Xc = X[:, 1:]
    fit = cox_fit(Xc, t, e)
    beta, se = np.asarray(fit["beta"]), np.asarray(fit["se"])
    n, p = int(fit["n"]), len(beta)
    events = int(e.sum())

    z = beta / np.where(se > 0, se, np.nan)
    pval = 2 * st.norm.sf(np.abs(z))
    rows = []
    for i, nmv in enumerate(names[1:]):
        rows.append({
            "变量": nmv,
            "β": round(float(beta[i]), digits),
            "SE": round(float(se[i]), digits),
            "z": round(float(z[i]), digits),
            "P值": fmt_p(float(pval[i])) + p_stars(float(pval[i])),
            "HR": round(float(np.exp(beta[i])), digits),
            "HR 95%CI": (f"{np.exp(beta[i] - 1.96 * se[i]):.{digits}f}–"
                         f"{np.exp(beta[i] + 1.96 * se[i]):.{digits}f}"),
        })
    coef = pd.DataFrame(rows)

    lp = Xc @ beta
    ci = c_index(t, e, lp)
    ll = float(fit["loglik"])
    ll0 = _cox_null_loglik(t, e)
    lrt = max(2.0 * (ll - ll0), 0.0)
    p_lrt = float(st.chi2.sf(lrt, p)) if p > 0 else float("nan")
    epv = events / max(p, 1)

    fit_tbl = pd.DataFrame([
        {"指标": "样本量 n", "取值": n},
        {"指标": "事件数", "取值": events},
        {"指标": "自变量个数", "取值": p},
        {"指标": "EPV", "取值": round(epv, 1)},
        {"指标": "-2 对数似然", "取值": round(-2 * ll, 3)},
        {"指标": "AIC", "取值": round(-2 * ll + 2 * p, 3)},
        {"指标": "全局似然比 χ²", "取值": round(lrt, 3)},
        {"指标": "似然比 P值", "取值": fmt_p(p_lrt) + p_stars(p_lrt)},
        {"指标": "C-index（表观）", "取值": round(float(ci["c_index"]), 3)},
    ])

    res = Result.create(
        "Cox 回归预测模型", run, n=n, events=events, n_terms=p,
        c_index=round(float(ci["c_index"]), 3),
    )
    res.add_table("coefficients", coef)
    res.add_table("model_fit", fit_tbl)
    res.add_metric("c_index_apparent", round(float(ci["c_index"]), 3))
    res.add_metric("lrt_p", round(p_lrt, 4) if np.isfinite(p_lrt) else "-")
    res.add_metric("epv", round(epv, 1))

    terms = []
    for i, nmv in enumerate(names[1:]):
        sign = "+" if beta[i] >= 0 else "-"
        terms.append(f" {sign} {abs(beta[i]):.3f}×{nmv}")
    res.add_text("模型公式：h(t) = h₀(t) × exp(" + ("".join(terms).strip() or "0") + ")。")
    if refs:
        res.add_text("分类变量参考水平：" + "；".join(f"{k0}={v0}" for k0, v0 in refs.items()))
    res.add_text(
        "系数表的 HR 是训练集内的表观估计；对外报告请用验证集的 C-index 与时间 AUC。"
    )
    if epv < 10:
        res.warn(f"EPV={epv:.1f}，低于 10，HR 与 C-index 都可能被高估，建议减少变量或做 bootstrap 校正")
    if not fit.get("converged", True):
        res.warn("Cox 迭代未收敛，系数可能不稳定；检查是否存在完全分离或强共线变量")
    if ci["c_index"] < 0.6:
        res.warn(f"表观 C-index={ci['c_index']:.3f}，区分度偏低，先别急着做列线图")

    if plot and len(coef):
        from .forest import forest_plot

        frows = []
        for i, r in coef.iterrows():
            lo, hi = r["HR 95%CI"].split("–")
            frows.append({"label": r["变量"], "est": float(r["HR"]),
                          "lo": float(lo), "hi": float(hi), "p": float(pval[i])})
        forest_plot(frows, unit="HR", title="Cox 预测模型各变量 HR",
                    label="model_forest_cox", res=res, xlabel="HR（对数刻度）",
                    log_scale=True, ref=1.0, digits=2)

        if times:
            from .nomogram_plus import nomogram_cox

            keep, tw = _cox_times(t, times)
            for w in tw:
                res.warn(w)
            sub = nomogram_cox(data, time=time, event=event, xs=xs,
                               categorical=categorical, times=keep,
                               run=res.run, plot=True)
            _absorb(res, sub, prefix="")

    _export_pred(res, export)
    res.save()
    return res


def validate_cox_prediction(
    train: pd.DataFrame,
    valid: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    test: pd.DataFrame | None = None,
    categorical: list[str] | None = None,
    times: tuple[float, ...] | None = (12.0, 36.0, 60.0),
    roc_times: tuple[float, ...] | None = None,
    roc_colors: dict[str, str] | None = None,
    shap: bool = True,
    n_boot: int = 200,
    digits: int = 3,
    plot: bool = True,
    run: RunContext | None = None,
) -> Result:
    """Cox 模型的呈现、评价与验证（界面「模型呈现、评价与验证」）。

    支持训练/测试/验证三集。三集分工与 logistic 版一致：训练集拟合，测试集调参，
    验证集定稿后只评一次。硬性检查：**测试集 C-index 不应高于训练集**，
    高于时结果标 ``auc_order_ok=False`` 并给出调参排查顺序。

    关键口径：验证集的预测生存率用**训练集的基线累积风险**换算。若让验证集自己重估基线，
    相当于先在验证集上校准一遍，校准曲线会显得比实际好。

    ``roc_times`` 画时间依赖 ROC 的时点（缺省取 ``times``）；``roc_colors`` 指定各集颜色；
    ``shap`` 控制是否输出 SHAP 贡献（线性 Cox 有闭式解，不依赖 shap 包）。
    """
    from .survival import cox_fit
    from .survpred import c_index, time_auc

    parts: list[tuple[str, pd.DataFrame]] = [(_TRAIN, train)]
    if test is not None and len(test):
        parts.append((_TEST, test))
    parts.append((_VALID, valid))
    cleaned = [(nm, _clean_cox_single(d, time, event, xs)) for nm, d in parts]
    for nm, d in cleaned:
        if len(d) < 10:
            raise ValueError(f"{nm}有效样本仅 {len(d)} 例，评价不可靠")
    if int(cleaned[0][1][event].sum()) < 10:
        raise ValueError(f"训练集事件仅 {int(cleaned[0][1][event].sum())} 例，Cox 模型不能可靠估计")

    both = pd.concat([d for _, d in cleaned], ignore_index=True)
    Xall, names, refs = design_matrix(both, xs, categorical)
    bounds = np.cumsum([0] + [len(d) for _, d in cleaned])
    Xtr = Xall[bounds[0]:bounds[1]]
    t_tr = cleaned[0][1][time].to_numpy(dtype=float)
    e_tr = cleaned[0][1][event].to_numpy(dtype=int)
    fit = cox_fit(Xtr[:, 1:], t_tr, e_tr)
    beta = np.asarray(fit["beta"])

    segs: list[tuple[str, np.ndarray, np.ndarray, np.ndarray]] = []
    for i, (nm, d) in enumerate(cleaned):
        Xi = Xall[bounds[i]:bounds[i + 1]]
        segs.append((nm, d[time].to_numpy(dtype=float),
                     d[event].to_numpy(dtype=int), Xi[:, 1:] @ beta))

    all_t = np.concatenate([tt for _, tt, _, _ in segs])
    keep, tw = _cox_times(all_t, times)
    horizon = float(keep[len(keep) // 2])

    cis = {nm: c_index(tt, ee, lp, n_boot=(n_boot if nm == _TRAIN else max(50, n_boot // 2)))
           for nm, tt, ee, lp in segs}
    aucs = {nm: time_auc(tt, ee, lp, keep) for nm, tt, ee, lp in segs}
    survs = {nm: _surv_from_train(t_tr, e_tr, segs[0][3], tt, lp, keep)
             for nm, tt, ee, lp in segs}

    from .calibration import calibration_survival

    cals = {nm: calibration_survival(tt, ee, survs[nm], keep, plot=False, n_groups=4)
            for nm, tt, ee, lp in segs}

    j_h = int(np.argmin(np.abs(np.array(keep) - horizon)))
    thr = np.linspace(0.01, 0.6, 60)
    dcas = {nm: _dca_from_prob(tt, ee, 1 - survs[nm][:, j_h], horizon, thr)
            for nm, tt, ee, lp in segs}

    order = check_auc_order(
        float(cis[_TRAIN]["c_index"]),
        float(cis[_TEST]["c_index"]) if _TEST in cis else None,
        float(cis[_VALID]["c_index"]), label="C-index",
    )

    res = Result.create(
        "Cox 模型的评价与验证", run, n_train=int(len(t_tr)),
        n_valid=int(len(segs[-1][1])), events_train=int(e_tr.sum()),
        horizon=horizon, c_index_train=round(float(cis[_TRAIN]["c_index"]), 3),
        c_index_valid=round(float(cis[_VALID]["c_index"]), 3),
        three_way=bool(_TEST in cis), auc_order_ok=bool(order["ok"]),
    )
    perf_rows = []
    for nm, tt, ee, lp in segs:
        c = cis[nm]
        row = {
            "数据集": nm, "n": len(tt), "事件数": int(ee.sum()),
            "C-index": round(float(c["c_index"]), digits),
            "C-index 95%CI": (f"{c['ci_low']:.3f}–{c['ci_high']:.3f}"
                              if "ci_low" in c else "—"),
        }
        for _, r in aucs[nm].iterrows():
            row[f"AUC@{r['time']:g}"] = round(float(r["auc"]), digits)
        perf_rows.append(row)
    res.add_table("performance", pd.DataFrame(perf_rows))

    # ---- 时间依赖 ROC（界面「ROC曲线」页签）----
    from .survpred import time_roc

    rt = tuple(float(x) for x in (roc_times if roc_times else keep))
    rt = tuple(x for x in rt if 0 < x < float(np.max(all_t))) or (horizon,)
    rocs = {nm: {x: time_roc(tt, ee, lp, x) for x in rt} for nm, tt, ee, lp in segs}
    auc_rows = []
    for nm, tt, ee, lp in segs:
        a = aucs[nm].set_index("time")["auc"]
        row = {"数据集": nm, "n": len(tt), "事件数": int(ee.sum()),
               "C-index": round(float(cis[nm]["c_index"]), digits)}
        for x in rt:
            row[f"AUC@{x:g}"] = round(float(a.get(x, np.nan)), digits) if x in a.index else "—"
        auc_rows.append(row)
    res.add_table("roc_auc", pd.DataFrame(auc_rows))
    roc_pts = []
    for nm in rocs:
        for x, tab in rocs[nm].items():
            t2 = tab.copy()
            t2.insert(0, "时间", x)
            t2.insert(0, "数据集", nm)
            roc_pts.append(t2)
    if roc_pts:
        res.add_table("roc_points", pd.concat(roc_pts, ignore_index=True).round(4),
                      save=False)


    res.add_table("time_auc", pd.concat(
        [aucs[nm].assign(数据集=nm) for nm, _, _, _ in segs], ignore_index=True).round(4))
    for nm in (_TRAIN, _TEST, _VALID):
        if nm not in cals:
            continue
        key = {"训练集": "calibration_train", "测试集": "calibration_test",
               "验证集": "calibration_valid"}[nm]
        res.add_table(key, cals[nm].tables["calibration"].round(4))
        dkey = {"训练集": "dca_train", "测试集": "dca_test", "验证集": "dca_valid"}[nm]
        res.add_table(dkey, dcas[nm].round(4))

    tag = {"训练集": "train", "测试集": "test", "验证集": "valid"}
    for nm in (_TRAIN, _TEST, _VALID):
        if nm in cis:
            res.add_metric(f"c_index_{tag[nm]}", round(float(cis[nm]["c_index"]), 3))
            res.add_metric(f"c_index_ci_{tag[nm]}",
                           [round(cis[nm].get("ci_low", float("nan")), 3),
                            round(cis[nm].get("ci_high", float("nan")), 3)])

    # 高低危分层（切点取训练集风险中位数，其余段沿用）
    cut = float(np.median(segs[0][3]))
    groups = {nm: np.where(lp > cut, "高危", "低危") for nm, _, _, lp in segs}
    km_rows = []
    from .survival import km_curve

    for nm, tt, ee, lp in segs:
        for g in ("低危", "高危"):
            m = groups[nm] == g
            if m.sum() < 5:
                continue
            cv = km_curve(tt[m], ee[m])
            at_h = float(cv[cv["time"] <= horizon]["surv"].iloc[-1])
            km_rows.append({"数据集": nm, "风险组": g, "n": int(m.sum()),
                            "事件数": int(ee[m].sum()),
                            f"{horizon:g} 时点生存率": round(at_h, digits)})
    if km_rows:
        res.add_table("km_by_risk", pd.DataFrame(km_rows))

    if plot:
        plt = style()
        colors = {_TRAIN: "#2f54eb", _TEST: "#fa8c16", _VALID: "#eb2f96"}
        colors.update(roc_colors or {})

        # ROC：每集一张（多时点）+ 每个时点一张三集叠加，对应界面三个结果页签
        cmap = plt.get_cmap("viridis")
        for nm, _, _, _ in segs:
            fig, ax = plt.subplots()
            for i, x in enumerate(rt):
                tab = rocs[nm][x]
                ax.plot(tab["fpr"], tab["tpr"], lw=1.6,
                        color=cmap(i / max(len(rt) - 1, 1)), label=f"{x:g}")
            ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
            ax.set_xlabel("1 - 特异度")
            ax.set_ylabel("敏感度")
            ax.set_title(f"时间依赖 ROC（{nm}）")
            ax.legend(frameon=False, title="时点", fontsize=8)
            res.add_figure(fig, {"训练集": "roc_train", "测试集": "roc_test",
                                 "验证集": "roc_valid"}[nm])
            plt.close(fig)

        for x in rt:
            fig, ax = plt.subplots()
            for nm, _, _, _ in segs:
                tab = rocs[nm][x]
                ax.plot(tab["fpr"], tab["tpr"], color=colors.get(nm), lw=1.8, label=nm)
            ax.plot([0, 1], [0, 1], "--", color="grey", lw=1)
            ax.set_xlabel("1 - 特异度")
            ax.set_ylabel("敏感度")
            ax.set_title(f"ROC 曲线叠加（t={x:g}）")
            ax.legend(frameon=False, loc="lower right")
            res.add_figure(fig, f"roc_overlay_t{x:g}")
            plt.close(fig)

        fig, ax = plt.subplots()
        for nm, _, _, _ in segs:
            a = aucs[nm]
            ax.plot(a["time"], a["auc"], "o-", color=colors[nm], label=nm)
        ax.set_ylim(0.4, 1.0)
        ax.axhline(0.5, color="grey", ls="--", lw=1)
        ax.set_xlabel("随访时间")
        ax.set_ylabel("时间依赖 AUC")
        ax.set_title("时间依赖 AUC")
        ax.legend(frameon=False)
        res.add_figure(fig, "time_auc_train_valid")
        plt.close(fig)

        fig, axes = plt.subplots(1, len(segs), figsize=(4.6 * len(segs), 4.2), squeeze=False)
        for j, (nm, _, _, _) in enumerate(segs):
            ax = axes[0][j]
            ct = cals[nm].tables["calibration"]
            for tval, sub in ct.groupby("time"):
                ax.plot(sub["预测生存率"], sub["KM实际生存率"], "o-", label=f"{tval:g}")
            lo = float(min(ct["预测生存率"].min(), ct["KM实际生存率"].min()))
            hi = float(max(ct["预测生存率"].max(), ct["KM实际生存率"].max()))
            pad = max(0.03 * (hi - lo), 0.02)
            ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], "--", color="grey", lw=1)
            # 两轴必须等范围、等比例：否则"理想校准"那条 45° 线在两个尺度下会变斜，
            # 明明校准良好的点在图上看着系统性偏离（实测 x 0.1–0.9 / y 0.15–0.9 就有这效果）
            ax.set_xlim(lo - pad, hi + pad)
            ax.set_ylim(lo - pad, hi + pad)
            ax.set_aspect("equal", adjustable="box")
            ax.set_xlabel("预测生存率")
            ax.set_ylabel("KM 实际生存率")
            ax.set_title(f"校准曲线（{nm}）")
            ax.legend(frameon=False, title="时点", fontsize=8)
        fig.tight_layout()
        res.add_figure(fig, "calibration_train_valid")
        plt.close(fig)

        fig, ax = plt.subplots()
        for nm, _, _, _ in segs:
            d = dcas[nm]
            ax.plot(d["threshold"], d["net_benefit"], color=colors[nm], label=nm)
        d0 = dcas[_TRAIN]
        ax.plot(d0["threshold"], d0["net_benefit_all"], "--", color="grey", label="全部干预")
        ax.axhline(0, color="black", lw=0.8, label="不干预")
        ax.set_xlabel("阈值概率")
        ax.set_ylabel("净获益")
        ax.set_title(f"决策曲线（{horizon:g} 时点）")
        ax.legend(frameon=False)
        res.add_figure(fig, "dca_train_valid")
        plt.close(fig)

        fig, axes = plt.subplots(1, len(segs), figsize=(4.6 * len(segs), 4.2), squeeze=False)
        for j, (nm, tt, ee, lp) in enumerate(segs):
            ax = axes[0][j]
            for g, color in (("低危", "#2f54eb"), ("高危", "#eb2f96")):
                m = groups[nm] == g
                if m.sum() < 5:
                    continue
                cv = km_curve(tt[m], ee[m])
                ax.step(cv["time"], cv["surv"], where="post", color=color,
                        label=f"{g}（n={int(m.sum())}）")
            ax.set_ylim(0, 1.02)
            ax.set_xlabel("随访时间")
            ax.set_ylabel("生存率")
            ax.set_title(f"风险分层 KM（{nm}）")
            ax.legend(frameon=False)
        fig.tight_layout()
        res.add_figure(fig, "km_risk_groups")
        plt.close(fig)

    # ---- SHAP（界面「SHAP」页签）----
    if shap:
        from .explain_model import shap_linear, shap_summary

        sh = shap_linear(np.asarray(fit["beta"], float), Xtr[:, 1:], names[1:], refs)
        sub = shap_summary(sh, top=int(min(10, Xtr.shape[1] - 1)), plot=plot,
                           run=res.run, unit="log HR")
        _absorb(res, sub, prefix="")
        res.add_text(
            "SHAP 基于训练集线性预测值（log HR）计算：某样本各变量贡献之和加基线值，"
            "等于该样本的 log HR，取指数即相对基线的风险比。"
        )

    for w in tw:
        res.warn(w)
    nums = "，".join(f"{nm} {cis[nm]['c_index']:.3f}" for nm, _, _, _ in segs)
    res.add_text(f"C-index：{nums}。时间依赖 AUC 取 {', '.join(f'{x:g}' for x in keep)}。")
    if not order["ok"]:
        for msg in order["issues"]:
            res.warn(msg)
        res.add_text(
            "⚠ 测试集 C-index 高于训练集，本次结果不作为最终模型性能报告；"
            "请先调参（增加变量/减弱正则/加迭代）或重新划分，再跑一次。"
        )
    else:
        for msg in order["issues"]:
            res.add_text(msg)
        if _TEST in cis:
            res.add_text("C-index 顺序正常（训练 ≥ 测试），测试集可用于调参，验证集留作最终报告。")
    res.add_text(
        "验证集的预测生存率由训练集基线累积风险换算，未在验证集上重新校准；"
        "外部使用前还应做 calibration-in-the-large 与斜率校正。"
    )
    n_va = int(len(segs[-1][1]))
    if n_va < 50:
        res.warn(f"验证集仅 {n_va} 例，C-index 的 95%CI 较宽，结论宜谨慎")
    if float(cis[_VALID]["c_index"]) < 0.6:
        res.warn(f"验证集 C-index={cis[_VALID]['c_index']:.3f}，区分度不足，不宜直接临床使用")
    res.save()
    return res


def cox_prediction_flow(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    ratio: float = 0.7,
    test_ratio: float = 0.0,
    seed: int = 1234,
    strata: str | list[str] | None = None,
    split_col: str | None = None,
    p_enter: float | None = 0.1,
    stepwise: str = "none",
    categorical: list[str] | None = None,
    times: tuple[float, ...] | None = (12.0, 36.0, 60.0),
    n_boot: int = 200,
    digits: int = 3,
    export: str | tuple[str, ...] | None = None,
    run: RunContext | None = None,
) -> Result:
    """Cox 预测模型五步一次跑完（对应「Cox回归法预测模型」五个页签）。

    与 logistic 版的差别：结局是 (time, event)，核心指标换成 C-index 与时间依赖 AUC，
    变量筛选走 Cox 单因素；拆分时建议按事件分层，保证两集事件数相近。
    """
    require_columns(df, list(dict.fromkeys([time, event, *xs])), "Cox 预测模型全流程")
    # 表单里这一项默认留空（不该预填用户数据里不存在的列名），
    # 但下游要按列名取拆分结果，所以在这里统一成实际使用的列名
    split_col = (split_col or "").strip() or "split_value"
    res = Result.create(
        "Cox 预测模型全流程", run, n=int(len(df)), ratio=float(ratio),
        seed=int(seed), p_enter=p_enter, stepwise=stepwise,
    )

    step1 = split_dataset(
        df, ratio=ratio, seed=seed, strata=strata if strata is not None else [event],
        split_col=split_col, outcome=event, test_ratio=test_ratio, run=res.run,
    )
    _absorb(res, step1, prefix="1_")

    split_csv = res.run.dir / "data" / "dataset_all.csv"
    if split_csv.exists():
        data = pd.read_csv(split_csv, encoding="utf-8-sig")
    else:
        data = df.copy()
        data[split_col] = _random_split(
            df, ratio, seed, strata if strata is not None else [event]
        ).to_numpy()
    tr = data[data[split_col] == _TRAIN].copy()
    va = data[data[split_col] == _VALID].copy()
    te = data[data[split_col] == _TEST].copy()
    if len(tr) == 0 or len(va) == 0:
        raise ValueError("拆分结果为空的训练集或验证集，请检查 ratio")

    both = pd.concat([tr] + ([te] if len(te) else []) + [va], ignore_index=True)
    step2 = compare_sets(both, split_col=split_col, vars=[*xs, time], run=res.run)
    _absorb(res, step2, prefix="2_")

    from .uni import uni_multivar

    step3 = uni_multivar(
        tr, y=None, candidates=xs, family="cox", time=time, event=event,
        p_enter=p_enter, categorical=categorical, stepwise=stepwise,
        digits=digits, plot=False, run=res.run, name="训练集统计分析（Cox 单因素 → 多因素）",
    )
    _absorb(res, step3, prefix="3_")

    entered = [v for v in (step3.metrics.get("entered") or []) if v in xs]
    final_xs = entered or list(xs)
    if not entered:
        res.warn("筛选后没有变量入选，最终模型退回全部候选变量，请在方法学中说明")
    res.add_metric("final_terms", final_xs)

    step4 = fit_cox_prediction(
        tr, time=time, event=event, xs=final_xs, categorical=categorical,
        times=times, digits=digits, plot=True, run=res.run,
    )
    _absorb(res, step4, prefix="4_")

    step5 = validate_cox_prediction(
        tr, va, time=time, event=event, xs=final_xs,
        test=(te if len(te) else None), categorical=categorical,
        times=times, n_boot=n_boot, digits=digits, plot=True, run=res.run,
    )
    _absorb(res, step5, prefix="5_")

    res.add_metric("c_index_train", step5.metrics.get("c_index_train"))
    res.add_metric("c_index_valid", step5.metrics.get("c_index_valid"))
    res.add_metric("n_final_terms", len(final_xs))
    res.add_metric("auc_order_ok", step5.metrics.get("auc_order_ok"))
    if step5.metrics.get("auc_order_ok") is False:
        res.add_text(
            "本次三集 C-index 顺序异常（测试集高于训练集），已给出排查与调参建议；"
            "调整后请重跑，不要直接使用当前数字投稿。"
        )
    res.add_text(
        "五步均已完成。写论文的顺序：拆分（含种子、按事件分层）→ 两集基线（报 SMD）→ "
        "训练集 Cox 单因素/多因素 → 最终模型 HR 与列线图 → 两集 C-index、时间 AUC、校准、DCA。"
    )
    _export_pred(res, export)
    res.save()
    return res
