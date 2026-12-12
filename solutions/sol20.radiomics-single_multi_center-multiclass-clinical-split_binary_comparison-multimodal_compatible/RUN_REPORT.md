# sol20 跑通报告

> 方案：传统组学-(单)多中心-多分类-临床-拆分二分类对比-兼容多模态
> 路径：`solutions/sol20.radiomics-single_multi_center-multiclass-clinical-split_binary_comparison-multimodal_compatible`
> 日期：2026-08-15

## 结论

**data → train → eval 三阶段全部跑通**，产出完整多分类 + 二分类对比指标。

## 运行方式

```bash
cd solutions/sol20.radiomics-single_multi_center-multiclass-clinical-split_binary_comparison-multimodal_compatible
PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE \
  python main.py --mode data      # 生成 split_info/label-RND-*.csv
  python main.py --mode train     # 影像组学特征提取 + 多分类建模
  python main.py --mode eval      # 临床基线 + 临床/融合建模 + 多分类汇总 + One-vs-Others 二分类
```

venv：`C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol`（py3.13.14, sklearn 1.9）。

## 数据

- 影像：`E:/kunai/data/imaging/CT`（images 237 + masks 237，CT 160×160×20）。
- 原始多分类标签：`label_multiclass.csv`（ID + label，4 类 0/1/2/3）。
- 临床：`clinical.csv`（237 样本，8 个临床特征）。
- 划分：分层 train/test → train 内再分层 val；`label-RND-0.csv` 为 train(115)/val(50)/test(72)。

## 主要结果（Micro-AUC，One-vs-Rest 平均）

| Signature | train | val | test |
|-----------|-------|-----|------|
| Clinical (SVM) | 0.643 | 0.645 | 0.644 |
| Radiomics (RandomForest) | 0.998 | 0.650 | 0.595 |
| Combined (SVM) | 1.000 | 0.636 | 0.594 |

二分类对比（class 0 vs Others，`binary_0_metrics.csv`）已输出 Accuracy/AUC/95%CI/Sens/Spec/PPV/NPV/F1/阈值，含 DeLong/NRI/IDI/DCA/Calibration/Hosmer-Lemeshow 图。

> 注：train 的 Radiomics/Combined 接近 1.0 属正常过拟合现象（树模型/融合在小样本上），test 才是泛化指标。

## 关键产物

- `results/multiclass_metrics_summary.csv` — 三签名 Micro-AUC 汇总。
- `results/binary_0_metrics.csv` — One-vs-Others(class=0) 二分类指标。
- `results/hosmer_lemeshow_0.csv` — H-L 检验。
- `results/{Clinical,Radiomics,Combined}_metrics.csv` — 各签名逐类/逐模型指标。
- `img/` — 89 张图（ROC/混淆矩阵/DCA/校准/DeLong/NRI/IDI 热图等）。
- `data/` — clinical.csv / statics_all.csv / statics.csv。
- `features/Radiomics_rad_features.csv` — 影像组学特征缓存（106 特征）。

## 为跑通做的修复

### 方案内（sol20）
1. **dataset.py**：原 `--mode data` 直接读 `split_info/label-RND-0.csv`（尚未生成，鸡生蛋崩溃）。改为 `make_base_split()` 从 `label_multiclass.csv` 分层生成基础划分，再 `generate_val_splits()` 生成 train/val/test。
2. **train.py**：
   - `modals` 为空时 yaml 解析为 `None` → `modals = get_param('modals', ['']) or ['']`。
   - `corr('pearson')` 把字符串 `group` 列也纳入 → 排除 `labels + [group_info]`。
3. **eval.py**：
   - 两处 `corr('spearman')` 同样排除 `group`/`label`。
   - `get_binary_prediction(...).columns = ['ID','-0',mn]`（3 名对 2 列）→ 改为 `['ID', mn]`（去掉 `-0` 占位列，规避 merge 冲突）。
4. **config.yaml**：移除未实现的 `NomoFusion`（原 Step3.2 需用户自备 nomo-fusion.csv）。

### 库内（zkey_open/zkey_algo/custom/components）
1. **comp1.create_clf_model / create_clf_model_none_overfit**：LR `solver='liblinear'` 不支持多分类 → 改 `solver='lbfgs'`（本机 numpy2.x 无 LAPACK 死锁；2 号机已有 MKL_THREADING_LAYER=SEQUENTIAL 兜底）。
2. **comp1.plot_feature_importance**：多分类 LR 的 `coef_` 为 (n_classes, n_features) 导致索引越界 → 按类取平均绝对系数，并做长度对齐；补 `prefix` 关键字。
3. **comp1.draw_matrix**：新增 `col_map`/`row_map` 处理，剔除 Onekey 专有关键字，避免透传 seaborn 报错。
4. **comp1.draw_roc_per_class**：重写为多分类 One-vs-Rest ROC + 指标 DataFrame（Label/AUC/Acc/95%CI/Sens/Spec/PPV/NPV/Cohort + Micro-AUC/Macro-AUC 行）。
5. **comp1.get_binary_gt / get_binary_prediction**：扩展支持 DataFrame/CSV 签名（binary_label/binary_col/keep_col），保留原数组调用向后兼容。

## 备注

- 训练中出现的 `readerthread UnicodeDecodeError` 为 lightgbm 在 Win+py3.13 的无害警告（已知）。
- 若需严谨建模（非"跑通"），Radiomics 的 LASSO 特征筛选与 RandomForest 超参可进一步调优，避免 train 过拟合。
