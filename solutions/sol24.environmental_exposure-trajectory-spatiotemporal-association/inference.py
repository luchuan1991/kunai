"""推理：给定个体轨迹 → 估算动态暴露 → 预测健康风险，并产出可视化。

演示"多源时空大数据驱动的环境健康研究"如何落到单个研究对象。
"""

import numpy as np

from dataset import make_study
from train import run_pipeline, estimate_point_exposure, time_weighted_exposure


def _predict_risk(cum, age, bmi, smoke, ses, model):
    """用拟合的 Logistic 模型预测个体风险（特征标准化后）。"""
    beta = model["beta"]
    xmean, xstd = model["xmean"], model["xstd"]
    z = np.array([cum, age, bmi, float(smoke), ses])
    z = (z - xmean) / xstd
    logit = beta[0] + beta[1:].dot(z)
    return float(1.0 / (1.0 + np.exp(-logit)))


def run_inference(subject_idx=0):
    meta, df_cov = make_study()
    res = run_pipeline(meta, df_cov)
    model = res["model"]
    cum = res["cum_est"]

    # 选取示例个体（默认索引 0），也可取暴露最高/最低者对比
    s = subject_idx if subject_idx < len(meta["subjects"]) else 0
    sub = meta["subjects"][s]
    age = float(df_cov["age"][s]); bmi = float(df_cov["bmi"][s])
    smoke = int(df_cov["smoke"][s]); ses = float(df_cov["ses"][s])

    risk = _predict_risk(cum[s], age, bmi, smoke, ses, model)
    pop_mean = float(np.mean([
        _predict_risk(cum[i], df_cov["age"][i], df_cov["bmi"][i],
                      int(df_cov["smoke"][i]), df_cov["ses"][i], model)
        for i in range(len(cum))
    ]))

    print("=" * 64)
    print("  sol89 个体推理示例")
    print("=" * 64)
    print(f"受试者 #{s}：年龄 {age:.0f}，BMI {bmi:.1f}，吸烟 {'是' if smoke else '否'}")
    print(f"估算累积暴露 = {cum[s]:.2f} μg/m³（人群均值 {cum.mean():.2f}）")
    print(f"预测健康风险 = {risk:.3f}（{risk*100:.1f}%）| 人群平均风险 {pop_mean*100:.1f}%")

    # 该个体轨迹逐点暴露（用于可视化/解释）
    pe = estimate_point_exposure(sub["gps_lat"], sub["gps_lon"], sub["gps_hour"], meta)
    daily = time_weighted_exposure(pe, sub["micro"])
    print(f"当日轨迹时间加权暴露 = {daily:.2f} μg/m³（停留点越多，室内微环境越低）")

    _visualize(meta, sub, pe, res)
    return res


def _visualize(meta, sub, point_exposure, res):
    """轨迹 × 暴露可视化（matplotlib 不可用时跳过）。"""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        print("（matplotlib 不可用，跳过可视化）")
        return

    # 图1：轨迹点按暴露着色 + 监测站
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.5))
    sc = ax[0].scatter(sub["gps_lon"], sub["gps_lat"], c=point_exposure,
                       cmap="jet", s=22)
    ax[0].scatter(meta["stations_lon"], meta["stations_lat"], c="k",
                  marker="^", s=60, label="Stations")
    ax[0].set_title(f"Subject #{sub['id']} point-level exposure (ug/m3)")
    ax[0].set_xlabel("Longitude"); ax[0].set_ylabel("Latitude")
    fig.colorbar(sc, ax=ax[0], fraction=0.046)
    ax[0].legend(loc="upper right")

    # 图2：暴露-风险响应曲线
    lo, hi = res["cum_est"].min(), res["cum_est"].max()
    grid = np.linspace(lo, hi, 100)
    model = res["model"]
    xmean, xstd = model["xmean"], model["xstd"]
    risks = []
    for c in grid:
        z = np.array([c, 50.0, 27.0, 0.3, 0.5])  # 基线协变量（中位附近）
        z = (z - xmean) / xstd
        logit = model["beta"][0] + model["beta"][1:].dot(z)
        risks.append(1.0 / (1.0 + np.exp(-logit)))
    ax[1].plot(grid, risks, color="crimson")
    ax[1].set_title("Exposure-health risk response (baseline covariates)")
    ax[1].set_xlabel("Cumulative exposure (ug/m3)"); ax[1].set_ylabel("Predicted risk")
    fig.tight_layout()
    fig.savefig("sol89_inference.png", dpi=120)
    print("可视化已保存：sol89_inference.png")


if __name__ == "__main__":
    run_inference()
