# 补齐第五批 9 个包（统计与机器学习）

延续上一批，7 个 Python 包 + 3 个 R 包，全部带示例任务，学科统一为「统计与机器学习」。

## 一、结果

| 类别 | 数量 | 本轮 |
|---|---|---|
| Python 包 | **22** | +6 |
| R 包 | **10** | +3 |

### Python 包

| 条目 | 版本 | 示例 |
|---|---|---|
| AutoGluon / GluonTS | v1.6.2 / v0.17.0 | 3 条 |
| Fairlearn / AIF360 | v0.14.0 / v0.6.1 | 2 条 |
| Keras 3 / keras3 (R) | v3.15.1 / v1.5.1 | 3 条 |
| Ultralytics YOLO | v8.4.174 | 3 条 |
| SDV | v1.38.5 | 2 条 |
| pyextremes / Copulas / pyvinecopulib | v2.5.0 / v0.14.1 / v1.0.1 | 3 条 |

### R 包

| 条目 | 版本 | 示例 |
|---|---|---|
| EFAtools / psychTools / irrCAC / lavaanPlot | v1.1 / v2.6 / v1.4 / v0.8 | 3 条 |
| missRanger / miceadds | v2.6 / v3.20 | 2 条 |
| DoE.base / FrF2 / rsm / qcc | v1.2 / v2.3 / v2.10 / v2.7 | 3 条 |

这批 9 个本机**全部未装**，如实报不可用。

## 二、一个测试定得太死

跑全量回归时，上一批加的 `test_every_card_example_is_chinese_imperative` 失败了。

原因：Keras 卡片的第三条示例是

```
在 R 里用 Keras 3 / keras3 (R) 对 ISLR2 的 Hitters 数据拟合小型神经网络预测薪水
```

而我那条测试断言「必须以「用 」开头」。截图原文就是这么写的。

**是测试写错了，不是数据错了。** 让数据去迁就测试是本末倒置。

改成判断「句子里有动作用词」而不是死扣开头两个字：

```python
assert ("用 " in ex[:12])
```

这样 `用 X …` 和 `在 R 里用 X …` 都过。

## 三、补了一条防复发的测试

`test_python_packages_not_in_r_list`：

```python
for p in ac.PY_PACKAGES:
    assert "modules" in (p.get("manifest") or {})
for p in ac.R_PACKAGES:
    assert "r_packages" in (p.get("manifest") or {})
```

第四批我把 7 个 Python 包插错了列表，当时是靠验证脚本报 `TypeError` 才发现的。
现在这条测试直接卡住：Python 包必须有 `modules`，R 包必须有 `r_packages`。

另一条 `test_no_duplicate_slugs`：第几批都往同一张表加，很容易粘贴出重复 slug。
重复的话 upsert 会互相覆盖，最后只剩一个。

## 四、验证

| 检查 | 结果 |
|---|---|
| 9 个条目齐全 | ✅ |
| 版本逐字对比截图 | ✅ |
| 无重复 slug | ✅ |
| Python/R 包未混入对方列表 | ✅ |
| 统计与机器学习条目都有 ≥2 条示例 | ✅ |
| `test_agent_api` 全量 | **47/47** |

## 五、累计

五批下来共 **53 个环境条目**：

| 类别 | 数量 |
|---|---|
| 运行时 | 6 |
| 命令行工具 | 11 |
| 桌面应用 | 4 |
| Python 包 | **22** |
| R 包 | **10** |

本机可用仍是 9 个（Python、Node、TeX、NumPy/SciPy、pandas、Matplotlib/seaborn、
statsmodels、scikit-learn、PyTorch），其余按"云主机预装"对待。
