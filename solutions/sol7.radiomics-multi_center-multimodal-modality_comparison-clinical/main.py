"""
main.py - Unified entry point for sol7: 传统组学-多中心-多模态-模态对比-临床

train.py / eval.py / dataset.py 均为从 Jupyter Notebook 导出的脚本（无 run 函数），
因此本入口通过 subprocess 直接执行脚本（参考 sol1 的实现），并注入
PYTHONPATH=E:/kunai/solutions 以便 `utils.*` / `zkey_algo.*` 正常导入。

Usage:
    python main.py --mode data      # 数据准备与划分 (dataset.py)
    python main.py --mode train     # 影像组学建模 (train.py)
    python main.py --mode eval      # 效能评估/临床/Nomogram (eval.py)
    python main.py --mode infer     # 推理与可视化 (inference.py)
    python main.py --mode all       # 依序执行上述全部
"""
import argparse
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SOLUTIONS = os.path.dirname(_HERE)  # E:/kunai/solutions


def run_script(script_path):
    env = dict(os.environ)
    env['PYTHONPATH'] = _SOLUTIONS + os.pathsep + env.get('PYTHONPATH', '')
    env['MPLBACKEND'] = 'Agg'
    env['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
    env['PYTHONIOENCODING'] = 'utf-8'
    result = subprocess.run(
        [sys.executable, script_path], cwd=_HERE,
        capture_output=True, encoding='utf-8', errors='replace', env=env,
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.returncode != 0:
        print(f"\n[main] {script_path} 退出码 {result.returncode}，中止。", file=sys.stderr)
        sys.exit(result.returncode)
    return result


def main():
    parser = argparse.ArgumentParser(description='sol7: 传统组学-多中心-多模态-模态对比-临床 pipeline')
    parser.add_argument('--mode', type=str, default='train',
                        choices=['data', 'train', 'eval', 'infer', 'all'],
                        help='Which step to run: data/train/eval/infer/all')
    args = parser.parse_args()

    if args.mode in ('data', 'all'):
        print("=== Step0: 数据划分 (dataset.py) ===")
        run_script("dataset.py")

    if args.mode in ('train', 'all'):
        print("=== Step1: 影像组学建模 (train.py) ===")
        run_script("train.py")

    if args.mode in ('eval', 'all'):
        print("=== Step2-6: 效能评估 (eval.py) ===")
        run_script("eval.py")

    if args.mode in ('infer', 'all'):
        print("=== Step7: 推理与可视化 (inference.py) ===")
        run_script("inference.py")


if __name__ == '__main__':
    main()
