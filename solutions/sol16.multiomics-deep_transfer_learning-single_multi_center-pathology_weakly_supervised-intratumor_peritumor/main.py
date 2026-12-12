"""
sol16: Multi-omics — deep transfer learning — single/multi-center — pathology weakly supervised — tumoral/peritumoral.
Usage:
    python main.py --mode data      # Generate dataset splits and patch training data
    python main.py --mode train     # Train radiomics and pathology DL models
    python main.py --mode infer     # Patch2WSI aggregation and Grad-CAM
    python main.py --mode eval      # Signature comparison (ROC/DeLong/DCA/calibration)
"""
import argparse


def main():
    parser = argparse.ArgumentParser(
        description='sol16: Multi-omics radiology + pathology weakly supervised with tumoral/peritumoral')
    parser.add_argument('--mode', type=str, required=True, choices=['data', 'train', 'infer', 'eval'])
    parser.add_argument('--config', default='config.yaml', help='Path to config file')
    parser.add_argument('--task_type', default='ALL',
                        help='Radiomics task type: ALL/INTRA/PERI (default: ALL)')
    args = parser.parse_args()

    if args.mode == 'data':
        from dataset import generate_label_split, generate_patch_splits
        generate_label_split()
        generate_patch_splits()

    elif args.mode == 'train':
        from train import run_patch_dl_training, run_radiomics_pipeline
        # 三个签名（瘤内+瘤周 ALL / 瘤内 INTRA / 瘤周 PERI）分别建模，供 eval 比较
        for _tt in ['ALL', 'INTRA', 'PERI']:
            run_radiomics_pipeline(task_type=_tt)
        run_patch_dl_training()

    elif args.mode == 'infer':
        from inference import run_patch2wsi, run_patch_gradcam
        run_patch2wsi()
        run_patch_gradcam()

    elif args.mode == 'eval':
        from eval import run_signature_comparison
        run_signature_comparison()


if __name__ == '__main__':
    main()
