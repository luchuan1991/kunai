# fig4sci-rmd 模板：森林图（HR/OR/β + 95% CI）
#
# 用法：Rscript forest.R [data.csv]
# CSV 列：label（亚组名）、estimate、ci_low、ci_high
# 比值型指标（HR/OR/RR）把 log_scale 设为 TRUE，参考线给 1；β 用线性轴、参考线 0。

source(Sys.getenv("FIG4SCI_SCAFFOLD", "scaffold.R"))
suppressPackageStartupMessages(library(ggplot2))

log_scale <- TRUE          # HR/OR 改这里；β 用 FALSE
ref_value <- if (log_scale) 1 else 0

demo <- function() {
  data.frame(
    label    = c("Age >= 65", "Male", "CKD stage 3-4", "Diabetes"),
    estimate = c(1.82, 1.15, 2.40, 0.95),
    ci_low   = c(1.21, 0.86, 1.55, 0.72),
    ci_high  = c(2.74, 1.54, 3.72, 1.25)
  )
}

input <- read_input(demo, stem = "forest")
df <- input$data
if (!all(c("label", "estimate", "ci_low", "ci_high") %in% names(df))) {
  stop("CSV 必须含 label / estimate / ci_low / ci_high 四列")
}
if (any(df$ci_high < df$ci_low)) stop("存在 ci_high < ci_low 的条目，检查上下界是否传反")
if (log_scale) {
  # 对数轴前必须先确认全部 > 0，否则 scale_x_log10 会静默丢点并给 warning
  cols <- c("estimate", "ci_low", "ci_high")
  if (any(df[cols] <= 0, na.rm = FALSE)) {
    stop("对数轴上 estimate / ci_low / ci_high 必须全部 > 0；β 类指标请把 log_scale 设为 FALSE")
  }
}

df$label <- factor(df$label, levels = rev(df$label))

p <- ggplot(df, aes(y = label, x = estimate)) +
  geom_vline(xintercept = ref_value, linetype = "dashed",
             colour = fig4sci_palette[["neutral_mid"]], linewidth = 0.35) +
  geom_errorbarh(aes(xmin = ci_low, xmax = ci_high), height = 0, linewidth = 0.5,
                 colour = fig4sci_palette[["red_strong"]]) +
  geom_point(size = 1.6, colour = fig4sci_palette[["red_strong"]]) +
  labs(x = if (log_scale) "Hazard ratio (95% CI)" else "Estimate (95% CI)", y = NULL,
       title = if (input$demo) "DEMO data — do not submit" else NULL) +
  theme_fig4sci()

if (log_scale) p <- p + scale_x_log10()

save_pub(p, input$stem, width_mm = 89, height_mm = 60)
