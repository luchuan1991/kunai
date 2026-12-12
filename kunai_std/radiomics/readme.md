# `radiomics`

影像组学（radiomics）：黄Sir/HuangSir 功能在 kunai_std 内的迁移实现。与 HuangSir 的对应关系（主链路）

- 文件数：12，代码行数约 2422

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 72 | 影像组学（radiomics）：黄Sir/HuangSir 功能在 kunai_std 内的迁移实现。与 HuangSir 的对应关系（主链路） |
| `datasets.py` | 245 | NIfTI-1 读写（纯 numpy，无需 nibabel/SimpleITK）。为什么要自己写 |
| `features.py` | 349 | 影像组学特征提取：PyRadiomics 兼容命名，纯 numpy 实现。覆盖范围（与 HuangSir 默认参数对应） |
| `model.py` | 188 | 影像组学建模：Rad-score、二分类、多分类、生存（Cox + KM 分层）。与 HuangSir step4/step5 的对应 |
| `parity.py` | 206 | 功能对照（parity）：HuangSir 212 条功能账本 → kunai_std 的处置结论。为什么需要这张表 |
| `pipeline.py` | 307 | 影像组学流水线：step0 预处理 → step1 提取 → step2 特征表 → step3 筛选 → step4 建模 → step5 验证 → step6 报告。 |
| `preprocess.py` | 182 | 影像预处理：重采样、归一化、裁剪、去噪、超分（经典插值版）。与 HuangSir 的对应关系 |
| `report.py` | 213 | 报告输出：Markdown / HTML / Word（三线表 + 图 + 方法学描述）。HuangSir 的 step6 出 Word 报告与图表包；本模块保留"一份报告能直接给导师看"的形态， |
| `roi.py` | 204 | ROI 与生境：瘤内 / 瘤周环 / 多区域 / 生境分区。HuangSir 的对应功能 |
| `selection.py` | 201 | 特征筛选：稳定性（ICC）→ 方差 → 相关性 → 单变量 → Lasso。与 HuangSir step3 的对应 |
| `table.py` | 123 | 特征表：把"每例一个 CSV/一行"汇总成可建模的宽表。对应 HuangSir 的 step2（feature table）+ 通道/多序列拼接 |
| `tools.py` | 132 | 影像工具箱：脱敏、纹理特征图、特征热图、质控图。对应 HuangSir 的普通工具箱里与影像分析直接相关的几项 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `Volume` | 类 | `datasets.py` | 一幅影像（或掩膜）：数据 + 空间信息。数组顺序为 ``(x, y, z)``，与 NIfTI 的 Fortran order 对应； |
| `read_nifti` | 函数 | `datasets.py` | 读 ``.nii`` / ``.nii.gz``。 |
| `write_nifti` | 函数 | `datasets.py` | 写 NIfTI-1。``dtype`` 默认 int16（影像常规）；浮点特征图请传 ``np.float32``。 |
| `to_nibabel` | 函数 | `datasets.py` | 转成 nibabel.Nifti1Image（装了 nibabel 才有）。 |
| `from_nibabel` | 函数 | `datasets.py` | — |
| `load_any` | 函数 | `datasets.py` | 按扩展名分派：``.nii/.nii.gz`` 用内置读写；``.npy`` 直接读数组； |
| `read_dicom_series` | 函数 | `datasets.py` | 读一个 DICOM 序列目录 → 体积。需要 pydicom。 |
| `ExtractConfig` | 类 | `features.py` | 提取配置（与 params_*.yaml 对应）。 |
| `first_order` | 函数 | `features.py` | — |
| `shape_3d` | 函数 | `features.py` | — |
| `glcm_features` | 函数 | `features.py` | — |
| `extract_case` | 函数 | `features.py` | 提取一例的特征，返回扁平 dict（键为 PyRadiomics 风格列名）。 |
| `extract_with_pyradiomics` | 函数 | `features.py` | 委托 PyRadiomics（装了才有）。参数与 params_ct_fixed_bin_width_25_v1.yaml 等价。 |
| `feature_class_of` | 函数 | `features.py` | 从列名解析特征族（供报告分组与筛选）。 |
| `summarize` | 函数 | `features.py` | 按特征族统计维度，写进 summary.json。 |
| `concordance_index` | 函数 | `model.py` | Harrell's C：风险高者更早发生事件的比例（0.5 = 随机）。 |
| `rad_score` | 函数 | `model.py` | 按系数算 Rad-score。``coefs`` 来自 Lasso/Logistic 的系数表。 |
| `train_classification` | 函数 | `model.py` | 二分类：直接复用机器学习线（同一套划分/编码/评价，避免两套口径）。 |
| `train_multiclass` | 函数 | `model.py` | 多分类（One-vs-Rest）。指标给 macro-AUC 与准确率。 |
| `train_survival` | 函数 | `model.py` | 生存建模：Cox（多因素）→ Rad-score → 中位分层 KM → C-index。 |
| `load_ledger` | 函数 | `parity.py` | — |
| `classify` | 函数 | `parity.py` | 返回 (处置, kunai_std 入口, 说明)。 |
| `table` | 函数 | `parity.py` | 逐条结果（供 Markdown 与 JSON 输出）。 |
| `coverage` | 函数 | `parity.py` | 按功能族统计处置分布，并给总体覆盖率。 |
| `write_markdown` | 函数 | `parity.py` | 生成对照表 Markdown（按功能族分组）。 |
| `summary_text` | 函数 | `parity.py` | — |
| `RadiomicsConfig` | 类 | `pipeline.py` | 一次流水线的全部参数（序列化进 manifest，便于复现）。 |
| `discover_cases` | 函数 | `pipeline.py` | 扫描 ``<root>/images`` 与 ``<root>/masks``，按 ID 配对。支持两种命名：``ID.nii.gz`` 与 ``ID_image.nii.gz`` / ``ID_ma |
| `run_pipeline` | 函数 | `pipeline.py` | 执行完整流水线，返回汇总 Result（含报告路径与关键指标）。 |
| `resample_to_spacing` | 函数 | `preprocess.py` | 重采样到目标体素间距。掩膜默认最近邻（``order=0``），避免产生小数标签。 |
| `resample_like` | 函数 | `preprocess.py` | 把 ``volume`` 重采样到 ``reference`` 的网格上（多模态对齐的基本操作）。 |
| `normalize` | 函数 | `preprocess.py` | 强度归一化。 |
| `crop_to_mask` | 函数 | `preprocess.py` | 按掩膜外接盒裁剪（各方向留 ``margin_mm`` 毫米）。 |
| `denoise` | 函数 | `preprocess.py` | 去噪：``gaussian``（sigma 体素）或 ``median``（奇数窗口）。 |
| `super_resample` | 函数 | `preprocess.py` | 各向同性上采样（bicubic）。 |
| `preprocess_case` | 函数 | `preprocess.py` | 一站式预处理（与 HuangSir step0 等价的顺序）。 |
| `build_report` | 函数 | `report.py` | 写报告。``sections`` 为 {小节名: DataFrame}，按插入顺序输出。 |
| `radiomics_report` | 函数 | `report.py` | 把前面各步的 Result 汇总成一份报告（不重复计算）。 |
| `positive_mask` | 函数 | `roi.py` | 取 ROI 布尔掩膜；``label`` 为 None 时视为"所有正整数标签"。 |
| `distance_map` | 函数 | `roi.py` | 掩膜内的到边界距离（mm）与外部的到掩膜距离，分别由 ``edt`` 两个方向得到。 |
| `ring_mask` | 函数 | `roi.py` | 掩膜外扩形成的环：``inner_mm < 到瘤体距离 <= outer_mm``。 |
| `erode_mask` | 函数 | `roi.py` | 按毫米内缩（``by_mm=0`` 返回原掩膜）。 |
| `multi_region` | 函数 | `roi.py` | 生成多区域掩膜字典：``tumor`` / ``core`` / ``ring_3`` / ``ring_5`` … |
| `check_geometry` | 函数 | `roi.py` | 几何一致性检查（HuangSir 的 preflight 也做这件事）。 |
| `habitat_partition` | 函数 | `roi.py` | 生境分区：ROI 内按强度（或局部均值）聚成 k 个亚区。 |
| `ith_score` | 函数 | `roi.py` | 无监督瘤内异质性评分（ITH）：生境比例熵 + Simpson + 生境均值离散度。 |
| `icc_filter` | 函数 | `selection.py` | ICC 稳定性筛选。要求 ``df`` 里每个特征有 ``n_readers`` 列（列名形如 ``feat__r1``/``feat__r2``）， |
| `variance_filter` | 函数 | `selection.py` | 去掉常数/近常数特征（方差≈0 的列对模型无信息，且会让标准化除零）。 |
| `corr_prune` | 函数 | `selection.py` | 相关剪枝：|r|≥阈值时保留方差更大（信息量更多）的一个。 |
| `univariate` | 函数 | `selection.py` | 单变量统计：二分类用 AUC/秩和，生存用 Cox 单因素（近似用 log-rank 分组）。 |
| `lasso_select` | 函数 | `selection.py` | Lasso（需要 sklearn）。返回入选特征与系数表。 |
| `select_features` | 函数 | `selection.py` | 完整筛选链：ICC → 方差 → 相关 → （可选）Lasso。 |
| `case_id_from_name` | 函数 | `table.py` | 从文件名推 ID：去掉 ``_image``/``_mask`` 后缀与扩展名。 |
| `collect_feature_csvs` | 函数 | `table.py` | 把 ``[{ID, channel, features...}]`` 汇总为宽表（多通道加前缀）。 |
| `merge_clinical` | 函数 | `table.py` | 左连接临床表，返回 (合并表, 对齐报告)。 |
| `build_feature_table` | 函数 | `table.py` | 对外主函数：汇总 + 合并 + 落盘。 |
| `anonymize_border` | 函数 | `tools.py` | 把图像四角（或上/下边条）置零，去掉烧录的文字信息。 |
| `texture_map` | 函数 | `tools.py` | 生成纹理特征图（局部窗口统计），返回与影像同尺寸的浮点体积。 |
| `feature_heatmap` | 函数 | `tools.py` | 特征热图：行=样本，列=特征，z-score 后显示，用于一眼看出批次效应。 |
| `save_figure` | 函数 | `tools.py` | 统一保存图（300dpi）。 |
| `anonymize_file` | 函数 | `tools.py` | 文件级脱敏：读 NIfTI → 遮盖 → 写回。图片（jpg/png）走 PIL。 |

## 依赖

`nibabel`、`numpy`、`pandas`、`scipy`、`sklearn`

## 对外导出（`__init__.__all__`）

`Volume`、`read_nifti`、`write_nifti`、`load_any`、`read_dicom_series`、`preprocess_case`、`resample_to_spacing`、`resample_like`、`normalize`、`crop_to_mask`、`denoise`、`super_resample`、`multi_region`、`ring_mask`、`habitat_partition`、`ith_score`、`check_geometry`、`ExtractConfig`、`extract_case`、`extract_with_pyradiomics`、`summarize`、`build_feature_table`、`merge_clinical`、`case_id_from_name`、`select_features`、`icc_filter`、`variance_filter`、`corr_prune`、`univariate`、`lasso_select`、`train_classification`、`train_survival`、`train_multiclass`、`rad_score`、`concordance_index`、`build_report`、`radiomics_report`、`feature_heatmap`、`texture_map`、`anonymize_border`、`anonymize_file`、`RadiomicsConfig`、`run_pipeline`、`discover_cases`、`coverage`、`summary_text`、`parity_table`、`write_markdown`、`write_parity`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
