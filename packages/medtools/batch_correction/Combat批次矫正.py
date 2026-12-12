## 获得视频教程

import pandas as pd
from neuroCombat import neuroCombat
from zkey_algo import get_param_in_cwd

feature_file = r'/mnt/data/zkey/ZkeyDS/CT/rad_features.csv'
label_file = r"/mnt/data/zkey/ZkeyDS/CT/label_multicenter.csv"
clinic_file = r"/mnt/data/zkey/ZkeyDS/CT/clinical.csv"
rad_data = pd.read_csv(feature_file)


ids_ = rad_data['ID']
rad_data = rad_data.drop('ID', axis=1)
label_data = pd.read_csv(label_file)
clinical_data = pd.read_csv(clinic_file)
covars = pd.merge(label_data, clinical_data, on='ID', how='inner')

data_combat = neuroCombat(dat=rad_data.T,
    covars=covars,
    batch_col=get_param_in_cwd('dataset_column', 'group'),
    categorical_cols=get_param_in_cwd('categorical_cols', ['age', 'gender']))
rad_data = pd.DataFrame(data_combat['data'].T, columns=rad_data.columns)
rad_data.insert(0, 'ID', ids_)
rad_data.to_csv(feature_file.replace('.csv', '_combat.csv'), index=False)
rad_data

import pandas as pd
from neuroCombat import neuroCombat
from zkey_algo import get_param_in_cwd

label_file = get_param_in_cwd('label_file')
clinic_file = get_param_in_cwd('clinic_file')

ids_ = rad_data['ID']
rad_data = rad_data.drop('ID', axis=1)
label_data = pd.read_csv(label_file)
clinical_data = pd.read_csv(clinic_file)
covars = pd.merge(label_data, clinical_data, on='ID', how='inner')

data_combat = neuroCombat(dat=rad_data.T,
    covars=covars,
    batch_col=get_param_in_cwd('dataset_column', 'group'),
    categorical_cols=get_param_in_cwd('categorical_cols', ['age', 'gender']))
rad_data = pd.DataFrame(data_combat['data'].T, columns=rad_data.columns)
rad_data.insert(0, 'ID', ids_)
rad_data

