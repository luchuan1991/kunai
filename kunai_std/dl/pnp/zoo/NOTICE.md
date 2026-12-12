# 第三方代码来源与许可证

`kunai_std/dl/pnp/zoo/` 下的 attention / backbone / conv / mlp / rep 五个子目录，
代码来自 **External-Attention-pytorch**：

- 仓库：https://github.com/xmu-xiaoma666/External-Attention-pytorch
- 许可证：**MIT License, Copyright (c) 2021 xmu-xiaoma666**（上游 `setup.py` 声明 Apache，
  以仓库根目录 `LICENSE` 文件（MIT）为准；两者都与本项目 Apache-2.0 兼容）
- 迁移改动：**仅重写 import 语句**（`timm.models.layers` 等工具函数 → 本地 `zoo/_compat.py`
  垫片；`from model.x.y import z` → 相对导入）。算法逻辑、超参默认值、注释均保持原样。
- 每个文件头部保留原始路径与版权声明，便于逐个核对。

## 依赖分级

| 标记 | 含义 |
|------|------|
| 无标记 | 只依赖 torch，垫片已覆盖 timm 工具函数，可直接运行 |
| `einops` | 需要 `pip install einops`（纯 Python，~100 KB） |
| `timm` | 使用了 timm 内部 builder 或整模型（如 ViT/DeiT/Container/MobileNetV3），
  脱离 timm 无法运行，需 `pip install timm` 且版本需与其 API 匹配 |

实际可用状态以 `python -m kunai_std.dl.pnp.zoo._check` 的输出为准——
该脚本会逐模块执行上游自带的自测块，PASS/FAIL 均为实测结果，不做推断。

## 已修复的上游缺陷（迁移时发现，非本库引入）

| 文件 | 问题 | 处理 | 验证 |
|------|------|------|------|
| `attention/PSA.py` | `SPC_out[:,idx,:,:,:] = conv(...)` 对需要梯度的视图原地赋值，torch≥1.9 反传报 `variables needed for gradient computation has been modified by an inplace operation` | 改为先收集再 `torch.stack`，语义等价 | 前向+反传通过，输出 `(50,512,7,7)` |
| `backbone/MobileViT.py` | `MV2Block` 的 3×3 深度卷积写成 `stride=1`，导致**下采样完全失效**（224 输入一路保持 112×112，池化后维度错） | 改为 `stride=self.stride` | 三层级下采样恢复，输出 `(1,1000)` |
| `backbone/MobileViT.py` | `AvgPool2d(image_size//32, 1)` 硬编码池化核，换输入尺寸时核与特征图不匹配 | 改为 `AdaptiveAvgPool2d(1)` | 224/256 输入均正确 |
| `backbone/VOLO.py` | 使用 `np.int`（numpy 1.24 起已移除） | 替换为 `int`（2 处） | 输出 `(1,1000)` |

这些改动都在代码里以 `[kunai patch]` 注释标出，便于与上游 diff。

## 版本兼容结论（实测）

| 依赖 | 实测结论 |
|------|----------|
| 无额外依赖（仅 torch） | 61 个模块可直接跑 |
| `einops` | 9 个模块（注意力 4 + 骨干 5），纯 Python 小包，建议装 |
| `timm` | 13 个模块**分成两派**：9 个要 `timm==0.6.x`（用 `timm.models.layers`/`helpers` 旧 API），4 个要 `timm>=0.9`（用 `timm.layers` 新 API）。**同一环境无法同时满足**，按需选择 |
