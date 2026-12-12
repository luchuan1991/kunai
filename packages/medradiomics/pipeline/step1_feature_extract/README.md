# Step 1 特征提取

目标：读取 `queue_manifest.json` 中已经匹配好的 image / mask 队列，一键调用 PyRadiomics 提取特征。

入口：

```text
python -m pipeline.step1_feature_extract.extract_features --manifest results/queue_manifest.json
```

输入要求：

```text
Image: 预处理后的逐通道 2D/3D 标量 .nii.gz
Mask:  与通道绑定的正整数离散 labelmap .nii.gz
Mask label: 默认提取全部正整数 label；只有显式专家配置才限定单个 label
```

输出：

```text
features.csv
feature_extraction_summary.json
feature_extraction_parameters.json
```

`feature_extraction_summary.json` 会记录样本量、总特征维度、通道、ROI 标签和 `featureTypeCounts`。
`feature_extraction_parameters.json` 记录每个实际执行 profile、2D/3D 适配、参数哈希和专家覆盖来源。
页面 02 模块会读取二者，用于展示特征类型构成图和特征矩阵。

默认不传 `--settings`：系统按 `channel_plan` 为 CT 选 25 HU 固定 bin width，为经过 ROI z-score 的
MR/超声/通用通道选 0.25 固定 bin width。`--settings` 表示人工全局覆盖，异构 profile 队列会在预检阻断。
