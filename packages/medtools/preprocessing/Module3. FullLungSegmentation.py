## 获得视频教程

import os

from zkey_algo.mietb.segmentation.FullLungSegmentation import seg_full_lung

root = r'/mnt/data/zkey/ZkeyDS/covid19/train/images'
save_dir = os.path.join(root, '../masks')
seg_full_lung(root, save_dir=save_dir)

