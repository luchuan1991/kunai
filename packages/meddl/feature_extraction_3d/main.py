"""
main.py for sol12: 3D deep learning + radiomics + clinical fusion.

Usage:
    python main.py --mode data     # Generate dataset splits
    python main.py --mode train    # Train 3D DL and radiomics models
    python main.py --mode infer    # 3D Grad-CAM and feature extraction
    python main.py --mode eval     # Evaluate with clinical and Nomogram
"""

import argparse


def main():
    parser = argparse.ArgumentParser(description='sol12: 3D DL + radiomics + clinical')
    parser.add_argument('--mode', type=str, required=True,
                        choices=['data', 'train', 'infer', 'eval'])
    args = parser.parse_args()

    if args.mode == 'data':
        pass
    elif args.mode == 'train':
        import train
        train.run_3d_dl_training()
        train.run_radiomics_pipeline(task_type='Rad')
    elif args.mode == 'infer':
        import inference
        inference.run_3d_gradcam()
        inference.run_3d_feature_extraction()
    elif args.mode == 'eval':
        import eval
        eval.run_clinical_baseline()
        eval.run_clinical_model()
        eval.run_nomogram_summary()

if __name__ == '__main__':
    main()
