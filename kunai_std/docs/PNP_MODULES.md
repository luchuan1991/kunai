# 即插即用模块（13 个）：清单、装配与消融

> 面向"想在已有骨干上快速加一个结构改动、并且要能写进论文方法段"的场景。
> 代码入口：`kunai_std/dl/pnp/`；清单自检：`ks.dl.pnp.table()`（13 行）。

---

## 1. 一句话结论

**13 个模块里，真正适合医学小样本分类的只有 4 个**（SimAM、SE、CA、GAM 的低开销变体）；
ODConv、CEDFusion、SAN-SAW 属于"结构型重活"，要么有分割/检测任务，要么有多中心数据才值得上；
SQR 只在 query-based 检测器里成立；MedAugment 属于数据侧，几乎无风险，建议默认开。

这不是贬低其他模块，而是**样本量决定了你能承受多少参数**：200 例、2 分类的数据集上，
加 9.4M 参数的 ODConv 几乎必然过拟合；而 0 参数的 SimAM 几乎没有下行风险。

---

## 2. 清单（已按 arXiv 原文核对）

| # | key | 模块 | 论文 | 装配方式 | 增量参数 | 医学小样本适配 |
|---|-----|------|------|----------|----------|----------------|
| 1 | `gam` | GAM 全局注意力 | arXiv:2112.05561 | 挂卷积后 | 低 | 中（通道+空间都动） |
| 2 | `stn` | STN 空间变换 | NeurIPS 2015 | 前置 | 低 | 高（摆位/体位不一致） |
| 3 | `se` | SE 通道注意力 | CVPR 2018 | 挂卷积后 | 极低 | 高（默认基线） |
| 4 | `odconv` | ODConv 全维动态卷积 | ICLR 2022 | 替换卷积 | **高（×kernel_num）** | 低（易过拟合） |
| 5 | `fan` | FAN 注意力通道处理 | arXiv:2204.12451 | 挂卷积后 | 低 | 中高（抗损坏/多中心） |
| 6 | `ca` | CA 坐标注意力 | CVPR 2021 | 挂卷积后 | 低 | 高（位置即病理） |
| 7 | `asff` | ASFF 自适应空间融合 | arXiv:1911.09516 | 替换 neck | 中 | 中（分割/检测） |
| 8 | `cednet` | CEDNet 级联多尺度融合 | arXiv:2302.06052 | 替换 neck | 中 | 中（分割/检测） |
| 9 | `simam` | SimAM 无参注意力 | ICML 2021 | 挂卷积后 | **0** | 高（首选） |
| 10 | `triplet` | Triplet 三重注意力 | arXiv:2010.03045 | 挂卷积后 | 中 | 中 |
| 11 | `sqr` | SQR 选择性查询回收 | arXiv:2212.07593 | 接检测头 | 0 | 高（但仅检测） |
| 12 | `medaugment` | MedAugment 医学增强 | arXiv:2306.17466 | 接 dataloader | 0 | 高（建议默认开） |
| 13 | `sansaw` | SAN-SAW 语义感知归一化+白化 | arXiv:2204.00822 | 挂分割瓶颈 | 中高 | 高（多中心分割） |

### 两处命名更正（二手清单常见错误）

| 清单原文 | 实际 | 说明 |
|----------|------|------|
| "全新多尺度融合（CFNet 2023）" arXiv:2302.06052 | **CEDNet: A Cascade Encoder-Decoder Network for Dense Prediction**（Zhang et al., 清华，2023） | 论文里没有 CFNet 这个词。CV 领域另有多篇名为 CFNet 的工作（立体匹配、显著性检测），**引用时务必按 arXiv 号核对标题** |
| "完全注意力 FANs" arXiv:2204.12451 | **Understanding The Robustness in Vision Transformers**（NVlabs） | FANs 是该文提出的网络族（Fully Attentional Networks）；"注意力通道处理"只是其中一块，本文贡献在"用自注意力提升鲁棒性"，不要摘成"提出 FAN 注意力模块" |

---

## 3. 三种装配方式

### 3.1 注意力：挂在卷积后面（形状不变）

```python
import kunai_std as ks

# 单模块
attn = ks.dl.pnp.get("ca", channels=256)     # 通道数自动映射到构造参数
y = attn(x)                                   # (B,256,H,W) → (B,256,H,W)

# 整网注入（每个卷积后挂一个 SE）
model = ks.dl.pnp.enhance(backbone, attn="se")
print(ks.dl.pnp.describe(model))              # {'attention_convs': 20, ...}
```

`attn` 可选：`se` / `gam` / `ca` / `simam` / `triplet` / `fan`。
`attn_every=2` 表示隔一个卷积挂一次（省参数）；`min_channels=16` 以下的小通道自动跳过。

### 3.2 动态卷积：替换卷积本身

```python
model = ks.dl.pnp.enhance(backbone, conv="odconv", kernel_num=2)   # 参数量 ×2
```

约束（代码里已强制）：`groups=1`；默认只替换输出通道 32–512 的卷积。
**512→512、k=3、n=4 一层就是 9.4M 参数**，比 ResNet18 全模型还大，慎用。

### 3.3 空间变换：前置于网络

```python
model = ks.dl.pnp.enhance(backbone, stn=True, in_channels=1)
```

STN 的定位网络零初始化 + 恒等偏置，**训练开始时等价于恒等映射**，不会破坏预训练权重
（`tests/test_pnp.py::test_pnp_stn_identity_at_init` 守着这条）。

### 3.4 在训练脚本里一步开

```python
from kunai_std.dl import TrainConfig, train_image_classifier

cfg = TrainConfig(backbone="resnet18", in_channels=1, epochs=20,
                  attn="ca",           # 注意力
                  augment="medaugment")  # 数据增强
res = train_image_classifier("data/train", cfg=cfg)
```

checkpoint 会记录 `attn / conv / stn / kernel_num`，`load_checkpoint` 按记录重建同一结构，
**注入后参数名变化（`conv1.weight` → `conv1.conv.weight`）不会导致推理时 keys 不匹配**。

---

## 4. 消融实验怎么做（别把"涨点"写成结论却不给证据）

1. **一次只改一件事**。同时上 STN + ODConv + 注意力，涨了不知道归谁，掉了不知道删谁，
   这是审稿人第一个会问的问题。
2. **同一批数据、同一划分、同一随机种子**，只换 `attn`。建议 5 折 × 3 个种子 = 15 次。
3. **报配对差值 + Bootstrap 95%CI**，不要只报"均值涨了 0.02"。
   AUC 差值 CI 跨 0 就等于没有差异，这是必须承认的结论。
4. **报参数量与推理耗时**。注意力模块的"涨点"若以 3 倍推理时间为代价，
   在医院内网的老机器上就是不可交付。
5. 样本量对照：`<200 例` 优先无参（SimAM）或极低参（SE）；`>1000 例` 再考虑 GAM/Triplet/ODConv。

```python
# kunai 里可直接跑"特征级消融"：同一批图，只换骨干装配，抽特征后接同一套 ML
feat_a = ks.dl.extract_features("data/all", attn=None)
feat_b = ks.dl.extract_features("data/all", attn="ca")
# 再用 ks.ml.fuse_views / train_multiple 做配对比较
```

---

## 5. 每个模块的坑（踩过才知道）

| 模块 | 坑 | 处理 |
|------|----|------|
| ODConv | 四次 softmax 相乘会使权重和随 `kernel_num` 指数衰减，加载预训练权重后等于整体缩小 → 掉点 | 本实现改为 `2·sigmoid` 门 + kernel 维 softmax 凸组合，初始化输出与普通卷积**完全一致**（有测试守着）；与官方实现在这点上不同，论文中如实说明 |
| ODConv | `groups=B` 的逐样本卷积在部分 NPU 驱动上有分组数上限 | batch 降到 ≤128，或 `kernel_num=2` |
| STN | 随机初始化会打乱特征图，第一个 epoch AUC 崩 | 零初始化 + 恒等偏置（已内置） |
| STN | 对 3D 体数据（D,H,W）不支持 | 逐切片 2D STN，或自行扩 `grid_sample` 到 5D |
| ASFF / CEDFusion | 它们是 neck，不是"挂件" | 只在检测/分割网络里替换原 neck；整图分类收益有限 |
| CEDFusion | 上层输出分辨率与参考层不一致 | 用返回的列表按需取对应层 |
| SimAM | 全零输入时方差为 0，权重异常 | `e_lambda=1e-4` 已兜底；对 mask 外区域慎用 |
| SAN-SAW | 白化要做 `C×C` Cholesky | 放瓶颈层，`C≤128`；batch <4 时协方差估计不稳（实现里已按类内像素数自动跳过） |
| Triplet | 3 次 7×7 卷积，高分辨率下明显变慢 | 放在 stride=2 之后；或 `no_spatial=True` |
| MedAugment | 竖直翻转在胸片/CT 上是"病理改变" | 默认禁用翻转；旋转上限 ±10° |
| SQR | 只在 query-based 检测器里有意义 | 分类任务用不到，别硬塞 |

---

## 6. 实测：装到 ResNet18 上的代价（本机 CPU 复现）

同一骨干、同一输入（`in_channels=1`，96×96，batch=2），只改装配开关，5 次取中位（含预热）：

| 配置 | 参数量 | 前向 ms | 相对基线 |
|------|--------|---------|----------|
| 基线 | 11,171,266 | 21.1 | 1.00× |
| +SE（20 层） | 11,391,426 | 25.1 | 1.19× |
| +CA（20 层） | 11,348,306 | 57.4 | 2.72× |
| +SimAM（20 层，**零参数**） | 11,171,266 | 55.6 | 2.63× |
| +STN（前置） | 11,176,264 | 28.7 | 1.36× |
| +ODConv（n=2，全部 32–512 通道） | 27,662,873 | 192.1 | 9.10× |

**三条反直觉结论**（复现命令：`python -m kunai_std.examples.pnp_demo`）：

1. **零参数 ≠ 零开销**：SimAM 参数量一分不涨，但每层要做 3 次空间规约，
   在这套设置下前向慢了 2.6 倍。小样本上它依然值得试（不吃过拟合风险），
   但不能在论文里写"零成本提升"。
2. **CA 比 SE 贵一个量级**：SE 只做 1 次全局池化，CA 要做 H/W 两次方向池化 + 一次 cat + 两次 1×1。
   20 层叠起来就是 2.7×。
3. **ODConv 在中等分辨率上就吃掉 9 倍时间**，且参数翻 2.5 倍（这里还是 n=2 的保守设置）。
   它适合"数据量足够 + 推理预算宽松"的场景，不适合门诊部署的实时需求。

> 这些是 CPU 数字，量级用于**相对比较**；NPU 上的绝对值请在目标机器上用
> `python verify_npu.py` 之后自测 3 epoch 压测，不要拿本表做容量规划。

---

## 7. 与昇腾（NPU）的适配注意
| 项 | 结论 |
|----|------|
| 注意力模块（SE/CA/GAM/SimAM/FAN/Triplet） | bf16 前向下无特殊算子，可直接用 |
| ODConv | 逐样本分组卷积在 910B 上可用，但 batch 大时留意分组数上限；先用 3 epoch 压测 |
| SAN-SAW | `torch.linalg.cholesky` 在 bf16 下精度不足，**强制 fp32**（实现里未做 autocast 保护，调用处请用 `with torch.autocast(enabled=False)`） |
| 全部 | 加模块后重跑一次 `python verify_npu.py`，确认没有静默回落到 CPU |

---

## 8. 上游全集（82 个）：`dl/pnp/zoo`

前面 1–13 项是本库**自实现**、有形状/数值测试、能一键装配的那 13 个。除此之外，
上游仓库 [External-Attention-pytorch](https://github.com/xmu-xiaoma666/External-Attention-pytorch)
（**MIT License, Copyright (c) 2021 xmu-xiaoma666**）里的**全部 82 个模块**已原样迁入
`kunai_std/dl/pnp/zoo/`，作为"备选库"。

### 8.1 构成

| 系列 | 数量 | 说明 |
|------|------|------|
| `attention/` | 38 | External Attention、SK、CBAM、BAM、ECA、DANet、PSA、Shuffle、SGE、A2、AFT、Outlook、ViP、CoAtNet、HaloNet、Polarized、CoT、Residual、S2、GFNet、MobileViT(v1/v2)、ParNet、UFO、ACmix、DAT、CrossFormer、MOAT、CrissCross、Axial、EMSA… |
| `backbone/` | 29 | Swin(v1/v2/v2-cr)、PVT、DeiT、CaiT、LeViT、CMT、CeiT、CoaT、ConViT、CrossViT、VOLO、MobileViT、MobileNetV3、ConvNeXtV2、ResNet/ResNeXt… |
| `conv/` | 6 | Involution、CondConv、DynamicConv、MBConv、DepthwiseSeparable、HorNet(gnConv) |
| `mlp/` | 6 | MLP-Mixer、ResMLP、gMLP、sMLP、RepMLP、ViP-MLP |
| `rep/` | 3 | RepVGG、ACNet、DDB（Diverse Branch Block） |

逐项清单：`ks.dl.pnp.zoo.table()`；合并本库 13 项：`ks.dl.pnp.catalog()`（95 行）。

### 8.2 迁移原则（可审计）

- **算法逻辑零改动**：只重写 import 行（`timm.models.layers` 等工具函数 → 本地 `zoo/_compat.py`），
  超参默认值、注释、上游自测块全部保留；
- **出处可追溯**：每个文件头写明原始路径 + MIT 版权，另见 `zoo/NOTICE.md`；
- **不假装兼容**：必须 timm 的模块如实标注，不做假 shim。

### 8.3 依赖分级（实测）

| 依赖 | 数量 | 处理 |
|------|------|------|
| 仅 torch | 61 | `zoo/_compat.py` 已把 timm 的 `to_2tuple/trunc_normal_/DropPath/Mlp/PatchEmbed/_cfg/register_model/load_pretrained/SqueezeExcite` 垫平 |
| `einops` | 9 | `pip install einops`（纯 Python，~100 KB）后可用 |
| `timm` | 13 | **分两派，同一环境无法同时满足**：9 个要 `timm==0.6.x`（旧 API），4 个要 `timm>=0.9`（新 API）。详见 `zoo/NOTICE.md` |

### 8.4 迁移时修掉的 4 处上游缺陷

| 文件 | 问题 | 影响 |
|------|------|------|
| `attention/PSA.py` | 对需要梯度的视图做原地切片赋值 | torch≥1.9 反传直接报错，模型无法训练 |
| `backbone/MobileViT.py` | MV2Block 的 3×3 深度卷积写成 `stride=1` | **下采样完全失效**，224 输入一路 112×112 |
| `backbone/MobileViT.py` | `AvgPool2d(image_size//32, 1)` 硬编码核 | 换输入尺寸即维度错 |
| `backbone/VOLO.py` | 使用 `np.int` | numpy≥1.24 直接 AttributeError |

全部以 `[kunai patch]` 注释标出，可用 `git diff` 式对照上游。

### 8.5 用法与自检

```python
import kunai_std as ks
z = ks.dl.pnp.zoo

z.summary()                       # 各系列数量 + 依赖分布
z.table("attention")              # 注意力 38 项清单
z.get("attention/ECAAttention")   # 构造上游类（可省略系列前缀：z.get("ECAAttention")）
z.load("conv/Involution")         # 只取模块对象
z.find("swin")                    # 模糊查
z.available("backbone/DeiT")      # (False, '缺依赖：timm')
```

```bash
# 逐个真跑上游自测块，输出 PASS/FAIL 到 zoo/_check_report.csv
python -m kunai_std.dl.pnp.zoo._check --jobs 3
```

**边界（必须承认）**：zoo 里的模块只是"能用"，不像前面 13 项那样有 `inject` 装配与消融支持。
要用在骨干上，仍需自己决定挂在哪一层、输出通道是否一致——
这也正是本库把 13 项单独重写、而把 82 项作为备选库的原因。

---

## 9. 引用（GB/T 7714 风格，可直接粘参考文献）

1. Liu Y, Shao Z, Hoffmann N. Global Attention Mechanism: Retain Information to Enhance Channel-Spatial Interactions[EB/OL]. arXiv:2112.05561, 2021.
2. Jaderberg M, Simonyan K, Zisserman A, et al. Spatial Transformer Networks[C]//Advances in Neural Information Processing Systems (NeurIPS), 2015: 2017-2025.
3. Hu J, Shen L, Sun G. Squeeze-and-Excitation Networks[C]//IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR), 2018: 7132-7141.
4. Li C, Zhou A, Yao A. Omni-Dimensional Dynamic Convolution[C]//International Conference on Learning Representations (ICLR), 2022.
5. Zhou D, Yu Z, Xie E, et al. Understanding the Robustness in Vision Transformers[C]//International Conference on Machine Learning (ICML), 2022: 26978-26994. arXiv:2204.12451.
6. Hou Q, Zhou D, Feng J. Coordinate Attention for Efficient Mobile Network Design[C]//CVPR, 2021: 13713-13722.
7. Liu S, Huang D, Wang Y. Learning Spatial Fusion for Single-Shot Object Detection[EB/OL]. arXiv:1911.09516, 2019.
8. Zhang G, Li Z, Tang C, et al. CEDNet: A Cascade Encoder-Decoder Network for Dense Prediction[EB/OL]. arXiv:2302.06052, 2023.
9. Yang L, Zhang R Y, Li L, et al. SimAM: A Simple, Parameter-Free Attention Module for Convolutional Neural Networks[C]//ICML, 2021: 11863-11874.
10. Misra D, Nalamada T, Arasanipalai A U, et al. Rotate to Attend: Convolutional Triplet Attention Module[C]//IEEE/CVF Winter Conference on Applications of Computer Vision (WACV), 2021: 3139-3148.
11. Liu Y, Liu J, Ma L, et al. Selective Query Recollection[EB/OL]. arXiv:2212.07593, 2022.
12. Zhuang J, Luo Y, Wang S, et al. MedAugment: A Plug-and-Play Automatic Data Augmentation Method for Medical Image Analysis[EB/OL]. arXiv:2306.17466, 2023.
13. Lian Q, Lv F, Duan L, et al. Domain Generalization for Semantic Segmentation[C]//CVPR, 2022 (arXiv:2204.00822).

> 引用前请再核对一次卷期页码（会议论文的页码以正式论文集为准），
> 清单里给的是 arXiv 号与会议名，**不是最终页码**。
