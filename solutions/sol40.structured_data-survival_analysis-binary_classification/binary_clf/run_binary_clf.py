"""通用二分类机器学习全流程脚本。

输入特征表 + 一个 label 列，严格防泄漏地执行：
分层拆分 -> SelectKBest 特征筛选（仅训练集 fit）-> 标准化（仅训练集 fit）
-> 训练 LR / RandomForest / XGBoost / KNN / SVM / ExtraTrees / LightGBM / MLP
-> 指标对比 + 混淆矩阵 + 特征重要性。

用法示例（在方案目录内执行）：
  PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg \
    python binary_clf/run_binary_clf.py \
    --data data/binary_demo.csv --label label --k 10 --test-size 0.2 \
    --out binary_clf/out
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
from collections import Counter
from math import ceil

import matplotlib
matplotlib.use('Agg')  # 无界面后端
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

# 兼容层导入：utils.* -> zkey_algo.custom.components.*
# 防御性注入 medml 路径，避免未设置 PYTHONPATH 时导入失败
_MEDML = _KP('E:/kunai/packages/medml')
if _MEDML not in sys.path:
    sys.path.insert(0, _MEDML)
from utils.metrics import analysis_pred_binary  # noqa: E402
from utils.ml import create_clf_model_none_overfit  # noqa: E402

MODEL_NAMES = ['LR', 'RandomForest', 'XGBoost', 'KNN',
               'SVM', 'ExtraTrees', 'LightGBM', 'MLP']


def _setup_chinese_font():
    """配置 matplotlib 中文显示，返回实际使用的字体名。"""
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


def load_and_validate(path: str, label_col: str):
    """读取表、打印概况、处理 label 二分类与数值特征。"""
    if not os.path.exists(path):
        raise SystemExit('错误: 输入文件不存在: %s' % path)
    df = pd.read_csv(path)

    if label_col not in df.columns:
        raise SystemExit(
            '错误: 缺少标签列 "%s"。实际列: %s' % (label_col, list(df.columns)))

    print('数据 shape: %s' % (df.shape,))

    # 缺失情况
    missing = df.isna().sum()
    missing = missing[missing > 0]
    if len(missing) > 0:
        print('缺失值列（按列）:')
        for col, cnt in missing.items():
            print('  %s: %d' % (col, cnt))
    else:
        print('缺失值: 无')

    # label 分布
    y_raw = df[label_col].copy()
    print('标签 "%s" 分布:' % label_col)
    print(y_raw.value_counts(dropna=False).sort_index().to_string())

    # 去掉 label 缺失行
    if y_raw.isna().any():
        keep = y_raw.notna()
        df = df.loc[keep].reset_index(drop=True)
        y_raw = y_raw.loc[keep].reset_index(drop=True)
        print('已剔除 %d 行标签缺失记录。' % int((~keep).sum()))

    # label 二分类校验 + 非 0/1 提示与映射
    uniq = sorted(pd.unique(y_raw.dropna()).tolist())
    if len(uniq) != 2:
        raise SystemExit(
            '错误: 标签列 "%s" 不是二分类（当前取值 %d 类: %s）。'
            % (label_col, len(uniq), uniq))
    if set(uniq) != {0, 1}:
        print('提示: 标签取值 %s 非 0/1，将按 %s->0, %s->1 自动映射。'
              % (uniq, uniq[0], uniq[1]))
        mapping = {uniq[0]: 0, uniq[1]: 1}
        y = y_raw.map(mapping).astype(int).values
    else:
        y = y_raw.astype(int).values

    # 特征列：数值列才参与建模，非数值列跳过
    feature_cols = [c for c in df.columns if c != label_col]
    numeric_cols = []
    for c in feature_cols:
        s = pd.to_numeric(df[c], errors='coerce')
        if s.notna().any():
            numeric_cols.append(c)
        else:
            warnings.warn('跳过非数值特征列: "%s"' % c)
    if not numeric_cols:
        raise SystemExit('错误: 没有可用的数值特征列。')
    X = df[numeric_cols].apply(pd.to_numeric, errors='coerce')
    return X, y, numeric_cols


def main() -> None:
    parser = argparse.ArgumentParser(
        description='通用二分类机器学习全流程')
    parser.add_argument('--data', default='data/binary_demo.csv',
                        help='输入 csv 路径')
    parser.add_argument('--label', default='label', help='标签列名')
    parser.add_argument('--k', type=int, default=10,
                        help='SelectKBest 保留特征数')
    parser.add_argument('--test-size', type=float, default=0.2,
                        help='测试集比例')
    parser.add_argument('--out', default='out', help='输出目录')
    args = parser.parse_args()

    if args.k < 1:
        raise SystemExit('错误: --k 必须 >= 1。')
    if not (0.0 < args.test_size < 1.0):
        raise SystemExit('错误: --test-size 必须在 (0,1) 之间。')

    font_name = _setup_chinese_font()
    use_chinese = font_name is not None
    if not use_chinese:
        warnings.warn('未找到可用中文字体，图表将使用英文标签。')

    X, y, feature_cols = load_and_validate(args.data, args.label)
    os.makedirs(args.out, exist_ok=True)

    # 1. 分层拆分前校验：样本量需保证每类在测试集至少保留 1 个样本
    n_samples = len(y)
    n_classes = len(np.unique(y))
    min_class = min(Counter(y.tolist()).values())
    min_per_class = int(ceil(1.0 / args.test_size))
    n_test_est = int(ceil(n_samples * args.test_size))
    n_train_est = n_samples - n_test_est
    if n_test_est < n_classes or n_train_est < n_classes or min_class < 2:
        suggest = n_classes * min_per_class
        raise SystemExit(
            '错误: 样本量过少（当前 %d 个，标签 %d 类），无法进行分层拆分。'
            '测试集比例 %.2f 下要求每类至少 %d 个样本，'
            '以保证测试集每类至少保留 1 个。'
            '请至少提供约 %d 个样本，或调小 --test-size。'
            % (n_samples, n_classes, args.test_size,
               min_per_class, suggest))

    # 1. 分层拆分（严格：先拆分再处理）
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=args.test_size, random_state=42, stratify=y)
    print('分层拆分: 训练集 %d 样本, 测试集 %d 样本。'
          % (X_train.shape[0], X_test.shape[0]))

    # 2. 缺失值：仅用训练集中位数填补（fit 训练集，transform 测试集）
    if X_train.isna().any().any():
        from sklearn.impute import SimpleImputer
        imputer = SimpleImputer(strategy='median')
        X_train = pd.DataFrame(
            imputer.fit_transform(X_train), columns=feature_cols)
        X_test = pd.DataFrame(
            imputer.transform(X_test), columns=feature_cols)
        print('检测到缺失值，已用训练集中位数填补。')
    else:
        X_train = pd.DataFrame(X_train, columns=feature_cols)
        X_test = pd.DataFrame(X_test, columns=feature_cols)

    # 3. SelectKBest 特征筛选（仅训练集 fit）
    n_features = X_train.shape[1]
    k = min(args.k, n_features)
    selector = SelectKBest(f_classif, k=k)
    X_train_sel = selector.fit_transform(X_train, y_train)
    X_test_sel = selector.transform(X_test)
    selected_mask = selector.get_support(indices=True)
    selected_cols = [feature_cols[i] for i in selected_mask]
    print('特征筛选: 从 %d 个特征中保留 %d 个: %s'
          % (n_features, k, selected_cols))

    # 4. 标准化（仅训练集 fit）
    scaler = StandardScaler()
    X_train_std = scaler.fit_transform(X_train_sel)
    X_test_std = scaler.transform(X_test_sel)

    # 5. 训练各模型
    models = create_clf_model_none_overfit(MODEL_NAMES)
    results = []
    cm_dict = {}
    importances = None
    for name in MODEL_NAMES:
        model = models[name]
        model.fit(X_train_std, y_train)
        try:
            score = model.predict_proba(X_test_std)[:, 1]
        except Exception:  # noqa: BLE001
            score = model.decision_function(X_test_std)
        acc, auc, ci, tpr, tnr, ppv, npv, prec, rec, f1, thres = \
            analysis_pred_binary(y_test, score)
        pred = (score >= thres).astype(int)
        cm = confusion_matrix(y_test, pred, labels=[0, 1])
        cm_dict[name] = cm
        results.append({
            'Model': name,
            'Accuracy': acc,
            'AUC': auc,
            'AUC_CI_low': ci[0],
            'AUC_CI_high': ci[1],
            'Sensitivity': tpr,
            'Specificity': tnr,
            'PPV': ppv,
            'NPV': npv,
            'F1': f1,
            'Threshold': thres,
        })
        if name == 'RandomForest':
            importances = model.feature_importances_
        print('%s: AUC=%.4f, Accuracy=%.4f, F1=%.4f'
              % (name, auc, acc, f1))

    results_df = pd.DataFrame(results).sort_values('AUC', ascending=False)

    # 6. model_results.csv
    csv_path = os.path.join(args.out, 'model_results.csv')
    results_df.to_csv(csv_path, index=False, float_format='%.6f')
    print('已保存指标: %s' % csv_path)

    # 7. 混淆矩阵（动态布局：每行 4 列，按模型数决定行数）
    n_models = len(results_df)
    ncols = 4
    nrows = int(ceil(n_models / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(16, 4 * nrows))
    axes = np.asarray(axes).ravel()
    pos_label = '正类' if use_chinese else 'Positive'
    neg_label = '负类' if use_chinese else 'Negative'
    for i, name in enumerate(results_df['Model'].tolist()):
        cm = cm_dict[name]
        ax = axes[i]
        im = ax.imshow(cm, cmap='Blues', interpolation='nearest')
        ax.set_title(name)
        ax.set_xticks([0, 1])
        ax.set_xticklabels([neg_label, pos_label])
        ax.set_yticks([0, 1])
        ax.set_yticklabels([neg_label, pos_label])
        ax.set_xlabel('预测' if use_chinese else 'Predicted')
        ax.set_ylabel('实际' if use_chinese else 'Actual')
        for r in range(2):
            for c in range(2):
                ax.text(c, r, str(cm[r, c]), ha='center', va='center',
                        color='white' if cm[r, c] > cm.max() / 2 else 'black',
                        fontsize=14)
        fig.colorbar(im, ax=ax, fraction=0.046)
    # 隐藏多余空子图（模型数不是 4 的倍数时）
    for j in range(n_models, len(axes)):
        axes[j].axis('off')
    cm_png = os.path.join(args.out, 'confusion_matrices.png')
    fig.suptitle('混淆矩阵' if use_chinese else 'Confusion matrices', fontsize=16)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(cm_png, dpi=150, bbox_inches='tight')
    plt.close(fig)
    print('已保存混淆矩阵: %s' % cm_png)

    # 8. 特征重要性（RandomForest，画筛选后的特征）
    if importances is not None and len(importances) == len(selected_cols):
        order = np.argsort(importances)[::-1]
        feat_names = [selected_cols[i] for i in order]
        feat_vals = importances[order]
        fig, ax = plt.subplots(figsize=(8, max(4, 0.4 * len(feat_names))))
        ypos = np.arange(len(feat_names))
        ax.barh(ypos, feat_vals, color='#1f77b4')
        ax.set_yticks(ypos)
        ax.set_yticklabels(feat_names)
        ax.invert_yaxis()
        ax.set_xlabel('特征重要性' if use_chinese else 'Feature importance')
        ax.set_title('RandomForest 特征重要性' if use_chinese
                     else 'RandomForest feature importance')
        ax.grid(axis='x', alpha=0.3)
        fi_png = os.path.join(args.out, 'feature_importance.png')
        fig.tight_layout()
        fig.savefig(fi_png, dpi=150, bbox_inches='tight')
        plt.close(fig)
        print('已保存特征重要性: %s' % fi_png)

    # 9. report.md
    best = results_df.iloc[0]
    report_path = os.path.join(args.out, 'report.md')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write('# 二分类模型训练报告\n\n')
        f.write('## 数据概况\n\n')
        f.write('- 数据文件: %s\n' % args.data)
        f.write('- 样本数: %d（训练 %d / 测试 %d）\n'
                % (len(X), X_train.shape[0], X_test.shape[0]))
        f.write('- 特征数: %d（筛选后 %d 个）\n' % (n_features, k))
        pos_n = int(np.sum(y == 1))
        neg_n = int(np.sum(y == 0))
        f.write('- 标签分布: 正类 %d, 负类 %d\n\n' % (pos_n, neg_n))

        f.write('## %d 模型指标对比\n\n' % len(results_df))
        f.write('| 模型 | Accuracy | AUC | AUC 95% CI | Sensitivity | '
                'Specificity | PPV | NPV | F1 | 阈值 |\n')
        f.write('| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n')
        for _, row in results_df.iterrows():
            f.write('| %s | %.4f | %.4f | %.4f-%.4f | %.4f | %.4f | '
                    '%.4f | %.4f | %.4f | %.4f |\n'
                    % (row['Model'], row['Accuracy'], row['AUC'],
                       row['AUC_CI_low'], row['AUC_CI_high'],
                       row['Sensitivity'], row['Specificity'],
                       row['PPV'], row['NPV'], row['F1'], row['Threshold']))

        f.write('\n## 最佳模型\n\n')
        f.write('按 AUC 排序，最佳模型为 **%s**（AUC=%.4f，95%% CI '
                '%.4f-%.4f）。\n\n'
                % (best['Model'], best['AUC'], best['AUC_CI_low'],
                   best['AUC_CI_high']))
        f.write('- Accuracy: %.4f\n' % best['Accuracy'])
        f.write('- Sensitivity: %.4f\n' % best['Sensitivity'])
        f.write('- Specificity: %.4f\n' % best['Specificity'])
        f.write('- F1: %.4f\n\n' % best['F1'])

        f.write('## 结论\n\n')
        f.write('模拟数据中前 8 个特征与标签强相关，各模型 AUC 应明显高于 '
                '0.5。\n')
        f.write('流程严格防泄漏：特征筛选与标准化仅在训练集上拟合，'
                '测试集仅做 transform。\n')
    print('已保存报告: %s' % report_path)
    print('完成。')


if __name__ == '__main__':
    main()
