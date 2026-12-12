"""
main.py for sol13: Delta radiomics (Pre/Post/Delta comparison) with clinical.

Usage:
    python main.py --mode data     # Generate dataset splits
    python main.py --mode train    # Train Pre, Post, and Delta radiomics models
    python main.py --mode eval     # Clinical baseline, signature and algorithm comparison
"""

import argparse

def main():
    parser = argparse.ArgumentParser(description='sol13: Delta radiomics Pre/Post/Delta comparison')
    parser.add_argument('--mode', type=str, required=True, choices=['data', 'train', 'eval'])
    args = parser.parse_args()

    if args.mode == 'data':
        import dataset
        dataset.run()
    elif args.mode == 'train':
        import train
        from config import get_param  # unified config loader
        train.run_radiomics_pipeline(task_type='PreRad', modals=['Pre'])
        train.run_radiomics_pipeline(task_type='PostRad', modals=['Post'])
        delta_mode = get_param('delta_mode', 'sub')
        train.run_radiomics_pipeline(task_type='DeltaRad', modals=['Pre', 'Post'], delta_mode=delta_mode)
    elif args.mode == 'eval':
        import eval
        eval.run_clinical_baseline()
        eval.run_clinical_model()
        eval.run_signature_comparison()
        eval.run_algorithm_comparison()
        eval.run_summary_nomogram()

if __name__ == '__main__':
    main()
