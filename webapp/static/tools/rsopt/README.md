# 响应面优化（Response surface optimization）

科研作图 → 统计与模型。第一列为因变量 y，其余三列为自变量 x；首行列名。

## 这张图在做什么

对实验数据做 OLS 回归，把拟合方程画成 3D 响应面：
横轴与纵轴是两个自变量，高度与颜色都是预测的 y。一阶模型给出平面，
二阶模型给出可弯曲的曲面与内部极值点。

卡片默认一阶模型，图上方用 A-B / A-C / B-C 切换因子对；作图时未参与的两个因子
固定在各自均值。

## 输入

| 位置 | 内容 |
|---|---|
| 首行 | 列名：第一列因变量（如 OD），其后依次为 A、B、C |
| 其后每行 | 一次实验的 y 与 x 取值 |
| 缺失 | 整行跳过，状态栏报告跳过行数 |

样本数要求：一阶模型 > 4；三因子二阶模型 > 10（共 10 个参数）。
当前核心面向**三因子**，列数不对会直接提示。

## 模型与统计

| 类型 | 方程 | 参数数 |
|---|---|---|
| 一阶 | y = b0 + b1A + b2B + b3C | 4 |
| 二阶 | 一阶 + b11A² + b22B² + b33C² + b12AB + b13AC + b23BC | 10 |

- 系数用正规方程求 OLS；标准误 = √(MSE·(X′X)⁻¹对角元)。
- p 值 = 双尾 t 检验，t = β/SE，df = n − p，用不完全 beta 函数计算，
  与 R `summary(lm())` 口径一致。
- R² 与调整 R² 一并给出；变量多时只看 R² 容易虚高。
- 二阶模型求驻点 xs = −½·B⁻¹·b，其中 B 为二次项/2 构成的对称矩阵；
  Hessian 负定（B 负定）时该点为内部极大点。

**注意原卡片说明里有一处笔误**：它写「B 项 P 值明显大于 0.05，说明 B 项显著」，
按通用约定恰好相反——**p < 0.05 才是显著**。本页状态栏与导出的系数表都按正确口径标记。

## 图形设置

- 图表设置：配色（jet / viridis / turbo / RdBu / terrain / coolwarm / Spectral）、
  方位角、仰角、Z 轴高度比例、网格精度、网格线、明暗增强、色带
- 标题设置 / 坐标轴设置 / 图例设置（色带标题）/ 图形大小
- 导出：SVG / PNG / PDF / TIFF；另可导出「term / estimate / std_error / t / p / R² / 驻点」CSV

## 示例数据

`demo1.csv`：15 行中心复合设计，因变量 OD，自变量 A/B/C。

| 模型 | R² | 调整 R² | 关键结果 |
|---|---|---|---|
| 一阶 | 0.7104 | 0.6315 | OD = −0.1095 − 0.0154A + 0.0662B + 0.0606C；仅 B 显著（p=0.00034） |
| 二阶 | 0.9597 | 0.8870 | B (p=0.0110)、B² (p=0.00517) 显著；极大点 A=6.780, B=24.085, C=2.899，预测 OD=1.9071 |

一阶系数与卡片说明给出的公式完全一致。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/rsopt/rsopt_core.js` | OLS、t/p、R²、驻点、网格预测、调用 S3D.fig |
| `webapp/static/assets/tool_rsopt.js` | 四页签 + 因子对切换 + 导出 |
| `webapp/static/tools/rsopt/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `rs_opt`（tool = rsopt） |
| `scripts/plot_response_surface.py` | 离线 1×3 联图（两套四件套，300dpi） |

依赖与加载顺序：`corrheat_core.js`（CH.ibeta）→ `surface3d_core.js`（S3D.fig）→ `rsopt_core.js`。

## 边界

- 样本少时二阶模型容易过拟合，务必做缺失诊断与验证实验。
- 驻点落在实验范围外属于外推，不能直接用于生产。
- 相关/回归是描述性的，不能证明因果。

## 方法学出处

Box GEV, Wilson KB. 1951（响应面法）；Myers RH, Montgomery DC《Response Surface Methodology》。
t 检验 p 值口径同 R `stats::lm`。
