# sol42. 深度学习 + 影像组学融合的生存分析

> 本说明依据本目录 `config.yaml` 整理（2026-11-29 补）。参数以配置为准，运行前请按本机数据路径核对。

## 方案定位

把**深度特征**与**手工影像组学特征**融合后做生存分析：手工特征可解释、深度特征表达力强，
两者拼接后通常比单用其一更稳。终点为总生存（OS）。

与同号 `sol42.radiomics-single_multi_center-survival_analysis-clinical`
（纯影像组学 + 临床）是**两套不同方案**，仅编号相同——本条多了深度学习分支。

## 配置要点（取自 config.yaml）

| 项 | 值 | 含义 |
|---|---|---|
| `event_col` | `OS` | 事件状态列（1=死亡/事件，0=删失） |
| `duration_col` | `OStime` | 随访时间列 |
| `data_pattern` | `demo_data/crop3d` | 3D 裁剪后的图像目录 |
| `dl_sel_model` / `model_name` | `ShuffleNet` | 深度主干（轻量、适合小样本） |
| `subsets` | `[train, val, test]` | 三段划分，test 独立留出 |
| `extractor_settings.with_fd` | `False` | 一阶统计特征：关闭 |
| `extractor_settings.with_top` | `False` | 纹理特征：关闭 |
| `extractor_settings.with_hessian` | `False` | Hessian 特征：关闭 |
| `pvalue` | `0.05` | 手工特征初筛阈值 |
| `epoch` | `3` | 训练轮数 |

## 需要注意的两个矛盾点（运行前必须先定）

1. **`extractor_settings` 三个开关全为 `False`** —— 意味着手工组学特征实际不会提取，
   此时"融合"退化为"纯深度学习"。若要做真正的融合，需至少打开 `with_top`（纹理）。
2. **`pvalue: 0.05` 做特征初筛再用同一数据集建模** —— 会引入选择偏倚、AUC 虚高。
   正确做法是在**训练集内**筛选，或改用 LASSO / 交叉验证内筛选。
   投稿时这一点必被追问。

## 运行前提

1. `demo_data/` 是演示数据；换真实数据时需同时替换 `clinic_file`、`crop3d` 与 `split_info`。
2. `label_file` 用反斜杠 `split_info\label-RND-0.csv`，在 Linux/mac 上需改成正斜杠。
3. 生存分析要求 `OStime` 单位为月且**已按统一口径换算**，混用日/月是最常见的错误来源。

## 目录说明

```
sol42.deep-radiomics-survival/
├─ config.yaml          主配置（生存任务 + 深度特征）
├─ custom_settings/     模态模板（CT/MR/PET/US）
├─ data/                临床表（clinical.csv、statics.csv）
├─ demo_data/           演示数据与标签
├─ dl_models/           深度权重输出
└─ split_info/          train/val/test 划分
```

## 投稿提示

- 生存类模型必须报 **C 指数 + 时间依赖 AUC + 校准**，只报 C 指数不够。
- 融合模型要给出**消融**（仅临床 / 仅组学 / 仅深度 / 融合），否则无法证明融合有价值。
- `test` 集只能用一次。若反复调参后看 test 结果，test 实际上已变成验证集。
