"""
Inference pipeline for sol22: Automatic segmentation — run inference on new samples.
"""

import glob
import os

from config import get_param  # unified config loader

# ===== Inference: 2D segmentation on new samples =====

def run_2d_inference(data_root=None, model_name=None, save_dir=None, fmt='coco'):
    """
    Run 2D segmentation inference on new image samples.
    fmt: 'coco' (JPEGImages subdirectory) or 'imagemask' (images subdirectory).
    Saves predicted masks to {save_dir}/{model_name}/test_results/.
    """
    from zkey_algo.segmentation.eval_segmentation import inference, init

    data_root = data_root or get_param('data_root', None)
    model_name = model_name or get_param('model_name', 'fcn_resnet50')
    save_dir = save_dir or get_param('save_dir', '.')

    model_root = os.path.join(save_dir, model_name, 'viz')
    subdir = 'JPEGImages' if fmt == 'coco' else 'images'
    test_samples = glob.glob(os.path.join(data_root, '*', subdir, '*'))
    test_samples = [s for s in test_samples if s.lower().endswith(('.jpg', '.png', '.bmp'))]

    out_dir = os.path.join(save_dir, model_name, 'test_results')
    model, class_names, device = init(model_root)
    results = inference(test_samples, model, device=device, class_names=class_names, save_dir=out_dir)
    print(f"2D inference complete: {len(test_samples)} samples -> {out_dir}")
    return results


# ===== Inference: 3D segmentation on new samples =====

def run_3d_inference(data_root=None, model_name=None, save_dir=None):
    """
    Run 3D segmentation inference on new NIfTI image samples.
    Saves predicted masks to {save_dir}/{model_name}/infer/.
    """
    from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import inference as inference3d
    from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import init as init3d

    data_root = data_root or get_param('data_root', None)
    model_name = model_name or get_param('model_name', 'Unet')
    save_dir = save_dir or get_param('save_dir', '.')
    roi_size = get_param('roi_size', [48, 48, 16])
    num_classes = get_param('num_classes', 2)

    data = glob.glob(os.path.join(data_root, 'images', '*.nii.gz'))
    m, t, d = init3d(model_name,
                     model_path=os.path.join(save_dir, model_name, f'{model_name}.pth'),
                     num_classes=num_classes)
    infer_dir = os.path.join(save_dir, model_name, 'infer')
    inference3d(data, m, t, d, roi_size=roi_size, save_dir=infer_dir)
    print(f"3D inference complete: {len(data)} samples -> {infer_dir}")


if __name__ == '__main__':
    seg_type = get_param('seg_type', '2d')
    if seg_type == '3d':
        run_3d_inference()
    else:
        run_2d_inference()
