import pandas as pd
from zkey_algo.custom.components.comp2 import split_dataset4sol

# model_root，模型存放位置
label_path = r'/mnt/data/zkey/ZkeyDS/CT/label.csv'

# label_path指定你单中心的label文件路径
data = pd.read_csv(label_path)
rt = split_dataset4sol(data, data['label'], cv=False, save_dir='.',  n_trails=10, test_size=0.3)
x1, x2 = rt[0]

x1

x2

