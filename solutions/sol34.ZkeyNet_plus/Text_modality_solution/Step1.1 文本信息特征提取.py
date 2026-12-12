import os

import pandas as pd
from config import get_param  # unified config loader

os.makedirs('features', exist_ok=True)
text = pd.read_csv(get_param('text_file', None), dtype={'ID': str})
text

from zkey_algo.custom.utils.key2 import key2tfidf
from zkey_algo.text.series_desc import cut_words

analysis_columns = get_param('analysis_columns', None)
if analysis_columns is None:
    analysis_columns = [c for c in text.columns if c != 'ID']

features = None
for analysis_column in analysis_columns:
    print(f'正在分析:{analysis_column}')
    desc_features = key2tfidf(cut_words(text, analysis_column, dictionary='dict/dictionary.txt', stop_words='dict/stopwords.txt'),
                              group_column='ID', corpus_columns=f"{analysis_column}")
    if features is None:
        features = desc_features
    else:
        features = pd.merge(features, desc_features, on='ID', how='outer')

features.to_csv('features/text_features.csv', index=False, encoding='utf-8-sig')
features

from utils.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=64, prefix='TEXT_', not_compress='ID')
cm_features.to_csv('features/text_compress_features.csv', index=False, encoding='utf-8-sig')

