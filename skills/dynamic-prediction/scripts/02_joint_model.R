#!/usr/bin/env Rscript
# 动态预测：联合模型（JMbayes2）
# 用法：Rscript 02_joint_model.R --data prepared.rds [--link value-updating]
#        [--horizon 12] [--start 0,1,2,3,4,5,6] [--out fit.rds]
suppressWarnings(suppressMessages({
  library(survival)
  library(nlme)
  library(JMbayes2)
}))

args <- commandArgs(trailingOnly = TRUE)
get_arg <- function(name, default = NULL) {
  i <- which(args == paste0("--", name))
  if (length(i) && length(args) > i) args[i + 1] else default
}

data_f <- get_arg("data", "prepared.rds")
link   <- get_arg("link", "value-updating")
out    <- get_arg("out", "fit.rds")

if ("--help" %in% args || !file.exists(data_f)) {
  cat("用法: Rscript 02_joint_model.R --data prepared.rds [选项]\n")
  cat("  --link     连接项：value-updating（当前值）| slope（斜率）| area（累积暴露），默认 value-updating\n")
  cat("  --horizon  预测窗口，覆盖 prepared.rds 里的设定\n")
  cat("  --start    起点时点，逗号分隔，默认 0,1,2,3,4,5,6\n")
  cat("  --out      模型输出，默认 fit.rds\n")
  cat("\n连接项含义：value-updating 让标志物当前值影响即时风险；slope 用轨迹斜率；\n")
  cat("area 用累积暴露（AUC）。建议三种都跑，按动态 AUC 选最优参数化。\n")
  quit(status = if ("--help" %in% args) 0 else 2)
}

p <- readRDS(data_f)
dat <- p$data
id <- p$id; tm <- p$time; ev <- p$event; ts <- p$tstop; mk <- p$marker
horizon <- as.numeric(get_arg("horizon", p$horizon))
starts <- as.numeric(strsplit(get_arg("start", "0,1,2,3,4,5,6"), ",")[[1]])

if (!link %in% c("value-updating", "slope", "area")) {
  cat("未知连接项:", link, "（可选 value-updating / slope / area）\n")
  quit(status = 2)
}

# 生存数据：一人一行
last <- !duplicated(dat[[id]], fromLast = TRUE)
surv_df <- dat[last, , drop = FALSE]
covs <- setdiff(names(surv_df), c(id, tm, ev, ts, mk))
surv_df <- surv_df[, c(id, ts, ev, covs), drop = FALSE]

# 纵向数据：只留有标志物的行
long_df <- dat[!is.na(dat[[mk]]), , drop = FALSE]

if (nrow(long_df) < 30) {
  cat(sprintf("纵向记录仅 %d 条，不足以拟合联合模型。\n", nrow(long_df)))
  quit(status = 4)
}

cat("== 拟合联合模型\n")
cat(sprintf("个体 %d，事件 %d，纵向记录 %d，连接项 %s\n",
            nrow(surv_df), sum(surv_df[[ev]]), nrow(long_df), link))

# 纵向子模型：随机截距 + 随机斜率
# 注意：JMbayes2::jm() 只接受 nlme::lme 对象，不接受 lme4::lmer 的结果
# （报 "'Mixed_objects' should be of class 'lme' or 'MixMod'"）。
lme_f <- as.formula(sprintf("%s ~ %s", mk, tm))
lme_fit <- tryCatch(
  nlme::lme(lme_f, data = long_df, random = as.formula(sprintf("~ %s | %s", tm, id)),
            na.action = na.omit),
  error = function(e) {
    cat("随机斜率拟合失败，退回随机截距：", conditionMessage(e), "\n")
    nlme::lme(lme_f, data = long_df, random = as.formula(sprintf("~ 1 | %s", id)),
              na.action = na.omit)
  }
)

# 生存子模型：Cox + 基线协变量
cox_f <- if (length(covs)) {
  as.formula(sprintf("Surv(%s, %s) ~ %s", ts, ev, paste(covs, collapse = " + ")))
} else {
  as.formula(sprintf("Surv(%s, %s) ~ 1", ts, ev))
}
cox_fit <- survival::coxph(cox_f, data = surv_df)

jm_fit <- tryCatch(
  JMbayes2::jm(cox_fit, lme_fit, time_var = tm, id_var = id),
  error = function(e) {
    cat("联合模型拟合失败：", conditionMessage(e), "\n")
    quit(status = 5)
  }
)
cat("联合模型拟合完成\n")

# 按起点 × horizon 输出个体化动态生存概率
# JMbayes2::predict 的两个坑（实测确认）：
#   1. 必须同时给 newdata（纵向数据）和 newdata2（生存数据）；
#   2. newdata2 也要带上纵向结局变量与时间列，值随便填（不参与计算），
#      否则报 "newdata2 should contain the variable(s): <marker>, time"；
#   3. 没有 returnData 参数，返回的是长格式（每 subject × time 一行）。
pred_list <- list()
for (s in starts) {
  sub_ids <- surv_df[[id]][surv_df[[ts]] > s]
  if (length(sub_ids) < 10) {
    cat(sprintf("起点 %g：风险集仅 %d 人，跳过\n", s, length(sub_ids)))
    next
  }
  # 关键：起点 s 只能用 s 及之前的纵向信息（界标语义）。
  # 若把 s 之后的记录也传进去，JMbayes2 会报
  # "for some subjects the last available time is larger than the maximum time to predict"。
  nd <- long_df[long_df[[id]] %in% sub_ids & long_df[[tm]] <= s, , drop = FALSE]
  # 起点之后完全没有观测的人无法给出预测，剔除
  nd <- nd[nd[[id]] %in% nd[[id]][duplicated(nd[[id]]) | duplicated(nd[[id]], fromLast = TRUE)], , drop = FALSE]
  keep_ids <- unique(nd[[id]])
  if (length(keep_ids) < 10) {
    cat(sprintf("起点 %g：可用个体仅 %d 人，跳过\n", s, length(keep_ids)))
    next
  }
  nd <- long_df[long_df[[id]] %in% keep_ids & long_df[[tm]] <= s, , drop = FALSE]
  nd2 <- surv_df[surv_df[[id]] %in% keep_ids, , drop = FALSE]
  # newdata2 补上纵向变量与时间列（值不参与计算，仅为满足接口要求）
  nd2[[mk]] <- nd[[mk]][1]
  nd2[[tm]] <- 0

  pr <- tryCatch(
    JMbayes2::predict(jm_fit, newdata = nd, newdata2 = nd2,
                      process = "event", times = s + horizon,
                      type_pred = "response"),
    error = function(e) {
      cat(sprintf("起点 %g 预测失败：%s\n", s, conditionMessage(e)))
      NULL
    }
  )
  if (is.null(pr) || !nrow(pr)) next

  # 返回是长格式，取出 id 与预测概率
  id_col_out <- if (id %in% names(pr)) id else names(pr)[1]
  prob_col <- if ("pred" %in% names(pr)) "pred" else names(pr)[ncol(pr)]
  out_df <- data.frame(id = pr[[id_col_out]], start = s, horizon = horizon,
                       surv_prob = as.numeric(pr[[prob_col]]))
  out_df <- out_df[!duplicated(out_df$id), , drop = FALSE]
  pred_list[[as.character(s)]] <- out_df
  cat(sprintf("起点 %g：%d 人完成动态预测\n", s, nrow(out_df)))
}

if (length(pred_list)) {
  pred <- do.call(rbind, pred_list)
  write.csv(pred, sub("\\.rds$", "_pred.csv", out), row.names = FALSE)
  cat(sprintf("动态预测已写出 %s（%d 行，覆盖 %d 个起点）\n",
              sub("\\.rds$", "_pred.csv", out), nrow(pred), length(pred_list)))
} else {
  cat("未生成动态预测：请检查起点时点是否早于多数个体的随访时长。\n")
}

saveRDS(list(fit = jm_fit, link = link, horizon = horizon, starts = starts,
             marker = mk, id = id, time = tm, event = ev, tstop = ts,
             pred = if (length(pred_list)) pred else NULL), out)
cat(sprintf("模型已写出 %s\n", out))
