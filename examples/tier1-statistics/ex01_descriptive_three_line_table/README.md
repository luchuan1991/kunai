# ex01 · 描述性统计与规范三线表（Table 1）

## 目的
用合成临床队列生成论文标准的「基线特征表」（Table 1），按预后分组分层描述连续/分类变量并自动给出组间比较 p 值。

## 运行
```bash
python run.py
```
输出：`output/table1.csv`（可直接贴进论文的 Markdown 三线表同步打印到终端）。

## 学到的
- 连续变量用 `均值±标准差` 或 `中位数(IQR)` 呈现
- 组间比较：连续变量 Welch t 检验、分类变量 χ² 检验
- 三线表的「分层 + p 值」结构

## 映射平台资产
- 包 `medstat` 模块 `01_descriptive_normality` / `02_three_line_table`
- 课程 M1 章节 1.1；方案 sol57

## 合规
全程合成数据，无任何真实患者信息。
