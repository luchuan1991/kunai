"""
Training and inference pipeline for sol22: Automatic segmentation — 2D (COCO/ImageMask) and 3D.
"""

import glob
import os

from config import get_param  # unified config loader

# ===== Step 0.1: 2D segmentation training — COCO format =====

def run_2d_segmentation_coco():
    """
    Train 2D segmentation model on COCO-format (labelme) annotated data.
    Runs inference on test samples and saves results to {save_dir}/{model_name}/test_results/.
    """
    from zkey_algo.segmentation.eval_segmentation import inference, init
    from zkey_algo.segmentation.run_segmentation import main as seg_main

    class Params:
        dataset = 'xxx_coco_fmt'
        data_path = get_param('data_root', None)
        model = get_param('model_name', 'fcn_resnet50')
        lr = 0.001
        workers = 4
        batch_size = 4
        val_batch_size = 1
        print_freq = 1
        epochs = get_param('epochs', 50)
        optimizer = 'sgd'
        momentum = 0.9
        weight_decay = 1e-4
        downsample_ratio = 1
        save_dir = get_param('save_dir', '.')
        resume = ''
        dist_url = 'env://'
        world_size = 1
        pretrained = True
        aux_loss = False
        test_only = False
        save_per_epoch = False
        base_size = 480
        crop_size = 480

    seg_main(Params)

    model_root = os.path.join(get_param('save_dir', '.'), get_param('model_name', 'fcn_resnet50'), 'viz')
    test_samples = glob.glob(os.path.join(get_param('data_root', None), '*', 'JPEGImages', '*'))
    test_samples = [s for s in test_samples if s.lower().endswith(('.jpg', '.png', '.bmp'))]
    save_dir = os.path.join(get_param('save_dir', '.'), get_param('model_name', 'fcn_resnet50'), 'test_results')

    model, class_names, device = init(model_root)
    results = inference(test_samples, model, device=device, class_names=class_names, save_dir=save_dir)
    print(f"2D COCO inference complete: {len(test_samples)} samples -> {save_dir}")
    return results


# ===== Step 0.2: 2D segmentation training — ImageMask format =====

def run_2d_segmentation_imagemask():
    """
    Train 2D segmentation model on general ImageMask format data.
    Runs inference on test samples and saves results to {save_dir}/{model_name}/test_results/.
    """
    from zkey_algo.segmentation.eval_segmentation import inference, init
    from zkey_algo.segmentation.run_segmentation import main as seg_main

    class Params:
        dataset = 'xxx_general_image_mask'
        data_path = get_param('data_root', None)
        model = get_param('model_name', 'fcn_resnet50')
        lr = 0.001
        workers = 4
        batch_size = 4
        val_batch_size = 1
        print_freq = 1
        epochs = get_param('epochs', 50)
        optimizer = 'sgd'
        momentum = 0.9
        weight_decay = 1e-4
        downsample_ratio = 1
        save_dir = get_param('save_dir', '.')
        resume = ''
        dist_url = 'env://'
        world_size = 1
        pretrained = True
        aux_loss = False
        test_only = False
        save_per_epoch = False
        base_size = 480
        crop_size = 480

    seg_main(Params)

    model_root = os.path.join(get_param('save_dir', '.'), get_param('model_name', 'fcn_resnet50'), 'viz')
    test_samples = glob.glob(os.path.join(get_param('data_root', None), '*', 'images', '*'))
    test_samples = [s for s in test_samples if s.lower().endswith(('.jpg', '.png', '.bmp'))]
    save_dir = os.path.join(get_param('save_dir', '.'), get_param('model_name', 'fcn_resnet50'), 'test_results')

    model, class_names, device = init(model_root)
    results = inference(test_samples, model, device=device, class_names=class_names, save_dir=save_dir)
    print(f"2D ImageMask inference complete: {len(test_samples)} samples -> {save_dir}")
    return results


# ===== Step 0.3: 3D segmentation training =====

def run_3d_segmentation():
    """
    Train 3D segmentation model (Unet/Segres/Unetr) on NIfTI image/mask data.
    Runs 3D inference and saves predictions to {save_dir}/{model_name}/infer/.
    """
    from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import inference as inference3d
    from zkey_algo.segmentation3D.modelzoo.eval_3dsegmentation import init as init3d
    from zkey_algo.segmentation3D.modelzoo.run_3dsegmentation import main as seg_main

    my_dir = get_param('data_root', None)
    roi_size = get_param('roi_size', [48, 48, 16])
    num_classes = get_param('num_classes', 2)
    model_name = get_param('model_name', 'Unet')
    save_dir = get_param('save_dir', '.')

    class Params:
        train = get_param('data_root', None)
        valid = None
        val_size = 0.1
        roi_size = get_param('roi_size', [48, 48, 16])
        num_classes = get_param('num_classes', 2)
        j = 0
        model_name = get_param('model_name', 'Unet')
        init_lr = 0.001
        batch_size = 4
        iters_verbose = 10
        epochs = get_param('epochs', 50)
        optimizer = 'Adamax'
        val_interval = 4
        cached_ratio = 0
        gpu = '0'
        save_dir = get_param('save_dir', '.')
        max2use = get_param('max2use', None)

    seg_main(Params)

    data = glob.glob(os.path.join(my_dir, 'images', '*.nii.gz'))
    m, t, d = init3d(model_name,
                     model_path=os.path.join(save_dir, model_name, f'{model_name}.pth'),
                     num_classes=num_classes)
    infer_dir = os.path.join(save_dir, model_name, 'infer')
    inference3d(data, m, t, d, roi_size=roi_size, save_dir=infer_dir)
    print(f"3D segmentation inference complete: {len(data)} samples -> {infer_dir}")


if __name__ == '__main__':
    run_2d_segmentation_coco()
