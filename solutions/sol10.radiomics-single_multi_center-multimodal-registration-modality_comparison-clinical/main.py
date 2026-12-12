"""
main.py for sol10: Multi-modal traditional radiomics with modal comparison and clinical.

Usage:
    python main.py --mode data        # Generate dataset splits
    python main.py --mode train       # Run radiomics training pipeline
    python main.py --mode eval        # Run evaluation and metric summary
"""

import argparse


def main():
    parser = argparse.ArgumentParser(description='sol10: Multi-modal traditional radiomics pipeline')
    parser.add_argument('--mode', type=str, required=True,
                        choices=['data', 'train', 'eval'],
                        help='Pipeline mode: data/train/eval')
    args = parser.parse_args()

    if args.mode == 'data':
        pass
    elif args.mode == 'train':
        pass
    elif args.mode == 'eval':
        import eval
        eval.run_clinical_baseline()
        eval.run_clinical_model()
        eval.run_modal_comparison()
        eval.run_nomogram_summary()

if __name__ == '__main__':
    main()
