"""
sol29. 2D深度(迁移)学习-二分类-创新不够、工作量来凑
Usage:
    python main.py --mode data      # 数据准备与划分
    python main.py --mode train     # 模型训练
    python main.py --mode eval      # 效能评估
    python main.py --mode infer     # 推理与可视化
"""
import argparse


def run_data(config_file):
    """Run data preparation"""
    print("Running data preparation...")
    # Import and run the dataset preparation
    from dataset import run as dataset_run
    dataset_run(config_file)

def run_train(config_file):
    """Run model training"""
    print("Running model training with standardized approach...")
    # Use our new standardized training approach
    from train_standard import main as train_main
    train_main()

def run_eval(config_file):
    """Run evaluation"""
    print("Running evaluation...")
    # Import and run the evaluation
    from eval import run as eval_run
    eval_run(config_file)

def run_infer(config_file):
    """Run inference"""
    print("Running inference...")
    # Import and run the inference
    from inference import run as infer_run
    infer_run(config_file)

def main():
    parser = argparse.ArgumentParser(description="sol29. 2D深度(迁移)学习-二分类-创新不够、工作量来凑")
    parser.add_argument('--mode', choices=['data','train','eval','infer'],
                        default='train', help='运行模式')
    parser.add_argument('--config', default='config.yaml', help='配置文件路径')
    args = parser.parse_args()

    if args.mode == 'data':
        run_data(args.config)
    elif args.mode == 'train':
        run_train(args.config)
    elif args.mode == 'eval':
        run_eval(args.config)
    elif args.mode == 'infer':
        run_infer(args.config)

if __name__ == '__main__':
    main()
