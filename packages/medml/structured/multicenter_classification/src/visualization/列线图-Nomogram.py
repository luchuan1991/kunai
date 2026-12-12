## 获得视频教程

import pandas as pd
from zkey_algo.custom.components import nomogram

feature_path = r'/mnt/data/zkey/ZkeyDS/survival.csv'
df = pd.read_csv(feature_path, header=0)
print(df.columns)
df

## 获得视频教程

# 绘制Nomagram
nomogram.nomogram(df, duration='duration', result='event', 
                  columns=['prob00', 'prob001', 'prob004', 'prob005', 'prob006', 'prob007', 'prob008', 'prob009'],
                  survs=[36, 60] , x_range="0.15,0.25,0.5,0.75,0.9",
                  surv_names=['3-year Survival', '5-year Survival'], 
                  height=5800)

## 获得视频教程

nomogram.risk_nomogram(df, result='event', columns=['prob00', 'prob001', 'prob004', 'prob005', 'prob006', 'prob007', 'prob008', 'prob009'], 
                       height=5800, x_range="0.15,0.25,0.5,0.75,0.9")

