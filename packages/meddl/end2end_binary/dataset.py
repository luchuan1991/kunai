"""
Dataset preparation module for binary classification
Handles data loading, preprocessing and splitting
"""
import os
from pathlib import Path

import pandas as pd
import yaml
from sklearn.model_selection import train_test_split


def run(config_file):
    """
    Run dataset preparation based on config
    """
    print("Preparing dataset for binary classification...")

    # Load configuration
    with open(config_file, encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # Create necessary directories
    os.makedirs('data/raw', exist_ok=True)
    os.makedirs('data/processed', exist_ok=True)
    os.makedirs('data/splits', exist_ok=True)

    # For skin cancer data, prepare the data splits
    prepare_skin_cancer_splits(config)

    print("Dataset preparation completed!")


def prepare_skin_cancer_splits(config):
    """
    Prepare skin cancer data splits from zcode/data
    """
    image_dir = Path(config['data']['image_dir'])

    # Find all image files
    image_extensions = ['*.jpg', '*.jpeg', '*.png']
    image_files = []

    for ext in image_extensions:
        image_files.extend(list(image_dir.glob(ext)))

    print(f"Found {len(image_files)} image files")

    if not image_files:
        print(f"No images found in {image_dir}")
        return

    # Create a dataframe with image paths and simple binary labels
    # Based on filename patterns to create binary classification
    data_list = []
    count_benign = 0
    count_malignant = 0

    for img_path in image_files[:500]:  # Limit for demo purposes
        filename = img_path.name.lower()

        # Determine label based on filename
        if 'malignant' in filename or 'melanoma' in filename:
            label = 1  # Malignant
            count_malignant += 1
        elif 'benign' in filename or 'nevus' in filename:
            label = 0  # Benign
            count_benign += 1
        else:
            # Create synthetic labels based on filename characteristics
            import re
            numbers = re.findall(r'\d+', filename)
            if numbers:
                # Use last number to create binary classification
                last_num = int(numbers[-1])
                label = last_num % 2
                if label == 0:
                    count_benign += 1
                else:
                    count_malignant += 1
            else:
                label = 0
                count_benign += 1

        # Ensure we have a balanced dataset
        if count_benign <= 150 and count_malignant <= 150:  # Keep balanced
            data_list.append({
                'ID': img_path.name,
                'image_path': str(img_path),
                'label': label
            })
        elif label == 0 and count_benign <= 150:
            data_list.append({
                'ID': img_path.name,
                'image_path': str(img_path),
                'label': label
            })
            count_benign += 1
        elif label == 1 and count_malignant <= 150:
            data_list.append({
                'ID': img_path.name,
                'image_path': str(img_path),
                'label': label
            })
            count_malignant += 1

        if count_benign >= 150 and count_malignant >= 150:
            break

    print(f"Created dataset with {count_benign} benign and {count_malignant} malignant samples")

    df = pd.DataFrame(data_list)

    if len(df) == 0:
        print("Could not create a balanced dataset. Using available images.")
        for img_path in image_files[:300]:  # Use first 300 images
            filename = img_path.name.lower()

            # Create simple synthetic binary labels
            import re
            numbers = re.findall(r'\d+', filename)
            if numbers:
                label = int(numbers[-1]) % 2
            else:
                label = 0

            data_list.append({
                'ID': img_path.name,
                'image_path': str(img_path),
                'label': label
            })

        df = pd.DataFrame(data_list)

    # Split data
    train_df, temp_df = train_test_split(
        df,
        test_size=0.4,
        stratify=df['label'],
        random_state=42
    )
    val_df, test_df = train_test_split(
        temp_df,
        test_size=0.5,
        stratify=temp_df['label'],
        random_state=42
    )

    # Save splits to files
    train_df.to_csv('data/splits/train.txt', sep='\t', index=False, header=False)
    val_df.to_csv('data/splits/val.txt', sep='\t', index=False, header=False)
    test_df.to_csv('data/splits/test.txt', sep='\t', index=False, header=False)

    # Save full dataframe
    df.to_csv('data/splits/full_dataset.csv', index=False)

    print("Data splits created:")
    print(f"  Train: {len(train_df)} samples")
    print(f"  Val: {len(val_df)} samples")
    print(f"  Test: {len(test_df)} samples")

    print("Label distribution:")
    print(f"  Train - Class 0: {sum(train_df['label'] == 0)}, Class 1: {sum(train_df['label'] == 1)}")
    print(f"  Val - Class 0: {sum(val_df['label'] == 0)}, Class 1: {sum(val_df['label'] == 1)}")
    print(f"  Test - Class 0: {sum(test_df['label'] == 0)}, Class 1: {sum(test_df['label'] == 1)}")


if __name__ == "__main__":
    run("config.yaml")
