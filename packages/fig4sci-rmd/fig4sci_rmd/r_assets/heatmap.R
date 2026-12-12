# fig4sci-rmd 模板：热图（ggplot2 geom_tile，可注数值）
#
# 用法：Rscript heatmap.R [data.csv]
# CSV 列：row、col、value（长表）；给了 label 列则按 label 注文字
# 富注释热图（行列聚类、多注释轨道）请用 ComplexHeatmap，见 references/r-workflow.md。

source(Sys.getenv("FIG4SCI_SCAFFOLD", "scaffold.R"))
suppressPackageStartupMessages(library(ggplot2))

demo <- function() {
  grid <- expand.grid(row = paste0("R", 1:5), col = paste0("C", 1:5))
  grid$value <- as.vector(outer(1:5, 1:5, function(i, j) (i * j) / 25))
  grid$label <- sprintf("%.2f", grid$value)
  grid
}

input <- read_input(demo, stem = "heatmap")
df <- input$data
if (!all(c("row", "col", "value") %in% names(df))) {
  stop("CSV 必须含 row / col / value 三列")
}

df$row <- factor(df$row, levels = unique(df$row))
df$col <- factor(df$col, levels = unique(df$col))

p <- ggplot(df, aes(x = col, y = row, fill = value)) +
  geom_tile(colour = "white", linewidth = 0.3) +
  scale_fill_gradientn(colours = c("#0F4D92", "#42949E", "#FFD700", "#B64342")) +
  labs(x = NULL, y = NULL, fill = "Value",
       title = if (input$demo) "DEMO data — do not submit" else NULL) +
  theme_fig4sci() +
  theme(axis.text.x = element_text(angle = 30, hjust = 1))

if ("label" %in% names(df)) {
  p <- p + geom_text(aes(label = label), size = 2, colour = "black")
}

save_pub(p, input$stem, width_mm = 89, height_mm = 80)
