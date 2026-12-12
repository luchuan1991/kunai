"""R 权威实现的薄封装：mice / glmnet / cmprsk（基于 ``kunai_std.rbridge``）。

只封装三件"R 明显更权威"的事，其余方法继续用 Python：

| 方法 | R 包 | 为什么优先 R |
|------|------|-------------|
| 多重插补 | ``mice`` | PMM 的 donor 抽样、predictorMatrix、loggedEvents 是领域标准 |
| 惩罚回归 | ``glmnet`` | 坐标下降 + 热启动 + λ 路径，与书中 ``cv.glmnet`` 完全一致 |
| 竞争风险 | ``cmprsk::crr`` | Fine-Gray 原始实现，含方差估计与 failcode 语义 |

引擎选择统一走 :func:`resolve_engine`：``auto`` 有 R 用 R、无 R 回退 Python；
``r`` 强制 R（不可用即报错）；``python`` 强制 Python。实际引擎写进 ``metrics.engine``，
论文方法学可据此如实交代。
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..rbridge import REngineError, r_status, read_outputs, run_r, write_input


def _r_str(x) -> str:
    """R 字符串字面量（转义反斜杠与引号）。"""
    return '"' + str(x).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _rvec(items) -> str:
    return "c(" + ", ".join(_r_str(x) for x in items) + ")"


@lru_cache(maxsize=32)
def has_r_package(pkg: str) -> bool:
    """检测单个 R 包**能否真正加载**（``r_status`` 只预检常用包，glmnet 等需单独查）。

    为什么不用 ``requireNamespace``
    ----------------------------
    ``requireNamespace("mice")`` 只验证 mice 自己的 .rdb 能读，**不加载它的依赖**。
    实测本机 R 4.6.2：mice 装了、依赖 broom 缺，``requireNamespace`` 返回 TRUE，
    但 ``library(mice)`` 立即报 "there is no package called 'broom'"。
    结果 ``resolve_engine`` 乐观选了 R，R 脚本跑到一半失败，Python 兜底又没接上，
    最终返回一张全 NaN 的 methods 表——**比直接报错更糟**，因为调用方看不出哪里错了。

    所以这里改用 ``library()``：它做的正是运行时要做的事，检测口径与执行口径一致。

    实现细节：R 代码**写进临时脚本再跑**，不用 ``Rscript -e``。
    Windows 下 ``-e`` 里的双引号会被 cmd 解析撕开（实测报"不是内部或外部命令"），
    脚本文件没有这层转义问题，跨平台一致。
    """
    st = r_status()
    if not st.available:
        return False
    if pkg in st.packages and not st.packages[pkg]:
        return False
    code = (
        # character.only = TRUE 要求传**字符串**：写成 library(survival, ...) 会把
        # survival 当变量求值，报 "object 'survival' not found"，所有包都被判成缺失。
        f'ok <- suppressWarnings(suppressMessages(tryCatch({{library({_r_str(pkg)}, '
        f'character.only = TRUE); TRUE}}, error = function(e) FALSE)))\n'
        'cat(if (isTRUE(ok)) "TRUE" else "FALSE")\n'
    )
    tmp = Path(tempfile.mkdtemp(prefix="kunai_pkgchk_"))
    try:
        script = tmp / "check_pkg.R"
        script.write_text(code, encoding="utf-8")
        p = subprocess.run(
            [st.rscript, "--vanilla", str(script)],
            capture_output=True, text=True, timeout=180,
            encoding="utf-8", errors="replace", cwd=str(tmp),
        )
        return p.stdout.strip().upper().endswith("TRUE")
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def resolve_engine(engine: str = "auto", packages: tuple[str, ...] = ()) -> tuple[str, str]:
    """决定实际引擎，返回 (``"r"``/``"python"``, 说明)。"""
    engine = (engine or "auto").lower()
    if engine not in {"auto", "r", "python"}:
        raise ValueError("engine 只能是 auto / r / python")
    if engine == "python":
        return "python", "显式指定 Python"
    st = r_status()
    if not st.available:
        if engine == "r":
            raise REngineError("未找到 Rscript：请安装 R 或设置 KUNAI_RSCRIPT")
        return "python", "未找到 Rscript，已回退 Python"
    missing = [p for p in packages if not has_r_package(p)]
    if missing:
        if engine == "r":
            raise REngineError(f"R 缺少包：{', '.join(missing)}")
        return "python", f"R 缺包（{', '.join(missing)}），已回退 Python"
    return "r", f"{st.version or 'R'}；包齐全：{', '.join(packages) or 'base'}"


def _run(df: pd.DataFrame, code: str, packages: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    """写输入 → 跑 R → 读 ``out_*.csv``。R 脚本已保存，便于人工复核。"""
    with tempfile.TemporaryDirectory(prefix="kunai_r_") as tmp:
        write_input(df, tmp, "input.csv")
        run_r(code, tmp, packages=list(packages))
        tables, _figs = read_outputs(tmp)
    return tables


def r_mice(
    df: pd.DataFrame, cols: list[str], m: int = 5, max_iter: int = 10,
    method: str = "pmm", seed: int = 42,
) -> dict:
    """调用 ``mice::mice`` 做多重插补，返回与 Python 版同构的字典。"""
    code = f"""
suppressPackageStartupMessages(library(mice))
d <- read.csv("input.csv", check.names = FALSE, fileEncoding = "UTF-8")
cols <- {_rvec(cols)}
set.seed({int(seed)})
sub <- d[, cols, drop = FALSE]
imp <- mice(sub, m = {int(m)}, maxit = {int(max_iter)}, method = "{method}", printFlag = FALSE)
for (i in seq_len({int(m)})) {{
  out <- complete(imp, i)
  write.csv(out, sprintf("out_imp_%02d.csv", i), row.names = FALSE, fileEncoding = "UTF-8")
}}
info <- data.frame(variable = cols, method = imp$method[cols], stringsAsFactors = FALSE)
write.csv(info, "out_methods.csv", row.names = FALSE, fileEncoding = "UTF-8")
if (!is.null(imp$loggedEvents)) {{
  write.csv(imp$loggedEvents, "out_logged.csv", row.names = FALSE, fileEncoding = "UTF-8")
}}
"""
    tables = _run(df[cols], code, ("mice",))
    datasets = [tables[k] for k in sorted(tables) if k.startswith("imp_")]
    if not datasets:
        raise RuntimeError("mice 未产出插补数据；检查 R 包版本与变量类型")
    methods = {}
    if "methods" in tables:
        methods = dict(zip(tables["methods"]["variable"], tables["methods"]["method"],
                           strict=False))
    return {"datasets": datasets, "methods": methods,
            "log": tables.get("logged", pd.DataFrame()), "engine": "r:mice"}


def r_glmnet(
    X: pd.DataFrame, y: np.ndarray, family: str = "binomial", alpha: float = 1.0,
    cv: int = 5, time: np.ndarray | None = None, event: np.ndarray | None = None,
    seed: int = 42,
) -> dict:
    """调用 ``glmnet::cv.glmnet``（书中口径），返回系数、λ 与 CV 曲线。"""
    d = X.copy()
    d.columns = [f"x{i}" for i in range(d.shape[1])]
    d["..y"] = np.asarray(y, float)
    if family == "cox":
        d["..time"] = np.asarray(time, float)
        d["..event"] = np.asarray(event, int)
    xs = _rvec(list(d.columns[: X.shape[1]]))
    libs = "library(glmnet); library(survival)" if family == "cox" else "library(glmnet)"
    yexpr = 'Surv(d[["..time"]], d[["..event"]])' if family == "cox" else 'd[["..y"]]'
    fam = '"cox"' if family == "cox" else f'"{family}"'
    code = f"""
suppressPackageStartupMessages({{{libs}}})
d <- read.csv("input.csv", check.names = FALSE)
x <- as.matrix(d[, {xs}, drop = FALSE])
yv <- {yexpr}
set.seed({int(seed)})
fit <- cv.glmnet(x, yv, family = {fam}, alpha = {float(alpha)}, nfolds = {int(cv)})
bmin <- as.matrix(coef(fit, s = "lambda.min"))
b1se <- as.matrix(coef(fit, s = "lambda.1se"))
write.csv(data.frame(var = rownames(bmin), coef_min = as.numeric(bmin),
                     coef_1se = as.numeric(b1se)),
          "out_coef.csv", row.names = FALSE)
write.csv(data.frame(lambda = fit$lambda, cvm = fit$cvm, cvsd = fit$cvsd,
                     nzero = fit$nzero), "out_cv.csv", row.names = FALSE)
write.csv(data.frame(lambda_min = fit$lambda.min, lambda_1se = fit$lambda.1se),
          "out_lambda.csv", row.names = FALSE)
"""
    tables = _run(d, code, ("glmnet", "survival") if family == "cox" else ("glmnet",))
    coef = tables["coef"].rename(columns={"var": "变量", "coef_min": "系数(lambda.min)",
                                          "coef_1se": "系数(lambda.1se)"})
    # R 的 coef() 会把 "(Intercept)" 一并返回，行数比变量数多 1；
    # 早先这里直接 list(X.columns) 覆盖，长度对不上就抛
    # "Length of values (4) does not match length of index (5)"。
    coef["变量"] = ["截距" if str(v) in ("(Intercept)", "Intercept") else str(v)
                    for v in coef["变量"]]
    return {"coef": coef, "cv": tables["cv"], "lambda": tables["lambda"],
            "engine": "r:glmnet"}


def r_crr(time: np.ndarray, status: np.ndarray, X: pd.DataFrame, cause: int = 1) -> dict:
    """调用 ``cmprsk::crr`` 拟合 Fine-Gray 亚分布风险模型。"""
    d = X.copy()
    d.columns = [f"x{i}" for i in range(d.shape[1])]
    d.insert(0, "..time", np.asarray(time, float))
    d.insert(1, "..status", np.asarray(status, int))
    xs = _rvec(list(d.columns[2:]))
    code = f"""
suppressPackageStartupMessages(library(cmprsk))
d <- read.csv("input.csv", check.names = FALSE)
x <- as.matrix(d[, {xs}, drop = FALSE])
fit <- crr(d[["..time"]], d[["..status"]], cov1 = x, failcode = {int(cause)})
se <- sqrt(diag(fit$var))
write.csv(data.frame(var = colnames(x), beta = as.numeric(fit$coef), se = as.numeric(se)),
          "out_crr.csv", row.names = FALSE)
write.csv(data.frame(loglik = fit$loglik, converged = fit$converged),
          "out_fit.csv", row.names = FALSE)
"""
    tables = _run(d, code, ("cmprsk",))
    tab = tables["crr"]
    fit = tables.get("fit", pd.DataFrame())
    return {"beta": tab["beta"].to_numpy(), "se": tab["se"].to_numpy(),
            "loglik": float(fit["loglik"].iloc[0]) if not fit.empty else float("nan"),
            "converged": bool(fit["converged"].iloc[0]) if not fit.empty else True,
            "engine": "r:cmprsk"}


def r_doctor() -> dict:
    """R 状态摘要（供文档与排查用）。"""
    st = r_status()
    return {"available": st.available, "rscript": st.rscript, "version": st.version,
            "packages": {p: has_r_package(p) for p in
                         ("mice", "glmnet", "survival", "cmprsk", "pROC", "metafor", "lme4")}}
