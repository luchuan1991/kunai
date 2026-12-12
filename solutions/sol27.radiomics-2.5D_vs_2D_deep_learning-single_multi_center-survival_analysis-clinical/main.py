import argparse
import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'


def main():
    parser = argparse.ArgumentParser(
        description='Sol27: 传统组学-2.5D vs 2D深度学习-(单)多中心-生存分析-临床'
    )
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        required=True,
                        help=(
                            'data  — 生成数据划分 (dataset.py)\n'
                            'train — 2D+2.5D深度学习生存模型训练 (train.py)\n'
                            'infer — Grad-CAM可视化+特征提取 (inference.py)\n'
                            'eval  — 组学/临床/联合Cox+指标汇总 (eval.py)'
                        ))
    args = parser.parse_args()

    if args.mode == 'data':
        import dataset
        dataset.run()
    elif args.mode == 'train':
        import train
        train.run()
    elif args.mode == 'infer':
        import inference
        inference.run()
    elif args.mode == 'eval':
        import eval
        eval.run()


if __name__ == '__main__':
    main()
