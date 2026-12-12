"""
main.py for sol36: 3D 自动勾画 + 3D deep learning + radiomics + clinical fusion.

Usage:
    python main.py --mode data     # Generate dataset splits
    python main.py --mode train    # 3D auto-seg + 3D DL + radiomics + DL/Rad fusion
    python main.py --mode infer    # 3D Grad-CAM and feature extraction
    python main.py --mode eval     # seg eval + clinical + Nomogram
"""

import argparse


def main():
    parser = argparse.ArgumentParser(description='sol36: 3D auto-seg + 3D DL + radiomics + clinical')
    parser.add_argument('--mode', type=str, required=True,
                        choices=['data', 'train', 'infer', 'eval'])
    args = parser.parse_args()

    if args.mode == 'data':
        import dataset
        dataset.run_data_split()
    elif args.mode == 'train':
        import train
        train.run_all()
    elif args.mode == 'infer':
        import inference
        inference.run_3d_gradcam()
        inference.run_3d_feature_extraction()
    elif args.mode == 'eval':
        import eval
        eval.run_seg_eval()
        eval.run_clinical_baseline()
        eval.run_clinical_model()
        eval.run_nomogram_summary()

if __name__ == '__main__':
    main()
