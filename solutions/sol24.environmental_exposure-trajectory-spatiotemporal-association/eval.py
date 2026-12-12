"""评估：汇总暴露重建精度与暴露-健康关联结论。"""


def _interpret_evalue(ev):
    if ev >= 2.0:
        return "稳健：需很强的未测量混杂才能推翻结论"
    if ev >= 1.5:
        return "中等：中等强度未测量混杂可能推翻结论"
    return "脆弱：较弱未测量混杂即可推翻结论"


def run_eval(res):
    print("=" * 64)
    print("  sol89 环境暴露-轨迹大数据-关联分析 — 评估结果")
    print("=" * 64)

    print(f"\n【1. 暴露面重建精度】（IDW 由监测站重建 vs 真值）")
    print(f"  RMSE = {res['exposure_surface_rmse']:.2f} μg/m³ | "
          f"MAE = {res['exposure_surface_mae']:.2f} | R² = {res['exposure_surface_r2']:.3f}")
    print("  说明：重建精度决定下游暴露测量误差，误差越大关联越被稀释（回归稀释）。")

    print(f"\n【2. 暴露-健康主关联】（Logistic，校正年龄/BMI/吸烟/SES）")
    print(f"  粗 OR = {res['or_crude']:.3f} (P={res['or_crude_p']:.4f})")
    print(f"  校正 OR = {res['or_adj']:.3f} "
          f"({res['or_adj_lo']:.3f}~{res['or_adj_hi']:.3f}), P={res['or_adj_p']:.4f}")
    print(f"  结论：暴露每升 1 个标准差，"
          f"{'风险升高' if res['or_adj'] > 1 else '风险降低'}"
          f"{'且显著' if res['or_adj_p'] < 0.05 else '但不显著'}")

    print(f"\n【3. E-value 因果稳健性】"
          f"{'（via medcausal）' if res['used_medcausal'] else '（自包含兜底）'}")
    print(f"  E-value = {res['evalue']:.3f} → {_interpret_evalue(res['evalue'])}")
    print("  含义：未测量的混杂需达到此强度（RR）才能将结论解释掉。")

    if res["iptw"]:
        ip = res["iptw"]
        print(f"\n【4. IPTW 逆概率加权】（高 vs 低暴露，via medcausal）")
        print(f"  风险差 ATE = {ip['ate']:.3f} (95%CI {ip['ci'][0]:.3f}~{ip['ci'][1]:.3f})")
        print(f"  加权前最大 SMD = {ip['smd_max_before']:.3f} → "
              f"加权后 = {ip['smd_max_after']:.3f} → "
              f"{'已均衡(<0.1)' if ip['smd_balanced'] else '未完全均衡'}")

    print(f"\n【5. 分布滞后模型】各滞后日系数（含当日）：")
    for i, c in enumerate(res["dlm_coef"]):
        tag = "当日" if i == 0 else f"历史第{i}日"
        print(f"  {tag}: β = {c:+.4f}")
