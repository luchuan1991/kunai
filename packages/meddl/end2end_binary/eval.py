"""
Evaluation module for binary classification
Handles model evaluation and metric calculation
"""
import os
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import torch
import torchvision.transforms as transforms
import yaml
from PIL import Image
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from torchvision import models


def run(config_file):
    """
    Run evaluation based on config
    """
    print("Running evaluation for binary classification...")

    # Load configuration
    with open(config_file, encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # Evaluate the model
    evaluate_model_from_checkpoint(config)

    print("Evaluation completed!")


def evaluate_model_from_checkpoint(config):
    """
    Load trained model and evaluate on test set
    """
    # Find the most recent model checkpoint
    model_dir = Path(config['output']['model_dir'])
    model_files = list(model_dir.glob("*.pth"))

    if not model_files:
        print("No trained models found. Please run training first.")
        return

    # Use the most recent model
    latest_model = max(model_files, key=os.path.getctime)
    print(f"Loading model: {latest_model}")

    # Load the model
    model = models.resnet18(pretrained=False)
    num_features = model.fc.in_features
    model.fc = torch.nn.Linear(num_features, config['model']['num_classes'])

    model.load_state_dict(torch.load(str(latest_model), map_location=torch.device('cpu')))
    model.eval()

    # Get test data
    test_data = prepare_test_data(config)

    if test_data is None:
        print("Could not load test data. Skipping evaluation.")
        return

    # Perform evaluation
    evaluate_on_test_set(model, test_data, config)


def prepare_test_data(config):
    """
    Prepare test data for evaluation
    """
    # We'll simulate test data loading based on our skin cancer dataset
    # Since we're using a real dataset approach in the training, we need to
    # recreate the test setup for evaluation
    skin_data_path = Path('/mnt/data/vscode/zcode/data/imaging/skin4seg')
    image_files = []

    # Get sample image files
    for ext in ['*.jpg', '*.png', '*.jpeg']:
        image_files.extend(list(skin_data_path.glob(ext)))

    if not image_files:
        return None

    # Create a test subset (using last 50 images as test)
    test_files = image_files[-50:]
    if len(test_files) < 10:  # Use at least 10
        test_files = image_files[:min(50, len(image_files))]

    # Create simple synthetic labels
    test_data = []
    for img_path in test_files:
        filename = img_path.name.lower()

        # Create synthetic labels similar to training approach
        import re
        numbers = re.findall(r'\d+', filename)
        if numbers:
            label = int(numbers[-1]) % 2
        else:
            label = 0

        test_data.append({'image_path': str(img_path), 'label': label})

    return test_data


def evaluate_on_test_set(model, test_data, config):
    """
    Evaluate the model on test data
    """
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = model.to(device)

    # Define transforms for evaluation (no augmentation)
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=config['preprocessing']['normalize_mean'],
            std=config['preprocessing']['normalize_std']
        )
    ])

    # Lists to store predictions and true labels
    all_preds = []
    all_labels = []
    all_probs = []

    model.eval()
    with torch.no_grad():
        for item in test_data:
            try:
                # Load and preprocess image
                image = Image.open(item['image_path']).convert('RGB')
                image_tensor = transform(image).unsqueeze(0).to(device)

                # Get prediction
                outputs = model(image_tensor)
                probs = torch.softmax(outputs, dim=1)
                _, predicted = torch.max(outputs, 1)

                all_preds.append(predicted.item())
                all_labels.append(item['label'])
                all_probs.append(probs[0][1].item())  # Probability of positive class
            except Exception as e:
                print(f"Error processing {item['image_path']}: {str(e)}")
                continue

    if len(all_labels) == 0:
        print("No data could be processed for evaluation.")
        return

    # Calculate metrics
    accuracy = accuracy_score(all_labels, all_preds)

    # Check if we have both classes for ROC AUC
    unique_labels = np.unique(all_labels)
    if len(unique_labels) > 1:
        try:
            auc_score = roc_auc_score(all_labels, all_probs)
        except ValueError:
            auc_score = float('nan')
            print("Could not calculate AUC - single class in test set or invalid values")
    else:
        auc_score = float('nan')

    precision = precision_score(all_labels, all_preds, average='weighted', zero_division=0)
    recall = recall_score(all_labels, all_preds, average='weighted', zero_division=0)
    f1 = f1_score(all_labels, all_preds, average='weighted', zero_division=0)

    # Print results
    print("Evaluation Results:")
    print(f"  Accuracy: {accuracy:.4f}")
    print(f"  AUC Score: {auc_score:.4f}" if not np.isnan(auc_score) else "  AUC Score: N/A (single class)")
    print(f"  Precision: {precision:.4f}")
    print(f"  Recall: {recall:.4f}")
    print(f"  F1 Score: {f1:.4f}")

    print("\nDetailed Classification Report:")
    print(classification_report(all_labels, all_preds))

    # Generate plots
    plot_evaluation_results(all_labels, all_preds, all_probs, config)


def plot_evaluation_results(y_true, y_pred, y_prob, config):
    """
    Plot evaluation results
    """
    fig, axes = plt.subplots(2, 2, figsize=(15, 12))

    # Confusion Matrix
    cm = confusion_matrix(y_true, y_pred)
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', ax=axes[0, 0])
    axes[0, 0].set_title('Confusion Matrix')
    axes[0, 0].set_xlabel('Predicted')
    axes[0, 0].set_ylabel('Actual')

    # Classification Report Visualization
    report = classification_report(y_true, y_pred, output_dict=True)
    df_report = pd.DataFrame(report).iloc[:-1, :].T  # Exclude 'accuracy' row

    # Only plot precision, recall, f1-score for classes 0 and 1
    if '0' in df_report.columns and '1' in df_report.columns:
        metrics = ['precision', 'recall', 'f1-score']
        class_metrics = df_report.loc[metrics, ['0', '1']]

        class_metrics.T.plot(kind='bar', ax=axes[0, 1])
        axes[0, 1].set_title('Precision, Recall, F1-Score by Class')
        axes[0, 1].set_xlabel('Class')
        axes[0, 1].set_ylabel('Score')
        axes[0, 1].legend()
        axes[0, 1].tick_params(axis='x', rotation=0)

    # ROC Curve (if we have both classes)
    if len(np.unique(y_true)) > 1:
        try:
            fpr, tpr, _ = roc_curve(y_true, y_prob)
            auc_score = roc_auc_score(y_true, y_prob)
            axes[1, 0].plot(fpr, tpr, label=f'ROC Curve (AUC = {auc_score:.2f})')
            axes[1, 0].plot([0, 1], [0, 1], 'k--', label='Random')
            axes[1, 0].set_title('ROC Curve')
            axes[1, 0].set_xlabel('False Positive Rate')
            axes[1, 0].set_ylabel('True Positive Rate')
            axes[1, 0].legend()
        except ValueError:
            axes[1, 0].text(0.5, 0.5, 'Cannot plot ROC\n(single class)',
                            horizontalalignment='center', verticalalignment='center',
                            transform=axes[1, 0].transAxes)
            axes[1, 0].set_title('ROC Curve (N/A)')
    else:
        axes[1, 0].text(0.5, 0.5, 'Single Class in Test Set\nCannot Plot ROC',
                        horizontalalignment='center', verticalalignment='center',
                        transform=axes[1, 0].transAxes)
        axes[1, 0].set_title('ROC Curve (N/A)')

    # Predictions Distribution
    axes[1, 1].hist([np.array(y_true)[np.array(y_true)==0].size,
                     np.array(y_true)[np.array(y_true)==1].size],
                    bins=2, alpha=0.5, label='True Labels', align='left')
    axes[1, 1].hist([np.array(y_pred)[np.array(y_pred)==0].size,
                     np.array(y_pred)[np.array(y_pred)==1].size],
                    bins=2, alpha=0.5, label='Predicted Labels', align='left')
    axes[1, 1].set_title('Distribution of True vs Predicted Labels')
    axes[1, 1].set_xlabel('Class')
    axes[1, 1].set_ylabel('Count')
    axes[1, 1].set_xticks([0, 1])
    axes[1, 1].legend()

    plt.tight_layout()

    # Save the plot
    plot_dir = Path(config['output']['plot_dir'])
    plot_dir.mkdir(exist_ok=True)
    plot_path = plot_dir / f"evaluation_results_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.png"
    plt.savefig(plot_path, dpi=300, bbox_inches='tight')
    print(f"Evaluation plot saved to: {plot_path}")

    # Show plot
    plt.show()


if __name__ == "__main__":
    run("config.yaml")
