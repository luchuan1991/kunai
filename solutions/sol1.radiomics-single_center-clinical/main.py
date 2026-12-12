"""
main.py - Unified entry point for sol1: 传统组学-单中心-临床
Usage:
    python main.py --mode train      # Run radiomics feature extraction and model training
    python main.py --mode eval       # Run clinical baseline stats and metrics summary
    python main.py --mode dataset    # (No separate dataset step for sol1)
    python main.py --mode all        # Run all steps in order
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
    parser = argparse.ArgumentParser(description='sol1: 传统组学-单中心-临床 pipeline')
    parser.add_argument('--mode', type=str, default='all',
                        choices=['train', 'eval', 'all'],
                        help='Which step to run: train, eval, or all')
    args = parser.parse_args()

    if args.mode in ('train', 'all'):
        print("=== Running Step1: Radiomics Modeling (train.py) ===")
        run_script("train.py")

    if args.mode in ('eval', 'all'):
        print("=== Running Step2-4: Clinical Stats & Metrics Summary (eval.py) ===")
        run_script("eval.py")

if __name__ == '__main__':
    main()
