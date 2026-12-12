# 结构化数据机器学习

> CSV临床/组学数据的多中心机器学习建模，按任务类型分为三大方向

---

## 子模块

| 目录 | 任务 | 核心脚本 |
|------|------|---------|
| `multicenter_classification/` | 多中心分类（二分类 / 多分类） | Comp2-结构化数据-二分类.py、Comp2-结构化数据-多中心二分类.py |
| `multicenter_regression/` | 多中心回归（连续值预测） | Comp2-结构化数据-回归.py |
| `multicenter_survival/` | 多中心生存分析（OS / PFS / DFS） | lifelines Cox、scikit-survival RSF |

---

## 选择指南

```
我有 CSV 数据
  ├── 标签是 0/1 或类别  →  multicenter_classification/
  ├── 标签是连续数值     →  multicenter_regression/
  └── 有生存时间+事件列  →  multicenter_survival/
```

---

## 通用数据格式

```csv
ID,feature1,feature2,...,label,center
patient001,1.2,3.4,...,1,A
patient002,2.1,1.5,...,0,B
```

---

## 通用依赖

```bash
pip install -r multicenter_classification/requirements.txt
```
