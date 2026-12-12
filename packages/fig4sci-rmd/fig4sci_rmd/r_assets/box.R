# fig4sci-rmd 模板：分组箱线图（叠加原始点）
#
# 用法：Rscript box.R [data.csv]
# CSV 列：group（分组）、value（数值）；可选 sample（样本 ID，用于配对连线）
# 箱线用 geom_boxplot(outlier.shape = NA)，原始点用 geom_jitter 呈现分布密度。

source(Sys.getenv("FIG4SCI_SCAFFOLD", "scaffold.R"))
suppressPackageStartupMessages(library(ggplot2))

demo <- function() {
  set.seed(1)
  data.frame(
    group = rep(c("Control", "Week 6", "Week 13"), each = 20),
    value = c(rnorm(20, 1.0, 0.25), rnorm(20, 1.4, 0.30), rnorm(20, 1.6, 0.35))
  )
}

input <- read_input(demo, stem = "box")
df <- input$data
if (!all(c("group", "value") %in% names(df))) stop("CSV 必须含 group / value 两列")

df$group <- factor(df$group, levels = unique(df$group))
colors <- unname(fig4sci_palette[c("blue_main", "green_3", "red_strong", "teal", "violet")])
colors <- rep(colors, length.out = nlevels(df$group))

p <- ggplot(df, aes(x = group, y = value, fill = group)) +
  geom_boxplot(width = 0.55, outlier.shape = NA, linewidth = 0.35, colour = "black") +
  geom_jitter(width = 0.12, size = 0.5, alpha = 0.55,
              colour = fig4sci_palette[["neutral_dark"]]) +
  scale_fill_manual(values = colors) +
  labs(x = NULL, y = "Value", fill = NULL,
       title = if (input$demo) "DEMO data — do not submit" else NULL) +
  theme_fig4sci() +
  theme(legend.position = "none")

save_pub(p, input$stem, width_mm = 89, height_mm = 70)
