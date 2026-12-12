# fig4sci-rmd 模板：分组柱状图（带误差线）
#
# 用法：Rscript grouped_bar.R [data.csv]
# CSV 列：category（x 轴分类）、group（图例分组）、value（柱高）；可选 sd（误差）
# 无参数时用演示数据，输出文件名会带 _demo 后缀，避免误当真实结果投出去。

source(Sys.getenv("FIG4SCI_SCAFFOLD", "scaffold.R"))
suppressPackageStartupMessages(library(ggplot2))

demo <- function() {
  data.frame(
    category = rep(c("AUROC", "AUPRC", "F1"), each = 3),
    group    = rep(c("Ours", "Baseline-A", "Baseline-B"), times = 3),
    value    = c(0.92, 0.85, 0.78, 0.88, 0.82, 0.80, 0.90, 0.84, 0.79),
    sd       = c(0.02, 0.03, 0.04, 0.02, 0.03, 0.02, 0.03, 0.04, 0.03)
  )
}

input <- read_input(demo, stem = "grouped_bar")
df <- input$data
if (!all(c("category", "group", "value") %in% names(df))) {
  stop("CSV 必须含 category / group / value 三列")
}

df$category <- factor(df$category, levels = unique(df$category))
df$group    <- factor(df$group, levels = unique(df$group))
colors <- unname(fig4sci_palette[c("blue_main", "green_3", "red_strong", "teal", "violet")])
colors <- rep(colors, length.out = nlevels(df$group))

p <- ggplot(df, aes(x = category, y = value, fill = group)) +
  geom_col(position = position_dodge(width = 0.78), width = 0.72,
           colour = NA) +
  scale_fill_manual(values = colors) +
  labs(x = NULL, y = "Score", fill = NULL,
       title = if (input$demo) "DEMO data — do not submit" else NULL) +
  theme_fig4sci()

if ("sd" %in% names(df)) {
  p <- p + geom_errorbar(
    aes(ymin = value - sd, ymax = value + sd),
    position = position_dodge(width = 0.78), width = 0.18, linewidth = 0.3
  )
}

save_pub(p, input$stem, width_mm = 89, height_mm = 70)
