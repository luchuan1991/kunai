"""
sol18: Traditional Radiomics — Single/Multi-center — Intra/Peritumoral — Clinical — Any Comparison

Usage:
    python main.py --mode data      # Generate dataset splits
    python main.py --mode train     # Run radiomics + ML training
    python main.py --mode eval      # Clinical baseline + signature/algorithm comparison + nomogram
"""

import argparse


def main():
    parser = argparse.ArgumentParser(
        description='sol18: Radiomics with intra/peri-tumoral regions, clinical comparison, nomogram')
    parser.add_argument('--mode', choices=['data', 'train', 'eval'],
                        default='train', help='Run mode')
    parser.add_argument('--task_type', default=None,
                        help='Radiomics task type: IntraPeri / INTRA / PERI (train mode)')
    args = parser.parse_args()

    if args.mode == 'data':
        from dataset import generate_val_splits
        generate_val_splits()

    elif args.mode == 'train':
        from train import run_radiomics_pipeline
        task_types = [args.task_type] if args.task_type else ['IntraPeri', 'INTRA', 'PERI']
        for tt in task_types:
            run_radiomics_pipeline(task_type=tt)

    elif args.mode == 'eval':
        from eval import (
            run_algorithm_comparison,
            run_clinical_baseline,
            run_clinical_model,
            run_nomogram_summary,
            run_signature_comparison,
        )
        run_clinical_baseline()
        run_clinical_model()
        run_signature_comparison()
        run_algorithm_comparison()
        run_nomogram_summary()

if __name__ == '__main__':
    main()
