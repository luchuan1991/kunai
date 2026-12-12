# sol41. 病理-弱监督深度学习-迁移学习-单（多）中心

## 方案简介

病理弱监督深度学习迁移学习，含Patch预处理、WSI推理、多实例学习建模。

## 目录结构

```
sol41. 病理-弱监督深度学习-迁移学习-单（多）中心/
├── main.py        # 统一入口
├── dataset.py     # 数据准备与划分
├── train.py       # 模型训练
├── eval.py        # 效能评估（ROC / 临床 / Nomogram）
├── inference.py   # 推理、特征提取、可视化
├── utils.py       # 通用工具
├── config.yaml    # 超参数与路径配置
└── README.md      # 本文件
```

## 运行流程

```bash
# 1. 数据准备
python main.py --mode data

# 2. 模型训练
python main.py --mode train

# 3. 效能评估
python main.py --mode eval

# 4. 推理与可视化
python main.py --mode infer
```

## 配置说明

编辑 `config.yaml` 修改数据路径、任务列名、模型选择等参数。

## 依赖

```bash
pip install zkey-algo pandas numpy scikit-learn matplotlib
```
