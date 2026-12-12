# sol35 跑通说明（OVERVIEW）

**方案**：2D 深度（迁移）学习 - 传统组学 - (单)多中心 - 多分类 - 临床 - 拆分二分类对比
**路径**：`E:\kunai\solutions\sol35.2D_deep_transfer_learning-radiomics-single_multi_center-multiclass-clinical-split_binary_comparison`
**状态**：data / train / eval / infer 四模式全部跑通 ✅

## 一、做了什么

sol35 原文件是「Auto-merged from Step files」格式的模块级脚本（无 `run()` 函数、含 IPython `display()` 残留、私有库签名残留），无法被 `main.py` 的 `from xxx import run` 调用。本次参照已跑通的 sol20（多分类）与 sol26（2D DL）将其重构成结构化五模块，并修掉多处 bug。

### 重构的文件
| 文件 | 内容 |
|------|------|
| `main.py` | 四模式分发（data/train/eval/infer） |
| `dataset.py` | `make_base_split` 分层 train/test + 拆 val + 生成 DL 的 train/val TSV + labels.txt |
| `train.py` | 组学建模（复用预提取特征）→ resnet18 多分类训练 → DLR 后融合 |
| `eval.py` | DL 多分类指标 → 临床基线 → 临床建模 → Combined 融合 → 指标汇总 → One-vs-Others 二分类对比 |
| `inference.py` | Grad-CAM 可视化（采样 8 张） |

### 修复的 bug
1. `config.yaml`：`data_pattern` 由 `images`（.nii.gz）改为 `crop2d`（.png）；移除未开源的 `NomoFusion`；`label_file` 反斜杠改正斜杠。
2. `display()` 未 import → NameError（dataset/eval 多处）。
3. `LogisticRegression(penalty='none')` → `penalty=None`（sklearn1.9）。
4. DL 结果 ID 映射 `.png→.gz` 错误 → 改为 `.png→.nii.gz`（否则与组学 ID 无法 join）。
5. `eval.py` 里 `mydir` 未定义、`analysis_features(legend=...)` 无此参数。
6. **二分类对比 val/test 塌缩**：原按「train vs 非train」文件切分，val 与 test 都读 `_test.csv` 导致指标相同 → 改为读全量后按 group 过滤，val/test 正确分离。

### 补齐的共享库能力
`packages/medml/zkey_algo/classification/run_classification.py` 原来只写紧凑格式 `BST_*.txt`（`fname\tscore\tlabel\tgt`，二分类够用），多分类融合需要完整每类概率。本次新增 `_predict_proba` + `_write_proba_results`，额外输出 `viz/BST_TRAIN_RESULTS.csv` / `BST_VAL_RESULTS.csv`（`fpath + label-0..label-3`），与 `.txt` 并存、不破坏 sol5 等二分类方案的读取。

## 二、运行方式

```bash
cd solutions/sol35...
PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE \
  "C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe" \
  main.py --mode {data,train,eval,infer}
```

数据：237 例 CT，4 类标签（Zkey/AI/NB/Class），划分 train=115 / val=50 / test=72。

## 三、结果（test 集）

**多分类 Micro-AUC（results/metrics.csv）**

| 签名 | train | val | test |
|------|-------|-----|------|
| Clinical（SVM） | 0.586 | 0.663 | 0.620 |
| Radiomics（RandomForest） | 0.609 | 0.558 | 0.612 |
| DL2D（resnet18） | 0.697 | 0.647 | 0.596 |
| DLR（RandomForest） | 0.640 | 0.587 | 0.592 |
| Combined（SVM） | 0.632 | 0.529 | 0.485 |

**One-vs-Others 二分类（task_spec=0，results/binary_0_metrics.csv）test AUC**：DL2D 0.714 最优，Combined 0.640、Clinical 0.634、Radiomics 0.381、DLR 0.190。

> 说明：DL 仅 3 epoch、lr=0.01（本机 CPU 验证链路性质），val top-1 准确率约 0.38；正式建模应去 2 号机 GPU、加 epoch、lr 降到 1e-3。

## 四、产物清单

- `split_info/`：label-RND-0..9.csv + train/val-RND-0.txt + labels.txt（13 个）
- `results/`：66 个 CSV（各签名 × 各算法 train/test 每类概率 + metrics.csv + binary_0_metrics.csv）
- `img/`：55 个 SVG（ROC/混淆矩阵/特征重要性/DCA/校准/Delong/NRI/IDI 等）
- `models/`：28 个 pkl（Radiomics/DLR 各 7 算法 + Clinical/Combined 各 7 算法）
- `dl_models/resnet18/`：best_model.pth + viz/（BST txt/csv + 每类概率）+ Grad-CAM/（8 张）
- `data/`：clinical.csv + statics.csv + statics_all.csv
- `features/Radiomics_features.csv`：复用预提取的 237×108 组学特征

## 五、遗留 / 注意

- `NomoFusion`（「As Your Wish 自定义模型」）未开源（需用户自备 nomo-fusion.csv），已从 compare_models/sel_model 移除。
- 二分类对比里部分模型出现 `Threshold=inf`（模型预测全为单类，正常现象，非 bug）。
