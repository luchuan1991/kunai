import os

import cv2
import numpy as np
import pandas as pd
from skimage.feature import greycomatrix, greycoprops, local_binary_pattern
from skimage.filters import gabor
from skimage.measure import shannon_entropy


# Define color feature extraction function
def extract_color_features(image):
    """Extract color features in RGB, LAB, and HSV color spaces."""
    # RGB color space
    b_mean, g_mean, r_mean = cv2.mean(image)[:3]
    b_std, g_std, r_std = np.std(image[:, :, 0]), np.std(image[:, :, 1]), np.std(image[:, :, 2])

    # Convert to LAB color space
    lab_image = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_mean, a_mean, b_mean_lab = cv2.mean(lab_image)[:3]
    l_std, a_std, b_std_lab = np.std(lab_image[:, :, 0]), np.std(lab_image[:, :, 1]), np.std(lab_image[:, :, 2])

    # Convert to HSV color space
    hsv_image = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    h_mean, s_mean, v_mean = cv2.mean(hsv_image)[:3]
    h_std, s_std, v_std = np.std(hsv_image[:, :, 0]), np.std(hsv_image[:, :, 1]), np.std(hsv_image[:, :, 2])

    # Calculate additional color features
    # Color ratios
    r_g_ratio = r_mean / (g_mean + 1e-6)
    r_b_ratio = r_mean / (b_mean + 1e-6)
    g_b_ratio = g_mean / (b_mean + 1e-6)

    # Color differences
    rg_diff = r_mean - g_mean
    rb_diff = r_mean - b_mean
    gb_diff = g_mean - b_mean

    # Additional HSV features
    hsv_std = [h_std, s_std, v_std]
    hsv_mean = [h_mean, s_mean, v_mean]

    # Additional LAB features
    lab_std = [l_std, a_std, b_std_lab]
    lab_mean = [l_mean, a_mean, b_mean_lab]

    return (r_mean, g_mean, b_mean, r_std, g_std, b_std,
            l_mean, a_mean, b_mean_lab, l_std, a_std, b_std_lab,
            h_mean, s_mean, v_mean, h_std, s_std, v_std,
            r_g_ratio, r_b_ratio, g_b_ratio,
            rg_diff, rb_diff, gb_diff)


# Define texture feature extraction function (using Gray Level Co-occurrence Matrix)
def extract_glcm_features(image, distances=[1, 3, 5], angles=[0, np.pi/4, np.pi/2, 3*np.pi/4]):
    """Extract GLCM texture features."""
    gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Calculate GLCM for each distance and angle combination
    glcm_features = []
    for distance in distances:
        glcm = greycomatrix(gray_image, distances=[distance], angles=angles, levels=256, symmetric=True, normed=True)

        contrast = greycoprops(glcm, 'contrast').mean()
        dissimilarity = greycoprops(glcm, 'dissimilarity').mean()
        homogeneity = greycoprops(glcm, 'homogeneity').mean()
        energy = greycoprops(glcm, 'energy').mean()
        correlation = greycoprops(glcm, 'correlation').mean()
        asm = greycoprops(glcm, 'ASM').mean()

        glcm_features.extend([contrast, dissimilarity, homogeneity, energy, correlation, asm])

    return glcm_features


# Define LBP feature extraction function
def extract_lbp_features(image, radius=3, n_points=24):
    """Extract Local Binary Pattern features."""
    gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    lbp = local_binary_pattern(gray_image, n_points, radius, method='uniform')
    lbp_hist, _ = np.histogram(lbp, bins=np.arange(0, n_points + 3), range=(0, n_points + 2), density=True)
    return lbp_hist.tolist()


# Define Gabor filter feature extraction function
def extract_gabor_features(image):
    """Extract Gabor filter features."""
    gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    frequencies = [0.1, 0.3, 0.5]
    features = []
    for frequency in frequencies:
        filt_real, filt_imag = gabor(gray_image, frequency=frequency)
        features.append(filt_real.mean())
        features.append(filt_imag.mean())
        features.append(filt_real.std())
        features.append(filt_imag.std())
    return features


# Define shape feature extraction function
def extract_shape_features(image):
    """Extract shape features from tongue contour."""
    gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray_image, 100, 200)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    if len(contours) > 0:
        contour = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(contour)
        perimeter = cv2.arcLength(contour, True)

        # Avoid division by zero
        if perimeter == 0:
            compactness = 0
        else:
            compactness = (perimeter ** 2) / (4 * np.pi * area)

        # Bounding rectangle
        x, y, w, h = cv2.boundingRect(contour)
        aspect_ratio = float(w) / h

        # Extent
        rect_area = w * h
        extent = float(area) / rect_area if rect_area != 0 else 0

        # Solidity
        hull = cv2.convexHull(contour)
        hull_area = cv2.contourArea(hull)
        solidity = float(area) / hull_area if hull_area != 0 else 0

        return area, perimeter, compactness, aspect_ratio, extent, solidity
    else:
        return 0, 0, 0, 0, 0, 0


# Define entropy feature extraction function
def extract_entropy_feature(image):
    """Extract entropy feature."""
    gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    entropy = shannon_entropy(gray_image)
    return entropy


# Process images and extract features
def process_images(image_dir, output_csv):
    """Process all images in directory and extract comprehensive features."""
    data = []

    # Traverse all PNG images in directory
    for filename in os.listdir(image_dir):
        if filename.endswith('.png'):
            img_path = os.path.join(image_dir, filename)
            image = cv2.imread(img_path)

            if image is None:
                print(f"Cannot read image {filename}")
                continue

            # Extract color features
            color_features = extract_color_features(image)

            # Extract GLCM texture features
            glcm_features = extract_glcm_features(image)

            # Extract LBP texture features
            lbp_features = extract_lbp_features(image)

            # Extract Gabor texture features
            gabor_features = extract_gabor_features(image)

            # Extract shape features
            shape_features = extract_shape_features(image)

            # Extract entropy feature
            entropy_feature = extract_entropy_feature(image)

            # Combine all features into a list
            all_features = list(color_features) + glcm_features + lbp_features + gabor_features + list(
                shape_features) + [entropy_feature]

            # Add filename and features to data list
            data.append([filename] + all_features)

    # Build column names
    color_columns = ['r_mean', 'g_mean', 'b_mean', 'r_std', 'g_std', 'b_std',
                     'l_mean', 'a_mean', 'b_mean_lab', 'l_std', 'a_std', 'b_std_lab',
                     'h_mean', 's_mean', 'v_mean', 'h_std', 's_std', 'v_std',
                     'r_g_ratio', 'r_b_ratio', 'g_b_ratio',
                     'rg_diff', 'rb_diff', 'gb_diff']

    # GLCM features for multiple distances and angles
    glcm_columns = []
    distances = [1, 3, 5]
    glcm_props = ['contrast', 'dissimilarity', 'homogeneity', 'energy', 'correlation', 'asm']
    for distance in distances:
        for prop in glcm_props:
            glcm_columns.append(f'glcm_{prop}_dist{distance}')

    lbp_columns = [f'lbp_{i}' for i in range(26)]  # LBP histogram has 26 features

    gabor_columns = ['gabor_real_mean_0.1', 'gabor_imag_mean_0.1', 'gabor_real_std_0.1', 'gabor_imag_std_0.1',
                     'gabor_real_mean_0.3', 'gabor_imag_mean_0.3', 'gabor_real_std_0.3', 'gabor_imag_std_0.3',
                     'gabor_real_mean_0.5', 'gabor_imag_mean_0.5', 'gabor_real_std_0.5', 'gabor_imag_std_0.5']

    shape_columns = ['area', 'perimeter', 'compactness', 'aspect_ratio', 'extent', 'solidity']

    entropy_column = ['entropy']

    # All column names
    columns = ['filename'] + color_columns + glcm_columns + lbp_columns + gabor_columns + shape_columns + entropy_column

    # Save to CSV file
    df = pd.DataFrame(data, columns=columns)
    df.to_csv(output_csv, index=False)
    print(f"Features saved to {output_csv}")


# Main function
if __name__ == '__main__':
    image_directory = '/graduate/tongue506/data2'  # Replace with your image directory path
    output_csv_file = 'tongue_features.csv'  # Output file path
    process_images(image_directory, output_csv_file)
