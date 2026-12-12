# medtools — 医学工具集

> kunai 的科研工程化底层工具：DICOM / NIfTI 读写转换、标注、影像预处理、可视化、批次校正。
> 对应资产库影像 IO 与预处理相关章节。

## 子模块

| 子模块 | 功能 | 关键文件 |
|--------|------|---------|
| `dicom2nii/` | DICOM ↔ NIfTI 互转（`nii2dcm` 工具封装） | `nii2dcm/`、`setup.py`、`requirements.txt` |
| `annotation/` | 标注格式转换（labelme `json` → 数据集 / 影像） | `json_to_dataset.py`、`json2jpg.py` |
| `batch_correction/` | 多中心批次效应校正（ComBat）、伪多中心数据生成 | `Combat批次矫正.py`、`生成伪多中心数据.py` |
| `preprocessing/` | 医学影像前处理流水线（自动分割 / 超分 / 多部位分割） | `Module0~6.*.py` |
| `visualization/` | 结果可视化（舌象颜色与纹理分析等） | `tongue_color_texture.py` |
| `journal_style/` | **期刊风格可视化**（6 套期刊风格 × 36 配色，PNG/SVG/PDF 导出） | `presets.py`、`theme.py`、`demo.py` |

## 快速开始

```python
# DICOM / NIfTI 互转
from medtools.dicom2nii import nii2dcm   # 见 dicom2nii/ 内接口

# 批次校正（ComBat）
from medtools.batch_correction import combat   # 见 Combat批次矫正.py
```

脚本化运行（推荐，各子模块自带说明）：

```bash
cd packages/medtools
python preprocessing/Module0.ZkeySeg.py --input ct.nii.gz --output ./seg/
python batch_correction/Combat批次矫正.py --help
```

## 依赖

核心：`pydicom` / `nibabel` / `SimpleITK` / `pyradiomics` / `numpy` / `pandas` / `pillow`。
`preprocessing` 的自动分割（`Module0`）依赖私有 `zkey_seg` 接口，缺失时不影响其余子模块。

## 合规说明

内置去标识化辅助能力，处理真实患者数据须遵守 [平台合规红线](https://github.com/) 与 IRB 审批要求，
严禁在代码中硬编码患者敏感信息（PHI）。

## 设计约定

- 各子模块相对独立，可单独 `pip install -e .` 后按需 import。
- 与 `medml`（影像组学）、`meddl`（深度学习）配合，承担"数据 IO → 预处理 → 可视化"的上游职责。
