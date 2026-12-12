"""
sol20: Traditional radiomics — (single-)multi-center — multi-class — clinical — split binary comparison — multi-modal.
Usage:
    python main.py --mode data      # Generate dataset splits
    python main.py --mode train     # Run radiomics + clinical ML training
    python main.py --mode eval      # Run evaluation and comparison
    python main.py --mode infer     # (No inference step for this solution)
"""
import argparse


def main():
    parser = argparse.ArgumentParser(
        description='sol20: Traditional radiomics multi-class with clinical and binary comparison')
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='Running mode')
    parser.add_argument('--config', default='config.yaml', help='Path to config file')
    parser.add_argument('--task_type', default='Radiomics',
                        help='Task type prefix (default: Radiomics)')
    parser.add_argument('--task_spec', type=int, default=0,
                        help='Class index for one-vs-others binary comparison (default: 0)')
    args = parser.parse_args()

    if args.mode == 'data':
        from dataset import generate_val_splits
        generate_val_splits()

    elif args.mode == 'train':
        from train import run_radiomics_pipeline
        run_radiomics_pipeline(task_type=args.task_type)

    elif args.mode == 'eval':
        from eval import (
            run_binary_comparison,
            run_clinical_baseline,
            run_clinical_model,
            run_combined_model,
            run_multiclass_summary,
        )
        run_clinical_baseline()
        run_clinical_model()
        run_combined_model()
        run_multiclass_summary()
        run_binary_comparison(task_spec=args.task_spec)

    elif args.mode == 'infer':
        print("No inference step defined for sol20. Use eval mode for model evaluation.")


if __name__ == '__main__':
    main()
