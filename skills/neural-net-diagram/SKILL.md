---
name: neural-net-diagram
description: 用 Python 生成 LaTeX/TikZ 代码，绘制期刊级神经网络结构图（PlotNeuralNet 风格：卷积/池化/全连接/Softmax 层块可视化）。触发词：神经网络图、网络结构图、架构图、模型图、PlotNeuralNet、深度学习结构图。
version: 1.0.0
category: figures
agent_created: true
disable-model-invocation: true
---

# neural-net-diagram — 神经网络结构图（PlotNeuralNet）

## 目的

用 Python（`scripts/blocks.py` + `scripts/tikzeng.py`）生成 LaTeX/TikZ 代码，绘制投稿级神经网络结构图。源自 PlotNeuralNet 项目，支持卷积、池化、全连接、Softmax、残差块等层类型的可视化，输出可编译为 PDF。

## 触发场景

- 「帮我画神经网络结构图」「画出这个模型的架构图」「PlotNeuralNet 风格结构图」
- 论文/报告需要展示 CNN、Transformer、多分支网络等的层结构。

## 工作流程

1. 用 `scripts/blocks.py` 定义层块（`Conv` / `Pool` / `FC` / `Softmax` / `Residual` 等）。
2. 用 `scripts/tikzeng.py` 按顺序组装层块，生成 `.tex` 代码。
3. 用 `pdflatex`（或项目提供的 `tikzmake.sh`）编译 `.tex` 得到 PDF 结构图。

## 依赖
依赖: Python 3 / LaTeX（TeX Live 或 MiKTeX，含 tikz 宏包）

## 输入
输入: 网络结构描述（层类型、顺序、参数：通道数/尺寸/连接关系）

## 输出
输出: .tex 源文件 + 编译后的 PDF 结构图

## 错误处理
错误处理: 缺 pdflatex 时提示安装 TeX Live/MiKTeX 或改用 SVG 备选；层块类型不支持时回退到通用 to_Conv / 自定义 TikZ 节点

## 示例

在对话里直接说明目标即可调用，例如：

> 用「neural-net-diagram — 神经网络结构图（PlotNeuralNet）」用 Python 生成 LaTeX/TikZ 代码，绘制期刊级神经网络结构图（PlotNeu…。

带脚本时按上文命令执行（参数以「使用步骤」为准）。
