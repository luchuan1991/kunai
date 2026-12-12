# sol14 跑通报告

> 方案：传统影像组学 · 单/多中心生存分析（含临床）
> 时间：2026-08-15
> 结论：**data / train / eval 三阶段全部跑通，无报错**。

## 一、运行结果

| 阶段 | 状态 | 关键输出 |
|------|------|----------|
| data | PASS | `split_info/label-RND-0.csv`：237 例（train 188 / test 49） |
| train | PASS | Uni-Cox 筛出 2 个 p<0.05 特征 → Pearson(0.9) 过滤 → LASSO 缩至 1 个特征 |
| eval | PASS | C-index + bootstrap 95%CI + 60 个月 time-dependent ROC/DCA/校准曲线 |

### 最终 Cox 模型（单特征）

- 入选特征：`original_glszm_SizeZoneNonUniformityNormalized`
- HR = 0.746（保护性），p = 0.0235

### 模型性能

| 指标 | train | test |
|------|-------|------|
| C-index (95% CI) | 0.5729 (0.4935–0.6482) | 0.4879 (0.3540–0.6286) |
| 60m time-dependent AUC | 0.590 | 0.389 |

**说明**：train 集区分度尚可，test 集泛化偏弱（<0.5），根源是纯 numpy 开源特征与生存结局关联弱，Uni-Cox 仅 2 个特征显著、LASSO 最终只剩 1 个，叠加单中心小样本（test 49 例）。属方法/数据固有局限，非运行错误。

## 二、产物清单

```
features/Rad_rad_features.csv        # 237×108 影像组学特征（复用 CT 目录预提取结果）
models/Rad_coxph.pkl                 # 拟合好的 CoxPH 模型
results/Rad_cox_train.csv            # train 风险分数(partial hazard)
results/Rad_cox_test.csv             # test 风险分数
results/metrics.csv                  # C-index 汇总
img/Rad_km_train.svg                 # Kaplan-Meier 高低危分层
img/Rad_feature_lasso.svg            # LASSO
img/uni_cox_results.csv              # 单因素 Cox 结果
img/Rad_{train,test}_60m_{roc,dca,cali}.svg   # 6 张时间依赖曲线
```

## 三、本次修复（去 onekey 化后的兼容问题）

1. **train.py**：`import train` 会连带执行 `if __name__ == '__main__'` 之后的 Step1 残留模块级代码（含 `get_x_y_survival(train_data, val_outcome=1, ...)` 等原私有库签名），导致 main.py 的 train 模式在 import 阶段崩溃。已重写为纯函数 + 入口。
2. **eval.py**：同样存在 Step2.1/2.2/4.x 残留代码，`import eval` 时触发 `uni_cox` 解包错误（开源版返回单 list，残留代码按元组解包）。已删除残留，只保留 `run_cindex_eval` / `run_time_dependent_auc`。
3. **time_settings 遍历**：config.yaml 为 `{5Year: 60}` 字典，原代码 `for t_point in time_settings` 取到的是键 `'5Year'` 而非数值 60，且 `get_time_dependent_gt` 调用缺参数。已改为取 `.values()` 并按三参签名 `(y_true, y_time, y_event, time_point)` 调用。
4. **C-index 方向**：确认 lifelines `concordance_index` 第二参数"越大=生存越久"，而 `predict_partial_hazard` 越大=风险越高，故须取负号（lifelines 官方示例亦为 `-cph.predict_partial_hazard(df)`）。
5. **健壮性**：加单类标签保护（ROC 无法在单类上绘制）、`plt.show()`→`plt.close()`（Agg 后端）。

## 四、复现命令

```bash
cd "E:/kunai/solutions/sol14.radiomics-single_multi_center-survival_analysis-clinical"
export PYTHONPATH="E:/kunai/zkey_open;E:/kunai/solutions"
export MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE
PY="C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe"
"$PY" main.py --mode data
"$PY" main.py --mode train
"$PY" main.py --mode eval
```
