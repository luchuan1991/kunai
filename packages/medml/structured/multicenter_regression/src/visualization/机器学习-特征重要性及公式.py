

import os

import joblib
import lightgbm as lgb
import matplotlib.pyplot as plt
import xgboost as xgb
from zkey_algo import get_param_in_cwd, init_CN
from zkey_algo.custom.components.comp1 import plot_feature_importance

init_CN()
COEF_THRESHOLD = 1e-6

model_root = r'../comp9-Solutions/sol1. 传统组学-单中心-临床/models'

save_dir = get_param_in_cwd('save_dir', 'viz')
os.makedirs(save_dir, exist_ok=True)
os.environ['PATH'] += ';' + os.path.join(os.environ['ZKEY_HOME'], r'zkey_envs\Library\graphviz')
for pkl in os.listdir(model_root):
    try:
        model = joblib.load(os.path.join(model_root, pkl))
        save_name = os.path.splitext(pkl)[0]
        print(model.__class__.__name__, "，模型位置：", pkl)
        if 'xgboost' in pkl.lower():
            plot_feature_importance(model, feature_names=list(model.get_booster().get_score().keys()), show=False)
            plt.savefig(os.path.join(save_dir, f"{save_name}_fimp.svg"), bbox_inches='tight')
            xgb.plot_tree(model, save_name=os.path.join(save_dir, save_name))
        elif 'lightgbm' in pkl.lower():
            plot_feature_importance(model, feature_names=model.feature_name_, show=False)
            plt.savefig(os.path.join(save_dir, f"{save_name}_fimp.svg"), bbox_inches='tight')
            lgb.plot_tree(model, orientation='vertical', save_name=os.path.join(save_dir, save_name), dpi=300)
        elif 'lr' in pkl.lower():
            feature_names = list(model.feature_names_in_)
            feat_coef = [(feat_name, coef) for feat_name, coef in zip(feature_names, model.coef_[0]) 
                         if COEF_THRESHOLD is None or abs(coef) > COEF_THRESHOLD]
            formula = ' '.join([f"{coef:+.6f} * {feat_name}" for feat_name, coef in feat_coef])
            score = f"label = {model.intercept_[0]} {'+' if formula[0] != '-' else ''} {formula}"
            print(score)
        else:
            r = plot_feature_importance(model, feature_names=list(model.feature_names_in_), show=False)
            if r:
                plt.savefig(os.path.join(save_dir, f"{save_name}_fimp.svg"), bbox_inches='tight')
        plt.show()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"可视化{model.__class__.__name__}遇到:{e}")

