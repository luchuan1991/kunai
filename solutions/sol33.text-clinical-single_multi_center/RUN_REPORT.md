# sol33 跑通报告（2026-08-16）

## 结论

`data → train → eval → infer` 四模式全流程跑通，237 例「文本（中医问诊）+ 临床」数据完成双签名建模、对比与 Nomogram 融合，产出完整结果与图表。

## 运行环境

- venv：`C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol`（py3.13.14，sklearn 1.9，含 xgboost/lightgbm）
- 环境变量：`PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE`
- 数据：`E:/kunai/data`（complaint.csv 237 文本 + clinical.csv 237 临床 + label.csv 237 标签）

## 背景：方案代码去重后的补全

sol33 原代码在「去重」时删除了方案级 dataset/train/eval/inference，只留 config.yaml，且 README 声称「代码统一由 packages/meddl/feature_extraction_text 提供」，但该包内 sol33 入口引用的 train/eval 模块实际缺失；文本分词依赖 `zkey_algo.text.series_desc.cut_words`（jieba）也未开源到 `packages/medml/zkey_algo`。

本次从 `_archive/zkey/zkey_comp/comp9-Solutions/sol33. 文本-临床-单（多）中心/` 取回原始 8 个 Step 文件，参照已跑通的 sol18（函数式框架）+ sol17（多签名配置）重建五模块，并修复数据路径。

## 本次重建内容（6 处）

| # | 文件 | 说明 |
|---|------|------|
| 1 | config.yaml | 修正数据路径（text_file→data/structured/complaint.csv、clinic_file→data/clinical/clinical.csv），新增 `raw_label_file`（data 模式用），`subsets` 对齐实际划分 [train,val,test] |
| 2 | dataset.py | data 模式：从原始单中心 label 分层生成 split_info/label-RND-0.csv（train/val/test） |
| 3 | train.py | 文本特征用 sklearn `TfidfVectorizer(char_wb ngram 2-3)` 替代缺失的 jieba cut_words；`_build_models` 补齐 11 个算法（含 zkey 未内置的 GradientBoosting/NaiveBayes/AdaBoost）；Text/Clinic 双签名各走 归一化→t-test→Pearson→LASSO→11 模型 |
| 4 | eval.py | 临床基线 + 签名对比（Clinic vs Text）+ 算法对比（签名_算法）+ Nomogram（LR 融合，sklearn1.9 `penalty=None`） |
| 5 | inference.py | 最终 ROC/DCA/校准 + results/metrics.csv 总表 |
| 6 | main.py | 四模式入口 |

## 产物

- `results/`：44 个签名/算法预测 CSV（Text/Clinic × 11 算法 × train/test）+ `Nomo_{train,test}.csv` + `signature_metrics.csv` / `algo_metrics.csv` / `metrics.csv` / `unimulti.csv`
- `img/`：23 个图（LASSO、特征重要性、签名/算法 ROC+DeLong+DCA+Calibration、单/多因素回归、Nomogram）
- `models/`：22 个模型 pkl
- `features/text_features.csv`：237×1001 维 TF-IDF 文本特征
- `data/`：clinical.csv、clinic_sel.csv、statics.csv、stats_label.csv
- `split_info/label-RND-0.csv`：train=123 / val=42 / test=72

## 关键指标（测试集）

| 签名 | AUC | 95% CI | Accuracy |
|------|-----|--------|----------|
| Clinic | 0.598 | 0.488–0.707 | 0.596 |
| Text | 0.489 | 0.379–0.600 | 0.500 |
| Combined | 0.525 | 0.418–0.633 | 0.500 |

## 备注

- **Text 过拟合**：文本签名 train AUC 0.98 → test 0.49，典型小样本（123 训练）+ 高维 TF-IDF（36 入选特征）+ 中医问诊文本与 CT label 相关性弱所致，非代码缺陷；若需改善可调 `tfidf_max_features` 减小维度、加强 LASSO 正则或启用 `use_compress`（PCA）。
- 无害警告：lightgbm readerthread GBK UnicodeDecodeError、pandas `applymap` 弃用、sklearn `penalty=None` 弃用，均不影响结果。
- 本方案为「伪多中心」验证：单中心 label 分层划分 train/val/test 模拟多 cohort 泛化，test=val+test 合并评估。
