"""
main.py - Unified entry point for sol2: 传统组学-多中心-临床-带模型调参
Usage:
    python main.py --mode dataset     # Generate data splits (multi-center)
    python main.py --mode train       # Radiomics feature extraction and model training with hyperparameter tuning
    python main.py --mode eval        # Clinical stats, model comparison, Nomogram
    python main.py --mode all         # Run all steps in order
"""

import argparse
import subprocess
import sys


def run_script(script_path):
    result = subprocess.run(
        [sys.executable, script_path], check=True,
        capture_output=True, encoding="utf-8", errors="replace",
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    return result


def main():
    parser = argparse.ArgumentParser(description='sol2: 传统组学-多中心-临床-带模型调参 pipeline')
    parser.add_argument('--mode', type=str, default='all',
                        choices=['dataset', 'train', 'eval', 'all'],
                        help='Which step to run: dataset, train, eval, or all')
    args = parser.parse_args()

    if args.mode in ('dataset', 'all'):
        print("=== Running Step0: 生成数据划分 (dataset.py) ===")
        run_script("dataset.py")

    if args.mode in ('train', 'all'):
        print("=== Running Step1: Radiomics建模-带调参 (train.py) ===")
        run_script("train.py")

    if args.mode in ('eval', 'all'):
        print("=== Running Step2-4: Clinical Stats & Model Comparison & Nomogram (eval.py) ===")
        run_script("eval.py")


if __name__ == '__main__':
    main()
