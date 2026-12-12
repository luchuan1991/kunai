# sol21 跑通报告

> 方案：生境分析-(多)单中心-不同区域对比-临床
> 路径：`solutions/sol21.habitat_analysis-multi_single_center-region_comparison-clinical`
> 日期：2026-08-15

## 结论

**data → train → eval → infer 四阶段全部跑通**，产出 4 个影像组学签名 + 临床 + 融合 Nomogram 的完整区域对比指标。

## 运行方式

```bash
cd solutions/sol21.habitat_analysis-multi_single_center-region_comparison-clinical
PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE python main.py --mode data
python main.py --mode train   # 复用 features 缓存后秒级；首次需先跑并行提取
python main.py --mode eval
python main.py --mode infer --habitat_npy <某 clusters npy 路径>
```

venv：`C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol`（py3.13.14, numpy 2.5.2, sklearn 1.9）。

## 数据

- 影像：`E:/kunai/data/imaging/CT`（images/masks 各 237，CT 160×160×20）。
- 生境 mask：`habitat/cluster_3/`（237 个 nii.gz，标签 0/1/2/3，3 个生境区域）。
- 原始 label：`label.csv`（二分类 0:162 / 1:75）。
- 临床：`clinical.csv`（237 样本，8 个临床特征）。
- 划分：分层 train/test = 165/72。

## 4 个影像组学签名

| 签名 | 区域 | mask 目录 | 标签 |
|------|------|-----------|------|
| Intra | 瘤内 | masks | 1 |
| Habitat | 所有生境融合 | habitat/cluster_3 | 1+2+3（`habitat_feature_fusion(fill)`） |
| HabitatH1 | 生境子区域 1 | habitat/cluster_3 | 1 |
| HabitatH2 | 生境子区域 2 | habitat/cluster_3 | 2 |

## 主要结果（test AUC，二分类）

| Signature | train | test |
|-----------|-------|------|
| Clinic (LR) | 0.594 | 0.504 |
| Intra (SVM) | 0.808 | **0.766** |
| HabitatH1 (LR) | 0.692 | 0.579 |
| Habitat (LR) | 0.693 | 0.569 |
| Combined (Nomogram) | 0.815 | 0.733 |

> 结论：瘤内（Intra）特征预测力最强，生境子区域/整体生境特征在二分类上预测力较弱（与 sol9/sol16 观察一致——生境异质性单独预测力有限），临床单独建模近随机；融合（Combined）test 0.733 略低于 Intra 0.766。

## 关键产物

- `results/metrics.csv` — 5 签名 × 2 cohort 汇总（Accuracy/AUC/95%CI/Sens/Spec/PPV/NPV）。
- `results/Nomo_{train,test}.csv`、`img/nomogram.png` — 临床+影像组学融合列线图。
- `results/{Intra,Habitat,HabitatH1,HabitatH2}_{模型}_{train,test}.csv` + `results/Clinic_*.csv` — 各签名预测。
- `results/unimulti.csv`、`data/statics*.csv`、`data/clinic_sel.csv` — 临床单/多因素分析。
- `img/` — 133 张图（ROC/DeLong/NRI/IDI/DCA/校准/H-L/混淆矩阵 + nomogram + habitat_viz）。
- `features/Intra_rad_features.csv` + `rad_features_h{1,2,3}.csv` — 特征缓存（各 237×107）。

## 为跑通做的修复

### 方案内（sol21）
1. **dataset.py**：鸡生蛋（读 `split_info/label-RND-0.csv` 才生成它）→ `make_base_split()` 从 `label.csv` 分层生成。
2. **train.py**：原只跑 `Intra`，重写 `_load_rad_features` 支持 4 签名（Intra 用 `masks`；Habitat 系列用 `habitat_dir`，Habitat=3 生境融合、HabitatH1/H2=单子区域）；`corr` 排除 group 列。
3. **main.py**：train 分支循环 4 签名。
4. **eval.py**：① 3 处 `r.columns=['ID','-0',mn]`（二分类 CSV 3 列，`-0` 为负类占位）→ `r=r.iloc[:,[0,-1]]; r.columns=['ID',mn]` 只留 ID+正类概率；② `LogisticRegression(penalty='none')`→`None`；③ `corr('spearman')` 排除 group/label。

### 库内（zkey_open）
- 沿用 sol20 已修复的多分类/绘图 API，本轮无新增库改动。

### 特征提取提速（重要）
- **单线程特征提取约 4s/样本**，4 签名（948 个提取任务）串行需 ~60 分钟。
- 用 multiprocessing 并行（8 进程 + worker 内 `OMP/MKL/OPENBLAS_NUM_THREADS=1` 避免 numpy 多线程超订阅）压到 **13 分钟**，预生成 4 个 features 缓存（脚本 `_archive/sol21_parallel_extract.py`）。
- ⚠️ 本机 numpy 2.5.2 下 `MKL_THREADING_LAYER=SEQUENTIAL` 反而让特征提取慢 3 倍且无必要（LAPACK 死锁只发生在 2 号机 numpy1.26.4），本机跑 sol 不要加该环境变量。

## 备注
- 训练日志的 `readerthread UnicodeDecodeError` 是 lightgbm 在 Win+py3.13 的已知无害警告。
- 若需严谨建模，生境特征（Habitat）在二分类上偏弱，建议结合多分类任务或瘤内瘤周联合评估其增量价值。
