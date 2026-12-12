"""
Sol23: 无监督聚类 + 弱监督病理 — 统一入口。
Usage:
    python main.py --mode data      # 检查 patch 目录
    python main.py --mode train     # 特征提取 + PCA + KMeans 聚类
    python main.py --mode eval      # 聚类质量评估（Silhouette/DB）
    python main.py --mode infer     # t-SNE 聚类可视化
"""
import argparse


def main():
    parser = argparse.ArgumentParser(description='Sol23: Unsupervised Clustering + Weakly-supervised Pathology')
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='运行模式')
    parser.add_argument('--config', default='config.yaml', help='配置文件路径')
    args = parser.parse_args()

    if args.mode == 'data':
        from dataset import check_data
        check_data()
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
