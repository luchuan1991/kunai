"""
main.py for sol14: Survival analysis with Cox regression.

Usage:
    python main.py --mode data    # Generate dataset splits
    python main.py --mode train   # Train Cox survival models
    python main.py --mode eval    # C-index and time-dependent AUC evaluation
"""

import argparse


def main():
    parser = argparse.ArgumentParser(description='sol14: Survival analysis with Cox regression')
    parser.add_argument('--mode', type=str, required=True, choices=['data', 'train', 'eval'])
    args = parser.parse_args()

    if args.mode == 'data':
        import dataset
    elif args.mode == 'train':
        import train
        train.run_survival_pipeline(task_type='Rad')
    elif args.mode == 'eval':
        import eval
        eval.run_cindex_eval()
        eval.run_time_dependent_auc()

if __name__ == '__main__':
    main()
