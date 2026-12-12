# sol24 环境暴露-轨迹大数据-时空关联分析 · 运行报告

> 运行时间：2026-08-16 · 环境：本机 CPU（kunai-sol venv，Python 3.13.14 / numpy 2.5.2 / matplotlib 3.9.4 / sklearn 1.9）
> 结论：**data → train → eval → infer 四阶段一次跑通，零修复。**

## 运行方式

```bash
cd solutions/sol24.environmental_exposure-trajectory-spatiotemporal-association
MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE \
  "C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe" main.py --mode {data|train|eval|infer}
```

## 依赖说明

- 主体为纯 numpy 自包含实现（教学版），**不依赖 zkey_open**。
- 因果稳健性复用平台核心库 `packages/medcausal`（`paths.setup("medcausal")` 加 sys.path），仅需 sklearn + math；import 失败时有自包含兜底（`_self_evalue` / `_weighted_smd`）。
- matplotlib 仅 infer 可视化环节使用。

## 四阶段结果

| 阶段 | 状态 | 关键输出 |
|------|------|---------|
| data | ✅ PASS | 300 受试者 / 12 监测站；结局患病率 0.547；GPS 144 点/人、信令 48 点/人 |
| train | ✅ PASS | 暴露面重建 RMSE=6.18、R²=0.704；校正 OR=1.392 (P=0.0084)；E-value=2.130 |
| eval | ✅ PASS | 见下方完整评估 |
| infer | ✅ PASS | 示例个体预测风险 38.4%（人群均值 54.7%）；产出 `sol89_inference.png` |

## 完整评估摘要

1. **暴露面重建精度**（IDW 重建 vs 真值）：RMSE 6.18 μg/m³、MAE 5.05、R² 0.704。
2. **暴露-健康主关联**（Logistic，校正年龄/BMI/吸烟/SES）：粗 OR 1.335 (P=0.0162) → 校正 OR 1.392 (1.088~1.779, P=0.0084)，暴露每升 1 标准差风险升高且显著。
3. **E-value 因果稳健性**（via medcausal）：2.130 → 稳健（需很强未测量混杂才能推翻）。
4. **IPTW**（高 vs 低暴露，via medcausal）：风险差 ATE 0.135 (95%CI 0.019~0.250)；加权前最大 SMD 0.241 → 加权后 0.008，已均衡(<0.1)。
5. **分布滞后模型**：当日 β=+0.291、历史第1日 +0.215、第2日 +0.244、第4日 −0.283、第7日 −0.262（近期效应强、远端衰减/负向）。

## 说明

- 目录名 `sol24.environmental_exposure-...`，README/文件头自述为「sol89」，两者指代同一方案（对应北大医院数智中心《数智赋能临床研究专题培训第 10 期》"人群移动与环境健康"主题）。
- 本方案为教学版合成数据；真实研究替换 GPS/信令/监测站/健康结局数据即可（详见 README「替换为真实数据」）。
