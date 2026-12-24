---
name: kunai-dl-line
description: 深度学习能力线的选型与避坑：图像分类训练、批量推理、深度特征抽取、Grad-CAM、即插即用注意力装配、2D U-Net 分割流水线、上游模块备选库。触发词：深度学习、图像分类、CNN、ResNet、训练模型、批量推理、深度特征、迁移学习、Grad-CAM、热力图、可解释性、注意力、SE、SimAM、ODConv、STN、U-Net、分割、自动勾画、掩膜、Dice、HD95、nnU-Net、昇腾、NPU、混合精度、自监督、扩散模型、DDP。
category: kunai-line
line: dl
version: 1.0.0
disable-model-invocation: false
---

# kunai-dl-line — 深度学习能力线

完整子命令与参数：`kunai-std dl --help`。不要手抄命令清单，registry 是唯一真相。
注意 CLI 只暴露 `train` / `predict` / `features` / `gradcam` / `seg-prepare` / `seg-train` / `seg-predict`；
`pnp` `enhance` `zoo` `catalog` `seg_metrics` 与四个缺口命令（`g1_ssl` `g2_report` `g3_diffusion` `g12_ddp`）只能走 Python API（`ks.dl.*`）。

## 命令怎么敲（registry ≠ CLI）

`registry`（`kunai_std/core/registry.py`）登记的是**能力清单**，是唯一真相；
但 **CLI 只暴露其中一部分子命令**，个别能力的 CLI 名字还与 registry 不同。
照 registry 名直接敲 `kunai-std dl <名字>` **可能报未知命令**。

正确的做法：

1. **先看 CLI 实际有什么**：`kunai-std dl --help`（这是命令名的唯一权威）
2. **CLI 里没有的能力走 Python API**：
   ```python
   import kunai_std as ks
   ks.dl.<函数名>(...)      # 函数名见 registry 的 entry 字段
   ```
3. **不确定就走智能体**：让 `kunai-std agent plan "<你的问题>"` 给出建议工具。

本技能正文里用到的命令名取自 registry，**敲之前先在 `--help` 里确认一次**。

## 决策树

| 场景 | 用什么 | 备注 |
|---|---|---|
| 图像分类训练 | `train` | 目录约定 `data/train/classA/*.png`，CT/MRI 用 `in_channels=1` |
| 批量推理出概率表 | `predict` | 出「文件 + 各类概率 + 预测」CSV，可直接进统计软件算 AUC |
| 抽深度特征供组学融合 | `features` | 全局池化向量 → `f0000`… CSV，回 `radiomics select` 或 `ml fusion` |
| Grad-CAM 可解释性 | `gradcam` | 给 `mask` 会顺带算定位指标 |
| 给现成骨干装模块 | `pnp`（看清单）/ `enhance`（装配） | 三个开关：`attn` `conv` `stn` |
| 上游 82 个模块当备选库 | `zoo`（分系列/依赖）/ `catalog`（13+82 合并 95 行） | 只保证能跑，没有装配 |
| 分割流水线四阶段 | `seg_prepare` → `seg_train` → `seg_predict` → `seg_metrics` | `seg_prepare` 与 `seg_metrics` 不需要 torch（体检与评价），中间两个要 |
| 自监督/报告生成/扩散/DDP | `g1_ssl` `g2_report` `g3_diffusion` `g12_ddp` | 缺口复现入口，默认 `demo=True` |

分割是影像组学的前置：`radiomics` 要掩膜，没掩膜就先跑这条流水线。

## 红线（违反会让结论失效或直接跑不起来）

1. **显式指定设备不可用时报错，不静默降级。** `KUNAI_DEVICE` / `--device` 取 `auto`（npu→cuda→cpu）、`npu:0`、`cuda:0`、`cpu`。写了 `npu:0` 而 `torch.npu` 不可用会直接抛错 —— 这是好事，别改成 fallback，否则你以为在昇腾上跑，其实在 CPU。
2. **昇腾三件套**：bf16 而非 fp16（910B 对 bf16 支持最好）；`pin_memory=True` 在 NPU 上直接报错；每轮 `npu.synchronize()` 否则计时失真、HBM 不释放。
3. **`amp` 只在 NPU 上真正生效**（`amp = cfg.amp and kind == "npu"`）。CUDA 上别以为自己在跑混合精度。
4. **选模不是只看 AUC。** AUC 是秩统计量，易分任务首轮就饱和；实现把 AUC 量化到 1e-6 后比较，平局看 `val_logloss`。若出现「概率塌陷」警告（AUC≥0.9 但全部判同一类），排序对而绝对风险全错，定阈值一个阳性都抓不到 —— 加大轮数、学习率降到 1e-4。
5. **checkpoint 记录了 `attn/conv/stn/kernel_num`。** `load_checkpoint` 按记录重建结构。注入过模块的模型若用裸 `build_model` 加载会报 missing/unexpected keys —— 这是"训练能用、推理炸了"最常见的原因。
6. **小样本（<200 例）优先 `simam`（零参数）或 `se`。** 多中心分割才上 `sansaw`；ODConv 在 200 例分类任务上大概率过拟合。**一次只加一种模块**，配 5 折 × 3 种子的配对 Bootstrap 再下结论；AUC 差值 CI 跨 0 就是没有差异。
7. **zoo（82 个上游）只保证能跑，不提供 `inject` 装配。** 13 项自实现才有测试与一键装配。依赖分级实测：61 个只需 torch、9 个需 `einops`、13 个需 `timm`，且 timm 分旧派（0.6.x，9 个）与新派（≥0.9，4 个），**同一环境无法同时满足**。
8. **坐标约定：`Volume.data` 是 `(x, y, z)`，层在最后一维。** 切片是 `data[:, :, k]`，不是 `data[k]`。
9. **HD95 口径**：两 mask 各取表面体素（3×3 腐蚀后取差集），互算欧氏距离（按 spacing 采样），取两方向 95 分位的**较大值**（保守）。任一方为空返回 nan，别当成 0。
10. **不做 nnU-Net 的自动配置**（自适应 patch/深度/归一化都没有）。要 SOTA 精度请用 nnU-Net；本线定位是"能在医院服务器跑起来、结果可复现"。2D 切片而非 3D 是有意的：3D 在 512×512×N 上显存吃不下，且单中心几十例极易过拟合。
11. **Grad-CAM 是模型注意力，不是病灶标注。** 热力图分辨率由最后特征图决定（ResNet18 下采样 32 倍，输入 64 时只有 2×2，插值回来就是四块色块），要定位就得让输入尺寸大到特征图至少 7×7（约 224）。不能给患者看。

## 数值验证记录

- pnp 13 项按 arXiv 原文逐条核对，**更正两处二手清单错误**：arXiv:2302.06052 是 **CEDNet**（级联编码-解码）而非 CFNet；arXiv:2204.12451 是 **Understanding the Robustness in Vision Transformers**（FANs 是该文提出的网络族），不要摘成"提出 FAN 注意力模块"。测试断言清单恰为 13 项且 `cednet` 标注「非 CFNet」。
- zoo 清单断言 82 项、attention 38 / backbone 29 / conv 6 / mlp 6 / rep 3，合并 `catalog` 为 95 行。迁移时修掉 4 处上游缺陷（PSA 对需梯度视图做 inplace 切片、MobileViT 下采样失效 + 池化硬编码、VOLO 的 `np.int`），全部以 `[kunai patch]` 标出。
- 装配代价实测（ResNet18、`in_channels=1`、96×96、batch=2、CPU、5 次取中位）：基线 11,171,266 参数 / 21.1 ms；+SE 11,391,426 / 25.1 ms（1.19×）；+CA 11,348,306 / 57.4 ms（2.72×）；+SimAM 11,171,266 / 55.6 ms（2.63×）；+STN 11,176,264 / 28.7 ms（1.36×）；+ODConv(n=2) 27,662,873 / 192.1 ms（9.10×）。**零参数 ≠ 零开销**，别在论文里写"零成本提升"。这些是 CPU 数字，只用于相对比较，容量规划请在目标机器上自测。
- 分割：球体平移 2 体素 → HD95 必须落在 2 mm（1.9–2.1）；Dice 空对空记 1、一空一满记 0。
- Grad-CAM 定位：随机热力图 `energy_enrichment`≈1.0，热力图落在病灶上时 >10，`top_precision`>0.6；峰值挪一格对富集倍数影响 <3% —— **富集倍数是唯一能跨病灶大小比较的判据**，`peak_in_mask` 太脆。

## 依赖说明

| 命令 | 需要 |
|---|---|
| `pnp` `zoo` `catalog` | 无（只读清单与元数据，不 import torch） |
| `seg_prepare` `seg_metrics` | `scipy`（Dice/HD95/后处理/切片筛选都是纯 numpy/scipy） |
| `train` `predict` `features` `gradcam` `seg_train` `seg_predict` `g1` `g2` `g3` `g12` | `torch`（昇腾另需 `torch_npu` 与 CANN） |
| zoo 部分模块 | 另需 `einops`（9 个）或真 `timm`（13 个） |

内网装不上 torch 时，先跑 `seg_prepare` 摸清数据配对，再决定要不要装 GPU 环境。

## 什么时候不该用这条线

- **要手工特征 + 统计建模** → `radiomics` 线；本线 `features` 出的是深度特征，两者不可混在同一张特征表里冒充同一来源。
- **表格数据** → `ml` 线。
- **要 SOTA 分割精度** → nnU-Net。
- **要统计推断**（P 值、CI、假设检验）→ 回 `stats` 线；本线的验证指标只给 Bootstrap CI。
- **3D 全卷积 / 病理弱监督 WSI** → 本线不做，走主仓 `meddl`。

## 产出

`runs/<run_id>/`：`tables/`（predictions、features、history）、`figures/`、`metrics.json`、`summary.md`；
训练另存 `best.pth`（含装配配置）；分割 `seg_predict` 输出 NIfTI 掩膜，可直接进影像组学。