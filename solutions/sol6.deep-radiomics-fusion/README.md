# sol6. 深度学习影像组学融合（2.5D 多通道）

> 本说明依据本目录 `config.yaml` 整理（2026-11-29 补）。参数以配置为准，运行前请按本机数据路径核对。

## 方案定位

用**多通道 2.5D 切片**（相邻层面堆叠为通道）做深度学习分类，属于"以图为主"的路线：
把 3D 信息压进 2D 网络，用通道数换取层间上下文，显存开销远低于 3D 卷积。

与同号 `sol6.pathology-weakly_supervised_deep_learning-transfer_learning-single_multi_center`
（病理弱监督）是**两套不同方案**，仅编号相同。

## 配置要点（取自 config.yaml）

| 项 | 值 | 含义 |
|---|---|---|
| `in_channels` | 5 | 每个样本堆叠 5 个相邻层面通道 |
| `data_pattern` | `.../CT/crop25d` | 预裁剪后的 2.5D 图像目录 |
| `sel_model_name` | `resnet101` | 主干网络 |
| `model_names` | `resnet50`, `resnet101` | 参与对比的模型 |
| `epoch` / `sel_epoch` | 3 / 空 | 训练轮数；`sel_epoch` 留空表示取最后一轮 |
| `task_column` | `label` | 监督标签列 |
| `dataset_column` | `group` | 数据集/中心分组列 |
| `train_file` / `val_file` | `split_info/train-RND-0.txt` 等 | 固定划分，便于复现 |
| `model_root` | `dl_models` | 权重输出目录 |

## 运行前提

1. **数据路径需改**：`data_pattern`、`radio_dir` 仍是旧的 `E:/kunai/...` 写法，
   在本机需改为 `data/imaging/CT/crop25d`。这类历史字面量由
   `kunai_paths.legacy_to_current()` 自动重写，但建议显式改成本机相对路径。
2. `split_info/label-RND-0.csv` 必须含 `label`、`group` 与文件名列，三者与图像目录要能对上。
3. 2.5D 需要先跑裁剪工具生成 `crop25d`；直接指向原始 DICOM 目录会读不到。

## 目录说明

```
sol6.deep-radiomics-fusion/
├─ config.yaml            主配置（深度学习任务）
├─ config_ext.yaml        扩展配置
├─ custom_settings/       模态模板（CT/MR/PET/US 的示例参数）
├─ data/                  临床表与筛选后的表
├─ split_info/            固定划分与标签（复现的关键）
└─ dl_models/             训练权重输出
```

## 评价与投稿提示

- 2.5D 相比 3D 卷积的优势是显存与收敛速度，劣势是层间信息被压缩。
  投稿时应给出 **与 3D 或 2D 单层的对照**，否则审稿人会问"为什么不是 3D"。
- 固定划分（`split_info`）务必随论文提交，否则结果无法复现。
- 报告 `in_channels` 的选择依据（相邻层间距、层厚），不要只写"5 通道"。
