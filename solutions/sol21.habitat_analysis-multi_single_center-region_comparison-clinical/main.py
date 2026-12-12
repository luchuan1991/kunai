"""
sol21: Habitat analysis — (multi-)single-center — region comparison — clinical.
Usage:
    python main.py --mode data      # Generate dataset splits
    python main.py --mode train     # Run radiomics pipeline on habitat regions
    python main.py --mode eval      # Run clinical baseline, model training, signature comparison, nomogram
    python main.py --mode infer     # Visualize habitat clusters
"""
import argparse


def main():
    parser = argparse.ArgumentParser(
        description='sol21: Habitat analysis with radiomics and clinical comparison')
    parser.add_argument('--mode', choices=['data', 'train', 'eval', 'infer'],
                        default='train', help='Running mode')
    parser.add_argument('--config', default='config.yaml', help='Path to config file')
    parser.add_argument('--task_type', default='Intra',
                        help='Task type prefix for radiomics (default: Intra)')
    parser.add_argument('--habitat_npy', default=None,
                        help='Path to habitat clusters.npy for visualization')
    args = parser.parse_args()

    if args.mode == 'data':
        from dataset import generate_val_splits
        generate_val_splits()

    elif args.mode == 'train':
        from train import run_radiomics_pipeline
        task_types = [args.task_type] if args.task_type != 'Intra' else \
            ['Intra', 'Habitat', 'HabitatH1', 'HabitatH2']
        for tt in task_types:
            run_radiomics_pipeline(task_type=tt)

    elif args.mode == 'eval':
        from eval import (
            run_algorithm_comparison,
            run_clinical_baseline,
            run_clinical_model,
            run_nomogram_summary,
            run_signature_comparison,
        )
        run_clinical_baseline()
        run_clinical_model()
        run_signature_comparison()
        run_algorithm_comparison()
        run_nomogram_summary()

    elif args.mode == 'infer':
        from inference import run_habitat_viz
        run_habitat_viz(path2npy=args.habitat_npy)


if __name__ == '__main__':
    main()
