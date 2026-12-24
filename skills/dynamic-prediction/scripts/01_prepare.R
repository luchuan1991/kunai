#!/usr/bin/env Rscript
# 动态预测：数据准备与检查
# 用法：Rscript 01_prepare.R --input data.csv --marker CRP [--id id] [--time time]
#        [--event event] [--tstop tstop] [--horizon 12] [--out prepared.rds]
suppressWarnings(suppressMessages({
  library(survival)
}))

args <- commandArgs(trailingOnly = TRUE)
get_arg <- function(name, default = NULL) {
  i <- which(args == paste0("--", name))
  if (length(i) && length(args) > i) args[i + 1] else default
}

input   <- get_arg("input")
marker  <- get_arg("marker", "marker")
id_col  <- get_arg("id", "id")
time_col <- get_arg("time", "time")
event_col <- get_arg("event", "event")
tstop_col <- get_arg("tstop", "tstop")
horizon <- as.numeric(get_arg("horizon", "12"))
out     <- get_arg("out", "prepared.rds")

if (is.null(input)) {
  cat("用法: Rscript 01_prepare.R --input data.csv --marker CRP [--horizon 12]\n")
  cat("  --id/--time/--event/--tstop 指定列名（默认 id/time/event/tstop）\n")
  cat("  --horizon 预测窗口（默认 12，与 --time 同单位）\n")
  quit(status = 2)
}

dat <- read.csv(input, stringsAsFactors = FALSE, check.names = FALSE)
need <- c(id_col, time_col, event_col, marker)
miss <- setdiff(need, names(dat))
if (length(miss)) {
  cat("缺少列:", paste(miss, collapse = ", "), "\n")
  cat("现有列:", paste(names(dat), collapse = ", "), "\n")
  quit(status = 3)
}

if (!tstop_col %in% names(dat)) {
  # 没给 tstop 就按每人的最大 time 推
  tstop <- tapply(dat[[time_col]], dat[[id_col]], max)
  dat[[tstop_col]] <- as.numeric(tstop[as.character(dat[[id_col]])])
  cat("未提供 tstop，已按每人的最大 time 推算\n")
}

# 事件只在末次记录有效，避免一人多行都被算成事件
ord <- order(dat[[id_col]], dat[[time_col]])
dat <- dat[ord, , drop = FALSE]
last <- !duplicated(dat[[id_col]], fromLast = TRUE)
dat[[event_col]] <- ifelse(last, as.numeric(dat[[event_col]]), 0)

n_id <- length(unique(dat[[id_col]]))
n_event <- sum(dat[[event_col]][last])
meas <- table(dat[[id_col]])

cat("== 数据概况\n")
cat(sprintf("个体数: %d\n", n_id))
cat(sprintf("测量记录数: %d\n", nrow(dat)))
cat(sprintf("事件数: %d\n", n_event))
cat(sprintf("每人测量次数: 中位 %g，最少 %g，最多 %g\n",
            median(meas), min(meas), max(meas)))
cat(sprintf("随访时长: 中位 %g，最大 %g\n",
            median(dat[[tstop_col]]), max(dat[[tstop_col]])))
cat(sprintf("标志物 %s 缺失比例: %.1f%%\n",
            marker, 100 * mean(is.na(dat[[marker]]))))

# 事件数太少时动态模型必然过拟合，直接拦住
if (n_event < 10) {
  cat("\n!! 事件数 < 10，不建议做动态预测模型（参数多、极易过拟合）。\n")
  cat("   请改用静态 Cox / 列线图，或扩大样本后再试。\n")
  quit(status = 4)
}

if (median(meas) < 2) {
  cat("\n!! 多数个体只有 1 次测量，缺少纵向信息。\n")
  cat("   动态预测需要重复测量，请确认数据是否为长格式（一人多行）。\n")
  quit(status = 4)
}

if (horizon > max(dat[[tstop_col]])) {
  cat(sprintf("\n!! horizon (%g) 超过最长随访 (%g)，该窗口的预测不可靠。\n",
              horizon, max(dat[[tstop_col]])))
}

saveRDS(list(data = dat, id = id_col, time = time_col, event = event_col,
             tstop = tstop_col, marker = marker, horizon = horizon), out)
cat(sprintf("\n已写出 %s\n", out))
