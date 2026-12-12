# sol16 跑通报告（Multi-omics · 瘤内+瘤周影像组学 + 病理弱监督）

## 一句话结论

sol16 的 **影像组学核心链路（瘤内 + 瘤周 + 临床 + 多模型 + 评估）已在本地完整跑通**，四个模式 `data / train / eval / infer` 全部 exit 0。病理弱监督深度学习部分因三处硬伤在本机跳过，需转 GPU 端（2 号机）执行。

## 跑通范围

| 模式 | 状态 | 产出 |
|------|------|------|
| data | PASS | `split_info/label-RND-0.csv`（237 例，train=165 / test=72，分层抽样） |
| train | PASS | 三签名 × 10 算法：30 个模型 pkl + 60 个预测 CSV；`features/rad_features_{1,2}.csv`（各 107 维特征） |
| eval | PASS | `results/signature_metrics.csv` + 12 张图（ROC / DeLong / DCA / 校准 / LASSO） |
| infer | PASS（降级） | 病理 Patch2WSI / Grad-CAM 因缺 patch 预测与 torch 优雅跳过 |

## 核心结果（测试集 AUC）

| 签名 | 训练集 AUC | 测试集 AUC | 说明 |
|------|-----------|-----------|------|
| ALL（瘤内+瘤周） | 0.856 | 0.744 | 融合签名，训练集最高 |
| INTRA（瘤内） | 0.808 | 0.766 | 单签名泛化最好 |
| PERI（瘤周） | 0.747 | 0.517 | 瘤周单独建模接近随机 |

结论与临床先验一致：瘤周单独预测力弱，但瘤内+瘤周融合能提升训练集拟合，泛化仍有限（样本量 237 偏小）。

## 本次修复的问题（6 处）

1. **dataset.py 模块级残留**：`import` 即执行 `pd.read_csv('split_info/label-RND-0.csv')`（文件尚不存在）导致 import 崩溃 → 重写为纯函数 `generate_label_split` / `generate_patch_splits`。
2. **config.yaml 路径与 mask 目录**：`data_pattern` 缺 `imaging` 层；新增 `raw_label_file` 与 `mask_dir`。
3. **瘤周数据位置**：`masks/` 目录仅含瘤内标签（[0,1]），瘤周标签 2 实际在 `masks_multi/`（237 文件全含 [0,1,2]）→ train.py 的 mask 目录改为可配置 `mask_dir`。
4. **特征提取累积 bug**：`ConventionalRadiomics` 实例在循环外创建，导致 `self.features` 跨 mask 累积、`rad_features_2.csv` 出现重复行 → 移入循环内每次新建。
5. **Pearson 相关性未排除 group 列**（字符串列导致 `corr()` 报错）→ 排除 `group_info`。
6. **main.py / eval.py 衔接**：train 分支改为循环跑 ALL/INTRA/PERI 三签名；`compare_models` 键名修正为 `compare_model`；删除 train.py 底部 `__main__` 残留。

## 病理弱监督部分为何本机跳过（三处硬伤）

- **数据未切片**：`data/imaging/multi_modal_omics/pathology/` 下是 237 个 `.svs` 全切片，尚未切成 jpg/png patch（需 `OKT-crop_WSI2patch` → `patch2predict` → `patch_normalize` 三步）。
- **缺 torch/monai**：kunai-sol venv 未装，且按项目约定 GPU 训练统一走远程 2 号机（`C:/ProgramData/Anaconda3/envs/kunai`，py3.10 + torch2.7.1+cu118）。
- **key2 接口不匹配**：`zkey_algo/custom/utils/key2.py` 当前是简化词频实现，`key2histogram(texts, topn)` 签名与 `run_patch2wsi` 调用的 `(df, id_col=, key_col=)` 不一致，需在 2 号机补齐 patch 聚合接口。

## 后续事项

1. **病理链路（2 号机）**：切 patch → 装 torch/monai → 补齐 key2 聚合接口 → 跑 `run_patch_dl_training` / `run_patch2wsi` / `run_patch_gradcam`。
2. **95% CI 数值异常**（历史待办，非本轮引入）：`calc_value_95ci` 的 DeLong 方差公式疑似错误，AUC 正确但 CI 区间异常，需核对。
3. **复现命令**（在 sol16 目录下）：

```bash
PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE \
  <kunai-sol python> main.py --mode data
  <kunai-sol python> main.py --mode train
  <kunai-sol python> main.py --mode eval
```
