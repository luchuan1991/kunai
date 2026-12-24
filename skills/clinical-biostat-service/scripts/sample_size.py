#!/usr/bin/env python3
"""临床研究样本量计算（仅标准库）。

支持：
  means    两组均数比较
  props    两组率比较
  surv     两组生存率比较（ Schoenfeld 近似，需事件数 )

用法：
    python3 sample_size.py --test means --effect 0.5 --alpha 0.05 --power 0.80
    python3 sample_size.py --test props --p1 0.60 --p2 0.75 --alpha 0.05 --power 0.80
    python3 sample_size.py --test surv  --p1 0.60 --p2 0.75 --alpha 0.05 --power 0.80

关键：效应量必须有依据（文献 / 预实验 / 临床意义最小差值）。
依据不足时用 --sensitivity 给出一组敏感性分析，不要只报一个数。
"""
from __future__ import annotations

import argparse
import math
import sys


def z_from_alpha(alpha: float, two_sided: bool = True) -> float:
    """标准正态分位数（Beasley-Springer-Moro / 有理逼近）。"""
    p = alpha / 2 if two_sided else alpha
    if not 0 < p < 0.5:
        raise SystemExit("alpha 需在 (0, 0.5) 之间")
    return norm_ppf(1 - p)


def norm_ppf(q: float) -> float:
    """标准正态分布分位数，Acklam 有理逼近，相对误差 < 1e-9。"""
    if not 0 < q < 1:
        raise SystemExit("分位数需在 (0,1)")
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00]
    plow, phigh = 0.02425, 1 - 0.02425
    if q < plow:
        r = math.sqrt(-2 * math.log(q))
        return (((((c[0]*r+c[1])*r+c[2])*r+c[3])*r+c[4])*r+c[5]) / \
               ((((d[0]*r+d[1])*r+d[2])*r+d[3])*r+1)
    if q <= phigh:
        r = q - 0.5
        s = r * r
        return (((((a[0]*s+a[1])*s+a[2])*s+a[3])*s+a[4])*s+a[5])*r / \
               (((((b[0]*s+b[1])*s+b[2])*s+b[3])*s+b[4])*s+1)
    r = math.sqrt(-2 * math.log(1 - q))
    return -(((((c[0]*r+c[1])*r+c[2])*r+c[3])*r+c[4])*r+c[5]) / \
            ((((d[0]*r+d[1])*r+d[2])*r+d[3])*r+1)


def n_means(effect: float, alpha: float, power: float, ratio: float) -> tuple[float, float]:
    """两组均数比较，effect 为标准化均数差（Cohen d）。返回 (n1, n2)。"""
    if effect <= 0:
        raise SystemExit("effect 必须 > 0")
    za = z_from_alpha(alpha)
    zb = norm_ppf(power)
    n1 = (1 + 1 / ratio) * ((za + zb) / effect) ** 2
    return n1, n1 * ratio


def n_props(p1: float, p2: float, alpha: float, power: float, ratio: float) -> tuple[float, float]:
    """两组率比较。返回 (n1, n2)。"""
    for p in (p1, p2):
        if not 0 < p < 1:
            raise SystemExit("p1/p2 需在 (0,1)")
    if abs(p1 - p2) < 1e-9:
        raise SystemExit("p1 与 p2 相同，无法计算样本量")
    za = z_from_alpha(alpha)
    zb = norm_ppf(power)
    pbar = (p1 + ratio * p2) / (1 + ratio)
    term_a = za * math.sqrt(pbar * (1 - pbar) * (1 + 1 / ratio))
    term_b = zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / ratio)
    n1 = ((term_a + term_b) / abs(p1 - p2)) ** 2
    return n1, n1 * ratio


def n_surv(p1: float, p2: float, alpha: float, power: float, ratio: float) -> tuple[float, float, float]:
    """两组生存率比较（Schoenfeld 近似）。返回 (需要事件数, n1, n2)。"""
    for p in (p1, p2):
        if not 0 < p < 1:
            raise SystemExit("p1/p2 需在 (0,1)")
    if abs(p1 - p2) < 1e-9:
        raise SystemExit("p1 与 p2 相同，无法计算样本量")
    za = z_from_alpha(alpha)
    zb = norm_ppf(power)
    hr = math.log(p2) / math.log(p1) if p1 < 1 and p2 < 1 else 1.0
    if abs(hr - 1) < 1e-6:
        raise SystemExit("由两个生存率算出的 HR 约为 1，无法计算")
    # Schoenfeld: d = (za+zb)^2 / (p(1-p) * (log HR)^2)，p 为分配比例
    p_alloc = 1 / (1 + ratio)
    events = ((za + zb) ** 2) / (p_alloc * (1 - p_alloc) * (math.log(hr) ** 2))
    # 由事件数反推样本量：事件数 ≈ N * 平均事件率
    avg_event_rate = (p1 + ratio * p2) / (1 + ratio)
    n_total = events / avg_event_rate
    n1 = n_total / (1 + ratio)
    return events, n1, n1 * ratio


def main() -> int:
    ap = argparse.ArgumentParser(description="临床研究样本量计算")
    ap.add_argument("--test", choices=["means", "props", "surv"], required=True)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--power", type=float, default=0.80)
    ap.add_argument("--ratio", type=float, default=1.0, help="试验组:对照组比例，默认 1")
    ap.add_argument("--effect", type=float, help="means：标准化均数差 Cohen d")
    ap.add_argument("--p1", type=float, help="props/surv：试验组率或生存率")
    ap.add_argument("--p2", type=float, help="props/surv：对照组率或生存率")
    ap.add_argument("--dropout", type=float, default=0.0, help="脱落率 0-1")
    ap.add_argument("--sensitivity", default="", help="敏感性分析，逗号分隔的效应量或率对")
    ap.add_argument("--out", default="", help="输出文件")
    args = ap.parse_args()

    if not 0 < args.alpha < 1:
        raise SystemExit("alpha 需在 (0,1)")
    if not 0 < args.power < 1:
        raise SystemExit("power 需在 (0,1)")
    if args.ratio <= 0:
        raise SystemExit("ratio 必须 > 0")
    if not 0 <= args.dropout < 1:
        raise SystemExit("dropout 需在 [0,1)")

    lines: list[str] = []
    lines.append(f"== 样本量计算（{args.test}）")
    lines.append(f"alpha={args.alpha}（双侧）  把握度={args.power}  分配比例={args.ratio}:1"
                 f"  脱落率={args.dropout}")

    def report(tag: str, n1: float, n2: float, extra: str = "") -> None:
        # 向上取整；脱落率按 1/(1-dropout) 放大
        n1i = math.ceil(n1 / (1 - args.dropout))
        n2i = math.ceil(n2 / (1 - args.dropout))
        lines.append(f"\n[{tag}]")
        lines.append(f"  试验组 n1 = {n1i}")
        lines.append(f"  对照组 n2 = {n2i}")
        lines.append(f"  合计 N  = {n1i + n2i}")
        if extra:
            lines.append(f"  {extra}")

    if args.test == "means":
        if args.effect is None:
            raise SystemExit("means 需要 --effect（标准化均数差）")
        lines.append(f"效应量：标准化均数差 d={args.effect}")
        n1, n2 = n_means(args.effect, args.alpha, args.power, args.ratio)
        report("主分析", n1, n2)
    elif args.test == "props":
        if args.p1 is None or args.p2 is None:
            raise SystemExit("props 需要 --p1 与 --p2")
        lines.append(f"预期率：试验组 {args.p1}，对照组 {args.p2}")
        n1, n2 = n_props(args.p1, args.p2, args.alpha, args.power, args.ratio)
        report("主分析", n1, n2)
    else:
        if args.p1 is None or args.p2 is None:
            raise SystemExit("surv 需要 --p1 与 --p2（生存率）")
        lines.append(f"预期生存率：试验组 {args.p1}，对照组 {args.p2}")
        ev, n1, n2 = n_surv(args.p1, args.p2, args.alpha, args.power, args.ratio)
        report("主分析", n1, n2, f"需要事件数 ≈ {math.ceil(ev)}")

    # 敏感性分析
    if args.sensitivity:
        lines.append("\n== 敏感性分析")
        for item in args.sensitivity.split(","):
            item = item.strip()
            if not item:
                continue
            try:
                if args.test == "means":
                    d = float(item)
                    n1, n2 = n_means(d, args.alpha, args.power, args.ratio)
                    report(f"d={d}", n1, n2)
                else:
                    a, b = [float(x) for x in item.split("/")]
                    if args.test == "props":
                        n1, n2 = n_props(a, b, args.alpha, args.power, args.ratio)
                        report(f"p1={a}, p2={b}", n1, n2)
                    else:
                        ev, n1, n2 = n_surv(a, b, args.alpha, args.power, args.ratio)
                        report(f"p1={a}, p2={b}", n1, n2,
                               f"需要事件数 ≈ {math.ceil(ev)}")
            except (ValueError, SystemExit) as exc:
                lines.append(f"  跳过 {item}：{exc}")

    lines.append("\n== 前提与提醒")
    lines.append("1. 效应量必须有依据：文献、预实验或临床意义最小差值。")
    lines.append("2. 依据不足时给敏感性分析区间，不要只报一个数。")
    lines.append("3. 生存率比较用的是 Schoenfeld 近似，正式方案建议用专业软件复核。")
    lines.append("4. 样本量还需考虑亚组分析与多重比较的膨胀。")

    text = "\n".join(lines)
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"\n已写出 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
