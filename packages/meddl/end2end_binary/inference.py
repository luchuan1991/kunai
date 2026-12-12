"""
Inference module for binary classification
Handles model inference, feature extraction and visualization
"""
import os
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
import torchvision.transforms as transforms
import yaml
from PIL import Image
from torchvision import models


def run(config_file):
    """
    Run inference based on config
    """
    print("Running inference for binary classification...")

    # Load configuration
    with open(config_file, encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # Run inference
    run_inference(config)

    print("Inference completed!")


def run_inference(config):
    """
    Perform inference on sample images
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
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    model = models.resnet18(pretrained=False)
    num_features = model.fc.in_features
    model.fc = torch.nn.Linear(num_features, config['model']['num_classes'])

    model.load_state_dict(torch.load(str(latest_model), map_location=device))
    model.to(device)
    model.eval()

    # Perform inference on sample images
    perform_sample_inference(model, device, config)


def perform_sample_inference(model, device, config):
    """
    Perform inference on sample images from the skin cancer dataset
    """
    # Get some sample images from the skin cancer dataset
    skin_data_path = Path('/mnt/data/vscode/zcode/data/imaging/skin4seg')
    image_files = []

    # Get sample image files
    for ext in ['*.jpg', '*.png', '*.jpeg']:
        image_files.extend(list(skin_data_path.glob(ext)))

    if not image_files:
        print("No images found for inference.")
        return

    # Take first 5 images for inference demonstration
    sample_images = image_files[:5]

    # Define transforms for inference (no augmentation)
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=config['preprocessing']['normalize_mean'],
            std=config['preprocessing']['normalize_std']
        )
    ])

    results = []
    fig, axes = plt.subplots(1, len(sample_images), figsize=(20, 4))

    if len(sample_images) == 1:
        axes = [axes]

    for i, img_path in enumerate(sample_images):
        try:
            # Load and preprocess image
            original_image = Image.open(img_path).convert('RGB')
            input_tensor = transform(original_image).unsqueeze(0).to(device)

            # Get prediction
            with torch.no_grad():
                outputs = model(input_tensor)
                probabilities = torch.softmax(outputs, dim=1)
                confidence, predicted = torch.max(probabilities, 1)

            # Get class name (binary classification: 0 or 1)
            class_name = "Malignant" if predicted.item() == 1 else "Benign"
            confidence_score = confidence.item()

            # Store results
            results.append({
                'image_path': str(img_path),
                'prediction': predicted.item(),
                'class_name': class_name,
                'confidence': confidence_score
            })

            # Display image with prediction
            img_np = np.array(original_image)
            axes[i].imshow(img_np)
            axes[i].axis('off')
            axes[i].set_title(f'Pred: {class_name}\nConf: {confidence_score:.3f}')

        except Exception as e:
            print(f"Error processing {img_path}: {str(e)}")
            continue

    plt.tight_layout()

    # Save the inference results plot
    plot_dir = Path(config['output']['plot_dir'])
    plot_dir.mkdir(exist_ok=True)
    plot_path = plot_dir / f"inference_results_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.png"
    plt.savefig(plot_path, dpi=300, bbox_inches='tight')
    print(f"Inference results plot saved to: {plot_path}")
    plt.show()

    # Print inference results
    print("\nInference Results:")
    for result in results:
        print(f"Image: {Path(result['image_path']).name}")
        print(f"  Prediction: {result['class_name']} (Class {result['prediction']})")
        print(f"  Confidence: {result['confidence']:.4f}")
        print()

    # Save results to CSV
    results_df = pd.DataFrame(results)
    results_path = Path(config['output']['log_dir']) / f"inference_results_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.csv"
    results_df.to_csv(results_path, index=False)
    print(f"Detailed inference results saved to: {results_path}")


def visualize_features(model, device, config):
    """
    Visualize learned features from the model
    """
    # This would require more advanced implementation
    # to extract and visualize features from convolutional layers
    print("Feature visualization not implemented in this version.")


def extract_features(model, device, config):
    """
    Extract features from the model for further analysis
    """
    # This would involve creating a modified model that outputs features
    # from an intermediate layer instead of the final classification
    print("Feature extraction not implemented in this version.")


if __name__ == "__main__":
    run("config.yaml")
