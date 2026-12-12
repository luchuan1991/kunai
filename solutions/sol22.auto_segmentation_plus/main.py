"""
sol22: Automatic segmentation — 2D (COCO/ImageMask) and 3D NIfTI segmentation.
Usage:
    python main.py --mode data      # Check data directory structure
    python main.py --mode train     # Train 2D or 3D segmentation model
    python main.py --mode eval      # Evaluate Dice/mIoU metrics
    python main.py --mode infer     # Run inference on new samples
"""
import argparse


def main():
    parser = argparse.ArgumentParser(
        description='sol22: Automatic segmentation — 2D COCO/ImageMask and 3D NIfTI')
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='Running mode')
    parser.add_argument('--config', default='config.yaml', help='Path to config file')
    parser.add_argument('--seg_type', default=None,
                        choices=['2d_coco', '2d_imagemask', '3d'],
                        help='Segmentation type (overrides config seg_type)')
    args = parser.parse_args()

    from config import get_param
    seg_type = args.seg_type or get_param('seg_type', '2d_coco')

    if args.mode == 'data':
        from dataset import check_data
        check_data()

    elif args.mode == 'train':
        if seg_type == '3d':
            from train import run_3d_segmentation
            run_3d_segmentation()
        elif seg_type == '2d_imagemask':
            from train import run_2d_segmentation_imagemask
            run_2d_segmentation_imagemask()
        else:
            from train import run_2d_segmentation_coco
            run_2d_segmentation_coco()

    elif args.mode == 'eval':
        if seg_type == '3d':
            from eval import run_3d_eval
            run_3d_eval()
        else:
            from eval import run_2d_eval
            run_2d_eval()

    elif args.mode == 'infer':
        if seg_type == '3d':
            from inference import run_3d_inference
            run_3d_inference()
        else:
            fmt = 'imagemask' if seg_type == '2d_imagemask' else 'coco'
            from inference import run_2d_inference
            run_2d_inference(fmt=fmt)


if __name__ == '__main__':
    main()
