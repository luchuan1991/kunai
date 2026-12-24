#!/usr/bin/env Rscript
# 动态预测：界标法（landmarking）
# 用法：Rscript 03_landmark.R --data prepared.rds [--landmark 1,2,3,4,5,6]
#        [--horizon 12] [--out fit.rds]
suppressWarnings(suppressMessages({
  library(survival)
}))

args <- commandArgs(trailingOnly = TRUE)
get_arg <- function(name, default = NULL) {
  i <- which(args == paste0("--", name))
  if (length(i) && length(args) > i) args[i + 1] else default
}

data_f <- get_arg("data", "prepared.rds")
out    <- get_arg("out", "fit.rds")

if ("--help" %in% args || !file.exists(data_f)) {
  cat("用法: Rscript 03_landmark.R --data prepared.rds [选项]\n")
  cat("  --landmark 界标时点，逗号分隔，默认 1,2,3,4,5,6\n")
  cat("  --horizon  预测窗口，默认取 prepared.rds 里的设定\n")
  cat("  --out      输出，默认 fit.rds\n")
  cat("\n界标法：在每个界标时点重建风险集，用界标前的最近一次观测值\n")
  cat("预测未来窗口的条件生存概率。假设少、计算量低、可处理新增变量；\n")
  cat("局限是界标时点选择缺统一标准，界标间结果可能不连续。\n")
  quit(status = if ("--help" %in% args) 0 else 2)
}

p <- readRDS(data_f)
dat <- p$data
id <- p$id; tm <- p$time; ev <- p$event; ts <- p$tstop; mk <- p$marker
horizon <- as.numeric(get_arg("horizon", p$horizon))
marks <- as.numeric(strsplit(get_arg("landmark", "1,2,3,4,5,6"), ",")[[1]])

cat("== 界标法动态预测\n")
cat(sprintf("标志物 %s，horizon %g，界标时点 %s\n", mk, horizon,
            paste(marks, collapse = ", ")))

last <- !duplicated(dat[[id]], fromLast = TRUE)
surv_df <- dat[last, , drop = FALSE]
covs <- setdiff(names(surv_df), c(id, tm, ev, ts, mk))

results <- list()
models <- list()

for (L in marks) {
  # 界标时点仍存活的人才进入该时点的风险集
  at_risk <- surv_df[[id]][surv_df[[ts]] > L]
  if (length(at_risk) < 20) {
    cat(sprintf("界标 %g：风险集仅 %d 人，跳过\n", L, length(at_risk)))
    next
  }

  # 朴素界标：取界标前最近一次观测值
  sub <- dat[dat[[id]] %in% at_risk & dat[[tm]] <= L, , drop = FALSE]
  sub <- sub[order(sub[[id]], sub[[tm]]), , drop = FALSE]
  sub <- sub[!duplicated(sub[[id]], fromLast = TRUE), , drop = FALSE]

  # 该个体的最终结局要平移到界标坐标系
  end <- surv_df[match(sub[[id]], surv_df[[id]]), , drop = FALSE]
  sub$lm_time <- end[[ts]] - L
  sub$lm_event <- end[[ev]]

  n_event <- sum(sub$lm_event)
  if (n_event < 10) {
    cat(sprintf("界标 %g：事件仅 %d 例，跳过\n", L, n_event))
    next
  }

  vars <- c(mk, covs)
  f <- as.formula(sprintf("Surv(lm_time, lm_event) ~ %s", paste(vars, collapse = " + ")))
  fit <- tryCatch(survival::coxph(f, data = sub), error = function(e) NULL)
  if (is.null(fit)) {
    cat(sprintf("界标 %g：拟合失败，跳过\n", L))
    next
  }

  # 预测界标后 horizon 时刻的条件生存概率
  sf <- tryCatch(survival::survfit(fit, newdata = sub), error = function(e) NULL)
  if (is.null(sf)) next
  tidx <- which.min(abs(sf$time - horizon))
  prob <- if (length(tidx)) sf$surv[tidx, ] else rep(NA_real_, nrow(sub))

  results[[as.character(L)]] <- data.frame(id = sub[[id]], landmark = L,
                                           horizon = horizon, surv_prob = as.numeric(prob))
  models[[as.character(L)]] <- fit
  cat(sprintf("界标 %g：风险集 %d 人，事件 %d 例，完成\n", L, nrow(sub), n_event))
}

if (!length(results)) {
  cat("\n没有可用的界标时点。请检查：界标是否早于多数个体的随访时长、事件数是否足够。\n")
  quit(status = 4)
}

pred <- do.call(rbind, results)
write.csv(pred, sub("\\.rds$", "_pred.csv", out), row.names = FALSE)
cat(sprintf("\n动态预测已写出 %s（%d 行，覆盖 %d 个界标时点）\n",
            sub("\\.rds$", "_pred.csv", out), nrow(pred), length(results)))

saveRDS(list(models = models, horizon = horizon, landmarks = marks,
             marker = mk, id = id, time = tm, event = ev, tstop = ts,
             pred = pred), out)
cat(sprintf("模型已写出 %s\n", out))
