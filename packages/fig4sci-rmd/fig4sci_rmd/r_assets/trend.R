# fig4sci-rmd 模板：多序列趋势折线（可带 uncertainty ribbon）
#
# 用法：Rscript trend.R [data.csv]
# CSV 列：x、series（序列名）、y；可选 sd（标准差，给了就画 mean ± sd 带）
# 无参数时用演示数据。

source(Sys.getenv("FIG4SCI_SCAFFOLD", "scaffold.R"))
suppressPackageStartupMessages(library(ggplot2))

demo <- function() {
  x <- seq(1, 10)
  grid <- expand.grid(x = x, series = c("Ours", "Baseline"))
  grid$y <- ifelse(grid$series == "Ours",
                   0.55 + 0.4 * (1 - exp(-grid$x / 3)),
                   0.50 + 0.33 * (1 - exp(-grid$x / 4)))
  grid$sd <- 0.02
  grid
}

input <- read_input(demo, stem = "trend")
df <- input$data
if (!all(c("x", "series", "y") %in% names(df))) {
  stop("CSV 必须含 x / series / y 三列")
}

colors <- unname(fig4sci_palette[c("blue_main", "green_3", "red_strong", "teal", "violet")])
colors <- rep(colors, length.out = length(unique(df$series)))

p <- ggplot(df, aes(x = x, y = y, colour = series, fill = series)) +
  scale_colour_manual(values = colors) +
  scale_fill_manual(values = colors) +
  labs(x = "Epoch", y = "Accuracy", colour = NULL, fill = NULL,
       title = if (input$demo) "DEMO data — do not submit" else NULL) +
  theme_fig4sci()

if ("sd" %in% names(df)) {
  p <- p + geom_ribbon(aes(ymin = y - sd, ymax = y + sd), alpha = 0.15, colour = NA)
}
p <- p + geom_line(linewidth = 0.6)

save_pub(p, input$stem, width_mm = 89, height_mm = 70)
