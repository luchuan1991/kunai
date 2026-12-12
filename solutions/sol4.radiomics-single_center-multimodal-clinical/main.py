"""
main.py - Unified entry point for sol4: 传统组学-单中心-多模态-临床
Usage:
    python main.py --mode dataset    # Generate data splits (Step0)
    python main.py --mode train      # Multi-modal radiomics modeling (Step1)
    python main.py --mode eval       # Clinical stats, Nomogram (Step2-Step4)
    python main.py --mode inference  # Model inference (Step2)
    python main.py --mode all        # Run all steps in order
"""
import argparse


def main():
    parser = argparse.ArgumentParser(description='sol4: 传统组学-单中心-多模态-临床 pipeline')
    parser.add_argument('--mode', type=str, default='all',
                        choices=['dataset', 'train', 'eval', 'inference', 'all'],
                        help='运行模式: dataset/train/eval/inference/all')
    parser.add_argument('--config', type=str, default='config.yaml',
                        help='配置文件路径')
    args = parser.parse_args()

    if args.mode in ('dataset', 'all'):
        import dataset  # noqa: F401
    if args.mode in ('train', 'all'):
        import train  # noqa: F401
    if args.mode in ('eval', 'all'):
        import eval  # noqa: F401
    if args.mode in ('inference', 'all'):
        import inference  # noqa: F401


if __name__ == '__main__':
    main()
