"""
main.py - Unified entry point for sol25
Usage:
    python main.py data      # Generate dataset splits
    python main.py train     # Train DL models (2.5D channel-fusion and 2D)
    python main.py eval      # Clinical statistics, model comparison, Nomogram
    python main.py infer     # Grad-CAM visualization and feature extraction
"""
import argparse


def main():
    parser = argparse.ArgumentParser(
        description='sol25: Multi-channel Image Fusion vs 2D Deep Learning - Clinical')
    parser.add_argument('mode', choices=['data', 'train', 'eval', 'infer'], help='Run mode')
    args = parser.parse_args()

    if args.mode == 'data':
        import dataset  # noqa: F401
    elif args.mode == 'train':
        import train  # noqa: F401
    elif args.mode == 'eval':
        import eval  # noqa: F401
    elif args.mode == 'infer':
        import inference  # noqa: F401

if __name__ == '__main__':
    main()
