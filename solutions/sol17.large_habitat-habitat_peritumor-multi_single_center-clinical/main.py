"""
sol17. “大”生境（生境、瘤周）-多(单)中心-临床
Usage:
    python main.py --mode data      # 数据准备（split + 瘤周 mask + 3 类生境 mask）
    python main.py --mode train     # 模型训练（5 个签名：INTRA/Peri1mm/Peri3mm/Peri5mm/Habitat）
    python main.py --mode eval      # 效能评估（临床 + 算法对比 + Signature 对比 + Nomogram）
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
    env = os.environ.copy()
    env['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
    env['MPLBACKEND'] = 'Agg'
    result = subprocess.run([sys.executable, script_path], cwd=HERE, env=env)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description="sol17. “大”生境（生境、瘤周）-多(单)中心-临床")
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='运行模式')
    parser.add_argument('--config', default='config.yaml', help='配置文件路径')
    args = parser.parse_args()

    script = SCRIPTS[args.mode]
    print(f"=== Running sol17 [{args.mode}] -> {script} ===")
    code = run_script(os.path.join(HERE, script))
    sys.exit(code)


if __name__ == '__main__':
    main()
