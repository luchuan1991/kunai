"""
sol5. 深度（迁移）学习-单（多）中心
Usage:
    python main.py --mode data      # 数据准备与划分
    python main.py --mode train     # 模型训练
    python main.py --mode eval      # 效能评估
    python main.py --mode infer     # 推理与可视化
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run_script(script_path):
    env = dict(os.environ)
    parent = os.path.dirname(HERE)
    env["PYTHONPATH"] = parent + os.pathsep + env.get("PYTHONPATH", "")
    env.setdefault("MPLBACKEND", "Agg")
    env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    return subprocess.run([sys.executable, script_path], cwd=HERE, env=env)


def main():
    parser = argparse.ArgumentParser(description="sol5. 深度（迁移）学习-单（多）中心")
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='运行模式')
    parser.add_argument('--config', default='config.yaml', help='配置文件路径')
    args = parser.parse_args()

    steps = {
        'data': 'dataset.py',
        'train': 'train.py',
        'eval': 'eval.py',
        'infer': 'inference.py',
    }
    print(f"=== Running sol5 [{args.mode}] -> {steps[args.mode]} ===")
    sys.exit(run_script(steps[args.mode]).returncode)


if __name__ == '__main__':
    main()
