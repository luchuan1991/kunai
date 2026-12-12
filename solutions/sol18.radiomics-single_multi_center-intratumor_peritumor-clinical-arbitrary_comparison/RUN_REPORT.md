# sol18 跑通报告（2026-08-15）

## 结论

`data → train → eval` 三模式全流程跑通，237 例 CT 影像组学（瘤内+瘤周）方案完整产出结果与图表。

## 运行环境

- venv：`C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol`（py3.13.14，sklearn 1.9，含 xgboost/lightgbm）
- 环境变量：`PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE`
- 数据：`E:/kunai/data/imaging/CT`（images 237 + masks_multi 237，多标签 0/1/2，1=瘤内 2=瘤周）

## 本次修复（6 处）

| # | 文件 | 问题 | 修复 |
|---|------|------|------|
| 1 | dataset.py | 模块级读不存在的 `split_info/label-RND-0.csv` 报错 | 重写：data 模式从 `radio_dir/label.csv` 做分层 train/test 划分生成 `label-RND-0.csv`（ID/group/label），再生成 10 个 val splits |
| 2 | train.py | 掩膜目录 `masks`（仅标签 0/1，无瘤周） | 改为 `masks_multi`（标签 0/1/2），加 `mask_dir` 配置项 |
| 3 | train.py | `corr()` 含 `group` 字符串列报 ValueError | Pearson 前排除 `group_info` 列 |
| 4 | config.yaml | 命名与 train 输出/实现不一致（sel_model 为 dict、compare_algos 为"模型_算法"、compare_models 用 Peri1mm 等未实现名） | 对齐：`sel_model: LR`、`compare_models: [IntraPeri,INTRA,PERI,Clinic]`、`compare_algos: [LR,SVM,XGBoost,KNN,RandomForest,LightGBM]` |
| 5 | eval.py | 三处多签名 merge 时 `-0` 占位列反复重叠报 `MergeError` | merge 前 `r = r[['ID', mn]]` 丢弃 `-0` |
| 6 | zkey_open 库 | `metrics._auc_delong` AUC 排序后索引错乱 + DeLong 方差用错（对全部样本求 var），导致 95%CI 输出错误（如 AUC 0.80 却给 CI 0.10–0.29） | 改 pairwise AUC + DeLong(1988) 结构分量方差 `S10/n_pos + S01/n_neg`；`delong.delong_roc_test` 同步修正 |

## 产物

- `results/`：48 个签名/算法预测 CSV + `signature_metrics.csv`、`algo_metrics_IntraPeri.csv`、`unimulti.csv`、`Nomo_{train,test}.csv`
- `img/`：3 个 LASSO 曲线、signature/algo 的 ROC/DeLong/DCA/Calibration 图、单/多因素回归 CSV
- `models/`：24 个模型 pkl
- `data/`：`clinical.csv`、`clinic_sel.csv`、`stats_label.csv`、`statics.csv`

## 关键指标（测试集，LR）

| 签名 | AUC | 95% CI | Accuracy |
|------|-----|--------|----------|
| INTRA（瘤内） | 0.742 | 0.612–0.872 | 0.736 |
| IntraPeri（瘤内+瘤周） | 0.641 | 0.483–0.798 | 0.750 |
| PERI（瘤周） | 0.432 | 0.279–0.585 | 0.597 |
| Clinic（临床） | 0.563 | 0.468–0.658 | 0.625 |

算法对比（IntraPeri 任务）测试集最优为 SVM（AUC 0.744）。

## 备注

- 并行特征提取脚本 `_archive/sol18_parallel_extract.py`（12 进程，26 分钟 → 5 分钟），生成 `features/rad_features_{1,2}.csv` 缓存后 train 复用。
- 无害警告：lightgbm readerthread 的 GBK UnicodeDecodeError、pandas `applymap` 弃用、sklearn `SVC(probability=True)` 弃用，均不影响结果。
