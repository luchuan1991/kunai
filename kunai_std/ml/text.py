"""中文文本特征：分词、TF-IDF、结构化文本指标。

为什么不用 jieba
----------------
内网机装包常被卡，而临床文本（主诉、病程记录、病理报告）的分词需求很窄：
把"字段级关键词"变成数值特征，喂给 tabular 模型。字符 n-gram 在这个场景下
与词典分词效果相当，且**完全离线、零模型文件、无未登录词问题**——
"肌酐升高""低分化腺癌"这类术语用 bigram 就能稳定捕获。

三种输入都有对应入口：

| 需求 | 入口 |
|------|------|
| 单条文本 → token 列表 | :func:`tokenize_zh` |
| 一列文本 → 数值特征矩阵 | :func:`tfidf_features` |
| 一列文本 → 体检（长度/重复率/高频词） | :func:`text_stats` |

注意：TF-IDF **必须在训练集 fit、验证集只 transform**，否则词表里混入验证集信息，
这是文本任务里最常见的泄漏。
"""
from __future__ import annotations

import re
from collections.abc import Iterable

import numpy as np
import pandas as pd

#: 中文高频虚词（单字 n-gram 里出现频率极高但无区分度）
_STOP = set("的了是在和与及或有为对以其之而且也就都不很更最将把被从向于吗呢吧啊等各该此上下中前后")
#: 英文停用词（够用即可，不做完整表）
_STOP_EN = {"the", "a", "an", "of", "and", "or", "to", "in", "on", "with", "for", "was", "were",
            "is", "are", "be", "been", "by", "at", "as", "that", "this", "it", "from"}

_RE_CJK = re.compile(r"[\u4e00-\u9fff]+")
_RE_WORD = re.compile(r"[A-Za-z]+|\d+\.?\d*")


def tokenize_zh(text: str, ngram: tuple[int, int] = (1, 2), min_len: int = 1) -> list[str]:
    """中文按字切 n-gram，英文/数字按词切；返回 token 列表。

    ``ngram=(1,2)`` 同时出单字与二元组，二元组才能表达"低分化""肌酐高"这类复合概念。
    """
    if not isinstance(text, str) or not text.strip():
        return []
    tokens: list[str] = []
    for seg in _RE_CJK.findall(text):
        for n in range(ngram[0], ngram[1] + 1):
            for i in range(len(seg) - n + 1):
                tok = seg[i:i + n]
                if n == 1 and (tok in _STOP or len(tok) < min_len):
                    continue
                tokens.append(tok)
    for w in _RE_WORD.findall(text):
        lw = w.lower()
        if lw not in _STOP_EN:
            tokens.append(lw)
    return tokens


def tfidf_features(
    series: Iterable,
    max_features: int = 300,
    ngram_range: tuple[int, int] = (1, 2),
    min_df: int = 2,
    sublinear_tf: bool = True,
    prefix: str = "txt",
) -> tuple[pd.DataFrame, list[str]]:
    """一列文本 → TF-IDF 数值矩阵（L2 归一化），返回 (特征表, 词表)。

    步骤与 sklearn 的 ``TfidfVectorizer`` 一致：TF → 平滑 IDF → L2 行归一化。
    词表按文档频次排序后截断到 ``max_features``，所以同一份训练集结果可复现。
    """
    docs = [tokenize_zh(t, ngram_range) for t in series]
    n_doc = len(docs)
    if n_doc == 0:
        return pd.DataFrame(), []

    df_count: dict[str, int] = {}
    for toks in docs:
        for tok in set(toks):
            df_count[tok] = df_count.get(tok, 0) + 1
    vocab = [t for t, c in sorted(df_count.items(), key=lambda kv: (-kv[1], kv[0]))
             if c >= min_df][:max_features]
    if not vocab:
        return pd.DataFrame(index=range(n_doc)), []
    index = {t: i for i, t in enumerate(vocab)}

    mat = np.zeros((n_doc, len(vocab)))
    for r, toks in enumerate(docs):
        for tok in toks:
            j = index.get(tok)
            if j is not None:
                mat[r, j] += 1
    if sublinear_tf:
        mat = np.where(mat > 0, 1 + np.log(np.where(mat > 0, mat, 1)), 0.0)
    idf = np.log((1 + n_doc) / (1 + np.array([df_count[t] for t in vocab]))) + 1
    mat = mat * idf
    norm = np.linalg.norm(mat, axis=1, keepdims=True)
    mat = mat / np.where(norm == 0, 1, norm)

    cols = [f"{prefix}_{t}" for t in vocab]
    return pd.DataFrame(mat, columns=cols), vocab


def text_stats(series: Iterable, top_n: int = 10) -> pd.DataFrame:
    """文本列体检：长度分布、重复率、高频词——先看这个再决定要不要上 TF-IDF。"""
    s = pd.Series(list(series)).astype(str)
    lengths = s.str.len()
    tokens = s.map(lambda t: len(tokenize_zh(t)))
    freq: dict[str, int] = {}
    for t in s:
        for tok in tokenize_zh(t, (2, 2)):
            freq[tok] = freq.get(tok, 0) + 1
    top = sorted(freq.items(), key=lambda kv: -kv[1])[:top_n]
    return pd.DataFrame([
        {"指标": "条数", "值": len(s)},
        {"指标": "非空条数", "值": int((s.str.strip() != "").sum())},
        {"指标": "平均字数", "值": round(float(lengths.mean()), 1)},
        {"指标": "字数 P50", "值": int(lengths.median())},
        {"指标": "字数 P95", "值": int(lengths.quantile(0.95))},
        {"指标": "完全重复率", "值": round(float(s.duplicated().mean()), 3)},
        {"指标": "平均 token 数", "值": round(float(tokens.mean()), 1)},
        {"指标": "高频二元组", "值": "；".join(f"{w}×{c}" for w, c in top[:5])},
    ])


def add_text_features(
    df: pd.DataFrame,
    text_col: str,
    max_features: int = 100,
    keep_raw: bool = False,
) -> pd.DataFrame:
    """把文本列换成"结构指标 + TF-IDF"并回拼到原表，供表格模型直接使用。

    结构指标（长度/数字个数/是否含否定词）常比 TF-IDF 更有解释力，别只留向量。
    """
    if text_col not in df.columns:
        raise ValueError(f"缺少文本列 {text_col!r}")
    s = df[text_col].astype(str)
    struct = pd.DataFrame({
        f"{text_col}_len": s.str.len(),
        f"{text_col}_n_num": s.map(lambda t: len(_RE_WORD.findall(t))),
        f"{text_col}_n_comma": s.str.count(r"[，,；;]"),
        f"{text_col}_has_neg": s.str.contains("无|未|否认|阴性").astype(int),
    }, index=df.index)
    tfidf, _ = tfidf_features(s, max_features=max_features, prefix=text_col)
    if not tfidf.empty:
        tfidf.index = df.index
    out = pd.concat([df.drop(columns=[text_col]) if not keep_raw else df, struct, tfidf], axis=1)
    return out
