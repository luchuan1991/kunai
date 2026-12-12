# sol13 跑通报告（2026-08-15，含 Nomogram + delta sub/div 验证）

## 结论

`python main.py --mode data/train/eval` 三阶段端到端跑通，退出码均 0。最终 `delta_mode: sub`（Post − Pre，canonical delta radiomics 模式）。

| 阶段 | 状态 | 产出 |
|------|------|------|
| `--mode data` | PASS | `split_info/label-RND-0.csv`（train 165 / val 36 / test 36，分层 70/15/15） |
| `--mode train` | PASS | PreRad / PostRad / DeltaRad 三签名 + LASSO + 11 算法，33 `.pkl` + 66 预测 CSV |
| `--mode eval` | PASS | 临床基线/模型 + 签名对比 + 算法对比 + **汇总 Nomogram**；`metrics.csv`(5 签名) + 全套 ROC/DeLong/NRI/IDI/DCA/校准图 + `nomogram.png` |

## 修复的 5 个阻塞（首轮）

1. `dataset.py` 鸡生蛋 + 反斜杠路径 → 重写分层划分，`main.py` 改显式 `dataset.run()`。
2. `config.yaml` label_file 反斜杠 → 正斜杠。
3. `train.py` Pearson `.corr()` 混入 `group` 字符串列 → 排除 `labels + [group_info]`。
4. `train.py`/`eval.py` 底部残留未加保护的 onekey 旧 notebook 代码（`import` 连带执行崩溃）→ 备份 `_archive/sol13_backup_2026-08-15/` 后截断删除。
5. `eval.py` 预测 CSV `-0` 占位列 ≥4 模型合并冲突 → `r = r[['ID', mn]]`。

## 本轮新增（Nomogram/Clinic + delta 路径）

6. **补 `run_summary_nomogram()`**：重建旧 Step4.3 汇总逻辑（修 `penalty='none'`→`None`、`-0` 列丢弃、模型拟合顺序、去 `display`），产出 Clinic/PreRad/PostRad/DeltaRad/Combined 五签名指标 + `img/nomogram.png` + `results/Nomo_{train,val,test}.csv`，`main.py --mode eval` 末尾接线。
7. **合成 Post 数据验证 delta 代码路径**：本地无真实 Pre/Post 配对，生成 `CT/Post/`（Post 影像 = Pre + 高斯噪声 σ=0.15·std，mask 硬链接，已写 `README.txt` 标注合成，脚本 `_archive/make_synthetic_post.py`）。
8. **sub / div 两分支均端到端验证**：sub（Post−Pre）与 div（Post/Pre）均训练出与 PreRad 不同的 DeltaRad 模型。

## 最终结果（`delta_mode: sub`，test 集）

| Signature | AUC | Accuracy |
|-----------|-----|----------|
| Clinic | 0.415 | 0.694 |
| PreRad | 0.800 | 0.861 |
| PostRad | 0.731 | 0.806 |
| **DeltaRad (sub)** | **0.571** | 0.694 |
| Combined | 0.695 | 0.778 |

- **sub 模式**：DeltaRad test AUC = 0.571（86/106 delta 特征非零）
- **div 模式**：DeltaRad test AUC = 0.669
- 两条 delta 路径均产出与 Pre/Post 不同的签名，代码路径验证通过。DeltaRad 弱于 Pre/Post 属预期：合成"Post"只是加噪，delta 未额外携带判别信号。

## 必须明确的 4 个局限（⚠️）

1. **Post 为合成数据**：`CT/Post/` 是 Pre + 高斯噪声的演示数据（非真实随访）。**结果仅验证代码链路，非临床结论**。真实 Pre/Post 配对影像到位后，替换 `CT/Post/images` 即可。
2. **95% CI 数值异常**：`calc_value_95ci` 公式 bug（项目 MEMORY 第 10 条），AUC 本身正确。
3. **AdaBoost/GradientBoost/NaiveBayes 退化为 LR**：`create_clf_model_none_overfit` 仅支持 8 算法，其余落 else 返回 LR（不影响 `sel_model` 选中的 LR/LightGBM）。
4. **Clinic 签名弱**：临床 8 特征单/多因素均不显著（数据特性），Clinic test AUC≈0.41。

## 复现命令

```bash
cd E:/kunai/solutions/sol13.radiomics-single_multi_center-delta-pre_post_comparison-clinical
export PYTHONPATH="E:/kunai/zkey_open;E:/kunai/solutions"
export MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE PYTHONIOENCODING=utf-8
python main.py --mode data && python main.py --mode train && python main.py --mode eval
```
