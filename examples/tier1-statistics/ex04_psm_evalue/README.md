# ex04 · 因果初探：PSM + E-value

## 目的
构造含混杂的暴露-结局场景，用倾向得分最近邻匹配控制混杂，比较粗略 OR 与匹配后 OR，并用 E-value 量化「未测混杂」需多强才能解释结果。

## 运行
```bash
python run.py
```
输出：`output/love_plot.png`（匹配前后标准化均数差 Love plot）。

## 学到的
- 倾向得分估计与 1:1 最近邻匹配
- 平衡性检验：SMD < 0.1 视为可接受
- E-value 的直觉：关联稳健性下限

## 映射平台资产
- 包 `medcausal`（PSM / E-value）；`medstat` 模块 `12_propensity_score_matching`
- 课程 M1 章节 1.5；方案 sol40

## 注意
PSM 仅平衡**已观测**混杂；E-value 给出未观测混杂的敏感度边界。
