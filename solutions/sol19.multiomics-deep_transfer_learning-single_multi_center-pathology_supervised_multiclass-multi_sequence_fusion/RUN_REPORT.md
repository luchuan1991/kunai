# sol19 跑通报告

> 多组学 - 深度迁移学习 - 病理监督(多分类) - 多序列融合

## 一、方案定位

sol19 是「多组学」方案，包含两条建模链路：

1. **病理多分类深度迁移学习**：patch 级 resnet18 多分类 + patch2WSI 多实例学习（MIL）聚合（直方图 + TF-IDF）。
2. **多序列影像组学融合**：CT 与 DWI 两个序列的影像组学特征提取 → 特征级融合（CT_DWI）→ 机器学习签名。

最终做 CT / DWI / CT_DWI 三签名的 ROC、DeLong、DCA、校准曲线对比。

## 二、数据现状

| 模态 | 数量 | 状态 |
|------|------|------|
| CT 影像 | 237 例（images + masks + label） | 完整可用 |
| DWI 影像 | 237 例（images + masks + label） | 完整可用 |
| 临床 | clinical.csv | 可用 |
| 病理 | 237 个 `.svs` 全切片（约 7.5 GB） | **未切片成 patch，本机无 openslide** |

两个关键事实：

- **病理 patch 缺失**：`multi_modal_omics/pathology/` 下是 237 个未切片的 `.svs` 全切片（每个 20–40 MB），本机无 openslide 无法切片。方案本意是先经 WSI→patch 切片再训练 DL，这一步在当前环境无法执行。
- **CT 与 DWI 同源**：经 md5 校验，`CT/images` 与 `DWI/images`、`CT/masks` 与 `DWI/masks` 完全相同（占位数据），因此两模态影像组学结果一致，CT_DWI 融合无法体现多序列互补增益。真实研究须替换为不同序列的真实影像。

## 三、跑通策略

- **影像组学多序列融合**：用真实数据（CT/DWI 各 237 例）完整跑通，产出 CT / DWI / CT_DWI 三签名。
- **病理 DL 多分类引擎**：因无病理 patch，用 `data/imaging/CT/crop2d`（237 个 2D png）+ `label_multiclass.csv`（4 类）替代病理 patch，验证 `run_classification` 迁移学习引擎与 `patch2WSI` MIL 聚合的代码链路。**正式建模前必须先完成 WSI→patch 切片。**

## 四、代码修复清单

共修复 8 处（方案代码 6 处 + zkey_open 库 2 处）：

1. `config.yaml`：`radio_dir` 从 Linux 占位 `/mnt/data/demo` 改为本机 `multi_modal_omics`；`compare_model`→`compare_models`；补 `data_pattern`、`patch_label_file`、`mask_id` 键。
2. `dataset.py`：重写为 `generate_radiomics_splits`（产出带 group 的 `label_with_group.csv`）+ `generate_patch_splits`（用 crop2d + 4 分类 label）。
3. `train.py`：抽 `_extract_features` / `_radiomics_ml` 两个函数；新增 `run_fusion`（CT/DWI 特征加前缀拼接）；修 `select_feature_mrmr` 参数（`num_features`→`topn`）；Pearson corr 排除 group 字符串列。
4. `eval.py`：results 读取只取 ID + 末列，避免 `-0` 占位列 merge 冲突。
5. `main.py`：train 分支多模态循环 + fusion 调度；data 分支双划分。
6. `inference.py`：`key2` 导入从 `from ...utils import key2` 改为 `from ...utils.key2 import key2histogram, key2tfidf`（否则被 `__init__.py` 的同名函数遮蔽）；`log` concat 后 `reset_index`（否则 crosstab 报 duplicate labels）。
7. **zkey_open `run_classification._auc`**：加多分类分支，4 类时退化为 top-1 准确率（二分类 AUC 逻辑不变），避免 `roc_auc_score` 多类报错。
8. **zkey_open `key2.key2tfidf`**：对字符串 token / 多分类整数列改用 crosstab 词频（原 `_discretize` 只适用 0~1 概率列，字符串列报 ValueError、整数列类别塌缩）。

## 五、四阶段结果

| 阶段 | 结果 |
|------|------|
| data | 影像组学 train=165 / val=72；病理 DL train=165 / val=72（4 类） |
| train | resnet18 4 类 1 epoch（loss 1.4585，val_acc 0.375）；CT/DWI 各 107 特征；CT_DWI 融合 213 特征；3 签名 × 8 模型 = 24 pkl |
| infer | patch2WSI MIL 聚合：histogram (237,3) + BoW TF-IDF (237,10) + Pred TF-IDF (237,3) + 融合 WSI 特征 (237,14) |
| eval | 3 签名 ROC / DeLong / DCA / 校准全部产出 |

## 六、签名对比结果（SVM，test 集）

| 签名 | Accuracy | AUC | 95% CI |
|------|----------|-----|--------|
| CT | 0.736 | 0.766 | 0.648 – 0.883 |
| DWI | 0.736 | 0.766 | 0.648 – 0.883 |
| CT_DWI | 0.722 | 0.754 | 0.631 – 0.878 |

CT 与 DWI 结果完全一致，源于 demo 数据两模态同源（md5 相同）。CT_DWI 融合略低于单模态，符合特征冗余且未调参的预期。

## 七、产出清单

- `features/`：CT/DWI 影像组学特征 + 4 个病理 MIL 聚合特征
- `results/`：48 个签名预测 CSV + `signature_metrics.csv`
- `img/`：3 张 LASSO 路径图 + 8 张签名对比图（ROC/DeLong/DCA/校准）
- `models/`：24 个签名模型 pkl + resnet18 权重（`best_model.pth` 44.8 MB）

## 八、已知限制

1. 病理部分为替代数据验证，非真实病理 patch，DL 结果无临床意义。
2. CT/DWI 同源，融合增益无法体现。
3. DL 仅 1 epoch（跑通验证），val_acc 0.375 接近 4 类随机基线 0.25，正式建模需 30–50 epoch + GPU。
4. 95% CI 沿用 zkey_open 已修正的 DeLong 公式，结果合理。
