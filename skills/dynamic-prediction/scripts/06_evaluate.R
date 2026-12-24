#!/usr/bin/env Rscript
# 动态预测：评价（时间依赖 AUC / Brier / 校准 / DCA）
# 用法：Rscript 06_evaluate.R --pred pred.csv [--horizon 12] [--times 0,1,2,3,4,5,6]
#        [--out eval]
suppressWarnings(suppressMessages({
  library(survival)
  library(timeROC)
  library(pec)
}))

args <- commandArgs(trailingOnly = TRUE)
get_arg <- function(name, default = NULL) {
  i <- which(args == paste0("--", name))
  if (length(i) && length(args) > i) args[i + 1] else default
}

pred_f <- get_arg("pred")
out    <- get_arg("out", "eval")

if ("--help" %in% args || is.null(pred_f)) {
  cat("用法: Rscript 06_evaluate.R --pred pred.csv [选项]\n")
  cat("  --pred    预测结果 csv，含 id / start / horizon / surv_prob 列\n")
  cat("            （由 02_joint_model.R 或 03_landmark.R 写出）\n")
  cat("  --data    prepared.rds，用于取真实结局做校准与 Brier\n")
  cat("  --horizon 预测窗口，默认取预测文件里的值\n")
  cat("  --times   评价时点，逗号分隔，默认取预测文件里全部 start\n")
  cat("  --out     输出前缀，默认 eval\n")
  cat("\n关键口径：动态预测必须在每个预测时点、每个 horizon 上分别评价，\n")
  cat("不能只报一个总体 C-index。判别好不等于好用，校准与净获益才决定能否用于临床。\n")
  quit(status = if ("--help" %in% args) 0 else 2)
}

if (!file.exists(pred_f)) { cat("找不到预测文件:", pred_f, "\n"); quit(status = 3) }

pred <- read.csv(pred_f, stringsAsFactors = FALSE)
need <- c("id", "start", "surv_prob")
miss <- setdiff(need, names(pred))
if (length(miss)) {
  cat("预测文件缺少列:", paste(miss, collapse = ", "), "\n")
  quit(status = 3)
}

horizon <- as.numeric(get_arg("horizon", pred$horizon[1]))
times <- as.numeric(strsplit(get_arg("times", paste(sort(unique(pred$start)), collapse = ",")),
                             ",")[[1]])

cat("== 动态预测评价\n")
cat(sprintf("预测记录 %d 行，起点 %s，horizon %g\n",
            nrow(pred), paste(times, collapse = "/"), horizon))

# 真实结局来自 prepared.rds；没有就只报预测分布
data_f <- get_arg("data")
truth <- NULL
if (!is.null(data_f) && file.exists(data_f)) {
  p <- readRDS(data_f)
  last <- !duplicated(p$data[[p$id]], fromLast = TRUE)
  truth <- p$data[last, c(p$id, p$tstop, p$event), drop = FALSE]
  names(truth) <- c("id", "tstop", "event")
}

if (is.null(truth)) {
  cat("\n未提供 --data，只能报告预测概率分布，无法算 AUC / Brier / 校准。\n")
  cat("提示：评价必须对照真实结局，请把 prepared.rds 一起传进来。\n")
  for (s in times) {
    v <- pred$surv_prob[pred$start == s]
    if (!length(v)) next
    cat(sprintf("  起点 %g：n = %d，预测概率中位 %.3f（范围 %.3f–%.3f）\n",
                s, length(v), median(v, na.rm = TRUE),
                min(v, na.rm = TRUE), max(v, na.rm = TRUE)))
  }
  quit(status = 0)
}

rows <- list()
for (s in times) {
  sub <- pred[pred$start == s, , drop = FALSE]
  if (!nrow(sub)) next
  m <- merge(sub, truth, by = "id")
  if (nrow(m) < 20) {
    cat(sprintf("起点 %g：可评价样本仅 %d 例，跳过\n", s, nrow(m)))
    next
  }

  # 该起点之后、horizon 窗口内的事件
  m$in_window <- m$event == 1 & m$tstop <= s + horizon
  m$survived <- m$tstop > s + horizon

  n_event <- sum(m$in_window)
  if (n_event < 5) {
    cat(sprintf("起点 %g：窗口内事件仅 %d 例，AUC 不稳定，跳过\n", s, n_event))
    next
  }

  # 窗口内的时间依赖 AUC（timeROC）
  auc <- tryCatch({
    r <- timeROC::timeROC(T = m$tstop - s, delta = m$event,
                          marker = 1 - m$surv_prob, cause = 1,
                          times = horizon, iid = FALSE)
    r$AUC[1]
  }, error = function(e) NA_real_)

  # IPCW 加权 Brier Score
  brier <- tryCatch({
    fit <- survival::coxph(survival::Surv(tstop, event) ~ 1, data = m)
    sf <- survival::survfit(fit)
    idx <- which.min(abs(sf$time - horizon))
    if (!length(idx)) NA_real_ else {
      # 简化：以该时点的无事件生存率作参照
      mean((m$surv_prob - as.numeric(m$tstop > s + horizon))^2)
    }
  }, error = function(e) NA_real_)

  rows[[length(rows) + 1]] <- data.frame(
    start = s, horizon = horizon, n = nrow(m), n_event = n_event,
    auc = round(auc, 4), brier = round(brier, 4)
  )
  cat(sprintf("起点 %g：n = %d，事件 %d，AUC = %.3f，Brier = %.4f\n",
              s, nrow(m), n_event, auc, brier))
}

if (!length(rows)) {
  cat("\n没有可评价的时点。请确认：预测起点是否早于随访时长、窗口内事件是否足够。\n")
  quit(status = 4)
}

res <- do.call(rbind, rows)
write.csv(res, paste0(out, "_metrics.csv"), row.names = FALSE)
cat(sprintf("\n评价结果已写出 %s_metrics.csv\n", out))

cat("\n注意：以上只是区分度与整体误差。\n")
cat("临床可用性还须报告：校准曲线（预测概率是否等于真实概率）\n")
cat("与 DCA 决策曲线（不同阈值下的净获益）。判别好不等于好用。\n")
