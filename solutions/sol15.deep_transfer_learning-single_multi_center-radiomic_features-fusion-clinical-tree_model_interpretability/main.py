"""
main.py —— sol15: 2D 深度学习 + 传统组学 + 临床特征融合（多中心）+ 树模型可解释性。

Usage:
    python main.py --mode data     # Step0 数据划分
    python main.py --mode train    # Step1 DL训练 + Step3 特征提取 + Step4 组学 + Step5 融合
    python main.py --mode infer    # Step2 Grad-CAM 可视化
    python main.py --mode eval     # Step6-8 临床基线 + 临床模型 + Nomogram
    python main.py --mode utils    # 树模型可解释性（特征重要性/树结构/LR公式）
"""

import argparse
import os
import subprocess
import sys

# 统一输出编码，避免 Windows GBK 控制台与子进程 UTF-8 输出冲突
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def run_script(script_path):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, script_path], check=True,
        capture_output=True, encoding="utf-8", errors="replace",
        env=env,
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    return result


def main():
    parser = argparse.ArgumentParser(description='sol15: 2D DL + radiomics + clinical fusion + interpretability')
    parser.add_argument('--mode', type=str, required=True,
                        choices=['data', 'train', 'infer', 'eval', 'utils'],
                        help='Pipeline mode: data/train/infer/eval/utils')
    args = parser.parse_args()

    if args.mode == 'data':
        print("=== Step0: 生成数据划分 (dataset.py) ===")
        run_script("dataset.py")
    elif args.mode == 'train':
        print("=== Step1/3/4/5: DL训练 + 特征提取 + 组学 + 融合 (train.py) ===")
        run_script("train.py")
    elif args.mode == 'infer':
        print("=== Step2: Grad-CAM 可视化 (inference.py) ===")
        run_script("inference.py")
    elif args.mode == 'eval':
        print("=== Step6-8: 临床基线 + 临床模型 + Nomogram (eval.py) ===")
        run_script("eval.py")
    elif args.mode == 'utils':
        print("=== 树模型可解释性 (interpret.py) ===")
        run_script("interpret.py")


if __name__ == '__main__':
    main()
