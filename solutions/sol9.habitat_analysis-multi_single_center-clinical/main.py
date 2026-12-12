"""
sol9. 生境分析-(多)单中心-临床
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

SCRIPTS = {
    'data': 'dataset.py',
    'train': 'train.py',
    'eval': 'eval.py',
    'infer': 'inference.py',
}


def run_script(script_path):
    """直接运行对应脚本（脚本为顶层执行的 Jupyter 风格），继承当前环境。"""
    result = subprocess.run([sys.executable, script_path], cwd=HERE)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description="sol9. 生境分析-(多)单中心-临床")
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='运行模式')
    parser.add_argument('--config', default='config.yaml', help='配置文件路径')
    args = parser.parse_args()

    script = SCRIPTS[args.mode]
    print(f"=== Running sol9 [{args.mode}] -> {script} ===")
    code = run_script(os.path.join(HERE, script))
    sys.exit(code)


if __name__ == '__main__':
    main()
