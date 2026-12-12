"""
sol35: 2D 深度（迁移）学习 - 传统组学 - (单)多中心 - 多分类 - 临床 - 拆分二分类对比
Usage:
    python main.py --mode data      # 生成数据划分
    python main.py --mode train     # 组学建模 + resnet18 多分类训练 + DLR 后融合
    python main.py --mode eval      # DL 多分类指标 + 临床基线与建模 + Combined + 指标汇总 + One-vs-Others 二分类对比
    python main.py --mode infer     # Grad-CAM 可视化
"""
import argparse
import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'


def main():
    parser = argparse.ArgumentParser(description='sol35: 2D深度迁移学习+组学 多分类 临床 拆分二分类对比')
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        required=True, help='运行模式')
    parser.add_argument('--config', default='config.yaml', help='配置文件路径')
    args = parser.parse_args()

    if args.mode == 'data':
        import dataset
        dataset.run(args.config)
    elif args.mode == 'train':
        import train
        train.run(args.config)
    elif args.mode == 'eval':
        import eval
        eval.run(args.config)
    elif args.mode == 'infer':
        import inference
        inference.run(args.config)


if __name__ == '__main__':
    main()
