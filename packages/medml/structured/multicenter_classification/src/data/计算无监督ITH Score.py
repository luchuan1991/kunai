import os
import numpy as np
import nibabel as nib
import pandas as pd
from zkey_algo.custom.components.habitat import cal_unsupervised_ITHscore

# 你自己的生境聚类结果的位置。
habitat_dir = r'habitat/cluster_3'
ith = []
for sample in os.listdir(habitat_dir):
    if not sample.endswith('.nii.gz'):
        continue
    arr = np.array(nib.load(os.path.join(habitat_dir, sample)).dataobj)
    ith.append([sample, cal_unsupervised_ITHscore(arr)])

ith = pd.DataFrame(ith, columns=['ID', 'ITHScore'])
ith.to_csv('ith_score.csv', index=False)
ith

ith.columns=['ID', 'label-1']
ith['label-0'] = 1 - ith['label-1']
ith[['ID', 'label-0', 'label-1']].to_csv('ith_score4eval.csv', index=False)
ith

