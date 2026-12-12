# # 📐 影像组学特征提取 (PyRadiomics)# > 从CT/MRI NIfTI影像中提取107维影像组学特征## ## 依赖# ```bash# pip install pyradiomics SimpleITK# ```## ## 输入格式# - `images/`: NIfTI图像 (.nii.gz)# - `masks/`: 分割掩膜 (.nii.gz)# - `label.csv`: ID + label

# PyRadiomics特征提取模板
import os; import pandas as pd; import numpy as np
# from radiomics import featureextractor  # 取消注释以实际运行

# 配置PyRadiomics
params = {
    'imageType': {'Original': {}, 'Wavelet': {}, 'LoG': {'sigma': [3.0, 5.0]}},
    'featureClass': {
        'firstorder': [], 'shape': [], 'glcm': [], 'glrlm': [],
        'glszm': [], 'gldm': [], 'ngtdm': []
    },
    'setting': {'Normalize': True, 'resampledPixelSpacing': [1, 1, 1]}
}

def extract_features(image_path, mask_path):
    """提取单个病例的影像组学特征"""
    # extractor = featureextractor.RadiomicsFeatureExtractor(params)
    # result = extractor.execute(image_path, mask_path)
    # return {k: v for k, v in result.items() if not k.startswith('diagnostics')}
    return {}  # placeholder

print("✅ 配置文件已就绪。安装 pyradiomics 后运行。")
print("特征维度: ~107 (Original: 18 + Wavelet: 72 + LoG: 17)")

