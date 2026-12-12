# fig4sci-rmd scaffold —— 统一版式、语义色板、出版导出
#
# 用法：在模板脚本开头 source("scaffold.R")，然后
#   p <- ggplot(...) + theme_fig4sci()
#   save_pub(p, "fig1", width_mm = 183)
#
# 只强依赖 ggplot2；svglite / ragg 缺失时自动降级到 grDevices 设备（有 message 提示）。

fig4sci_palette <- c(
  blue_main     = "#0F4D92",
  green_3       = "#8BCF8B",
  red_strong    = "#B64342",
  teal          = "#42949E",
  violet        = "#9A4D8E",
  neutral_light = "#CFCECE",
  neutral_mid   = "#767676",
  neutral_dark  = "#4D4D4D"
)

# 版式契约：左/下轴线、无网格、无框图例、字号按最终印刷尺寸定（6~8 pt）
theme_fig4sci <- function(base_size = 7, base_family = "sans") {
  ggplot2::theme_classic(base_size = base_size, base_family = base_family) +
    ggplot2::theme(
      axis.line        = ggplot2::element_line(linewidth = 0.35, colour = "black"),
      axis.ticks       = ggplot2::element_line(linewidth = 0.35, colour = "black"),
      axis.title       = ggplot2::element_text(size = base_size),
      axis.text        = ggplot2::element_text(size = max(base_size - 0.5, 5), colour = "black"),
      legend.title     = ggplot2::element_text(size = base_size - 0.3),
      legend.text      = ggplot2::element_text(size = max(base_size - 1, 5)),
      legend.key       = ggplot2::element_blank(),
      legend.background = ggplot2::element_blank(),
      panel.grid       = ggplot2::element_blank(),
      plot.title       = ggplot2::element_text(size = base_size + 0.5, face = "bold"),
      strip.background = ggplot2::element_blank(),
      strip.text       = ggplot2::element_text(size = base_size - 0.3, face = "bold"),
      plot.tag         = ggplot2::element_text(size = 8, face = "bold")
    )
}

# 输出目录：环境变量 FIG4SCI_OUT（由 fig4sci-rmd run 注入），否则 ./figures
fig4sci_out <- function() {
  out <- Sys.getenv("FIG4SCI_OUT", "")
  if (!nzchar(out)) out <- file.path(getwd(), "figures")
  dir.create(out, showWarnings = FALSE, recursive = TRUE)
  out
}

# 出版导出：默认 PDF + 600 dpi PNG；尺寸按毫米给（183 mm = 双栏整宽）
save_pub <- function(plot, name, width_mm = 183, height_mm = 120, dpi = 600,
                     formats = c("pdf", "png")) {
  out <- fig4sci_out()
  w <- width_mm / 25.4
  h <- height_mm / 25.4
  paths <- character(0)

  for (fmt in formats) {
    path <- file.path(out, paste0(name, ".", fmt))
    if (fmt == "pdf") {
      ok <- tryCatch({
        grDevices::cairo_pdf(path, width = w, height = h, family = "sans")
        TRUE
      }, error = function(e) FALSE)
      if (!ok) grDevices::pdf(path, width = w, height = h)
    } else if (fmt == "svg") {
      if (requireNamespace("svglite", quietly = TRUE)) {
        svglite::svglite(path, width = w, height = h)
      } else {
        grDevices::svg(path, width = w, height = h)
      }
    } else if (fmt == "png") {
      if (requireNamespace("ragg", quietly = TRUE)) {
        ragg::agg_png(path, width = w, height = h, units = "in", res = dpi)
      } else {
        grDevices::png(path, width = w, height = h, units = "in", res = dpi, type = "cairo")
      }
    } else if (fmt %in% c("tif", "tiff")) {
      if (requireNamespace("ragg", quietly = TRUE)) {
        ragg::agg_tiff(path, width = w, height = h, units = "in", res = dpi)
      } else {
        grDevices::tiff(path, width = w, height = h, units = "in", res = dpi)
      }
    } else {
      stop("unsupported format: ", fmt)
    }
    print(plot)
    grDevices::dev.off()
    paths <- c(paths, path)
    message("saved: ", path)
  }
  invisible(paths)
}

# 读输入 CSV：命令行第 1 个参数给路径；无参数则用演示数据（会在图标题与日志里标注）
read_input <- function(demo_builder, stem = "fig") {
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) >= 1) {
    path <- args[[1]]
    if (!file.exists(path)) stop("input CSV not found: ", path)
    message("input: ", path)
    return(list(data = utils::read.csv(path, check.names = FALSE), demo = FALSE, stem = stem))
  }
  message("no CSV given -> using DEMO data (never submit demo output)")
  list(data = demo_builder(), demo = TRUE, stem = paste0(stem, "_demo"))
}
