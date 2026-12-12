"""
Dataset preparation for sol22: Automatic segmentation.
No dataset splitting needed — segmentation uses the model's built-in val_size split.
"""

# ===== Step 0: Data preparation notes =====
# For 2D segmentation:
#   - COCO format (labelme): organize data as {data_root}/{cohort}/JPEGImages/ and annotations/
#   - ImageMask format: organize as {data_root}/{cohort}/images/ and masks/
# For 3D segmentation:
#   - Place NIfTI images in {data_root}/images/*.nii.gz
#   - Place NIfTI masks in {data_root}/masks/*.nii.gz
# The segmentation trainer handles train/val splitting internally via val_size parameter.

from config import get_param  # unified config loader


def check_data():
    """Verify data directory structure for 2D or 3D segmentation."""
    import os
    data_root = get_param('data_root', None)
    seg_type = get_param('seg_type', '2d')  # '2d' or '3d'

    if data_root is None:
        print("data_root not configured in config.yaml")
        return

    if seg_type == '3d':
        img_dir = os.path.join(data_root, 'images')
        mask_dir = os.path.join(data_root, 'masks')
        n_images = len([f for f in os.listdir(img_dir) if f.endswith('.nii.gz')]) if os.path.exists(img_dir) else 0
        n_masks = len([f for f in os.listdir(mask_dir) if f.endswith('.nii.gz')]) if os.path.exists(mask_dir) else 0
        print(f"3D data: {n_images} images, {n_masks} masks in {data_root}")
    else:
        cohorts = [d for d in os.listdir(data_root) if os.path.isdir(os.path.join(data_root, d))]
        for cohort in cohorts:
            img_dir = os.path.join(data_root, cohort, 'images')
            mask_dir = os.path.join(data_root, cohort, 'masks')
            n_images = len(os.listdir(img_dir)) if os.path.exists(img_dir) else 0
            n_masks = len(os.listdir(mask_dir)) if os.path.exists(mask_dir) else 0
            print(f"2D cohort {cohort}: {n_images} images, {n_masks} masks")
