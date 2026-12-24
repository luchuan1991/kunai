#!/usr/bin/env Rscript
# 动态预测：潜类别混合模型（lcmm）
# 用法：Rscript 04_lcmm.R --data prepared.rds [--nclass 2:5] [--link linear]
#        [--joint] [--out fit.rds]
suppressWarnings(suppressMessages({
  library(survival)
  library(lcmm)
}))

args <- commandArgs(trailingOnly = TRUE)
get_arg <- function(name, default = NULL) {
  i <- which(args == paste0("--", name))
  if (length(i) && length(args) > i) args[i + 1] else default
}

data_f <- get_arg("data", "prepared.rds")
nclass <- get_arg("nclass", "2:5")
link   <- get_arg("link", "linear")
joint  <- "--joint" %in% args
out    <- get_arg("out", "fit.rds")

if ("--help" %in% args || !file.exists(data_f)) {
  cat("用法: Rscript 04_lcmm.R --data prepared.rds [选项]\n")
  cat("  --nclass 类别数范围，如 2:5（默认）或 3（单个），用 BIC 选最优\n")
  cat("  --link   链接函数：linear | splines | thresholds，默认 linear\n")
  cat("  --joint  同时建模纵向过程与生存结局（Jointlcmm）\n")
  cat("  --out    输出，默认 fit.rds\n")
  cat("\n潜类别混合模型识别纵向指标的异质性发展轨迹，把人群分成潜类别组。\n")
  cat("先用 BIC 确定类别数，再看各型的预后差异。\n")
  quit(status = if ("--help" %in% args) 0 else 2)
}

p <- readRDS(data_f)
dat <- p$data
id <- p$id; tm <- p$time; ev <- p$event; ts <- p$tstop; mk <- p$marker

if (!link %in% c("linear", "splines", "thresholds")) {
  cat("未知链接函数:", link, "（可选 linear / splines / thresholds）\n")
  quit(status = 2)
}

# 类别数写成范围或单个数都接受
k <- if (grepl(":", nclass)) {
  as.integer(strsplit(nclass, ":")[[1]])
} else {
  as.integer(nclass)
}
ks <- if (length(k) == 2) seq(k[1], k[2]) else k

long_df <- dat[!is.na(dat[[mk]]), , drop = FALSE]
cat("== 潜类别混合模型\n")
cat(sprintf("个体 %d，纵向记录 %d，候选类别数 %s，链接 %s\n",
            length(unique(long_df[[id]])), nrow(long_df),
            paste(ks, collapse = "/"), link))

if (nrow(long_df) < 50) {
  cat("纵向记录不足 50 条，潜类别模型不稳定。\n")
  quit(status = 4)
}

fits <- list()
for (k_i in ks) {
  cat(sprintf("拟合 %d 类 ... ", k_i))
  f <- if (joint) {
    # Jointlcmm：纵向 + 生存同时建模
    last <- !duplicated(dat[[id]], fromLast = TRUE)
    surv_df <- dat[last, , drop = FALSE]
    lme_f <- as.formula(sprintf("%s ~ %s", mk, tm))
    tryCatch(
      lcmm::Jointlcmm(lme_f, survival::Surv(ts, ev) ~ 1,
                      data = long_df, subject = id, ng = k_i),
      error = function(e) NULL
    )
  } else {
    lme_f <- as.formula(sprintf("%s ~ %s", mk, tm))
    tryCatch(
      lcmm::hlme(lme_f, data = long_df, subject = id, ng = k_i),
      error = function(e) NULL
    )
  }
  if (is.null(f)) { cat("失败\n"); next }
  fits[[as.character(k_i)]] <- f
  cat(sprintf("BIC = %.2f\n", f$BIC))
}

if (!length(fits)) {
  cat("所有类别数都拟合失败。\n")
  quit(status = 5)
}

bics <- sapply(fits, function(f) f$BIC)
best_k <- names(fits)[which.min(bics)]
cat(sprintf("\n最优类别数：%s（BIC = %.2f）\n", best_k, min(bics)))

best <- fits[[best_k]]
# 后验分类概率
pp <- tryCatch(best$pprob, error = function(e) NULL)
if (!is.null(pp)) {
  cat("\n各类别人数与平均后验概率：\n")
  tab <- table(pp$class)
  for (cl in names(tab)) {
    sub_pp <- pp[pp$class == as.numeric(cl), , drop = FALSE]
    cat(sprintf("  类别 %s：%d 人，平均后验概率 %.3f\n",
                cl, tab[[cl]],
                mean(sub_pp[, grep("prob", names(sub_pp))[1]], na.rm = TRUE)))
  }
  write.csv(pp, sub("\\.rds$", "_class.csv", out), row.names = FALSE)
}

saveRDS(list(fits = fits, best = best, best_k = best_k, link = link,
             joint = joint, marker = mk, id = id, time = tm,
             event = ev, tstop = ts), out)
cat(sprintf("\n模型已写出 %s\n", out))
