"""
sol41. 病理-弱监督深度学习-迁移学习-单（多）中心
Usage:
    python main.py --mode data      # 数据准备与划分
    python main.py --mode train     # 模型训练
    python main.py --mode eval      # 效能评估
    python main.py --mode infer     # 推理与可视化
"""
import argparse


def main():
    parser = argparse.ArgumentParser(description="sol41. 病理-弱监督深度学习-迁移学习-单（多）中心")
    parser.add_argument('--mode', choices=['data','train','eval','infer'],
                        default='train', help='运行模式')
    parser.add_argument('--config', default='config.yaml', help='配置文件路径')
    args = parser.parse_args()

    if args.mode == 'data':
        from dataset import run
        run(args.config)
    elif args.mode == 'train':
        from train import run
        run(args.config)
    elif args.mode == 'eval':
        from eval import run
        run(args.config)
    elif args.mode == 'infer':
        from inference import run
        run(args.config)

if __name__ == '__main__':
    main()
