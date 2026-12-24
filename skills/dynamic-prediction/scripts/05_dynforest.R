#!/usr/bin/env Rscript
# 动态预测：动态随机森林（DynForest）
# 用法：Rscript 05_dynforest.R --data prepared.rds [--horizon 12] [--ntree 200]
#        [--out fit.rds]
suppressWarnings(suppressMessages({
  library(survival)
  library(DynForest)
}))

args <- commandArgs(trailingOnly = TRUE)
get_arg <- function(name, default = NULL) {
  i <- which(args == paste0("--", name))
  if (length(i) && length(args) > i) args[i + 1] else default
}

data_f <- get_arg("data", "prepared.rds")
ntree  <- as.integer(get_arg("ntree", "200"))
out    <- get_arg("out", "fit.rds")

if ("--help" %in% args || !file.exists(data_f)) {
  cat("用法: Rscript 05_dynforest.R --data prepared.rds [选项]\n")
  cat("  --horizon 预测窗口，默认取 prepared.rds 里的设定\n")
  cat("  --ntree   树的数量，默认 200\n")
  cat("  --out     输出，默认 fit.rds\n")
  cat("\n动态随机森林整合时间固定与时间依赖预测变量，适合高维、非线性场景。\n")
  cat("变量重要性用 VIMP、最小深度与 OOB 误差评估。代价是解释性弱于联合模型。\n")
  quit(status = if ("--help" %in% args) 0 else 2)
}

p <- readRDS(data_f)
dat <- p$data
id <- p$id; tm <- p$time; ev <- p$event; ts <- p$tstop; mk <- p$marker
horizon <- as.numeric(get_arg("horizon", p$horizon))

last <- !duplicated(dat[[id]], fromLast = TRUE)
surv_df <- dat[last, , drop = FALSE]
covs <- setdiff(names(surv_df), c(id, tm, ev, ts, mk))
long_df <- dat[!is.na(dat[[mk]]), , drop = FALSE]

cat("== 动态随机森林\n")
cat(sprintf("个体 %d，事件 %d，纵向记录 %d，树 %d，horizon %g\n",
            nrow(surv_df), sum(surv_df[[ev]]), nrow(long_df), ntree, horizon))

if (nrow(long_df) < 50 || sum(surv_df[[ev]]) < 20) {
  cat("数据量不足（纵向记录 < 50 或事件 < 20），随机森林容易过拟合。\n")
  quit(status = 4)
}

# 纵向部分：混合效应模型提取特征；固定部分：基线协变量
long_f <- as.formula(sprintf("%s ~ %s", mk, tm))
fixed_f <- if (length(covs)) {
  as.formula(sprintf("Surv(%s, %s) ~ %s", ts, ev, paste(covs, collapse = " + ")))
} else {
  as.formula(sprintf("Surv(%s, %s) ~ 1", ts, ev))
}

fit <- tryCatch(
  DynForest::DynForest(long_f, fixed_f, data = long_df,
                       idVar = id, timeVar = tm, ntree = ntree),
  error = function(e) { cat("拟合失败：", conditionMessage(e), "\n"); NULL }
)
if (is.null(fit)) quit(status = 5)

cat("拟合完成\n")

# 变量重要性：VIMP 与最小深度
vi <- tryCatch(DynForest::varimpDynForest(fit, nbs = 10), error = function(e) NULL)
if (!is.null(vi)) {
  cat("\n变量重要性（VIMP，越大越重要）：\n")
  v <- vi$OOB$lmg
  v <- sort(v, decreasing = TRUE)
  for (nm in names(v)) cat(sprintf("  %-20s %.4f\n", nm, v[[nm]]))
  write.csv(data.frame(variable = names(v), vimp = as.numeric(v)),
            sub("\\.rds$", "_vimp.csv", out), row.names = FALSE)
}

md <- tryCatch(DynForest::minDepthDynForest(fit, nbs = 10), error = function(e) NULL)
if (!is.null(md)) {
  cat("\n最小深度（越小越重要）：\n")
  d <- md$MD
  d <- d[order(d[, 1]), , drop = FALSE]
  print(utils::head(d, 10))
}

# OOB 误差
oob <- tryCatch(fit$oob.err, error = function(e) NULL)
if (!is.null(oob)) cat(sprintf("\nOOB 误差：%.4f\n", oob))

saveRDS(list(fit = fit, horizon = horizon, ntree = ntree, marker = mk,
             id = id, time = tm, event = ev, tstop = ts), out)
cat(sprintf("\n模型已写出 %s\n", out))
