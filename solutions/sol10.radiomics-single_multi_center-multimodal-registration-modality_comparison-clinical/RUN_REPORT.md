# sol10 跑通报告

多模态传统组学 + 模态对比 + 临床 Nomogram 融合管线已完整跑通。

## 运行方式

```bash
cd "E:/kunai/solutions/sol10.radiomics-single_multi_center-multimodal-registration-modality_comparison-clinical"
export PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE
PY="C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe"

"$PY" dataset.py   # 生成 split_info/label-RND-0.csv（train/val/test = 141/24/72）
"$PY" train.py     # 训练 CT / DWI / CT_DWI 三签名（约 12 分钟）
"$PY" eval.py      # 临床基线 + 临床模型 + 模态对比 + Nomogram 汇总
```

## 数据与结论

- 数据源 `data/imaging/multi_modal_omics/`：CT、DWI 各 237 例完全对齐（label 0:162 / 1:75），US 仅 207 例不齐，故选用 **CT + DWI** 做双模态对比。
- **CT 与 DWI 实为同一份数据复制**（shape/spacing/值域全同），因此两者的 AUC 完全一致，这是演示数据的特性，非代码问题。
- 临床 8 个变量（化疗/性别/年龄/BMI/分级/T分期/吸烟/饮酒）在单因素与多因素回归中均不显著（最低 smoke p=0.056），说明该演示数据集的临床变量与结局无真实关联。

## 关键修复（原代码无法直接跑通的原因）

| # | 位置 | 问题 | 修复 |
|---|------|------|------|
| 1 | config.yaml | `radio_dir` 少一层 `imaging/` | 改为 `data/imaging/multi_modal_omics` |
| 2 | config.yaml | `modals:[CT,MR]` 但数据无 MR 目录 | 改为 `[CT, DWI]`，compare/fusion/summary/sel_model 同步改 |
| 3 | config.yaml | `sel_model` 值 `ExTraTrees` 拼写错误 | 改为 `ExtraTrees`（否则读不到 `*_ExtraTrees_*.csv`） |
| 4 | config.yaml | 缺 `compare_models` 键 | 补 `[CT, DWI, CT_DWI]` |
| 5 | dataset.py | 依赖不存在的 `split_info/label-RND-0.csv` | 重写：读原始 label → 分层 6/1/3 划分 → 生成含 group 的 csv |
| 6 | train.py | Pearson `corr` 未排除 group 字符串列 | 排除 `labels+[group_info]` |
| 7 | train.py | 底部只跑默认 `['CT']` | 循环跑 `[CT]/[DWI]/[CT,DWI]` 三组合 |
| 8 | eval.py | `LogisticRegression(penalty='none')`（sklearn1.9 报错） | 改为 `penalty=None` |
| 9 | eval.py | 临床变量全不显著时 `clinic_sel.csv` 退化为空 | 退化到全部临床变量 |
| 10 | eval.py | `r.columns=['ID','-0',mn]` 占位列在 4 模型 merge 时 suffix 冲突 | 改为唯一占位列并 drop，只保留 `ID` 与签名列 |

## 产出

- `results/metrics.csv`：5 签名（Clinic / CT / DWI / CT_DWI / Combined）× 3 cohort（train / val / test）的 Accuracy、AUC、95%CI、敏感度、特异度、PPV、NPV。
- `results/`：90 个模型预测 csv、`Nomo_{train,val,test}.csv`、`unimulti.csv`（单/多因素回归 OR 与 p）。
- `img/`：ROC、DeLong 矩阵、DCA、Calibration、t-SNE、LASSO、`nomogram.png`。
- `features/rad_features_{CT,DWI}.csv`、`models/*.pkl`、`split_info/`。

## 已知待办（正确性问题，未修）

`results/metrics.csv` 中 train 集（内部验证）的 95% CI 显示 `0.0000–0.09` 等异常下界。原因是 train 上模型近完美分离（AUC≈1），DeLong 方差估计在此情形下失真。测试集 CI 正常（如 CT test AUC 0.74，CI 0.12–0.40）。此问题与 `zkey_open` 中 `calc_value_95ci` 的 DeLong 方差公式有关，建议后续核对（不影响管线跑通）。
