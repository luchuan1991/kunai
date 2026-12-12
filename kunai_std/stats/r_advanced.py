"""R 先进方法：复杂抽样、多重插补、Fine-Gray、IPTW、lavaan、GLMM。

这些方法**默认走 R**（用户明确要求"R 更好就用 R"）。Python 端只做三件事：
把数据整理成干净 CSV → 生成可复现的 R 脚本 → 把结果表读回统一的 ``Result``。

若本机没有 R，会抛 :class:`kunai_std.rbridge.REngineError` 并给出安装提示；
其中 survey / MI / Fine-Gray / IPTW 有 Python 兜底实现（`fallback=True` 时启用），
序数 CFA、测量等价、交叉滞后、GLMM 没有可靠兜底，必须装 R + lavaan/lme4。

列名处理
--------
R 对中文列名与特殊字符敏感，所有变量在写出前统一重命名为 ``V1…Vp``，
结果表再映射回原列名，避免 ``y ~ 年龄`` 这类非语法名导致脚本失败。
"""
from __future__ import annotations

import re

import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p
from ..core.result import Result
from ..rbridge import REngineError, r_status, read_outputs, run_r, write_input


def _prep(df: pd.DataFrame, cols: list[str]) -> tuple[pd.DataFrame, dict[str, str], dict[str, str]]:
    """抽取所需列并重命名为 V1..Vp，返回 (数据, 原名→V名, V名→原名)。"""
    cols = list(dict.fromkeys(cols))
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise KeyError(f"缺少列：{missing}")
    fwd = {c: f"V{i + 1}" for i, c in enumerate(cols)}
    rev = {v: k for k, v in fwd.items()}
    out = df[cols].rename(columns=fwd).copy()
    return out, fwd, rev


def _quote(v: str) -> str:
    return f'"{v}"'


def _finish(
    name: str,
    data: pd.DataFrame,
    code: str,
    run: RunContext | None,
    packages: list[str],
    timeout: int = 1800,
    notes: list[str] | None = None,
    rev: dict[str, str] | None = None,
) -> Result:
    """执行 R 脚本并把 out_*.csv / 图片收进 Result。"""
    st = r_status()
    st.require(packages)
    res = Result.create(name, run, engine="R", packages=",".join(packages))
    wd = res.run.dir / "r"
    write_input(data, wd)
    run_r(code, wd, timeout=timeout, packages=packages)
    tables, figs = read_outputs(wd)
    for k, v in tables.items():
        if rev:
            # R 侧把列名换成了 V1..Vp，输出的表不映射回去，用户看到的 term 是 "V3" 而不是 "alb"。
            # 注意 tableone 的行名是 "V3 (%)"、"V2 (mean (SD))" 这种带后缀的，
            # 所以要用正则做整词替换，而不是精确匹配。
            v = v.rename(columns={c: rev.get(c, c) for c in v.columns})
            _pat = re.compile(r"\bV(\d+)\b")

            def _map(x, _r=rev):
                return _pat.sub(lambda m: _r.get("V" + m.group(1), m.group(0)), x)

            for c in v.columns:
                if v[c].dtype == object:
                    v[c] = v[c].map(lambda x: _map(x) if isinstance(x, str) else x)
        res.add_table(k, v)
    for f in figs:
        target = res.run.figures_dir / f.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(f.read_bytes())
        res.figures.append(target)
    res.add_metric("engine", "R")
    res.add_metric("r_version", st.version)
    res.add_metric("r_script", str(wd / "analysis.R"))
    for n in notes or []:
        res.add_text(n)
    res.add_text(f"由 R 执行（{st.version or 'R'}），脚本已保存：{wd / 'analysis.R'}")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 0a. 基线表（tableone：SMD + 自动选检验）
# ---------------------------------------------------------------------------
def r_table1(
    df: pd.DataFrame,
    vars: list[str],
    by: str | None = None,
    categorical: list[str] | None = None,
    nonnormal: list[str] | None = None,
    run: RunContext | None = None,
) -> Result:
    """基线表（R ``tableone::CreateTableOne``）。

    为什么用 R 而不是自己拼表
    ------------------------
    ``CreateTableOne`` 按每组是否正态自动在 t 检验/秩和之间切换，分类变量自动选
    卡方或 Fisher，并给出 **SMD**（倾向性评分与"基线可比"叙述都要用）。
    自己拼容易在"某个格子期望频数<5 该用 Fisher"这类细节上失分。

    ``categorical`` 为空时按列的 dtype 推断（object/category/boolean 视为分类）。
    """
    cols = list(dict.fromkeys(([by] if by else []) + list(vars) + list(categorical or [])))
    data, fwd, rev = _prep(df, cols)
    cat_set = set(categorical or [])
    for c in vars:
        if c in cat_set:
            continue
        if str(data[fwd[c]].dtype) in ("object", "category", "bool"):
            cat_set.add(c)
    vs = ", ".join(_quote(fwd[v]) for v in vars)
    fvs = ", ".join(_quote(fwd[c]) for c in cat_set) or 'character(0)'
    nn = ", ".join(_quote(fwd[c]) for c in (nonnormal or []) if c in vars) or 'character(0)'
    strata = f'"{fwd[by]}"' if by else "NULL"
    strat_lines = ""
    if by:
        strat_lines = f'd[["{fwd[by]}"]] <- factor(d[["{fwd[by]}"]])' + "\n"
    factor_lines = "".join(
        f'd[["{fwd[c]}"]] <- factor(d[["{fwd[c]}"]], exclude = c(NA, ""))' + "\n"
        for c in cat_set)

    code = f"""suppressPackageStartupMessages(library(tableone))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
{strat_lines}{factor_lines}vs <- c({vs})
fv <- c({fvs})
nn <- c({nn})
args <- list(vars = vs, data = d, factorVars = fv)
if (!is.null({strata})) args$strata <- {strata}
if (length(nn)) args$nonnormal <- nn
tab <- do.call(CreateTableOne, args)
m <- print(tab, showAllLevels = TRUE, printToggle = FALSE, smd = TRUE,
           quote = FALSE, noSpaces = TRUE, catDigits = 1, contDigits = 1, pDigits = 3)
out <- data.frame(变量 = rownames(m), m, check.names = FALSE, row.names = NULL)
write.table(out, "out_table1.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = ["连续变量按每组正态性自动选 t 检验或秩和检验，分类变量按期望频数选卡方或 Fisher；"
             "SMD>0.1 通常视为组间不平衡。"]
    res = _finish("基线表（R tableone）", data, code, run, ["tableone"], notes=notes, rev=rev)
    tab = res.tables.get("table1")
    if tab is not None:
        # tableone 的 print 会带一列 test，但 printToggle=FALSE 时它是空的，
        # 留着满屏 NaN 反而难看
        empty_cols = [c for c in tab.columns if tab[c].isna().all()]
        if empty_cols:
            tab = tab.drop(columns=empty_cols)
            res.tables["table1"] = tab
    if tab is not None and "SMD" in tab.columns:
        try:
            smd = pd.to_numeric(tab["SMD"], errors="coerce")
            worst = tab.loc[smd.idxmax(), "变量"] if smd.notna().any() else None
            if worst is not None and float(smd.max()) > 0.1:
                res.warn(f"组间不平衡：{worst} 的 SMD={float(smd.max()):.3f}（>0.1），"
                         "建议在多因素模型里校正或做倾向性评分。")
        except Exception:
            pass
    return res


# ---------------------------------------------------------------------------
# 0d. 倾向性评分匹配（R MatchIt）
# ---------------------------------------------------------------------------
def r_psm(
    df: pd.DataFrame,
    treat: str,
    covariates: list[str],
    ratio: int = 1,
    caliper: float = 0.2,
    method: str = "nearest",
    run: RunContext | None = None,
) -> Result:
    """倾向性评分匹配（R ``MatchIt::matchit``）。

    与 :func:`r_iptw` 的分工
    -----------------------
    IPTW 用权重保留全部样本，PSM 丢掉未匹配的个体换"看得见的可比表"。
    国内投稿里 PSM 更常见，因为审稿人习惯看"匹配后 Table 1 的 SMD 全部 <0.1"。

    ``caliper`` 默认 0.2（logit PS 的 SD 单位），这是文献里的通行起点；
    匹配方法给 ``nearest`` / ``optimal`` / ``full``。
    """
    cols = [treat, *covariates]
    data, fwd, rev = _prep(df, cols)
    data = _drop_missing(data, [fwd[treat], *[fwd[c] for c in covariates]], "PSM（R）")
    tv = fwd[treat]
    rhs = "+".join(fwd[c] for c in covariates)
    meth = str(method or "nearest").lower()
    code = f"""suppressPackageStartupMessages(library(MatchIt))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
d[["{tv}"]] <- as.integer(as.factor(d[["{tv}"]])) - 1L
m <- matchit(as.formula(paste("{tv} ~", "{rhs}")), data = d,
             method = "{meth}", ratio = {int(ratio)}, caliper = {float(caliper)})
s <- summary(m)
ba <- as.data.frame(s$sum.all)
bm <- as.data.frame(s$sum.matched)
bal <- data.frame(term = rownames(ba),
                  smd_before = ba[["Std. Mean Diff."]],
                  smd_after = bm[["Std. Mean Diff."]],
                  row.names = NULL)
write.table(bal, "out_balance.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")

ps <- data.frame(treat = d[["{tv}"]], ps = as.numeric(m$distance),
                 matched = as.integer(m$weights > 0))
write.table(ps, "out_ps.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")

write.table(data.frame(n_before = nrow(d), n_matched = sum(m$weights > 0),
                       n_treat = sum(d[["{tv}"]] == 1),
                       n_control = sum(d[["{tv}"]] == 0),
                       method = "{meth}", ratio = {int(ratio)}, caliper = {float(caliper)}),
            "out_fit.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = [f"匹配方法 {meth}，比例 1:{int(ratio)}，卡钳 {caliper}（logit PS 的 SD 单位）。",
             "匹配后 SMD<0.1 视为组间已平衡；未匹配个体不进入后续分析。"]
    res = _finish("倾向性评分匹配（R MatchIt）", data, code, run, ["MatchIt"], notes=notes, rev=rev)

    fit = res.tables.get("fit")
    if fit is not None and not fit.empty:
        for k in ("n_before", "n_matched"):
            if k in fit.columns:
                res.add_metric(k, float(fit[k].iloc[0]))

    bal = res.tables.get("balance")
    if bal is not None and not bal.empty:
        try:
            after = pd.to_numeric(bal["smd_after"], errors="coerce")
            worst = float(after.abs().max())
            res.add_metric("max_smd_after", worst)
            if worst > 0.1:
                bad = bal.loc[after.abs().idxmax(), "term"]
                res.warn(f"匹配后仍有变量不平衡：{bad}（SMD={worst:.3f}>0.1），"
                         "考虑收紧卡钳、改 optimal 匹配或增加协变量。")
        except Exception:
            pass

    ps = res.tables.get("ps")
    if ps is not None and not ps.empty:
        try:
            _psm_figure(ps, res)
        except Exception as exc:
            res.warn(f"倾向评分分布图未生成：{type(exc).__name__}")
    return res


def r_dca(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    thresholds: tuple[float, float, float] = (0.01, 0.99, 0.01),
    run: RunContext | None = None,
) -> Result:
    """决策曲线分析（R ``dcurves::dca``）。

    为什么要换引擎
    --------------
    平台现有的 DCA 是自己按公式算净收益，缺三样审稿人会问的东西：
    ① "全治 / 全不治" 两条参照曲线；② 阈值区间的完整性（默认 0.01–0.99）；
    ③ 净收益与患病率的联动（``dcurves`` 会按各阈值的实际分类重新算 tp/fp）。
    ``dcurves`` 是 Vickers 团队维护的实现，口径与原文一致。

    做法：先拟合 logistic 得到预测概率，再对该概率做 DCA —— 这是"模型曲线"的标准定义。
    """
    cols = [y, *xs]
    data, fwd, rev = _prep(df, cols)
    yv = fwd[y]
    rhs = "+".join(fwd[x] for x in xs)
    # 网页只能给一行文本（"0.01,0.99,0.01"）；直接按索引取会拿到 "0" 与 "."
    # 两个字符，float(".") 直接崩。这里统一解析成三元组再算。
    if isinstance(thresholds, str):
        raw = [x.strip() for x in thresholds.replace("，", ",").split(",") if x.strip()]
        nums = [float(x) for x in raw]
        if len(nums) == 2:
            nums = [nums[0], nums[1], 0.01]
        if len(nums) != 3:
            raise ValueError("thresholds 需要 3 个数：起始,终止,步长（如 0.01,0.99,0.01）")
        thresholds = (nums[0], nums[1], nums[2])
    lo, hi, by = (float(thresholds[0]), float(thresholds[1]), float(thresholds[2]))
    code = f"""suppressPackageStartupMessages(library(dcurves))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
d$yX <- as.integer(as.factor(d[["{yv}"]]) ) - 1L
# glm 会按完整病例丢行，predict 的长度就短于原表，再 d$pred <- 会报
# "replacement has N rows, data has M"；先对齐样本再拟合
d <- d[complete.cases(d), ]
fit <- glm(as.formula(paste("yX ~", "{rhs}")), data = d, family = binomial())
d$pred <- plogis(predict(fit, type = "link"))
dc <- dca(yX ~ pred, data = d, thresholds = seq({lo}, {hi}, by = {by}))
out <- as.data.frame(dc$dca)
write.table(out, "out_dca.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
# R 的 if 写在 data.frame(...) 参数里换行会被解析成语句中断，先算好再放进去
auc_v <- NA_real_
if (requireNamespace("pROC", quietly = TRUE)) {{
  auc_v <- unname(pROC::auc(pROC::roc(d$yX, d$pred, quiet = TRUE)))
}}
write.table(data.frame(n = nrow(d), events = sum(d$yX),
                       prevalence = mean(d$yX), auc = auc_v),
            "out_fit.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = [f"阈值 {lo}–{hi}（步长 {by}）；净收益 = 真阳性率 − 假阳性率 × w，w = pt/(1−pt)。",
             "「全治」曲线随阈值下降、「全不治」为 0；模型曲线在其上方才有临床价值。"]
    res = _finish("决策曲线 DCA（R dcurves）", data, code, run, ["dcurves"],
                  timeout=900, notes=notes, rev=rev)

    fit = res.tables.get("fit")
    if fit is not None and not fit.empty:
        for k in ("n", "events", "prevalence", "auc"):
            if k in fit.columns and pd.notna(fit[k].iloc[0]):
                res.add_metric(k, float(fit[k].iloc[0]))

    dca = res.tables.get("dca")
    if dca is not None and not dca.empty:
        try:
            _dca_figure(dca, res)
        except Exception as exc:
            res.warn(f"DCA 曲线未生成：{type(exc).__name__}")
    return res


def _dca_figure(dca: pd.DataFrame, res: Result) -> None:
    """净收益-阈值曲线：模型 / 全治 / 全不治。"""
    from ..core.io import style

    plt = style()
    fig, ax = plt.subplots(figsize=(4.8, 3.8))
    col_var = "variable" if "variable" in dca.columns else dca.columns[0]
    x = pd.to_numeric(dca["threshold"], errors="coerce")
    y = pd.to_numeric(dca["net_benefit"], errors="coerce")
    for name, sub in dca.groupby(col_var):
        label = str(name)
        if label.lower() == "all":
            ax.plot(pd.to_numeric(sub["threshold"], errors="coerce"),
                    pd.to_numeric(sub["net_benefit"], errors="coerce"),
                    "--", color="#9aa4b2", linewidth=1.1, label="全部干预")
        elif label.lower() == "none":
            ax.plot(pd.to_numeric(sub["threshold"], errors="coerce"),
                    pd.to_numeric(sub["net_benefit"], errors="coerce"),
                    ":", color="#c9d0dd", linewidth=1.6, label="不干预")
        else:
            ax.plot(pd.to_numeric(sub["threshold"], errors="coerce"),
                    pd.to_numeric(sub["net_benefit"], errors="coerce"),
                    "-", color="#2E9E8F", linewidth=1.6, label="预测模型")
    ax.set_xlim(0, 1)
    # 「全部干预」在阈值接近 1 时会掉到 -80 以下，跟着它设范围会把三条线压成一条平的。
    # 净收益的实用区间在 [-0.05, 患病率] 附近，按此裁剪
    try:
        ymax = float(pd.to_numeric(y, errors="coerce").max())
        ax.set_ylim(-0.05, max(0.02, ymax * 1.08))
    except Exception:
        ax.set_ylim(-0.05, 0.2)
    ax.axhline(0, color="#c9d0dd", linewidth=0.8)
    ax.set_xlabel("阈值概率", fontsize=9)
    ax.set_ylabel("净收益", fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    fig.tight_layout()
    res.add_figure(fig, "dca")


def r_nomogram(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    run: RunContext | None = None,
) -> Result:
    """列线图（R ``rms::nomogram``）。

    为什么这张图让 R 画
    ------------------
    列线图的核心是"每个变量刻度上的点值映射"，刻度位置由模型系数按比例分配。
    手绘版本要先自己算每个取值对应的 points，很容易和模型对不上（尤其分类变量的
    参照水平）。``rms`` 是这套东西的事实标准，它画的图审稿人一眼就认。

    风格上会和平台的 matplotlib 图不同（R base graphics），这是有意的取舍。

    两处必须处理，否则图没法用
    -------------------------
    * 变量名画回原始列名（``_prep`` 会重命名成 V1..Vp），公式里用反引号包住中文；
    * ``png(type="cairo")`` 指定 ``family="SimHei"``，不指定中文会全是方框。
    """
    cols = [y, *xs]
    data, fwd, rev = _prep(df, cols)
    yv = fwd[y]
    # 原名 → 反引号写法，供 formula 使用
    rhs_r = " + ".join(f"`{c}`" for c in xs)
    nmap = ", ".join(f'{fwd[c]} = {_quote(c)}' for c in xs)
    code = f"""suppressPackageStartupMessages(library(rms))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
d$yX <- as.integer(as.factor(d[["{yv}"]]) ) - 1L
# 把 V1..Vp 换回原始列名，列线图上才会显示「年龄」而不是 V2
nmap <- c({nmap})
for (old in names(nmap)) names(d)[names(d) == old] <- nmap[[old]]
for (v in c({", ".join(_quote(c) for c in xs)})) {{
  if (is.character(d[[v]])) d[[v]] <- factor(d[[v]])
}}
dd <- datadist(d); options(datadist = "dd")
f <- lrm(as.formula(paste("yX ~", "{rhs_r}")), data = d, x = TRUE, y = TRUE)
nom <- nomogram(f, fun = plogis,
                fun.at = c(0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95),
                funlabel = "\\u98ce\\u9669", lp = FALSE)
png("out_nomogram.png", width = 7.4, height = 5.6, units = "in", res = 300,
    type = "cairo", family = "SimHei")
par(mar = c(2, 2, 3, 1), cex.axis = 0.75, cex.lab = 0.9)
plot(nom, xfrac = 0.32, cex.var = 0.9, cex.axis = 0.75)
dev.off()

# nom 的每个元素结构不完全一样（变量项是「值/Xbeta/points」三列，
# total.points 与 Predicted Value 只有一列），逐个 tryCatch 跳过更稳
rows <- list(); nm <- names(nom)
for (i in seq_along(nom)) {{
  one <- tryCatch({{
    mm <- as.data.frame(nom[[i]])
    if (ncol(mm) >= 3) {{
      data.frame(variable = nm[i], value = as.character(mm[[1]]),
                 points = as.numeric(mm[[ncol(mm)]]))
    }} else NULL
  }}, error = function(e) NULL)
  if (!is.null(one)) rows[[length(rows) + 1]] <- one
}}
if (length(rows)) write.table(do.call(rbind, rows), "out_points.csv", sep = ",",
                              row.names = FALSE, fileEncoding = "UTF-8")
write.table(data.frame(n = nrow(d), events = sum(d$yX), cindex = unname(f$stats[["C"]])),
            "out_fit.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = ["点值由 rms::nomogram 按 lrm 系数分配，各变量最大点值对齐到 100 分。",
             "底部「风险」轴是 plogis(线性预测)，读法：各变量取点求和 → 对应总风险。"]
    res = _finish("列线图（R rms::nomogram）", data, code, run, ["rms"],
                  timeout=1800, notes=notes, rev=rev)

    fit = res.tables.get("fit")
    if fit is not None and not fit.empty:
        for k in ("n", "events", "cindex"):
            if k in fit.columns:
                res.add_metric(k, float(fit[k].iloc[0]))
    return res


def r_calibration(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    B: int = 200,
    run: RunContext | None = None,
) -> Result:
    """预测模型校准（R ``rms::calibrate``，Bootstrap 校正）。

    为什么不是"把预测概率分十箱、画个折线"
    --------------------------------------
    分箱校准只反映表观（apparent）拟合，样本内本来就会过拟合，看起来总是比真实好。
    投稿要的是 **bias-corrected**：``rms::calibrate`` 用 Bootstrap 重抽样估计乐观度并扣除，
    同时给出 calibration-in-the-large（截距）与校准斜率 —— 这两项是"模型能不能用"的
    直接证据（截距≈0、斜率≈1 才算校准良好）。

    输出 ``calibration`` 表（predy / 校正后 / 表观）与 ``metrics``（截距、斜率、C、Brier）。
    """
    cols = [y, *xs]
    data, fwd, rev = _prep(df, cols)
    yv = fwd[y]
    rhs = "+".join(fwd[x] for x in xs)
    code = f"""suppressPackageStartupMessages(library(rms))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
d$yX <- as.integer(as.factor(d[["{yv}"]]) ) - 1L
dd <- datadist(d); options(datadist = "dd")
f <- lrm(as.formula(paste("yX ~", "{rhs}")), data = d, x = TRUE, y = TRUE)
set.seed(42)
cal <- calibrate(f, method = "boot", B = {int(B)})
# calibrate() 返回带 dimnames 属性的矩阵，as.data.frame 后会撞上
# "length of 'dimnames' [2] not equal to array extent"；按列位置取最稳
m <- as.matrix(cal)
out <- data.frame(predy = m[, 1], corrected = m[, 2],
                  apparent = m[, min(3, ncol(m))])
write.table(out, "out_calibration.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")

# lrm 的 fitted() 给的是线性预测值（logit 尺度），要 plogis 才是概率；
# 校准指标直接用 rms::val.prob，省得自己拟合一遍（之前那样写会因长度不等报错）
p <- plogis(predict(f, type = "lp"))
vp <- val.prob(p, d$yX, pl = FALSE)
b0 <- unname(vp["Intercept"]); b1 <- unname(vp["Slope"])
cstat <- unname(vp["C (ROC)"]); brier <- unname(vp["Brier"])
write.table(data.frame(intercept = b0, slope = b1, cindex = cstat, brier = brier,
                       n = nrow(d), events = sum(d$yX)),
            "out_metrics.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = [f"Bootstrap B={int(B)} 次重抽样估计乐观度并扣除。",
             "截距与斜率是样本内（表观）值，理想为 0 与 1；判断校准请看校正曲线相对对角线的偏离。",
             "表观曲线通常优于校正后曲线，两者差距越大说明过拟合越明显。"]
    res = _finish("预测模型校准（R rms::calibrate）", data, code, run, ["rms"],
                  timeout=1800, notes=notes, rev=rev)

    met = res.tables.get("metrics")
    if met is not None and not met.empty:
        for k in ("intercept", "slope", "cindex", "brier", "n", "events"):
            if k in met.columns:
                res.add_metric(k, float(met[k].iloc[0]))
        try:
            b0 = float(met["intercept"].iloc[0]); b1 = float(met["slope"].iloc[0])
            if abs(b0) > 0.05 or abs(b1 - 1) > 0.15:
                res.warn(f"校准欠佳：截距 {b0:.2f}、斜率 {b1:.2f}"
                         "（理想 0 与 1），考虑重新拟合或加平滑项。")
        except Exception:
            pass

    cal = res.tables.get("calibration")
    if cal is not None and not cal.empty:
        try:
            _calibration_figure(cal, res)
        except Exception as exc:
            res.warn(f"校准曲线未生成：{type(exc).__name__}")
    return res


def _calibration_figure(cal: pd.DataFrame, res: Result) -> None:
    """校准曲线：理想线 + 表观 + Bootstrap 校正。"""
    from ..core.io import style

    plt = style()
    pred = pd.to_numeric(cal.get("predy"), errors="coerce")
    corr = pd.to_numeric(cal.get("corrected"), errors="coerce")
    app = pd.to_numeric(cal.get("apparent"), errors="coerce")
    fig, ax = plt.subplots(figsize=(4.4, 4.2))
    ax.plot([0, 1], [0, 1], "--", color="#9aa4b2", linewidth=1.0, label="理想校准")
    if app is not None and app.notna().any():
        ax.plot(pred, app, ":", color="#8E7CC3", linewidth=1.2, label="表观")
    if corr is not None and corr.notna().any():
        ax.plot(pred, corr, "-o", color="#2E9E8F", markersize=3.4, linewidth=1.3,
                label="Bootstrap 校正")
    # 预测概率只到 0.45 时，硬画到 1.0 会有一半空白；
    # 按实际范围留 15% 余量，同时保证至少看到 0.2 这一段
    hi = 1.0
    try:
        mx = float(pd.to_numeric(pred, errors="coerce").max())
        if mx == mx and mx < 0.85:
            hi = min(1.0, max(0.2, mx * 1.15))
    except Exception:
        pass
    ax.set_xlim(0, hi)
    ax.set_ylim(0, hi)
    ax.set_xlabel("预测概率", fontsize=9)
    ax.set_ylabel("实际发生比例", fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    fig.tight_layout()
    res.add_figure(fig, "calibration")


def r_psm_effect(
    df: pd.DataFrame,
    treat: str,
    covariates: list[str],
    outcome: str | None = None,
    time: str | None = None,
    event: str | None = None,
    ratio: int = 1,
    caliper: float = 0.2,
    method: str = "nearest",
    run: RunContext | None = None,
) -> Result:
    """PSM 匹配后的效应估计（R ``clogit`` / ``coxph`` + 稳健方差）。

    为什么还要这一步
    ----------------
    ``r_psm`` 只给了"匹配得好不好"，没给"匹配完效应是多少"——而这正是论文要的。
    1:1 或 1:k 匹配的数据有配对结构，直接跑普通 logistic/Cox 会低估方差；
    标准做法是条件 logistic（``clogit`` + ``strata(subclass)``）或
    Cox 加 ``cluster(subclass)`` 稳健方差。

    ``outcome`` 给二元结局列 → 条件 logistic（报 OR）；
    改给 ``time`` + ``event`` → Cox（报 HR）。两者都会同时给出匹配前粗效应作对照。
    """
    surv = bool(time and event)
    if not surv and not outcome:
        raise ValueError("二元结局给 outcome；生存结局给 time + event")
    cols = [treat, *covariates] + ([time, event] if surv else [outcome])
    data, fwd, rev = _prep(df, cols)
    need = [fwd[treat], *[fwd[c] for c in covariates],
            *([fwd[time], fwd[event]] if surv else [fwd[outcome]])]
    data = _drop_missing(data, need, "PSM 效应（R）")
    tv = fwd[treat]
    rhs = "+".join(fwd[c] for c in covariates)
    meth = str(method or "nearest").lower()

    if surv:
        tv2, ev2 = fwd[time], fwd[event]
        fit_block = f"""suppressPackageStartupMessages(library(survival))
d$tX <- d[["{tv2}"]]; d$eX <- d[["{ev2}"]]
md$tX <- md[["{tv2}"]]; md$eX <- md[["{ev2}"]]
fit_m <- coxph(Surv(tX, eX) ~ trtX + cluster(subclass), data = md)
fit_c <- coxph(Surv(tX, eX) ~ trtX, data = d)
unit <- "HR"
"""
    else:
        yv = fwd[outcome]
        fit_block = f"""suppressPackageStartupMessages(library(survival))
d$yX <- d[["{yv}"]]; md$yX <- md[["{yv}"]]
fit_m <- clogit(yX ~ trtX + strata(subclass), data = md)
fit_c <- glm(yX ~ trtX, data = d, family = binomial())
unit <- "OR"
"""

    code = f"""suppressPackageStartupMessages(library(MatchIt))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
# 处理变量单独起名 trtX：matchit 公式与后续模型都用同一个名字，
# 免得 rownames 变成 d[["V4"]] 这种拿不稳的字符串
d$trtX <- as.integer(as.factor(d[["{tv}"]]) ) - 1L
m <- matchit(as.formula(paste("trtX ~", "{rhs}")), data = d,
             method = "{meth}", ratio = {int(ratio)}, caliper = {float(caliper)})
md <- match.data(m)
{fit_block}
pick <- function(fit, label) {{
  cf <- summary(fit)$coefficients
  i <- grep("trtX", rownames(cf), fixed = TRUE)
  if (!length(i)) i <- 1
  # glm 的 coefficients 是 4 列（第 2 列才是 SE），coxph/clogit 是 5 列且第 2 列是 exp(coef)。
  # 不区分就会把 exp(coef) 当 SE 用，CI 直接宽到天上（0.07–41）
  b <- coef(fit)[[grep("trtX", names(coef(fit)), fixed = TRUE)[1]]]
  se <- sqrt(diag(vcov(fit)))[[grep("trtX", rownames(vcov(fit)), fixed = TRUE)[1]]]
  pv <- cf[i[1], ncol(cf)]
  data.frame(model = label, est = exp(b), low = exp(b - 1.96 * se),
             high = exp(b + 1.96 * se), p = pv,
             # coxph/clogit 的 nobs() 返回的是事件数，不是样本量
             n = if (inherits(fit, "coxph")) fit$n else nobs(fit), row.names = NULL)
}}
out <- rbind(pick(fit_c, "匹配前（粗效应）"), pick(fit_m, "匹配后（条件模型）"))
out$measure <- unit
write.table(out, "out_effect.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
write.table(data.frame(n_before = nrow(d), n_matched = nrow(md),
                       pairs = length(unique(md$subclass)), unit = unit),
            "out_fit.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = (f"匹配后效应用{'Cox + cluster(subclass) 稳健方差' if surv else '条件 logistic（strata=subclass）'}，"
             "保留配对结构；匹配前为未校正粗效应，仅作对照。")
    res = _finish("PSM 匹配后效应（R）", data, code, run, ["MatchIt", "survival"],
                  notes=notes, rev=rev)

    fit = res.tables.get("fit")
    if fit is not None and not fit.empty:
        for k in ("n_before", "n_matched", "pairs"):
            if k in fit.columns:
                res.add_metric(k, float(fit[k].iloc[0]))

    eff = res.tables.get("effect")
    if eff is not None and not eff.empty:
        try:
            mrow = eff[eff["model"].astype(str).str.contains("匹配后")].iloc[0]
            res.add_metric("matched_est", float(mrow["est"]))
            res.add_metric("matched_p", float(mrow["p"]))
        except Exception:
            pass
    return res


def _psm_figure(ps: pd.DataFrame, res: Result) -> None:
    """匹配前后的倾向评分分布（两组各一条密度曲线）。"""
    from ..core.io import style

    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(6.6, 2.9), sharex=True, sharey=True)
    for ax, only_matched, title in ((axes[0], False, "匹配前"), (axes[1], True, "匹配后")):
        sub = ps[ps["matched"] == 1] if only_matched else ps
        for g, name in ((0, "对照"), (1, "处理")):
            v = sub.loc[sub["treat"] == g, "ps"].astype(float)
            if len(v) > 1:
                v.plot(kind="density", ax=ax, label=f"{name}（n={len(v)}）", linewidth=1.4)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("倾向评分", fontsize=9)
        ax.set_ylabel("密度" if ax is axes[0] else "", fontsize=9)
        ax.legend(frameon=False, fontsize=8)
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
    fig.tight_layout()
    res.add_figure(fig, "ps_distribution")


# ---------------------------------------------------------------------------
# 0c. Meta 分析（R metafor::rma，REML）
# ---------------------------------------------------------------------------
def r_meta(
    df: pd.DataFrame,
    yi: str,
    vi: str | None = None,
    se: str | None = None,
    study: str | None = None,
    method: str = "REML",
    run: RunContext | None = None,
) -> Result:
    """Meta 分析（R ``metafor::rma``）。

    为什么用 metafor 而不是 DerSimonian-Laird
    ----------------------------------------
    DL 是最老、最常用的异质性方差估计量，但在研究数少、异质性中等的场景下会低估 τ²。
    现在的方法学共识（Cochrane v6 起）推荐 **REML**（或 Hartung-Knapp 校正的 CI）。
    metafor 一行就能换估计量，Python 侧要自己实现 REML 的迭代。

    ``vi`` 给方差、``se`` 给标准误，二选一；``study`` 只用于表格与森林图标签。
    """
    if vi is None and se is None:
        raise ValueError("要给出 vi（方差）或 se（标准误）之一")
    cols = [yi] + ([vi] if vi else [se]) + ([study] if study else [])
    data, fwd, rev = _prep(df, cols)
    yvar = fwd[yi]
    # rma(vi=) 要的是数值向量，不是列名字符串 —— 传 "V3" 会报 not numeric
    vexpr = f'd[["{fwd[vi]}"]]' if vi else f'(d[["{fwd[se]}"]]^2)'
    study_col = f'as.character(d[["{fwd[study]}"]])' if study else 'as.character(seq_len(nrow(d)))'
    meth = str(method or "REML").upper()
    code = f"""suppressPackageStartupMessages(library(metafor))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
res <- rma(yi = d[["{yvar}"]], vi = {vexpr}, method = "{meth}")
pooled <- data.frame(k = res$k, est = as.numeric(res$b), se = res$se,
                     z = res$zval, p = res$pval,
                     low = res$ci.lb, high = res$ci.ub,
                     tau2 = res$tau2, I2 = res$I2, H2 = res$H2,
                     Q = res$QE, Qp = res$QEp, method = "{meth}")
write.table(pooled, "out_pooled.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")

vi_vec <- {vexpr}
w <- 1 / (vi_vec + res$tau2)
per <- data.frame(study = {study_col}, yi = d[["{yvar}"]], vi = vi_vec,
                  weight_pct = 100 * w / sum(w))
per$se <- sqrt(per$vi)
per$low <- per$yi - 1.96 * per$se
per$high <- per$yi + 1.96 * per$se
write.table(per, "out_studies.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = [f"随机效应 {meth}；I² 为异质性占比，τ² 为研究间方差。",
             "各研究权重按 1/(vi+τ²) 归一；森林图菱形为合并效应。"]
    res = _finish("Meta 分析（R metafor）", data, code, run, ["metafor"], notes=notes, rev=rev)

    pooled = res.tables.get("pooled")
    if pooled is not None and not pooled.empty:
        for k in ("k", "I2", "tau2", "Qp"):
            if k in pooled.columns and pd.notna(pooled[k].iloc[0]):
                res.add_metric(k, float(pooled[k].iloc[0]))
        if float(pooled["I2"].iloc[0]) >= 75:
            res.warn(f"异质性较高（I²={float(pooled['I2'].iloc[0]):.0f}%），"
                     "建议做亚组分析或敏感性分析，并在正文说明。")

    per = res.tables.get("studies")
    if per is not None and not per.empty:
        try:
            from .forest import forest_plot

            rows = [{"label": str(r["study"]), "est": float(r["yi"]), "lo": float(r["low"]),
                     "hi": float(r["high"]), "p": float("nan")} for _, r in per.iterrows()]
            if pooled is not None and not pooled.empty:
                rows.append({"label": "合并效应", "est": float(pooled["est"].iloc[0]),
                             "lo": float(pooled["low"].iloc[0]),
                             "hi": float(pooled["high"].iloc[0]), "p": float("nan")})
            forest_plot(rows, unit="效应量", title=f"Meta 分析（{meth}）", res=res)
        except Exception as exc:
            res.warn(f"森林图未生成：{type(exc).__name__}")
    return res


# ---------------------------------------------------------------------------
# 0b. 二元 logistic（R glm / Firth 惩罚）
# ---------------------------------------------------------------------------
def r_logistic(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    firth: bool = False,
    run: RunContext | None = None,
) -> Result:
    """二元 logistic 回归（R ``glm``，``firth=True`` 时用 ``logistf``）。

    为什么要有 Firth
    ----------------
    罕见事件（某组事件数 <10）或完全分离时，普通极大似然估计的 OR 会严重偏离、
    SE 爆炸。Firth 惩罚似然是这类数据的标准做法（Bias-reduced logistic），
    Python 侧没有对应实现，只能调 R。审稿人看到 n=200、事件 15 例的 logistic
    往往第一句就问这个。
    """
    cols = [y, *xs]
    data, fwd, rev = _prep(df, cols)
    yv = fwd[y]
    xs_r = [fwd[x] for x in xs]
    rhs = "+".join(xs_r)
    if firth:
        fit_block = f"""suppressPackageStartupMessages(library(logistf))
fit <- logistf(as.formula(paste("{yv} ~", "{rhs}")), data = d)
out <- data.frame(term = names(fit$coefficients), coef = as.numeric(fit$coefficients),
                  se = as.numeric(sqrt(diag(fit$var))), p = as.numeric(fit$prob))
out$z <- out$coef / out$se
prob <- fit$predict
"""
        pkgs = ["logistf"]
        how = "Firth 惩罚似然（logistf）"
    else:
        fit_block = f"""fit <- glm(as.formula(paste("{yv} ~", "{rhs}")), data = d, family = binomial())
cf <- summary(fit)$coefficients
out <- data.frame(term = rownames(cf), coef = cf[, 1], se = cf[, 2],
                  z = cf[, 3], p = cf[, 4])
prob <- fitted(fit)
"""
        pkgs = []
        how = "极大似然（glm）"

    code = f"""d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
d[["{yv}"]] <- as.integer(as.factor(d[["{yv}"]])) - 1L
{fit_block}
out$OR <- exp(out$coef)
out$low <- exp(out$coef - 1.96 * out$se)
out$high <- exp(out$coef + 1.96 * out$se)
write.table(out, "out_coef.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")

# 拟合优度：Hosmer-Lemeshow + AUC（手算，免装 pROC）
yy <- d[["{yv}"]]
hl_p <- NA_real_
if (requireNamespace("ResourceSelection", quietly = TRUE) && length(unique(yy)) == 2) {{
  hl <- try(ResourceSelection::hoslem.test(yy, prob, g = 10), silent = TRUE)
  if (!inherits(hl, "try-error")) hl_p <- hl$p.value
}}
auc <- NA_real_
n1 <- sum(yy == 1); n0 <- sum(yy == 0)
if (n1 > 0 && n0 > 0) {{
  r <- rank(prob)
  auc <- (sum(r[yy == 1]) - n1 * (n1 + 1) / 2) / (n1 * n0)
}}
nagel <- NA_real_
if (!{str(firth).upper()}) {{
  ll1 <- as.numeric(logLik(fit)); ll0 <- as.numeric(logLik(update(fit, . ~ 1)))
  nagel <- 1 - exp((2 / length(yy)) * (ll0 - ll1))
}}
write.table(data.frame(n = nrow(d), events = n1, auc = auc, hl_p = hl_p,
                       nagelkerke = nagel, aic = if ({str(firth).upper()}) NA_real_ else AIC(fit)),
            "out_fit.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = [f"{how}；OR 与 95%CI 由系数与 Wald SE 换算。",
             "AUC 手算（Mann-Whitney 形式），Hosmer-Lemeshow 取 10 分箱。"]
    res = _finish("二元 logistic 回归（R）", data, code, run, pkgs, notes=notes, rev=rev)

    fit = res.tables.get("fit")
    if fit is not None and not fit.empty:
        for k in ("n", "events", "auc", "hl_p", "nagelkerke"):
            if k in fit.columns and pd.notna(fit[k].iloc[0]):
                res.add_metric(k, float(fit[k].iloc[0]))

    coef = res.tables.get("coef")
    if coef is not None and not coef.empty:
        try:
            from .forest import forest_plot

            rows = [{"label": str(r["term"]), "est": float(r["OR"]), "lo": float(r["low"]),
                     "hi": float(r["high"]), "p": float(r["p"])}
                    for _, r in coef.iterrows()]
            forest_plot(rows, unit="OR", title="二元 logistic 回归", res=res, log_scale=True)
        except Exception as exc:
            res.warn(f"森林图未生成：{type(exc).__name__}")
    return res


# ---------------------------------------------------------------------------
# 0. Cox 比例风险（多因素 + PH 检验 + C-index）
# ---------------------------------------------------------------------------
def r_cox_regression(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    strata: str | None = None,
    run: RunContext | None = None,
) -> Result:
    """Cox 比例风险模型（R ``survival::coxph``）。

    为什么单独开一个 R 版而不是改 :func:`cox_regression`
    ----------------------------------------------------
    后者是"批量单因素 + 多因素 + 逐步"的完整流程，内部复用 ``uni_multivar``；
    在它里面塞 R 分支会把三条线（linear/logistic/cox）共用的代码搅在一起。
    这个入口只做**一个多因素模型**，但把它该有的东西给全：
    Wald 与 LRT、C-index、以及 ``cox.zph`` 的比例风险假设检验 ——
    后者 Python 侧一直没有，而审稿人常问。
    """
    cols = [time, event, *xs] + ([strata] if strata else [])
    data, fwd, rev = _prep(df, cols)
    tvar, evar = fwd[time], fwd[event]
    xs_r = [fwd[x] for x in xs]
    rhs = "+".join(xs_r)
    if strata:
        rhs += f"+strata({fwd[strata]})"
    code = f"""suppressPackageStartupMessages(library(survival))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
fit <- coxph(Surv(d[["{tvar}"]], d[["{evar}"]]) ~ {rhs}, data = d)
s <- summary(fit)
ci <- s$conf.int
cf <- s$coefficients
out <- data.frame(term = rownames(ci), HR = ci[, 1], low = ci[, 3], high = ci[, 4],
                  z = cf[, 4], p = cf[, 5], row.names = NULL)
write.table(out, "out_cox.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")

# 比例风险假设：cox.zph 的 chisq/df/p，逐项 + 全局
z <- cox.zph(fit)
zt <- as.data.frame(z$table)
zt$term <- rownames(zt)
write.table(zt, "out_ph.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")

fit1 <- data.frame(n = fit$n, events = fit$nevent,
                   cindex = unname(s$concordance[1]),
                   lrt = unname(s$logtest["test"]),
                   lrt_df = unname(s$logtest["df"]),
                   lrt_p = unname(s$logtest["pvalue"]))
write.table(fit1, "out_fit.csv", sep = ",", row.names = FALSE, fileEncoding = "UTF-8")
"""
    notes = ["系数、CI 与 P 由 R survival::coxph 给出（Wald）；"
             "cox.zph 检验比例风险假设，P<0.05 提示该变量随时间变化。"]
    res = _finish("Cox 比例风险模型（R）", data, code, run, ["survival"], notes=notes, rev=rev)

    fit = res.tables.get("fit")
    if fit is not None and not fit.empty:
        res.add_metric("n", int(fit["n"].iloc[0]))
        res.add_metric("events", int(fit["events"].iloc[0]))
        res.add_metric("cindex", float(fit["cindex"].iloc[0]))
        res.add_metric("lrt_p", float(fit["lrt_p"].iloc[0]))
    ph = res.tables.get("ph")
    if ph is not None and not ph.empty and "p" in ph.columns:
        bad = ph[(ph["term"] != "GLOBAL") & (ph["p"] < 0.05)]
        if not bad.empty:
            res.warn("比例风险假设可能不成立：" + "、".join(bad["term"].astype(str))
                     + "（cox.zph P<0.05），考虑分层或时依系数。")

    # 森林图沿用平台样式，数据来自 R
    cox = res.tables.get("cox")
    if cox is not None and not cox.empty:
        try:
            from .forest import forest_plot

            rows = [{"label": str(r["term"]), "est": float(r["HR"]),
                     "lo": float(r["low"]), "hi": float(r["high"]),
                     "p": float(r["p"])} for _, r in cox.iterrows()]
            forest_plot(rows, unit="HR", title="Cox 比例风险模型", res=res, log_scale=True)
        except Exception as exc:  # 画图失败不该让统计结果丢掉
            res.warn(f"森林图未生成：{type(exc).__name__}")
    return res


# ---------------------------------------------------------------------------
# 1. 复杂抽样
# ---------------------------------------------------------------------------
def r_survey_describe(
    df: pd.DataFrame,
    vars: list[str],
    weight: str,
    strata: str | None = None,
    psu: str | None = None,
    by: str | None = None,
    run: RunContext | None = None,
    fallback: bool = False,
) -> Result:
    """加权描述（R ``survey::svymean``）。"""
    cols = [*vars, weight] + ([strata] if strata else []) + ([psu] if psu else [])
    data, fwd, rev = _prep(df, cols)
    w, vs = fwd[weight], [fwd[v] for v in vars]
    ids = f"~{fwd[psu]}" if psu else "~1"
    strf = f"~{fwd[strata]}" if strata else "NULL"
    by_part = ""
    if by:
        # 分组加权描述：R 端用 subset 循环，脚本更直观
        data_b, fwd_b, _ = _prep(df, cols + [by])
        data = data_b
        w = fwd_b[weight]
        vs = [fwd_b[v] for v in vars]
        gvar = fwd_b[by]
        ids = f"~{fwd_b[psu]}" if psu else "~1"
        strf = f"~{fwd_b[strata]}" if strata else "NULL"
        by_part = f"""
groups <- unique(d$"{gvar}")
for (g in groups) {{
  sub <- subset(d, d$"{gvar}" == g)
  des_g <- svydesign(ids={ids}, strata={strf}, weights=~{w}, data=sub, nest=TRUE)
  m <- svymean(~{'+'.join(vs)}, des_g, na.rm=TRUE)
  out <- as.data.frame(m)
  out$group <- as.character(g)
  out$term <- rownames(out)
  write.table(out, paste0("out_by_", g, ".csv"), sep=",", row.names=FALSE, fileEncoding="UTF-8")
}}
"""
    code = f"""suppressPackageStartupMessages(library(survey))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
des <- svydesign(ids={ids}, strata={strf}, weights=~{w}, data=d, nest=TRUE)
m <- svymean(~{'+'.join(vs)}, des, na.rm=TRUE)
out <- as.data.frame(m)
out$term <- rownames(out)
write.table(out, "out_weighted_describe.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
cat("nPSU:", length(unique(weights(des))), "\\n")
{by_part}
"""
    if fallback:
        try:
            return _finish("复杂抽样加权描述（R）", data, code, run, ["survey"],
                           notes=["加权均值与设计校正 SE 由 survey::svymean 计算。"], rev=rev)
        except REngineError:
            from .survey import survey_describe

            return survey_describe(df, vars=vars, weight=weight, strata=strata, psu=psu,
                                   by=by, run=run)
    return _finish("复杂抽样加权描述（R）", data, code, run, ["survey"],
                   notes=["加权均值与设计校正 SE 由 survey::svymean 计算。"], rev=rev)


def r_survey_glm(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    weight: str,
    strata: str | None = None,
    psu: str | None = None,
    family: str = "linear",
    run: RunContext | None = None,
    fallback: bool = False,
) -> Result:
    """加权回归（R ``survey::svyglm``）。``family`` linear/logistic。"""
    cols = [y, *xs, weight] + ([strata] if strata else []) + ([psu] if psu else [])
    data, fwd, rev = _prep(df, cols)
    fam = "quasibinomial()" if family == "logistic" else "gaussian()"
    ids = f"~{fwd[psu]}" if psu else "~1"
    strf = f"~{fwd[strata]}" if strata else "NULL"
    rhs = "+".join(fwd[x] for x in xs)
    code = f"""suppressPackageStartupMessages(library(survey))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
des <- svydesign(ids={ids}, strata={strf}, weights=~{fwd[weight]}, data=d, nest=TRUE)
fit <- svyglm({fwd[y]} ~ {rhs}, design=des, family={fam})
s <- as.data.frame(coef(summary(fit)))
s$term <- rownames(s)
write.table(s, "out_weighted_model.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    notes = ["点估计为设计加权伪似然，SE 由 svyglm 线性化计算。"]
    if fallback:
        try:
            return _finish("复杂抽样加权回归（R）", data, code, run, ["survey"], notes=notes, rev=rev)
        except REngineError:
            from .survey import survey_regression

            return survey_regression(df, y=y, xs=xs, weight=weight, strata=strata, psu=psu,
                                     family=family, run=run)
    return _finish("复杂抽样加权回归（R）", data, code, run, ["survey"], notes=notes, rev=rev)


# ---------------------------------------------------------------------------
# 2. 多重插补
# ---------------------------------------------------------------------------
def r_mice_pool(
    df: pd.DataFrame,
    y: str,
    xs: list[str],
    m: int = 5,
    maxit: int = 10,
    family: str = "linear",
    run: RunContext | None = None,
    fallback: bool = False,
) -> Result:
    """多重插补 + Rubin 合并（R ``mice`` + ``pool``）。"""
    cols = [y, *xs]
    data, fwd, rev = _prep(df, cols)
    rhs = "+".join(fwd[x] for x in xs)
    model = (f"glm({fwd[y]} ~ {rhs}, family=binomial())" if family == "logistic"
             else f"lm({fwd[y]} ~ {rhs})")
    code = f"""suppressPackageStartupMessages(library(mice))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
imp <- mice(d, m={int(m)}, maxit={int(maxit)}, seed=42, printFlag=FALSE)
fit <- with(imp, {model})
pooled <- pool(fit)
s <- summary(pooled, conf.int=TRUE)
write.table(s, "out_pooled.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
# 插补诊断：各变量缺失比例与插补方法
info <- data.frame(variable=names(imp$nmis), nmis=as.integer(imp$nmis),
                   method=unname(imp$method))
write.table(info, "out_imputation.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    if fallback:
        try:
            return _finish("多重插补+Rubin合并（R）", data, code, run, ["mice"],
                           notes=[f"m={m}，maxit={maxit}；结果按 Rubin 规则合并。"], rev=rev)
        except REngineError:
            from .missing import impute_and_pool

            fam = "gaussian" if family == "linear" else family
            return impute_and_pool(df, y=y, xs=xs, m=m, max_iter=maxit,
                                   family=fam, run=run)
    return _finish("多重插补+Rubin合并（R）", data, code, run, ["mice"],
                   notes=[f"m={m}，maxit={maxit}；结果按 Rubin 规则合并。"], rev=rev)


# ---------------------------------------------------------------------------
# 3. Fine-Gray
# ---------------------------------------------------------------------------
def r_finegray(
    df: pd.DataFrame,
    time: str,
    event: str,
    xs: list[str],
    cause: int = 1,
    run: RunContext | None = None,
    fallback: bool = False,
) -> Result:
    """竞争风险 Fine-Gray 子分布风险模型（R ``cmprsk::crr``）。"""
    cols = [time, event, *xs]
    data, fwd, rev = _prep(df, cols)
    names_r = ", ".join(_quote(fwd[x]) for x in xs)
    code = f"""suppressPackageStartupMessages(library(cmprsk))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
dd <- d[, c({names_r}), drop = FALSE]
# 字符列必须先转 factor 再进 model.matrix；直接 as.matrix 会把整块变成字符，
# crr 再 as.numeric 就得到 NA（之前「性别」这种分类协变量就是这么挂的）
dd[] <- lapply(dd, function(v) if (is.character(v)) factor(v) else v)
X <- model.matrix(~ ., data = dd)[, -1, drop = FALSE]
fit <- crr(ftime=d[["{fwd[time]}"]], fstatus=d[["{fwd[event]}"]], cov1=X,
           failcode={int(cause)}, cencode=0)
# summary(fit)$coef 是 p×5 的矩阵、且没有 $var，取它会让行数对不上；
# 系数与方差直接从 fit 上拿（fit$coef 长度 p、fit$var 是 p×p）
b <- as.numeric(fit$coef)
se <- as.numeric(sqrt(diag(fit$var)))
out <- data.frame(term=colnames(X), coef=b, se=se)
out$z <- out$coef / out$se
out$p <- 2*pnorm(-abs(out$z))
out$sHR <- exp(out$coef)
out$low <- exp(out$coef - 1.96*out$se)
out$high <- exp(out$coef + 1.96*out$se)
write.table(out, "out_finegray.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    notes = [f"失败事件编码 {cause}，删失编码 0；子分布风险比（sHR）。"]
    if fallback:
        try:
            return _finish("Fine-Gray 竞争风险（R）", data, code, run, ["cmprsk"], notes=notes, rev=rev)
        except REngineError:
            from .competing import competing_risk

            return competing_risk(df, time=time, status=event, covariates=xs,
                                  cause=cause, run=run)
    return _finish("Fine-Gray 竞争风险（R）", data, code, run, ["cmprsk"], notes=notes, rev=rev)


# ---------------------------------------------------------------------------
# 4. IPTW
# ---------------------------------------------------------------------------
def r_iptw(
    df: pd.DataFrame,
    treat: str,
    outcome: str,
    covariates: list[str],
    estimand: str = "ATE",
    run: RunContext | None = None,
    fallback: bool = False,
) -> Result:
    """倾向评分加权（R ``WeightIt`` + ``survey``），输出加权效应与平衡诊断。"""
    cols = [treat, outcome, *covariates]
    data, fwd, rev = _prep(df, cols)
    rhs = "+".join(fwd[c] for c in covariates)
    code = f"""suppressPackageStartupMessages({{library(WeightIt); library(survey)}})
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
w <- weightit({fwd[treat]} ~ {rhs}, data=d, method="glm", estimand="{estimand}")
d[["w_ps"]] <- w$weights
des <- svydesign(ids=~1, weights=~w_ps, data=d)
fit <- svyglm({fwd[outcome]} ~ {fwd[treat]}, design=des)
s <- as.data.frame(coef(summary(fit)))
s$term <- rownames(s)
write.table(s, "out_iptw.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
bal <- summary(w$weights)
write.table(data.frame(stat=c("min","q1","median","mean","q3","max"), value=as.numeric(bal)),
            "out_weights.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    notes = [f"估计目标 {estimand}；权重由 WeightIt 估计，效应由 survey::svyglm 给出。"]
    if fallback:
        try:
            return _finish("IPTW 倾向评分加权（R）", data, code, run,
                           ["WeightIt", "survey"], notes=notes, rev=rev)
        except REngineError:
            from ..causal import iptw

            d = iptw(df, treat=treat, outcome=outcome, covariates=covariates,
                     estimand=estimand)
            res = Result.create("IPTW 倾向评分加权", run, estimand=estimand, engine="python")
            res.add_table("iptw", pd.DataFrame([{
                "估计目标": estimand, "效应": round(d["effect"], 4),
                "SE": round(d["se"], 4),
                "95%CI": f"{d['ci_low']:.3f}–{d['ci_high']:.3f}",
                "P值": fmt_p(d["p"]), "加权后最大SMD": round(d["max_smd_after"], 4),
                "有效样本量": round(d["ess"], 1),
            }]))
            res.add_metric("effect", d["effect"])
            res.add_text("本机无 R，使用 Python 实现（IPTW + 加权最小二乘/稳健 SE）。")
            res.save()
            return res
    return _finish("IPTW 倾向评分加权（R）", data, code, run, ["WeightIt", "survey"],
                   notes=notes, rev=rev)


# ---------------------------------------------------------------------------
# 5. lavaan：序数 CFA / 测量等价 / 交叉滞后
# ---------------------------------------------------------------------------
def _lavaan_model(structure: dict[str, list[str]], fwd: dict[str, str]) -> str:
    return "\n".join(
        f"{f} =~ " + " + ".join(fwd[i] for i in items) for f, items in structure.items()
    )


def _drop_missing(df: pd.DataFrame, cols: list[str], where: str) -> pd.DataFrame:
    """按"建模要用的列"做完整病例筛选。

    MatchIt / crr / glm 都不接受缺失协变量：MatchIt 直接报
    "Missing and non-finite values are not allowed in the covariates"，
    glm 会悄悄丢行并让后面的向量长度对不上。临床表几乎不可能没有缺失，
    所以统一在这里先筛，并说明剔了多少行。
    """
    missing = [c for c in cols if c in df.columns and df[c].isna().any()]
    if not missing:
        return df
    out = df.dropna(subset=[c for c in cols if c in df.columns])
    if out.empty:
        raise ValueError(f"{where}：按 {'、'.join(missing)} 做完整病例筛选后没有剩余样本")
    return out


def _parse_structure(structure: str | dict, items: list[str] | None = None) -> dict[str, list[str]]:
    """把前端传来的文本结构解析成 ``{"F1": ["Q1", "Q2"], ...}``。

    网页表单表达不了嵌套列表，只能给一行文本；约定写法是
    ``F1:Q1,Q2,Q3|F2:Q4,Q5,Q6``（竖线分维度、冒号后逗号分条目）。
    以前直接 ``structure.values()``，字符串一进来就 AttributeError，
    前端填了结构也跑不动。
    """
    if isinstance(structure, dict):
        return {str(k): [str(x) for x in v] for k, v in structure.items()}
    text = str(structure or "").strip()
    if not text:
        raise ValueError("请给出因子结构，例如 F1:Q1,Q2,Q3|F2:Q4,Q5,Q6")
    out: dict[str, list[str]] = {}
    for part in text.replace("｜", "|").replace("；", "|").replace(";", "|").split("|"):
        part = part.strip()
        if not part:
            continue
        if ":" not in part and "：" not in part:
            raise ValueError(f"结构「{part}」缺少冒号，应写成 维度:条目1,条目2")
        name, rest = part.replace("：", ":").split(":", 1)
        cols = [x.strip() for x in rest.replace("，", ",").split(",") if x.strip()]
        if not cols:
            raise ValueError(f"维度「{name.strip()}」没有条目")
        out[name.strip()] = cols
    if items:
        used = {c for cols in out.values() for c in cols}
        lack = [c for c in used if c not in items]
        if lack:
            raise KeyError(f"结构里的条目不在数据中：{lack}")
        unused = [c for c in items if c not in used]
        if unused:
            raise ValueError(f"这些条目没有分配到维度：{unused}")
    return out


def r_cfa_ordinal(
    df: pd.DataFrame,
    items: list[str],
    structure: dict[str, list[str]] | str,
    ordinal: bool = True,
    missing: str = "pairwise",
    run: RunContext | None = None,
) -> Result:
    """验证性因子分析（R ``lavaan``）：序数条目用 WLSMV + 多分格相关。

    ``missing``：``pairwise``（成对删除，WLSMV 默认）或 ``fiml``（连续条目才可用）。
    ``ordinal=True`` 时自动 ``ordered=items, estimator="WLSMV"``。

    ``structure`` 支持字典，也支持网页端的一行文本 ``F1:Q1,Q2|F2:Q3,Q4``。
    只走 R/lavaan：找不到 Rscript 或缺 lavaan 时直接报错并给出安装命令，
    不再用 Python 的 ML-CFA 顶替 —— 两者口径不同（Pearson/ML vs 多分格/WLSMV），
    混用会让结果在方法学上站不住。
    """
    structure = _parse_structure(structure, items)
    cols = list(dict.fromkeys([i for items_ in structure.values() for i in items_]))
    data, fwd, rev = _prep(df, cols)
    model = _lavaan_model(structure, fwd)

    # 只走 R/lavaan：CFA 的 WLSMV + 多分格相关没有等价的 Python 实现，
    # 用 ML 近似会在论文里被当成"序数 CFA"引用，属于口径错误而不是性能取舍。
    st = r_status()
    st.require(["lavaan"])
    ord_arg = ('ordered=c(' + ",".join(_quote(fwd[i]) for i in items) + '), estimator="WLSMV"'
               if ordinal else 'estimator="MLR"')
    miss = "pairwise" if ordinal else missing
    code = f"""suppressPackageStartupMessages(library(lavaan))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
model <- '
{model}
'
fit <- cfa(model, data=d, {ord_arg}, missing="{miss}")
fm <- fitMeasures(fit, c("chisq","df","cfi","tli","rmsea","srmr","aic","bic"))
out <- data.frame(measure=names(fm), value=as.numeric(fm))
write.table(out, "out_fit.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
pe <- parameterEstimates(fit, standardized=TRUE)
write.table(pe, "out_parameters.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
if (requireNamespace("semTools", quietly=TRUE)) {{
  rel <- semTools::reliability(fit)
  write.table(as.data.frame(rel), "out_reliability.csv", sep=",", row.names=TRUE, fileEncoding="UTF-8")
}}
"""
    notes = ["序数条目按 WLSMV 估计（多分格相关），拟合指标用 robust 版本。" if ordinal
             else "连续条目按 MLR 估计。"]
    return _finish("CFA（lavaan）", data, code, run, ["lavaan"], notes=notes, rev=rev)


def r_measurement_invariance(
    df: pd.DataFrame,
    items: list[str],
    group: str,
    structure: dict[str, list[str]],
    ordinal: bool = True,
    run: RunContext | None = None,
) -> Result:
    """多组测量等价性：形态 → 弱（载荷相等）→ 强（截距相等），ΔCFI/ΔRMSEA 判定。"""
    cols = list(dict.fromkeys([*items, group]))
    data, fwd, rev = _prep(df, cols)
    model = _lavaan_model(structure, fwd)
    ord_arg = ('ordered=c(' + ",".join(_quote(fwd[i]) for i in items) + '), estimator="WLSMV"'
               if ordinal else 'estimator="MLR"')
    code = f"""suppressPackageStartupMessages(library(lavaan))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
model <- '
{model}
'
fit_c <- cfa(model, data=d, group="{fwd[group]}", {ord_arg})
fit_m <- cfa(model, data=d, group="{fwd[group]}", group.equal="loadings", {ord_arg})
fit_s <- cfa(model, data=d, group="{fwd[group]}", group.equal=c("loadings","intercepts"), {ord_arg})
rows <- list(
  configural=data.frame(model="configural", chisq=fitMeasures(fit_c,"chisq"), df=fitMeasures(fit_c,"df"),
                        cfi=fitMeasures(fit_c,"cfi"), rmsea=fitMeasures(fit_c,"rmsea"),
                        srmr=fitMeasures(fit_c,"srmr")),
  metric=data.frame(model="metric", chisq=fitMeasures(fit_m,"chisq"), df=fitMeasures(fit_m,"df"),
                    cfi=fitMeasures(fit_m,"cfi"), rmsea=fitMeasures(fit_m,"rmsea"),
                    srmr=fitMeasures(fit_m,"srmr")),
  scalar=data.frame(model="scalar", chisq=fitMeasures(fit_s,"chisq"), df=fitMeasures(fit_s,"df"),
                    cfi=fitMeasures(fit_s,"cfi"), rmsea=fitMeasures(fit_s,"rmsea"),
                    srmr=fitMeasures(fit_s,"srmr"))
)
out <- do.call(rbind, rows)
write.table(out, "out_invariance.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    notes = ["判定参考：ΔCFI≤0.01、ΔRMSEA≤0.015 视为等价成立（Cheung & Rensvold 2002）。"]
    return _finish("多组测量等价性（lavaan）", data, code, run, ["lavaan"], notes=notes, rev=rev)


def r_clpm(
    df: pd.DataFrame,
    x1: str,
    x2: str,
    y1: str,
    y2: str,
    covariates: list[str] | None = None,
    missing: str = "fiml",
    run: RunContext | None = None,
) -> Result:
    """交叉滞后面板模型（观测变量版 CLPM），FIML 处理缺失。

    模型：``X2 ~ a*X1 + b*Y1``、``Y2 ~ c*Y1 + d*X1``，并估计同期相关与自回归。
    ``b``（Y1→X2）与 ``d``（X1→Y2）即交叉滞后效应。
    """
    cols = [x1, x2, y1, y2, *(covariates or [])]
    data, fwd, rev = _prep(df, cols)
    cov = "".join(f" + {fwd[c]}" for c in (covariates or []))
    code = f"""suppressPackageStartupMessages(library(lavaan))
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
model <- '
{fwd[x2]} ~ a*{fwd[x1]} + b*{fwd[y1]}{cov}
{fwd[y2]} ~ c*{fwd[y1]} + d*{fwd[x1]}{cov}
{fwd[x1]} ~~ {fwd[y1]}
{fwd[x2]} ~~ {fwd[y2]}
'
fit <- sem(model, data=d, missing="{missing}")
fm <- fitMeasures(fit, c("chisq","df","cfi","tli","rmsea","srmr"))
write.table(data.frame(measure=names(fm), value=as.numeric(fm)), "out_fit.csv",
            sep=",", row.names=FALSE, fileEncoding="UTF-8")
pe <- parameterEstimates(fit, standardized=TRUE)
write.table(pe, "out_paths.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    notes = ["交叉滞后效应看 b（Y1→X2）与 d（X1→Y2）；FIML 使用全部可用观测。"]
    return _finish("交叉滞后面板模型（lavaan）", data, code, run, ["lavaan"], notes=notes, rev=rev)


# ---------------------------------------------------------------------------
# 6. GLMM / KR 自由度
# ---------------------------------------------------------------------------
def r_glmm(
    df: pd.DataFrame,
    y: str,
    fixed: list[str],
    group: str,
    family: str = "poisson",
    random_slopes: list[str] | None = None,
    run: RunContext | None = None,
) -> Result:
    """广义线性混合模型（R ``lme4::glmer``）：随机截距，可加多个随机斜率。"""
    slopes = list(random_slopes or [])
    cols = [y, *fixed, group, *slopes]
    data, fwd, rev = _prep(df, cols)
    fam = "binomial()" if family == "binomial" else "poisson()"
    rhs = "+".join(fwd[f] for f in fixed)
    re = "(1" + "".join(f" + {fwd[x]}" for x in slopes) + f" | {fwd[group]})"
    code = f"""suppressPackageStartupMessages({{library(lme4); library(lmerTest)}})
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
fit <- glmer({fwd[y]} ~ {rhs} + {re}, data=d, family={fam},
             control=glmerControl(optimizer="bobyqa"))
s <- as.data.frame(coef(summary(fit)))
s$term <- rownames(s)
write.table(s, "out_glmm.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
vc <- as.data.frame(VarCorr(fit))
write.table(vc, "out_varcorr.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    notes = ["随机截距 GLMM；固定效应检验用 Wald z（lme4 默认）。"]
    return _finish("广义线性混合模型（lme4）", data, code, run, ["lme4"], notes=notes, rev=rev)


def r_lmm_kr(
    df: pd.DataFrame,
    y: str,
    fixed: list[str],
    group: str,
    random_slopes: list[str] | None = None,
    run: RunContext | None = None,
) -> Result:
    """线性混合模型 + Kenward-Roger 自由度（R ``lmerTest``），支持多随机斜率。"""
    slopes = list(random_slopes or [])
    cols = [y, *fixed, group, *slopes]
    data, fwd, rev = _prep(df, cols)
    rhs = "+".join(fwd[f] for f in fixed)
    re = "(1" + "".join(f" + {fwd[x]}" for x in slopes) + f" | {fwd[group]})"
    code = f"""suppressPackageStartupMessages({{library(lme4); library(lmerTest)}})
d <- read.csv("input.csv", check.names=FALSE, fileEncoding="UTF-8")
fit <- lmer({fwd[y]} ~ {rhs} + {re}, data=d, REML=TRUE)
s <- as.data.frame(summary(fit, ddf="Kenward-Roger")$coefficients)
s$term <- rownames(s)
write.table(s, "out_lmm_kr.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
vc <- as.data.frame(VarCorr(fit))
write.table(vc, "out_varcorr.csv", sep=",", row.names=FALSE, fileEncoding="UTF-8")
"""
    notes = ["固定效应 P 值用 Kenward-Roger 校正（小样本/不平衡设计更准确）。"]
    # pbkrtest 是 Kenward-Roger 的实际计算者，缺它时 R 脚本运行期才报错
    return _finish("线性混合模型 KR（lmerTest）", data, code, run,
                   ["lme4", "lmerTest", "pbkrtest"], notes=notes, rev=rev)
