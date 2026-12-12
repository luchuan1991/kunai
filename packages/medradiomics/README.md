# medradiomics — 影像组学全流程包

> 从黄老师影像组学系统（`C:/baidunetdiskdownload/hs`）收纳的 kunai 第 12 个核心包。
> 与 `radiomics/` 目录（独立可运行的教学系统）同源，此处为**标准化包版本**（可 `pip install` / `import`）。

## 结构

```
medradiomics/
├── pipeline/               # 完整数据流（79 py）
│   ├── run_pipeline.py     #   CLI 入口（--experiment --task --clinic --images --masks）
│   ├── core/               #   队列、协议、ComBat、韧性、报告、特征注册/融合
│   ├── step0_image_preprocess/   # 预处理
│   ├── step1_feature_extract/    # PyRadiomics 特征（engine: pyradiomics / fast）
│   ├── step2_feature_table/  step3_feature_selection/
│   ├── step4_modeling_validation/  step5_advanced_validation/  step6_reporting/
│   ├── step_deep_learning/   step_habitat/   step_pathology/
│   ├── step_report/          step_digital_twin/   step_stats_workbench/
│   └── ai_worker.py
├── models/                 # 模型目录（13 py）
│   ├── catalog.py          #   Backbone/权限/输入/维度注册表
│   ├── training_presets.py #   生存/分类锁定训练模板
│   ├── deep_learning/      #   MedicalNet 等
│   ├── pathology/          #   WSI 病理基础模型
│   └── nlp/                #   报告规则 NLP + Transformer
└── visualization/          # 期刊风格可视化（5 py）
    ├── presets.py          #   6 套期刊风格 × 36 配色（纯 Python）
    ├── theme.py            #   Matplotlib 主题 + 多格式导出
    ├── renderer.py         #   从 CSV/JSON 重绘统计图（ROC/校准/DCA/KM）
    └── svg_figures.py      #   SVG 示意图
```

## 快速开始

```python
from medradiomics.visualization import presets
style = presets.style_by_id("nature_series")     # 六套期刊风格

# CLI 全流程（需 PyRadiomics + SimpleITK + numpy 2.0）
python -m medradiomics.pipeline.run_pipeline \
  --experiment clinical_radiomics --task survival \
  --clinic 临床表.xlsx --images images/ --masks masks/
```

## 依赖

- 核心（`dependencies`）：numpy / scipy / pandas / scikit-learn / pyyaml
- 影像组学（`pyradiomics` extra）：pyradiomics==3.1.0 + SimpleITK + pykwalify + pywavelets + trimesh（需 numpy 2.0 匹配 wheel）
- 深度学习（`deep` extra）：torch / monai（走 2 号机 GPU）
- 报告（`report` extra）：python-docx / openpyxl
- 前端（`ui` extra）：streamlit / plotly

> 环境与计算路由（CPU 本机 / GPU 2 号机）详见 `radiomics/README-融合说明.md`。
