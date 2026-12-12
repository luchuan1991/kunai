

import os

import matplotlib.pyplot as plt
import shap

model_path = r"../comp9-Solutions/sol2. 传统组学-多中心 -临床 -带模型调参/models/Radiomics__XGBoost_label.pkl"
feature_path = r"../comp9-Solutions/sol2. 传统组学-多中心 -临床 -带模型调参/f.csv"
analysis_label = 1
analysis_sample = 2 

from zkey_algo.custom.viz.shap_clf import get_explainer, get_shap_value

os.makedirs('img', exist_ok=True)
explainer, model, features, shap_values = get_explainer(model_path, feature_path)
shap_value = get_shap_value(shap_values, analysis_label=analysis_label)
shap.plots.beeswarm(shap_value, show=False, max_display=10)
plt.savefig("img/feature_shap_value_distribution.svg", bbox_inches='tight')
plt.show()

shap_value = get_shap_value(shap_values, analysis_label=analysis_label, samples=analysis_sample)
shap.plots.waterfall(shap_value, max_display=10, show=False)
plt.savefig(f"img/{analysis_sample}_waterfall.svg", bbox_inches='tight')
plt.show()
shap_value.feature_names = [f.replace('_', '\n') + '\n' for f in shap_value.feature_names]
shap.plots.force(shap_value, show=False, matplotlib=True, figsize=(20, 4))
plt.savefig(f"img/{analysis_sample}_force.svg", bbox_inches='tight')
plt.show()

