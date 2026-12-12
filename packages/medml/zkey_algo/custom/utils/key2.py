# -*- coding: utf-8 -*-
"""
key2 —— 关键词统计（开源实现）。

两种用途：
1. 词频 / TF-IDF（文本序列）：key2histogram(texts, topn) / key2tfidf(texts, topn)
2. Patch2WSI 聚合（病理弱监督）：把每个 WSI 的所有 patch 级预测（类别 / 概率）
   编码为 WSI 级特征（直方图 + TF-IDF），供下游 WSI 级建模。

   调用约定（兼容 sol16 run_patch2wsi）：
       key2histogram(df, id_col='sample_id', key_col='pred', norm=True)
       key2tfidf(df, id_col='sample_id', prob_cols=['prob_0', 'prob_1'])
   也兼容旧接口：
       key2histogram(df, group_column='group', histo_columns='prob', norm=True)
       key2tfidf(df, group_column='group', corpus_columns='prob')
"""
import math

import numpy as np
import pandas as pd


def _tokenize(seq):
    toks = []
    for s in seq:
        if s is None:
            toks.append([])
        elif isinstance(s, str):
            toks.append(s.split())
        else:
            toks.append(list(s))
    return toks


def _discretize(series, n_bins=10):
    """把 0~1 连续值离散化为 0..n_bins-1 的「词」。"""
    v = np.asarray(series, dtype=float)
    v = np.nan_to_num(v, nan=0.0)
    w = np.floor(np.clip(v, 0.0, 1.0) * n_bins).astype(int)
    return np.clip(w, 0, n_bins - 1)


# --------------------------------------------------------------------------- #
# histogram
# --------------------------------------------------------------------------- #
def key2histogram(texts, topn=None, id_col=None, key_col=None,
                  group_column=None, histo_columns=None, norm=True, **kwargs):
    # ---- DataFrame：Patch2WSI 聚合 ----
    if isinstance(texts, pd.DataFrame):
        df = texts
        if group_column is not None:
            id_col = group_column
        id_col = id_col or 'sample_id'
        if key_col is None:
            key_col = histo_columns
        key_col = key_col or 'pred'
        key_col = key_col[0] if isinstance(key_col, (list, tuple)) else key_col

        # 类别直方图（按样本归一化频次）
        g = df.groupby(id_col)[key_col].value_counts(normalize=bool(norm))
        piv = g.unstack(fill_value=0.0)
        piv.columns = [f"hist_{c}" for c in piv.columns]
        return piv.reset_index().rename(columns={id_col: 'ID'})

    # ---- 文本词频（原功能） ----
    from collections import Counter
    c = Counter()
    for toks in _tokenize(texts):
        c.update(toks)
    return pd.DataFrame(c.most_common(topn), columns=['word', 'count'])


# --------------------------------------------------------------------------- #
# tfidf
# --------------------------------------------------------------------------- #
def key2tfidf(texts, topn=None, id_col=None, prob_cols=None,
              group_column=None, corpus_columns=None, n_bins=10, **kwargs):
    # ---- DataFrame：Patch2WSI 聚合 ----
    if isinstance(texts, pd.DataFrame):
        df = texts
        if group_column is not None:
            id_col = group_column
        id_col = id_col or 'sample_id'
        if prob_cols is None:
            prob_cols = corpus_columns
        if prob_cols is None:
            prob_cols = [c for c in df.columns
                         if c.startswith('prob_') or c.startswith('label-')]
        if not prob_cols:
            # 退化：用 pred 列做离散
            prob_cols = [c for c in df.columns if c in ('pred', 'prob')]
        prob_cols = [prob_cols] if isinstance(prob_cols, str) else list(prob_cols)

        frames = []
        for pc in prob_cols:
            col = df[pc]
            is_str = (pd.api.types.is_string_dtype(col)
                      or pd.api.types.is_object_dtype(col))
            is_prob = (not is_str) and pd.api.types.is_numeric_dtype(col) \
                and float(np.nanmax(col.astype(float))) <= 1.5 \
                and float(np.nanmin(col.astype(float))) >= -0.5
            if is_str or not is_prob:
                # 字符串 token / 多分类整数列：每个唯一值作为一个词，做词频（不做 IDF）
                tmp = df[[id_col]].copy()
                tmp['_w'] = col.astype(str)
                tf = pd.crosstab(tmp[id_col], tmp['_w']).astype(float)
                tf.columns = [f"tfidf_{pc}_{c}" for c in tf.columns]
                frames.append(tf)
                continue
            words = _discretize(col, n_bins)
            tmp = df[[id_col]].copy()
            tmp['_w'] = words
            # 每个样本的词频
            tf = pd.crosstab(tmp[id_col], tmp['_w']).astype(float)
            # IDF：每个词在多少个样本中出现
            df_cnt = (tf > 0).sum(axis=0)
            n_doc = max(1, len(tf))
            idf = np.log((1 + n_doc) / (1 + df_cnt)) + 1
            tfidf = tf * idf.values
            tfidf.columns = [f"tfidf_{pc}_{c}" for c in tfidf.columns]
            frames.append(tfidf)

        out = frames[0]
        for f in frames[1:]:
            out = out.join(f)
        return out.reset_index().rename(columns={id_col: 'ID'})

    # ---- 文本 TF-IDF（原功能） ----
    toks = _tokenize(texts)
    n = len(toks)
    df = {}
    for t in toks:
        for w in set(t):
            df[w] = df.get(w, 0) + 1
    out = {}
    for w, df_ in df.items():
        tf = sum(1 for t in toks if w in t) / n if n else 0
        idf = math.log((1 + n) / (1 + df_)) + 1
        out[w] = tf * idf
    items = sorted(out.items(), key=lambda x: -x[1])
    if topn:
        items = items[:topn]
    return pd.DataFrame(items, columns=['word', 'tfidf'])
