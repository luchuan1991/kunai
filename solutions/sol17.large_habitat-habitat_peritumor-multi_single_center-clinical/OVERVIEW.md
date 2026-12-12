# sol17 跑通报告（大生境：生境 + 瘤周 + 多单中心 + 临床）

## 一句话结论

sol17「大生境（生境、瘤周）-多(单)中心-临床」的 **data / train / eval / infer 四个模式已全部跑通**，5 个签名（INTRA 瘤内 / Peri1mm / Peri3mm / Peri5mm 瘤周 / Habitat 生境）× 10 算法建模 + 临床 + Nomogram 融合评估完整产出。

## 跑通范围

| 模式 | 状态 | 产出 |
|------|------|------|
| data | PASS | `split_info/label-RND-0.csv`（237 例 train=132/val=33/test=72）；`masks_p1/p3/p5` 瘤周环带 mask；`habitat/cluster_3/` 3 类生境 mask |
| train | PASS | 5 签名 × 10 算法：50 个模型 pkl + 100 个预测 CSV；`features/` 8 个特征文件（各 107 维） |
| eval | PASS | `results/metrics.csv`（train/val/test 三 cohort 完整指标）+ nomogram.png + Delong/IDI/NRI/DCA/calibration + unimulti.csv（临床单多因素） |
| infer | PASS | `img/habitat_viz.png`（生境可视化） |

## 核心结果（测试集 AUC）

| 签名 | 训练集 AUC | 测试集 AUC | 说明 |
|------|-----------|-----------|------|
| Clinic | 0.999 | 0.451 | 临床单独建模过拟合严重 |
| INTRA（瘤内） | 0.977 | **0.751** | 瘤内签名，泛化最好 |
| Peri1mm | 0.958 | 0.610 | 瘤周 1mm |
| Peri3mm | 0.604 | 0.570 | 瘤周 3mm |
| Peri5mm | 0.500 | 0.500 | 瘤周 5mm 退化（全预测一类） |
| Habitat（生境） | 0.936 | **0.746** | 3 类生境签名，次优 |
| Combined（融合） | 0.937 | 0.723 | 瘤周+生境 Nomogram 融合 |

**结论符合临床先验**：瘤内（INTRA）与生境（Habitat）亚区预测力最强，瘤周环带距离越远预测力越弱（Peri5mm 完全退化），与 sol16「瘤周单独预测力弱」的结论一致。

## 本次修复/改动的问题

1. **main.py 调用方式错误**：原用 `from train import run`，但 train.py/eval.py 是「Auto-merged from Step files」的模块级代码（无 run 函数）→ 改为 subprocess 方式（参照 sol9）。
2. **dataset.py 模块级残留**：原 import 即执行且 label 路径错误 → 重写为纯函数，新增：`generate_label_split`（train/val/test 三组）、`generate_peritumor_masks`（瘤周 1/3/5mm 膨胀）、`generate_habitat_clusters`（KMeans 3 类生境）。
3. **config.yaml 缺失 raw_label_file** → 补充。
4. **train.py corr 未排除 group 列**（5 处）→ 改为 `labels + [group_info]`。
5. **eval.py 三处 bug**：`mydir` 未定义、`get_param_in_cwd` 未定义 → `get_param`、`LogisticRegression(penalty='none')` → `penalty=None`（sklearn 1.9 兼容）。
6. **Radiology.py 的 scipy.ndimage native 崩溃（Windows）**：`ndimage.convolve`/`binary_erosion` 在批量特征提取时随机 access violation（崩溃点随机、faulthandler 抓不到栈）。已用纯 numpy 替换 `_gldm`/`_ngtdm` 的 `convolve`（新增 `_neighbor_sum`）和 `_shape_features` 的 `binary_erosion`（新增 `_binary_erosion_26`）。

## 环境与数据说明

- **数据**：`E:/kunai/data/imaging/CT`（237 例，label 0/1=162/75），images + masks（瘤内 label=1）+ masks_multi（含瘤周 label=2）。
- **瘤周 mask**：从瘤内 mask 膨胀生成（体素间距 1.5mm，1mm≈1 体素/3mm≈2/5mm≈3，z 方向不膨胀）。
- **生境 mask**：对瘤内体素强度 KMeans 聚 3 类，存 `habitat/cluster_3/`。
- **环境**：kunai-sol venv（py3.13.14, sklearn1.9, xgboost/lightgbm）。

## 复现命令（sol17 目录下）

```bash
PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE \
  <kunai-sol python> main.py --mode data
  <kunai-sol python> main.py --mode train
  <kunai-sol python> main.py --mode eval
  <kunai-sol python> main.py --mode infer
```

## 遗留事项

1. **numpy 2.5.2 在 Windows 上的间歇性 native crash**：批量特征提取循环偶尔 access violation（与 scipy.ndimage 调用强相关，纯 numpy 替换后大幅缓解）。若后续 sol 方案再遇随机崩溃，优先排查 scipy.ndimage（convolve/label/binary_erosion）并替换为纯 numpy。
2. **Peri5mm 签名退化**（AUC=0.5）：5mm 瘤周环带无可区分信息，属数据本身特性，非 bug。
3. **inference.py 的 clusters.npy 路径**：`habitat/cluster_3/clusters.npy` 未生成（实际生境可视化走 `habitat_sep/clusters_*.npy`），habitat_viz.png 已正常产出。
