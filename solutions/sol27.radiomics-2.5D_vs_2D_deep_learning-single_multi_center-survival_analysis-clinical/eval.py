"""
Sol27 eval 模式：传统组学 / 临床 / 2D DL / 2.5D DL / 联合 Cox 建模 + 指标汇总。

流程：
  Step 1.1  Radiomics：读预提取特征 → 标准化 → uni-Cox → Pearson → LASSO → CoxPH
  Step 2.1  临床基线统计表
  Step 2.2  Clinical：临床特征 uni-Cox → CoxPH
  Step 3.2  DL / DL25D：从 run_survival 的 BST 结果汇总风险分数
  Step 3.1  Combined：Radiomics + DL + DL25D + 临床特征 → CoxPH + Nomogram
  Step 4.1  C-index 汇总（bootstrap 95%CI）
  Step 4.2  time-dependent ROC / DCA / 校准曲线
  Step 4.3  Kaplan-Meier 曲线

统一约定：所有模型产出「风险分数」，风险越高值越大。
  - C-index 用 concordance_index(duration, -risk, event)
  - time-dependent AUC 用 analysis_pred_binary(gt, risk)
"""
import os
import warnings
from collections import OrderedDict

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import get_param

warnings.filterwarnings("ignore")
plt.rcParams['figure.dpi'] = 150


def _to_nii(s):
    s = str(s)
    return s if s.endswith(('.nii.gz', '.nii')) else f"{s}.nii.gz"


def load_label():
    labelf = get_param('label_file', 'split_info/label-RND-0.csv')
    label = pd.read_csv(labelf, dtype={'ID': str})
    label['ID'] = label['ID'].map(_to_nii)
    return label


def _save_pred(mn, preds):
    """preds: {subset: DataFrame[ID, risk]} -> results/{mn}_cox_predictions_{subset}.csv"""
    os.makedirs('results', exist_ok=True)
    for subset, df in preds.items():
        df = df.rename(columns={'risk': mn})
        df[['ID', mn]].to_csv(f'results/{mn}_cox_predictions_{subset}.csv', index=False)


def _load_pred(mn):
    """读取某模型的全部预测，返回 DataFrame[ID, mn]。"""
    parts = []
    for subset in get_param('subsets', []):
        f = f'results/{mn}_cox_predictions_{subset}.csv'
        if os.path.exists(f):
            parts.append(pd.read_csv(f, dtype={'ID': str}))
    if not parts:
        return pd.DataFrame(columns=['ID', mn])
    return pd.concat(parts, axis=0).drop_duplicates('ID')


# ============================================================ #
# Step 1.1  Radiomics 传统组学 Cox
# ============================================================ #
def radiomics_model(label):
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')
    group_col = get_param('dataset_column', 'group')
    subsets = get_param('subsets', [])

    rad_file = get_param('rad_features_file', None)
    if not rad_file or not os.path.exists(rad_file):
        raise RuntimeError(f'找不到预提取组学特征：{rad_file}，请先确认 config 的 rad_features_file')

    rad = pd.read_csv(rad_file, dtype={'ID': str})
    rad['ID'] = rad['ID'].map(_to_nii)
    df = rad.merge(label[['ID', event_col, duration_col, group_col]], on='ID', how='inner')
    feat_cols = [c for c in df.columns if c not in (event_col, duration_col, group_col, 'ID')]
    print(f'[Radiomics] 合并后 {df.shape[0]} 例，{len(feat_cols)} 个特征')

    from utils.comp1 import normalize_df, select_feature, lasso_cv_coefs

    data = normalize_df(df, not_norm=[event_col, duration_col, 'ID'], group=group_col)
    train = data[data[group_col] == 'train']

    from utils.survival import uni_cox
    sel = uni_cox(train, duration_col=duration_col, event_col=event_col,
                  cols=feat_cols, pvalue_thres=get_param('pvalue', 0.05))
    if not sel:
        sel = feat_cols[:20]
    print(f'[Radiomics] uni-Cox 选出 {len(sel)} 个特征')

    corr = train[sel].corr('pearson')
    sel = select_feature(corr, threshold=0.9, topn=2048, verbose=False)

    from sklearn.linear_model import Lasso
    X = train[sel].fillna(0).astype(float)
    y = train[event_col].astype(float)
    try:
        alpha = lasso_cv_coefs(X, y)
        lasso = Lasso(alpha=alpha, max_iter=5000)
        lasso.fit(X, y)
        lasso_sel = [f for f, c in zip(sel, lasso.coef_) if abs(c) > 1e-6]
    except Exception:
        lasso_sel = sel[:5]
    if not lasso_sel:
        lasso_sel = sel[:5]
    print(f'[Radiomics] LASSO 选出 {len(lasso_sel)} 个特征')

    from lifelines import CoxPHFitter
    cph = CoxPHFitter(penalizer=0.1)
    cph.fit(train[lasso_sel + [duration_col, event_col]],
            duration_col=duration_col, event_col=event_col)
    print(f'[Radiomics] Cox C-index(train) = {cph.concordance_index_:.4f}')

    preds = OrderedDict()
    for subset in subsets:
        s = data[data[group_col] == subset]
        risk = cph.predict_partial_hazard(s[lasso_sel].fillna(0))
        preds[subset] = pd.DataFrame({'ID': s['ID'].values, 'risk': risk.values})
    _save_pred('Radiomics', preds)
    return cph, lasso_sel


# ============================================================ #
# Step 2.1  临床基线统计
# ============================================================ #
def clinical_stats(label):
    clinic_file = get_param('clinic_file', None)
    clin = pd.read_csv(clinic_file, dtype={'ID': str})
    clin['ID'] = clin['ID'].map(_to_nii)
    df = clin.merge(label[['ID', 'group']], on='ID', how='inner')
    feat_cols = [c for c in df.columns if c not in ('ID', 'group')]

    from utils.comp1 import fillna
    from utils.stats import clinic_stats as _clinic_stats

    df = fillna(df)
    continuous = [c for c in feat_cols
                  if pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique() > 6]
    os.makedirs('data', exist_ok=True)
    try:
        stats = _clinic_stats(df, stats_columns=feat_cols, label_column='group',
                              group_column=None, continuous_columns=continuous,
                              pretty=True, verbose=False)
        stats.to_csv('data/statics.csv', index=False, encoding='utf_8_sig')
        print(f'[Clinical] 基线统计表已生成：{stats.shape}')
    except Exception as e:
        print(f'[Clinical] 基线统计跳过：{str(e)[:100]}')
    return clin


# ============================================================ #
# Step 2.2  Clinical 临床 Cox
# ============================================================ #
def clinical_model(label, clin):
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')
    group_col = get_param('dataset_column', 'group')
    subsets = get_param('subsets', [])

    df = clin.merge(label[['ID', event_col, duration_col, group_col]], on='ID', how='inner')
    feat_cols = [c for c in df.columns if c not in (event_col, duration_col, group_col, 'ID')]

    from utils.comp1 import normalize_df, fillna
    data = normalize_df(fillna(df), not_norm=[event_col, duration_col, 'ID'], group=group_col)
    train = data[data[group_col] == 'train']

    from utils.survival import uni_cox
    sel = uni_cox(train, duration_col=duration_col, event_col=event_col,
                  cols=feat_cols, pvalue_thres=get_param('pvalue', 0.05))
    if not sel:
        sel = feat_cols
    print(f'[Clinical] uni-Cox 选出 {len(sel)} 个临床特征')

    from lifelines import CoxPHFitter
    cph = CoxPHFitter(penalizer=0.5)
    cph.fit(train[sel + [duration_col, event_col]],
            duration_col=duration_col, event_col=event_col)
    print(f'[Clinical] Cox C-index(train) = {cph.concordance_index_:.4f}')

    preds = OrderedDict()
    for subset in subsets:
        s = data[data[group_col] == subset]
        risk = cph.predict_partial_hazard(s[sel].fillna(0))
        preds[subset] = pd.DataFrame({'ID': s['ID'].values, 'risk': risk.values})
    _save_pred('Clinical', preds)
    return cph, sel


# ============================================================ #
# Step 3.2  DL / DL25D 风险分数（读 run_survival 的 BST 结果）
# ============================================================ #
def get_dl_risk(model_root_key, sel_model_key, col_name, ext):
    model_root = os.path.join(get_param(model_root_key, 'dl_models'),
                              get_param(sel_model_key, 'resnet50'))
    viz = os.path.join(model_root, 'viz')
    parts = []
    for tag in ['TRAIN', 'VAL', 'TEST']:
        f = os.path.join(viz, f'BST_{tag}_RESULTS.txt')
        if os.path.exists(f):
            parts.append(pd.read_csv(f, sep='\t', header=None,
                                     names=['ID', col_name, 'event_', 'duration_']))
    if not parts:
        raise RuntimeError(f'未找到 {col_name} 结果，请先运行 train 模式')
    dl = pd.concat(parts, axis=0)
    dl['ID'] = dl['ID'].map(lambda x: os.path.basename(x).replace(ext, '.nii.gz'))
    dl = dl[['ID', col_name]].drop_duplicates('ID')
    print(f'[{col_name}] 读取风险分数 {len(dl)} 例')
    return dl


def _dl_to_preds(label, col_name, dl_df):
    group_col = get_param('dataset_column', 'group')
    subsets = get_param('subsets', [])
    preds = OrderedDict()
    for subset in subsets:
        s = label[label[group_col] == subset][['ID']].merge(dl_df, on='ID', how='inner')
        preds[subset] = pd.DataFrame({'ID': s['ID'].values, 'risk': s[col_name].values})
    _save_pred(col_name, preds)
    return dl_df


def dl_model(label):
    return _dl_to_preds(label, 'DL',
                        get_dl_risk('model_root', 'dl_sel_model', 'DL', '.png'))


def dl25d_model(label):
    return _dl_to_preds(label, 'DL25D',
                        get_dl_risk('model25d_root', 'dl25d_sel_model', 'DL25D', '.npy'))


# ============================================================ #
# Step 3.1  Combined 联合模型
# ============================================================ #
def combined_model(label, clin, clin_sel):
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')
    group_col = get_param('dataset_column', 'group')
    subsets = get_param('subsets', [])

    rad_pred = _load_pred('Radiomics')
    dl_pred = _load_pred('DL')
    dl25d_pred = _load_pred('DL25D')

    clin_feat = clin[['ID'] + [c for c in clin_sel if c in clin.columns]].copy()
    df = clin_feat.merge(rad_pred, on='ID', how='inner') \
                  .merge(dl_pred, on='ID', how='inner') \
                  .merge(dl25d_pred, on='ID', how='inner') \
                  .merge(label[['ID', event_col, duration_col, group_col]], on='ID', how='inner')

    from utils.comp1 import normalize_df, fillna
    keep = [event_col, duration_col, 'ID']
    data = normalize_df(fillna(df), not_norm=keep, group=group_col)
    comb_feat = [c for c in data.columns if c not in (event_col, duration_col, group_col, 'ID')]
    print(f'[Combined] 联合样本 {data.shape[0]} 例，特征：{comb_feat}')

    train = data[data[group_col] == 'train']
    from lifelines import CoxPHFitter
    cph = CoxPHFitter(penalizer=0.3)
    cph.fit(train[comb_feat + [duration_col, event_col]],
            duration_col=duration_col, event_col=event_col)
    print(f'[Combined] Cox C-index(train) = {cph.concordance_index_:.4f}')

    preds = OrderedDict()
    for subset in subsets:
        s = data[data[group_col] == subset]
        risk = cph.predict_partial_hazard(s[comb_feat].fillna(0))
        preds[subset] = pd.DataFrame({'ID': s['ID'].values, 'risk': risk.values})
    _save_pred('Combined', preds)

    # Nomogram（可选，失败不影响主链路）
    try:
        from utils import nomogram
        sur_name = get_param('time_settings', {})
        nomogram.nomogram(train, duration=duration_col, result=event_col,
                          columns=comb_feat,
                          survs=list(sur_name.values()),
                          surv_names=list(sur_name.keys()), with_r=False,
                          width=7000, height=5000, save_name='img/nomogram.png',
                          x_range='0.01,0.25,0.5,0.75,0.95')
        print('[Combined] Nomogram 已生成 img/nomogram.png')
    except Exception as e:
        print(f'[Combined] Nomogram 跳过：{str(e)[:100]}')

    return cph


# ============================================================ #
# Step 4.1  C-index 汇总
# ============================================================ #
def run_cindex(label):
    from lifelines.utils import concordance_index
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')
    group_col = get_param('dataset_column', 'group')
    subsets = get_param('subsets', [])
    summary_models = get_param('summary_models', [])

    def _bootstrap_ci(t, e, r, n=500, seed=0):
        rng = np.random.default_rng(seed)
        vals = []
        for _ in range(n):
            idx = rng.integers(0, len(t), len(t))
            try:
                vals.append(concordance_index(t[idx], -r[idx], e[idx]))
            except Exception:
                pass
        if len(vals) < 2:
            return (float('nan'), float('nan'))
        return tuple(np.percentile(vals, [2.5, 97.5]))

    metrics = []
    for mn in summary_models:
        pred = _load_pred(mn)
        merged = pred.merge(label, on='ID', how='inner')
        for subset in subsets:
            s = merged[merged[group_col] == subset]
            if len(s) < 5:
                continue
            ci = concordance_index(s[duration_col].values, -s[mn].values,
                                   s[event_col].values)
            lo, hi = _bootstrap_ci(s[duration_col].values, s[event_col].values,
                                   s[mn].values)
            metrics.append({'Model': mn, 'Cohort': subset, 'C-index': round(ci, 4),
                            '95% CI': f'{lo:.4f}-{hi:.4f}'})
            print(f'[C-index] {mn} @ {subset} (n={len(s)}): {ci:.4f} ({lo:.4f}-{hi:.4f})')
    metric_df = pd.DataFrame(metrics)
    metric_df.to_csv('results/metrics.csv', index=False)
    return metric_df


# ============================================================ #
# Step 4.2  time-dependent ROC / DCA / 校准
# ============================================================ #
def run_time_dependent(label):
    from utils.metrics import get_time_dependent_gt, analysis_pred_binary
    from utils.comp1 import draw_roc, draw_calibration, plot_DCA
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')
    group_col = get_param('dataset_column', 'group')
    subsets = get_param('subsets', [])
    summary_models = get_param('summary_models', [])

    join = None
    for mn in summary_models:
        pred = _load_pred(mn)
        join = pred if join is None else join.merge(pred, on='ID', how='inner')
    join = join.merge(label, on='ID', how='inner')

    rows = []
    for tname, time in get_param('time_settings', {}).items():
        for subset in subsets:
            s = join[join[group_col] == subset]
            if len(s) < 5:
                continue
            gt = get_time_dependent_gt(None, s[duration_col].values,
                                       s[event_col].values, time_point=time)
            if len(np.unique(gt)) < 2:
                print(f'[TD-AUC] {subset} @ {tname} (n={len(s)}): 单类标签，跳过')
                continue
            gts = [gt for _ in summary_models]
            preds = [s[mn].values for mn in summary_models]
            try:
                draw_roc(gts, preds, labels=summary_models,
                         title=f'Cohort {subset} {tname} ROC')
                plt.savefig(f'img/{tname}_{subset}_auc.svg', bbox_inches='tight')
                plt.close()
            except Exception as e:
                print(f'[TD-AUC] ROC 跳过：{str(e)[:80]}')
            try:
                plot_DCA(preds, gt, title=f'Cohort {subset} {tname} DCA',
                         labels=summary_models, y_min=-0.15, remap=True)
                plt.savefig(f'img/{tname}_{subset}_dca.svg', bbox_inches='tight')
                plt.close()
            except Exception as e:
                print(f'[TD-AUC] DCA 跳过：{str(e)[:80]}')
            try:
                draw_calibration(pred_scores=preds, n_bins=5, remap=True,
                                 y_test=gts, model_names=summary_models)
                plt.title(f'Cohort {subset} {tname} Calibration')
                plt.savefig(f'img/{tname}_{subset}_cali.svg', bbox_inches='tight')
                plt.close()
            except Exception as e:
                print(f'[TD-AUC] 校准跳过：{str(e)[:80]}')

            for mn, y, score in zip(summary_models, gts, preds):
                acc, auc, ci, tpr, tnr, ppv, npv, prec, rec, f1, thres = \
                    analysis_pred_binary(y, score)
                rows.append({'Signature': mn, 'Accuracy': acc, 'AUC': auc,
                             '95% CI': f'{ci[0]:.4f}-{ci[1]:.4f}',
                             'Sensitivity': tpr, 'Specificity': tnr,
                             'PPV': ppv, 'NPV': npv, 'Survival': tname,
                             'Cohort': subset})

    if rows:
        time_metrics = pd.DataFrame(rows)
        time_metrics.to_csv('results/time_dependent_metrics.csv', index=False)
        print(f'[TD-AUC] 已生成 {len(rows)} 条时间依赖指标')
    else:
        print('[TD-AUC] 无可用时间依赖指标')


# ============================================================ #
# Step 4.3  Kaplan-Meier 曲线
# ============================================================ #
def run_km(label):
    from lifelines import KaplanMeierFitter
    from lifelines.statistics import logrank_test
    event_col = get_param('event_col', 'event')
    duration_col = get_param('duration_col', 'duration')
    group_col = get_param('dataset_column', 'group')
    subsets = get_param('subsets', [])
    summary_models = get_param('summary_models', [])

    for mn in summary_models:
        pred = _load_pred(mn)
        merged = pred.merge(label, on='ID', how='inner')
        for subset in subsets:
            s = merged[merged[group_col] == subset]
            if len(s) < 5:
                continue
            med = s[mn].median()
            high = s[s[mn] > med]
            low = s[s[mn] <= med]
            plt.figure(figsize=(7, 5))
            kmf_h = KaplanMeierFitter()
            kmf_h.fit(high[duration_col], event_observed=high[event_col], label='High Risk')
            kmf_h.plot_survival_function(color='r')
            kmf_l = KaplanMeierFitter()
            kmf_l.fit(low[duration_col], event_observed=low[event_col], label='Low Risk')
            kmf_l.plot_survival_function(color='g')
            try:
                res = logrank_test(high[duration_col], low[duration_col],
                                   event_observed_A=high[event_col],
                                   event_observed_B=low[event_col])
                plt.text(0.05, 0.05, f'log-rank p={res.p_value:.3f}',
                         transform=plt.gca().transAxes)
            except Exception:
                pass
            plt.title(f'{mn} @ {subset}')
            plt.xlabel('Time (months)')
            plt.ylabel('Survival probability')
            plt.savefig(f'img/{mn}_KM_{subset}.svg', bbox_inches='tight')
            plt.close()
    print('[KM] Kaplan-Meier 曲线已生成')


# ============================================================ #
# 主入口
# ============================================================ #
def run():
    os.makedirs('img', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    os.makedirs('features', exist_ok=True)
    os.makedirs('data', exist_ok=True)

    label = load_label()

    radiomics_model(label)
    clin = clinical_stats(label)
    _, clin_sel = clinical_model(label, clin)
    dl_model(label)
    dl25d_model(label)
    combined_model(label, clin, clin_sel)
    run_cindex(label)
    run_time_dependent(label)
    run_km(label)
    print('[eval] 全部完成')


if __name__ == '__main__':
    run()
