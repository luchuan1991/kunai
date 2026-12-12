"""
Evaluation pipeline for sol14: Survival analysis — C-index, time-dependent AUC, Kaplan-Meier.
"""

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import utils as okcomp
from config import get_param  # unified config loader
from utils.metrics import analysis_pred_binary
from utils.metrics import calc_value_95ci
from utils.comp1 import plot_DCA, draw_calibration, draw_roc

plt.rcParams['figure.dpi'] = 300

# ===== Step 4.1: C-index computation =====

def run_cindex_eval():
    from lifelines.utils import concordance_index

    task_type = get_param('task_type', 'Rad')
    time_col = get_param('duration_col', 'duration')
    event_col = get_param('event_col', 'event')

    metric = []
    for subset in ['train', 'test']:
        result_file = f'results/{task_type}_cox_{subset}.csv'
        if not os.path.exists(result_file):
            continue
        df = pd.read_csv(result_file)
        # lifelines 约定：concordance_index 第二参数越大=生存越久；partial hazard 越大=风险越高，故取负号
        c_index = concordance_index(df[time_col], -df['risk_score'], df[event_col])

        # Bootstrap 95% CI（自实现，规避库版本签名不一致）
        def _bootstrap_ci(t, e, r, n_bootstrap=1000, seed=0):
            rng = np.random.default_rng(seed)
            vals = []
            for _ in range(n_bootstrap):
                idx = rng.integers(0, len(t), len(t))
                vals.append(concordance_index(t[idx], -r[idx], e[idx]))
            return np.percentile(vals, [2.5, 97.5])

        bootstrap_ci = _bootstrap_ci(df[time_col].values, df[event_col].values,
                                     df['risk_score'].values)
        ci_str = f"{bootstrap_ci[0]:.4f} - {bootstrap_ci[1]:.4f}"
        metric.append({'task_type': task_type, 'subset': subset,
                        'C-index': c_index, '95% CI': ci_str})
        print(f"{subset}: C-index = {c_index:.4f}, 95% CI = {ci_str}")

    metric_df = pd.DataFrame(metric)
    os.makedirs('results', exist_ok=True)
    metric_df.to_csv('results/metrics.csv', index=False)
    return metric_df

# ===== Step 4.2: Time-dependent AUC =====

def run_time_dependent_auc():
    from utils.metrics import get_time_dependent_gt

    task_type = get_param('task_type', 'Rad')
    time_col = get_param('duration_col', 'duration')
    event_col = get_param('event_col', 'event')
    time_settings = get_param('time_settings', {})
    # config.yaml 中 time_settings 为 {5Year: 60} 形式，统一取时间点数值列表
    if isinstance(time_settings, dict):
        time_settings = list(time_settings.values())

    for subset in ['train', 'test']:
        result_file = f'results/{task_type}_cox_{subset}.csv'
        if not os.path.exists(result_file):
            continue
        df = pd.read_csv(result_file)

        for t_point in time_settings:
            # get_time_dependent_gt(y_true, y_time, y_event, time_point)
            gt_binary = get_time_dependent_gt(
                None, df[time_col].values, df[event_col].values, time_point=t_point)
            if gt_binary is None:
                continue
            valid_mask = ~np.isnan(gt_binary)
            if valid_mask.sum() < 10:
                continue
            # 单类标签无法画 ROC，跳过
            if len(np.unique(gt_binary[valid_mask])) < 2:
                print(f"{subset} @ {t_point}m: 单类标签，跳过 ROC/DCA/校准")
                continue
            scores = df['risk_score'][valid_mask].values
            gt_valid = gt_binary[valid_mask]

            plt.figure(figsize=(6, 6))
            draw_roc([gt_valid], [scores], labels=[f'{t_point}m'], title=f'{task_type} {subset} {t_point}m AUC')
            plt.savefig(f'img/{task_type}_{subset}_{t_point}m_roc.svg', bbox_inches='tight')
            plt.close()

            plot_DCA(scores, gt_valid, title=f'{task_type} {subset} {t_point}m DCA', y_min=-0.15)
            plt.savefig(f'img/{task_type}_{subset}_{t_point}m_dca.svg', bbox_inches='tight')
            plt.close()

            draw_calibration(pred_scores=[scores], n_bins=5, y_test=[gt_valid],
                             model_names=[f'{task_type}_{t_point}m'])
            plt.title(f'{task_type} {subset} {t_point}m Calibration')
            plt.savefig(f'img/{task_type}_{subset}_{t_point}m_cali.svg', bbox_inches='tight')
            plt.close()

if __name__ == '__main__':
    run_cindex_eval()
    run_time_dependent_auc()
