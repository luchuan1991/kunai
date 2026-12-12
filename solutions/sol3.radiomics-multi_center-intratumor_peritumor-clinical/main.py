"""
main.py - Unified entry point for sol3: 传统组学-多中心-瘤内瘤周-临床
Usage:
    python main.py --mode train       # Radiomics (intra/peri/combined tumor)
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
    parser = argparse.ArgumentParser(description='sol3: 传统组学-多中心-瘤内瘤周-临床 pipeline')
    parser.add_argument('--mode', type=str, default='all',
                        choices=['train', 'eval', 'all'],
                        help='Which step to run: train, eval, or all')
    args = parser.parse_args()

    if args.mode in ('train', 'all'):
        print("=== Running Step1: Radiomics建模-瘤内/瘤周/联合 (train.py) ===")
        run_script("train.py")

    if args.mode in ('eval', 'all'):
        print("=== Running Step4-6: Clinical Stats & Model Comparison & Nomogram (eval.py) ===")
        run_script("eval.py")


if __name__ == '__main__':
    main()
