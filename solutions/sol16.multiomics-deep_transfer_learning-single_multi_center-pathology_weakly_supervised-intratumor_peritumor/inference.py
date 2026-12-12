"""
Inference pipeline for sol16: Pathology Patch2WSI aggregation + Grad-CAM.

说明：病理弱监督部分依赖 GPU 端训练好的 patch 模型（torch/monai），且需要
.svs 已切成 patch。本机无 GPU/torch 时，相关函数会打印提示并跳过，不阻断流程。
"""

import os

import numpy as np
import pandas as pd

from config import get_param


def run_patch2wsi(patch_result_file=None, save_dir='features'):
    """聚合 patch 级预测为 WSI 级特征（histogram + TF-IDF）。

    patch_result_file: 病理 patch 模型输出的预测 CSV（需 GPU 端先生成）。
    """
    os.makedirs(save_dir, exist_ok=True)

    patch_result_file = patch_result_file or get_param('patch_result_file', None)
    if patch_result_file is None:
        patch_result_file = 'results/patch_predictions.csv'

    if not os.path.exists(patch_result_file):
        print(f"[infer] 未找到 patch 预测结果 {patch_result_file}，跳过 Patch2WSI。")
        print("[infer] 需先在 GPU 端跑病理 patch DL 训练并输出 patch 预测。")
        return None

    from zkey_algo.custom.utils.key2 import key2histogram, key2tfidf

    patch_df = pd.read_csv(patch_result_file)

    pred_col = get_param('pred_column', 'pred')
    prob_cols = [c for c in patch_df.columns if c.startswith('prob_') or c.startswith('label-')]

    if 'sample_id' not in patch_df.columns:
        patch_df['sample_id'] = patch_df['ID'].apply(
            lambda x: os.path.basename(os.path.dirname(str(x))))

    hist_features = key2histogram(patch_df, id_col='sample_id', key_col=pred_col)
    hist_features.to_csv(os.path.join(save_dir, 'histogram.csv'), index=False)
    print(f"[infer] histogram 特征: {hist_features.shape}")

    combined = hist_features
    if prob_cols:
        tfidf_features = key2tfidf(patch_df, id_col='sample_id', prob_cols=prob_cols)
        tfidf_features.to_csv(os.path.join(save_dir, 'tfidf.csv'), index=False)
        print(f"[infer] TF-IDF 特征: {tfidf_features.shape}")
        combined = pd.merge(hist_features, tfidf_features, on='ID', how='inner')
        combined.to_csv(os.path.join(save_dir, 'histo_tfidf.csv'), index=False)
        print(f"[infer] 合并 histo+tfidf: {combined.shape}")

    return combined


def run_patch_gradcam():
    """在病理 patch 上做 Grad-CAM 可视化（需 GPU 端训练好的模型）。"""
    try:
        import torchvision.transforms as T  # noqa: F401
        from monai.visualize import GradCAM  # noqa: F401
        from PIL import Image  # noqa: F401
    except Exception as e:
        print(f"[infer] 缺少 torch/monai，跳过 Grad-CAM（需 GPU 端执行）：{e}")
        return

    from zkey_algo.classification.eval_classification import init_from_zkey

    model_root = os.path.join(get_param('save_dir', '.'), get_param('model_name', None), 'viz')
    save_dir = os.path.join(get_param('save_dir', '.'), get_param('model_name', None), 'gradcam_patches')
    os.makedirs(save_dir, exist_ok=True)

    model, class_names, device = init_from_zkey(model_root)
    target_layer = get_param('gradcam_layer', 'layer4')
    cam = GradCAM(nn_module=model, target_layers=target_layer)

    patch_dir = get_param('patch_dir', None)
    test_samples = glob.glob(os.path.join(patch_dir, '**', '*.jpg'), recursive=True)
    test_samples += glob.glob(os.path.join(patch_dir, '**', '*.png'), recursive=True)
    print(f"[infer] 找到 {len(test_samples)} 个 patch 用于 Grad-CAM")

    transform = T.Compose([
        T.Resize((224, 224)),
        T.ToTensor(),
        T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
    ])

    import matplotlib.pyplot as plt

    for sample_path in test_samples[:100]:
        img = Image.open(sample_path).convert('RGB')
        tensor = transform(img).unsqueeze(0).to(device)
        cam_result = cam(x=tensor)
        sample_name = os.path.splitext(os.path.basename(sample_path))[0]
        cam_arr = cam_result.cpu().numpy()[0, 0]

        fig, axes = plt.subplots(1, 2, figsize=(10, 5))
        axes[0].imshow(img)
        axes[0].set_title('Original')
        axes[0].axis('off')
        axes[1].imshow(img)
        axes[1].imshow(cam_arr, alpha=0.5, cmap='jet')
        axes[1].set_title('Grad-CAM')
        axes[1].axis('off')
        plt.savefig(os.path.join(save_dir, f'{sample_name}_cam.png'), bbox_inches='tight')
        plt.close()


if __name__ == '__main__':
    run_patch2wsi()
    run_patch_gradcam()
