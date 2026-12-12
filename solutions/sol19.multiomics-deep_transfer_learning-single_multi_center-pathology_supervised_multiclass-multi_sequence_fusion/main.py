"""
sol19: Multi-omics — deep transfer learning — single/multi-center — pathology supervised (multi-class) — multi-sequence fusion.
Usage:
    python main.py --mode data      # Generate dataset splits and patch training splits
    python main.py --mode train     # Train pathology DL (multi-class) and radiomics pipeline
    python main.py --mode infer     # Patch2WSI MIL aggregation (histogram + TF-IDF)
    python main.py --mode eval      # Signature comparison (ROC/DeLong/DCA/calibration)
"""
import argparse


def main():
    parser = argparse.ArgumentParser(
        description='sol19: Multi-omics pathology multi-class + multi-sequence radiomics fusion')
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='Running mode')
    parser.add_argument('--config', default='config.yaml', help='Path to config file')
    parser.add_argument('--task_type', default='Rad',
                        help='Radiomics task type prefix (default: Rad)')
    parser.add_argument('--modal', default='CT',
                        help='Modality for radiomics extraction (default: CT)')
    args = parser.parse_args()

    if args.mode == 'data':
        from dataset import generate_radiomics_splits, generate_patch_splits
        generate_radiomics_splits()
        generate_patch_splits()

    elif args.mode == 'train':
        from config import get_param
        from train import run_patch_dl_training, run_radiomics_pipeline, run_fusion
        # 1. 病理 DL（多分类，迁移学习）
        run_patch_dl_training()
        # 2. 影像组学：逐模态（CT / DWI）
        modals = get_param('multi_modal', ['CT', 'DWI'])
        for modal in modals:
            run_radiomics_pipeline(task_type=modal, modal=modal)
        # 3. 多序列融合（CT_DWI）
        run_fusion(modals)

    elif args.mode == 'infer':
        from inference import run_patch2wsi_multiclass
        run_patch2wsi_multiclass()

    elif args.mode == 'eval':
        from eval import run_signature_comparison
        run_signature_comparison()


if __name__ == '__main__':
    main()
