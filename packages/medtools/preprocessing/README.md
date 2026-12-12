# comp0 - MIET（医学图像处理）

医学图像工程工具箱（Medical Image Engineering Toolbox），提供医学影像的前处理与预处理能力，是组学特征提取和深度学习建模的上游基础模块。

## 模块说明

### Module0. ZkeySeg.py — 自动分割

调用 `zkey_seg` 接口对 CT/MR 图像进行多器官/组织的一键自动分割。

- **支持模态**：CT、MR
- **支持任务（tasks）**：肺部血管（lung\_vessels）、肝脏血管（liver\_vessels）、腹部器官（body）、脊椎（vertebrae）、椎体（vertebrae\_mr）等全身多部位
- **输入**：NIfTI 格式图像路径（`.nii.gz`），支持单文件或文件列表
- **输出**：对应分割 Mask 文件，保存到指定目录或原图同级 `ZkeySeg/` 文件夹

```python
zkey_seg(samples, save_dir='masks_seg', tasks='total', modal='ct', overwrite=True)
```

---

### Module1. 超分辨率采样.py — 图像超分辨率

对低分辨率医学图像进行超分辨率重建，提升图像质量，改善后续特征提取效果。

- **支持倍率**：2×、4× 等（通过 `scale` 参数指定）
- **输入**：NIfTI 格式图像（`.nii.gz`）
- **输出**：超分辨率重建后的图像文件

```python
model, device = init_super(scale=4)
inference_super(samples, model, device, scale=4, save_dir=save_dir)
```

---

### Module2. CNN-Patch2Predict.py — Patch 预测

将大尺寸医学图像（尤其是病理 WSI 或大体积 CT/MR）切分为 Patch 后逐块进行 CNN 推理，再聚合预测结果。用于解决显存限制下的全图推理问题。

```python
patch2predict(sample_dir)
```

---

### Module3. FullLungSegmentation.py — 全肺分割

专用于全肺区域的精细分割，支持 CT 图像中左右肺叶的完整提取，是肺部组学分析的前处理步骤。

---

### Module4. USSegNet.py — 超声图像分割

针对超声（Ultrasound）图像的分割网络，用于超声影像中目标区域（如甲状腺、乳腺结节等）的自动勾画。

---

### Module5. 腹部区域SegNet.py — 腹部器官分割

专用于腹部多器官分割，可识别肝脏、脾脏、肾脏、胰腺等腹部结构，生成对应 Mask 文件。

---

### Module6. 牙齿分割.py — 牙齿分割

针对口腔 CT（CBCT）图像的牙齿自动分割，逐颗牙齿生成独立 Mask，用于口腔科影像组学研究。

---

## 使用流程

```
原始 NIfTI 图像
    ↓ 超分辨率（可选）
    ↓ 自动分割（ZkeySeg / 专用分割网络）
    ↓ 生成 ROI Mask
    ↓ 进入 comp1（传统组学特征提取）或 comp4/comp5（深度学习）
```

## 依赖

- `zkey_algo.mietb.segmentation.SegmentationTools`
- `zkey_algo.mietb.super_resolution`
- `zkey_algo.mietb.patch_preprocess`
- `monai`、`torch`、`nibabel`
