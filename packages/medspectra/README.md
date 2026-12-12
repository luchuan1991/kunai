# medspectra — 光谱化学计量学工具包

对应资产库 **第八十二、九十三、九十七章**（VIS+NIR 双光谱干体重预测、
血透舌象双光谱、中药炮制光谱）。核心零重依赖（numpy），scikit-learn/scipy 可选。

## 模块

| 模块 | 功能 | 资产库章节 |
|------|------|-----------|
| `preprocessing.py` | SNV / MSC / Savitzky-Golay 平滑 / 一阶二阶导数 | 九十七 |
| `variable_selection.py` | CARS / UVE / SPA 变量选择 | 九十七 |
| `modeling.py` | PLSR / SVR 建模 + RPD 评估 | 九十七 |
| `sensor_features.py` | 电子眼 CIELAB 色度特征（RGB→Lab） | 九十七/九十八 |

## 快速开始

```bash
python -m medspectra.demo
```

```python
from medspectra import snv, msc, plsr, rpd
X_snv = snv(X)                       # 标准正态变量
X_msc = msc(X)                       # 多元散射校正
model = plsr(X_snv, y, n_comp=5)     # 偏最小二乘
print(rpd(y, model.predict(X_snv)))  # RPD 评价
```

## 依赖说明

- **核心**：numpy（必装）
- **PLSR/SVR/SG 平滑**：scikit-learn、scipy
