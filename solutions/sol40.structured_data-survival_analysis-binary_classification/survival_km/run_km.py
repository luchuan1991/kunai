# -*- coding: utf-8 -*-
"""通用生存分析 + Kaplan-Meier 曲线脚本。

输入一张包含生存时间（duration）、事件（event，0/1）、分组（group）的表，
对每个分组拟合 KaplanMeierFitter，绘制多组 KM 曲线（含 95% 置信区间），
并做 log-rank 检验（>=2 组时）。

用法示例（在方案目录内执行）：
  PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg \
    python survival_km/run_km.py \
    --data data/survival_demo.csv \
    --duration duration --event event --group group \
    --out survival_km/out
"""
import argparse
import os
import warnings

import matplotlib
matplotlib.use('Agg')  # 无界面后端，避免缺少显示环境时报错
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter
from lifelines.statistics import multivariate_logrank_test

# 曲线调色板（按组依次取色）
_PALETTE = [
    '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728',
    '#9467bd', '#8c564b', '#e377c2', '#7f7f7f',
]


def _setup_chinese_font():
    """配置 matplotlib 中文显示，返回实际使用的字体名。

    优先 SimHei，其次微软雅黑等；均不可用时返回 None（调用方回退英文标签）。
    """
    from matplotlib import font_manager
    candidates = ['SimHei', 'Microsoft YaHei', 'Noto Sans CJK SC',
                  'Arial Unicode MS', 'WenQuanYi Zen Hei']
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in available:
            plt.rcParams['font.sans-serif'] = [name, 'DejaVu Sans']
            plt.rcParams['axes.unicode_minus'] = False
            return name
    return None


def read_table(path: str) -> pd.DataFrame:
    """按扩展名判定分隔符读取表格，tsv/txt 用制表符，其余用逗号。"""
    if not os.path.exists(path):
        raise SystemExit('错误: 输入文件不存在: %s' % path)
    lower = path.lower()
    if lower.endswith('.tsv') or lower.endswith('.txt'):
        return pd.read_csv(path, sep='\t')
    return pd.read_csv(path)


def validate(df: pd.DataFrame, duration_col: str, event_col: str,
             group_col: str) -> pd.DataFrame:
    """校验必需列、duration 数值、event 0/1、group 非空。"""
    for col in (duration_col, event_col, group_col):
        if col not in df.columns:
            raise SystemExit(
                '错误: 缺少必需列 "%s"。实际列: %s' % (col, list(df.columns)))

    work = df.copy()

    # duration 转为数值，非法值报错
    work[duration_col] = pd.to_numeric(work[duration_col], errors='coerce')
    bad_duration = work[duration_col].isna().sum()
    if bad_duration > 0:
        raise SystemExit(
            '错误: "%s" 列存在 %d 个非数值/缺失值，请先清洗。' % (duration_col, bad_duration))
    if (work[duration_col] <= 0).any():
        warnings.warn('提示: "%s" 列存在 <=0 的值，KaplanMeierFitter 可能报错。' % duration_col)

    # event 校验 0/1
    event_vals = set(pd.unique(work[event_col].dropna()))
    if not event_vals.issubset({0, 1}):
        raise SystemExit(
            '错误: "%s" 列必须是 0/1（删失/事件），当前取值: %s' % (event_col, sorted(event_vals)))

    # group 非空，转为字符串分类
    work[group_col] = work[group_col].astype(str)
    if work[group_col].str.strip().eq('').any() or work[group_col].isna().any():
        raise SystemExit('错误: "%s" 列存在空值，请先清洗。' % group_col)

    if len(work) == 0:
        raise SystemExit('错误: 数据为空。')

    return work


def main() -> None:
    parser = argparse.ArgumentParser(
        description='通用生存分析 + Kaplan-Meier 曲线')
    parser.add_argument('--data', default='data/survival_demo.csv',
                        help='输入 csv/tsv 路径')
    parser.add_argument('--duration', default='duration',
                        help='生存时间列名')
    parser.add_argument('--event', default='event',
                        help='事件列名（0/1）')
    parser.add_argument('--group', default='group',
                        help='分组列名')
    parser.add_argument('--out', default='out', help='输出目录')
    args = parser.parse_args()

    font_name = _setup_chinese_font()
    use_chinese = font_name is not None
    if not use_chinese:
        warnings.warn('未找到可用中文字体，图表将使用英文标签。')

    df = validate(read_table(args.data), args.duration, args.event, args.group)
    os.makedirs(args.out, exist_ok=True)

    duration = df[args.duration].astype(float).values
    event = df[args.event].astype(int).values
    group_labels = df[args.group].astype(str).values

    groups = sorted(pd.unique(group_labels).tolist())
    print('读取 %d 条记录，共 %d 组: %s' % (len(df), len(groups), groups))

    # 拟合每组 KM 并画曲线
    fitters = []
    valid_groups = []
    summary_lines = []
    fig, ax = plt.subplots(figsize=(10, 6))
    for g in groups:
        mask = group_labels == g
        n = int(mask.sum())
        # 空组无法拟合（KaplanMeierFitter 对空数组会崩），跳过并提示
        if n == 0:
            warnings.warn('组 %s 样本数为 0，已跳过。' % g)
            continue
        t = duration[mask]
        e = event[mask]
        kmf = KaplanMeierFitter()
        kmf.fit(t, event_observed=e, label=g)
        kmf.plot_survival_function(
            ax=ax,
            ci_show=True,
            ci_alpha=0.2,
            show_censors=False,
            color=_PALETTE[len(fitters) % len(_PALETTE)],
        )
        fitters.append(kmf)
        valid_groups.append(g)

        n_event = int(e.sum())
        n_censor = n - n_event
        median = kmf.median_survival_time_
        median_str = '%.3f' % median if np.isfinite(median) else '未达到(NA)'
        summary_lines.append('组 %s: 样本数=%d, 事件数=%d, 删失数=%d, 中位生存时间=%s'
                             % (g, n, n_event, n_censor, median_str))
        print(summary_lines[-1])

    if not fitters:
        raise SystemExit('错误: 所有分组样本数均为 0，没有可拟合的数据。')

    # 图例 / 标题 / 坐标轴
    ax.set_xlabel('时间' if use_chinese else 'Time')
    ax.set_ylabel('生存概率' if use_chinese else 'Survival probability')
    ax.set_title('Kaplan-Meier 生存曲线' if use_chinese
                 else 'Kaplan-Meier survival curves')
    ax.set_ylim(-0.05, 1.05)
    ax.legend(title=args.group, loc='upper right')
    ax.grid(alpha=0.3)

    # 可选 number-at-risk 表（API 不符则省略）
    try:
        from lifelines.plotting import add_at_risk_counts
        add_at_risk_counts(*fitters, ax=ax)
    except Exception as exc:  # noqa: BLE001
        warnings.warn('add_at_risk_counts 不可用，已省略: %s' % exc)

    km_png = os.path.join(args.out, 'km_curve.png')
    fig.tight_layout()
    fig.savefig(km_png, dpi=150, bbox_inches='tight')
    plt.close(fig)
    print('已保存曲线: %s' % km_png)

    # log-rank 检验（>=2 组）
    logrank_lines = []
    if len(valid_groups) >= 2:
        valid_mask = np.isin(group_labels, valid_groups)
        try:
            result = multivariate_logrank_test(duration[valid_mask],
                                               group_labels[valid_mask],
                                               event_observed=event[valid_mask])
            p_value = result.p_value
            logrank_lines.append('log-rank 检验: 统计量=%.4f, p 值=%.6f'
                                 % (result.test_statistic, p_value))
            print(logrank_lines[-1])
        except Exception as exc:  # noqa: BLE001
            logrank_lines.append('log-rank 检验失败: %s' % exc)
            warnings.warn(logrank_lines[-1])
    else:
        logrank_lines.append('仅 %d 组，跳过 log-rank 检验（需 >=2 组）。'
                             % len(valid_groups))

    # 写汇总
    summary_path = os.path.join(args.out, 'km_summary.txt')
    with open(summary_path, 'w', encoding='utf-8') as f:
        f.write('通用生存分析汇总\n')
        f.write('数据文件: %s\n' % args.data)
        f.write('生存时间列: %s, 事件列: %s, 分组列: %s\n'
                % (args.duration, args.event, args.group))
        f.write('总样本数: %d\n\n' % len(df))
        f.write('各组统计:\n')
        for line in summary_lines:
            f.write('  %s\n' % line)
        f.write('\n')
        for line in logrank_lines:
            f.write('%s\n' % line)
    print('已保存汇总: %s' % summary_path)
    print('完成。')


if __name__ == '__main__':
    main()
