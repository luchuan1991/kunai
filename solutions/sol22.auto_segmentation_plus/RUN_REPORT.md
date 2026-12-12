# sol22 跑通报告

> 方案：自动勾画+（2D/3D 自动分割）
> 路径：`solutions/sol22.auto_segmentation_plus`
> 日期：2026-08-16

## 结论

**data → train → eval → infer 四阶段全部跑通**（3D 分割，VNet）。本机 CPU 冒烟验证完整链路，正式训练应上 2 号机 GPU。

## 运行方式

```bash
cd solutions/sol22.auto_segmentation_plus
PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg python main.py --mode data
python main.py --mode train   # 3D 分割训练 + 推理（本机 CPU 冒烟用 max2use=24 样本）
python main.py --mode eval    # Dice/mIoU 评估
python main.py --mode infer   # 独立推理入口
```

venv：`meddl-cpu`（py3.13.14, torch 2.13.0+cpu, monai 1.6.0）。

## 数据与配置

- 数据：`E:/kunai/data/imaging/CT`（images/masks 各 237，CT 160×160×20，mask 标签 0/1）。
- 模型：VNet（3D 分割，4560 万参数），num_classes=2，roi_size=[48,48,16]。
- 冒烟：`max2use: 24`（限样本）+ 5 epoch；正式训练删掉 max2use、epochs 调 60-90 上 GPU。

## 结果（冒烟）

- 训练：5 epoch，train 22 / val 2，best val mean-dice=0.0418（**随机初始化、无预训练、5 epoch 冒烟，仅验证链路**）。
- 推理：237 样本 pred mask → `models/VNet/infer/`。
- 评估：`results/metrics.csv` → VNet 全样本 Dice=0.0456, mIOU=0.0237。

> 说明：dice 低属预期（随机权重 + 5 epoch + 22 样本），非代码问题。正式建模用完整 237 样本 + 60-90 epoch + 2 号机 GPU。

## 关键产物

- `models/VNet/VNet.pth`（182MB）、`models/VNet/infer/*.nii.gz`（237 个预测 mask）。
- `results/metrics.csv`（模型级 Dice/mIoU）、`results/metrics_details.csv`（逐样本）。

## 为跑通做的修复

### 库内（zkey_open，补齐 segmentation3D 模块，全库受益）
- 新增 `zkey_algo/segmentation3D/`（4 文件）：
  - `modelzoo/run_3dsegmentation.py`：3D 分割训练引擎（`main(params)`）+ `Seg3DDataset` + `build_seg_model`（monai VNet/UNet/UNETR/SegResNet，DiceCELoss，best-dice 保存）。
  - `modelzoo/eval_3dsegmentation.py`：`init(model_name, model_path, num_classes)` + `inference(data, model, transform, device, roi_size, save_dir)`（sliding/整卷推理 + nibabel 保存）。
- **monai 3D 维度约定 `(B, C, H, W, D)`**：nibabel 读 (H,W,D) → resize 到 roi_size → 保持 (C,H,W,D)，mask 保留 channel 维 (1,H,W,D) 供 DiceCELoss one-hot。曾踩 (C,D,H,W) permute 错误 + mask 缺 channel 维两处坑。

### 方案内（sol22）
1. `config.yaml`：补 `seg_type: 3d`（原缺，main 默认走 2d_coco 会误入 2D 分支）、`roi_size`、`max2use`。
2. `train.py`：`run_3d_segmentation` 内 `class Params` 的同名赋值（`roi_size = roi_size` 等）在 class 作用域无法访问外层函数局部变量 → NameError，改为 class 体内直接 `get_param(...)`；加 `max2use`。
3. `eval.py`：`run_3d_eval` 的 `import SimpleITK`（venv 缺）→ `nibabel`；`groupby('model').agg('mean')` 对字符串 ID 列报 TypeError → `groupby('model')[['Dice','mIOU']].mean()`。

## 备注
- 本机为 CPU 冒烟（跑通验证），VNet 正式建模必须上 2 号机 GPU（`C:/ProgramData/Anaconda3/envs/kunai`，torch2.7.1+cu118）。
- 若切换 2D 分割（fcn/deeplab/unet），`segmentation` 模块目前为空目录，仍需补齐（本方案按 config 走 3D）。
