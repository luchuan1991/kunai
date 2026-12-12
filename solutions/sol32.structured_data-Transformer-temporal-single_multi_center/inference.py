# Auto-merged from Step files

# ============================================================
# Step2. Transformer SHAP可解释性.py
# ============================================================
from zkey_algo.custom.viz.transformer_shap import shap_viz

model_path = r"Transformer/Transformer/train/training-params-28.pth"
feature_path = r"data/train.csv"
shap_viz(model_path=model_path, feature_path=feature_path, analysis_sample=None, save_dir='img/shap')

