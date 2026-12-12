# kunai 运行时 R 包清单（与 env/runtime_manifest.toml 的 [r] cran 对齐）
# 用法：Rscript env/r_install.R
pkgs <- c(
  "jsonlite", "survival", "survey", "mice", "cmprsk", "lavaan", "lme4",
  "meta", "metafor", "rms", "tableone", "MatchIt", "glmnet", "data.table",
  "WeightIt", "lmerTest", "logistf", "ResourceSelection", "pROC",
  "ggplot2", "ggpubr", "forestploter", "readxl", "writexl"
)

missing <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly = TRUE)]
if (length(missing) == 0) {
  cat("全部 R 包已安装。\n")
} else {
  cat("安装缺失包：", paste(missing, collapse = ", "), "\n")
  install.packages(missing, type = "binary", repos = "https://cloud.r-project.org")
}
