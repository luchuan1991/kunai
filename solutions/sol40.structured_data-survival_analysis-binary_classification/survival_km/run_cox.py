"""通用生存分析 + Cox 多因素回归脚本。

输入一张包含生存时间（duration）、事件（event，0/1）及若干数值协变量的表，依次执行：
单因素 Cox（p 值筛选）-> LASSO-Cox 特征筛选 -> 多因素 Cox 回归
-> 风险评分（partial hazard）-> C-index -> time-dependent AUC。

产出（在 --out 目录）：
  cox_summary.txt ：单因素/多因素 Cox 表、LASSO 筛选特征、C-index 与各时间点 time-AUC
  forest_plot.png ：多因素 Cox 的 HR 森林图（含 95% CI）

用法示例（在方案目录内执行）：
  PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg \
    python survival_km/run_cox.py \
    --data data/survival_demo.csv \
    --duration duration --event event \
    --out survival_km/out_cox
"""

# -*- coding: utf-8 -*-
def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value
import argparse
import os
import sys
import warnings

import matplotlib
matplotlib.use('Agg')  # 无界面后端，避免缺少显示环境时报错
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# 兼容层导入：utils.* -> zkey_algo.custom.components.*
# 防御性注入 medml 路径，避免未设置 PYTHONPATH 时导入失败
_MEDML = _KP('E:/kunai/packages/medml')
if _MEDML not in sys.path:
    sys.path.insert(0, _MEDML)
from utils.survival import (  # noqa: E402
    uni_cox,
    lasso_cox_cv,
    multi_cox,
    get_x_y_survival,
    concordance_index,
    get_time_dependent_auc,
)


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


def validate(df: pd.DataFrame, duration_col: str, event_col: str) -> pd.DataFrame:
    """校验 duration 数值、event 0/1，返回清洗后的副本。"""
    for col in (duration_col, event_col):
        if col not in df.columns:
            raise SystemExit(
                '错误: 缺少必需列 "%s"。实际列: %s' % (col, list(df.columns)))

    work = df.copy()

    work[duration_col] = pd.to_numeric(work[duration_col], errors='coerce')
    bad_duration = work[duration_col].isna().sum()
    if bad_duration > 0:
        raise SystemExit(
            '错误: "%s" 列存在 %d 个非数值/缺失值，请先清洗。'
            % (duration_col, bad_duration))
    if (work[duration_col] <= 0).any():
        warnings.warn('提示: "%s" 列存在 <=0 的值，Cox 拟合可能报错。' % duration_col)

    event_vals = set(pd.unique(work[event_col].dropna()))
    if not event_vals.issubset({0, 1}):
        raise SystemExit(
            '错误: "%s" 列必须是 0/1（删失/事件），当前取值: %s'
            % (event_col, sorted(event_vals)))

    if len(work) == 0:
        raise SystemExit('错误: 数据为空。')

    return work


def detect_covariates(df: pd.DataFrame, duration_col: str, event_col: str,
                      explicit=None):
    """确定协变量列。

    explicit 非空时按序返回（跳过不存在的列）；否则自动取「数值列 ∩
    (排除 duration/event/group/ID)」。
    """
    exclude = {duration_col, event_col, 'group', 'ID'}
    if explicit:
        result = []
        for c in explicit:
            if c not in df.columns:
                warnings.warn('跳过不存在的协变量列: "%s"' % c)
                continue
            if c not in result:
                result.append(c)
        return result

    numeric = []
    for c in df.columns:
        if c in exclude:
            continue
        s = pd.to_numeric(df[c], errors='coerce')
        if s.notna().any():
            numeric.append(c)
        else:
            warnings.warn('跳过非数值列: "%s"' % c)
    return numeric


def _fmt(x):
    """把数值格式化为 4 位小数；None/NaN 记为 NA。"""
    try:
        val = float(x)
        if val != val:  # NaN
            return 'NA'
        return '%.4f' % val
    except (TypeError, ValueError):
        return 'NA'


def _parse_float_list(text):
    """把逗号分隔字符串解析为 float 列表；空返回 None。"""
    if not text:
        return None
    out = []
    for token in text.split(','):
        token = token.strip()
        if not token:
            continue
        try:
            out.append(float(token))
        except ValueError:
            warnings.warn('忽略无法解析的时间点: "%s"' % token)
    return out if out else None


def main() -> None:
    parser = argparse.ArgumentParser(
        description='通用生存分析 + Cox 多因素回归')
    parser.add_argument('--data', default='data/survival_demo.csv',
                        help='输入 csv/tsv 路径')
    parser.add_argument('--duration', default='duration',
                        help='生存时间列名')
    parser.add_argument('--event', default='event',
                        help='事件列名（0/1）')
    parser.add_argument('--covariates', default=None,
                        help='逗号分隔协变量列名（可选，不填则自动取数值列）')
    parser.add_argument('--pvalue', type=float, default=0.05,
                        help='单因素 Cox 筛选阈值')
    parser.add_argument('--time-points', default=None,
                        help='逗号分隔 time-AUC 时间点（可选）')
    parser.add_argument('--out', default='out_cox', help='输出目录')
    args = parser.parse_args()

    if not (0.0 < args.pvalue < 1.0):
        raise SystemExit('错误: --pvalue 必须在 (0,1) 之间。')

    font_name = _setup_chinese_font()
    use_chinese = font_name is not None
    if not use_chinese:
        warnings.warn('未找到可用中文字体，图表将使用英文标签。')

    # 1. 读表 + 校验
    data = validate(read_table(args.data), args.duration, args.event)
    print('读取 %d 条记录。' % len(data))

    # 2. 确定协变量列
    explicit = None
    if args.covariates:
        explicit = [c.strip() for c in args.covariates.split(',') if c.strip()]
    covariates = detect_covariates(data, args.duration, args.event, explicit)
    if not covariates:
        raise SystemExit('错误: 没有可用的协变量列，请用 --covariates 指定或检查数据。')

    # 预处理协变量为数值，并剔除常量列（避免 Cox 拟合崩溃）
    work = data.copy()
    usable = []
    for c in covariates:
        work[c] = pd.to_numeric(work[c], errors='coerce')
        if work[c].nunique(dropna=True) <= 1:
            warnings.warn('跳过常量协变量列: "%s"' % c)
            continue
        usable.append(c)
    covariates = usable
    if not covariates:
        raise SystemExit('错误: 所有协变量均为常量或不可数值化，无法进行 Cox 回归。')
    print('协变量列（%d 个）: %s' % (len(covariates), covariates))

    # 3. 单因素 Cox
    print('执行单因素 Cox 回归（p 值阈值 %.3f）...' % args.pvalue)
    sel, uni_info = uni_cox(
        work, args.duration, args.event, cols=covariates,
        pvalue_thres=args.pvalue, return_info=True)
    print('单因素 Cox 完成，共拟合 %d 个协变量，显著 %d 个: %s'
          % (len(uni_info), len(sel), sel))

    # 4. LASSO-Cox 筛选
    print('执行 LASSO-Cox 特征筛选...')
    X, y = get_x_y_survival(work, args.duration, args.event,
                            feature_cols=covariates)
    mask = X.notna().all(axis=1) & y.notna().all(axis=1)
    X = X.loc[mask]
    y = y.loc[mask]
    coef = lasso_cox_cv(X, y)
    lasso_sel = list(coef[coef != 0].index)
    print('LASSO 筛选特征（%d 个）: %s' % (len(lasso_sel), lasso_sel))

    # 最终多因素特征：LASSO 结果优先，其次单因素显著，最后全部协变量
    if lasso_sel:
        final_cols = [c for c in lasso_sel if c in covariates]
    elif sel:
        final_cols = [c for c in sel if c in covariates]
    else:
        final_cols = covariates
    print('多因素 Cox 使用特征（%d 个）: %s' % (len(final_cols), final_cols))

    # 5. 多因素 Cox
    print('拟合多因素 Cox 回归...')
    try:
        cph = multi_cox(work, args.duration, args.event, cols=final_cols)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(
            '错误: 多因素 Cox 拟合失败: %s。请检查协变量是否全为常量、'
            '样本量是否过少或是否存在完全共线。' % exc)

    # 构造与 multi_cox 内部一致的预测用数据（rename 成 duration/event 后 predict）
    df_multi = work[final_cols + [args.duration, args.event]].dropna().copy()
    df_multi = df_multi.rename(columns={args.duration: 'duration',
                                        args.event: 'event'})
    for c in final_cols:
        df_multi[c] = pd.to_numeric(df_multi[c], errors='coerce')
    df_multi = df_multi.dropna()
    if df_multi.shape[0] < 10:
        raise SystemExit('错误: 多因素分析有效样本过少（%d），无法计算风险评分。'
                         % df_multi.shape[0])
    print('多因素 Cox 拟合完成，用于预测的有效样本 %d 条。' % df_multi.shape[0])

    # 6. 风险评分（partial hazard = exp(xβ)，越大越危险）
    risk = cph.predict_partial_hazard(df_multi)

    # 7. C-index
    # lifelines 约定：concordance_index 第二参数越大 = 生存越久（风险越低）；
    # 而 risk（partial hazard = exp(xβ)）越大 = 风险越高，故取负号。
    cindex = concordance_index(df_multi['duration'], -risk, df_multi['event'])
    print('C-index = %.4f' % cindex)

    # 8. time-dependent AUC
    event_times = df_multi.loc[df_multi['event'] == 1, 'duration'].astype(float)
    if args.time_points:
        time_points = _parse_float_list(args.time_points)
    else:
        time_points = None
    if time_points is None:
        if len(event_times) == 0:
            time_points = []
            warnings.warn('无事件样本，跳过 time-AUC 计算。')
        else:
            raw = [float(np.median(event_times)),
                   float(np.percentile(event_times, 25)),
                   float(np.percentile(event_times, 75))]
            time_points = []
            for p in raw:
                p = round(p, 3)
                if p not in time_points:
                    time_points.append(p)
    time_auc = []
    for t in time_points:
        try:
            auc_t = get_time_dependent_auc(
                df_multi['duration'], df_multi['event'], risk, time_point=t)
        except Exception as exc:  # noqa: BLE001
            auc_t = float('nan')
            warnings.warn('时间点 %.3f 的 time-AUC 计算失败: %s' % (t, exc))
        time_auc.append((t, auc_t))
        print('time-AUC (t=%.3f) = %.4f' % (t, auc_t))

    # 9. 输出 cox_summary.txt
    os.makedirs(args.out, exist_ok=True)
    summary = cph.summary
    multi_rows = []
    for c in final_cols:
        if c not in summary.index:
            continue
        s = summary.loc[c]
        multi_rows.append({
            'covariate': c,
            'coef': float(s['coef']),
            'HR': float(s['exp(coef)']),
            'lower': float(s['exp(coef) lower 95%']),
            'upper': float(s['exp(coef) upper 95%']),
            'p': float(s['p']),
        })
    multi_info = pd.DataFrame(multi_rows)
    if not multi_info.empty:
        multi_info = multi_info.sort_values('HR', ascending=False)

    summary_path = os.path.join(args.out, 'cox_summary.txt')
    with open(summary_path, 'w', encoding='utf-8') as f:
        f.write('Cox 多因素回归分析汇总\n')
        f.write('数据文件: %s\n' % args.data)
        f.write('生存时间列: %s, 事件列: %s\n' % (args.duration, args.event))
        f.write('协变量列: %s\n' % ', '.join(covariates))
        f.write('总样本数: %d\n\n' % len(data))

        f.write('一、单因素 Cox\n')
        f.write('| 协变量 | HR | 95% CI | p |\n')
        f.write('| --- | --- | --- | --- |\n')
        if len(uni_info) == 0:
            f.write('| （无可拟合协变量） |\n')
        for _, row in uni_info.iterrows():
            ci = '%.4f-%.4f' % (row['lower'], row['upper'])
            f.write('| %s | %.4f | %s | %s |\n'
                    % (row['covariate'], row['HR'], ci, _fmt(row['p'])))
        f.write('\n')

        f.write('二、LASSO 筛选特征\n')
        if lasso_sel:
            for c in lasso_sel:
                f.write('- %s\n' % c)
        else:
            f.write('- （无，LASSO 未筛出特征）\n')
        f.write('\n')

        f.write('三、多因素 Cox\n')
        f.write('| 协变量 | coef | HR | 95% CI | p |\n')
        f.write('| --- | --- | --- | --- | --- |\n')
        if multi_info.empty:
            f.write('| （无可显示特征） |\n')
        for _, row in multi_info.iterrows():
            ci = '%.4f-%.4f' % (row['lower'], row['upper'])
            f.write('| %s | %.4f | %.4f | %s | %s |\n'
                    % (row['covariate'], row['coef'], row['HR'], ci,
                       _fmt(row['p'])))
        f.write('\n')

        f.write('四、模型性能\n')
        f.write('C-index: %.4f\n' % cindex)
        f.write('time-dependent AUC:\n')
        if time_auc:
            for t, auc_t in time_auc:
                f.write('  t=%.3f: %.4f\n' % (t, auc_t))
        else:
            f.write('  （无）\n')
    print('已保存汇总: %s' % summary_path)

    # 10. 森林图
    if multi_info.empty:
        warnings.warn('多因素 Cox 无可用特征，跳过森林图。')
    else:
        n_vars = len(multi_info)
        fig, ax = plt.subplots(figsize=(8, max(4, 0.55 * n_vars)))
        ypos = np.arange(n_vars)
        hr = multi_info['HR'].values.astype(float)
        lower = multi_info['lower'].values.astype(float)
        upper = multi_info['upper'].values.astype(float)
        # 用 log(HR) 线性轴绘制（HR 的 95% CI 在 log 尺度下对称），
        # 再用 HR 值标注刻度，避免 log 轴 formatter 的 Unicode 负号告警。
        log_hr = np.log(hr)
        xerr_low = log_hr - np.log(lower)
        xerr_high = np.log(upper) - log_hr
        ax.errorbar(log_hr, ypos, xerr=[xerr_low, xerr_high], fmt='o',
                    color='#1f77b4', ecolor='#1f77b4', capsize=3, markersize=5)
        ax.axvline(0.0, color='red', linestyle='--', linewidth=1.0)
        # 生成覆盖数据范围的 HR 刻度
        hr_ticks = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2, 1.5,
                    2.0, 2.5, 3.0, 4.0]
        lo = float(np.log(lower.min()))
        hi = float(np.log(upper.max()))
        hr_ticks = [t for t in hr_ticks if lo <= np.log(t) <= hi]
        ax.set_xticks([np.log(t) for t in hr_ticks])
        ax.set_xticklabels(['%g' % t for t in hr_ticks])
        ax.set_yticks(ypos)
        ax.set_yticklabels(multi_info['covariate'].tolist())
        ax.invert_yaxis()
        ax.set_xlabel('HR (95% CI)')
        ax.set_title('多因素 Cox 森林图' if use_chinese
                     else 'Multivariable Cox forest plot')
        ax.grid(axis='x', alpha=0.3)
        forest_path = os.path.join(args.out, 'forest_plot.png')
        fig.tight_layout()
        fig.savefig(forest_path, dpi=150, bbox_inches='tight')
        plt.close(fig)
        print('已保存森林图: %s' % forest_path)

    print('完成。')


if __name__ == '__main__':
    main()
