"""
Inference pipeline for sol19: Multi-class Patch2WSI MIL aggregation (histogram + TF-IDF).
"""

import os

import pandas as pd
from config import get_param  # unified config loader
from zkey_algo.custom.utils.key2 import key2histogram, key2tfidf

# ===== Step 2.3: Pathology multi-class MIL aggregation =====

def run_patch2wsi_multiclass(save_dir='features'):
    """
    Aggregate multi-class patch predictions to WSI-level features using histogram and TF-IDF.
    Reads BST_TRAIN_RESULTS.txt and BST_VAL_RESULTS.txt from DL training.
    """
    os.makedirs(save_dir, exist_ok=True)

    model_root = get_param('model_root', 'models')
    model_name = get_param('model_name', 'resnet50')

    def map2n(x):
        try:
            return int(x)
        except Exception:
            return 0

    train_log_path = os.path.join(model_root, model_name, 'viz/BST_TRAIN_RESULTS.txt')
    val_log_path = os.path.join(model_root, model_name, 'viz/BST_VAL_RESULTS.txt')

    train_log = pd.read_csv(train_log_path, names=['fname', 'prob', 'pred', 'gt'], sep='\t')
    train_log['pred'] = train_log['pred'].map(map2n)
    val_log = pd.read_csv(val_log_path, names=['fname', 'prob', 'pred', 'gt'], sep='\t')
    val_log['pred'] = val_log['pred'].map(map2n)

    log = pd.concat([train_log, val_log], axis=0).reset_index(drop=True)
    log['prob'] = log['prob'].round(decimals=2)
    log['group'] = log['fname'].map(lambda x: os.path.basename(x).split('_')[0])

    # Histogram of predictions
    hist_results = key2histogram(log, group_column='group', histo_columns='pred', norm=True)
    hist_results.to_csv(os.path.join(save_dir, 'path_pred_histogram.csv'), index=False)
    print(f"Histogram features: {hist_results.shape}")

    # Bag-of-words TF-IDF on prob-class strings
    log['prob_str'] = log[['prob', 'pred']].apply(
        lambda x: f"l{x['pred']:.0f}p{x['prob']:.1f}", axis=1)
    bow_results = key2tfidf(log, group_column='group', corpus_columns='prob_str')
    bow_results.columns = [c if c == 'ID' else c.replace('prob_str', 'bow_') for c in bow_results.columns]
    bow_results.to_csv(os.path.join(save_dir, 'path_prob_tfidf.csv'), index=False)
    print(f"BoW TF-IDF features: {bow_results.shape}")

    # TF-IDF on pred classes
    pred_tfidf = key2tfidf(log, group_column='group', corpus_columns='pred')
    pred_tfidf.to_csv(os.path.join(save_dir, 'path_pred_tfidf.csv'), index=False)
    print(f"Pred TF-IDF features: {pred_tfidf.shape}")

    # Combine all
    combined = pd.merge(hist_results, bow_results, on='ID', how='inner')
    combined = pd.merge(combined, pred_tfidf, on='ID', how='inner')
    combined.to_csv(os.path.join(save_dir, 'path_wsi_features.csv'), index=False)
    print(f"Combined WSI features: {combined.shape}")
    return combined

if __name__ == '__main__':
    run_patch2wsi_multiclass()
