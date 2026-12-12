"""
Pure statistical implementation of nomogram generation using statsmodels
without external ML dependencies.
"""
import warnings
from typing import Dict, List, Optional

import matplotlib.pyplot as plt
import numpy as np


def create_cox_nomogram(cph_model, feature_names: List[str], title: str = "Cox Regression Nomogram"):
    """
    Create a nomogram from a fitted Cox regression model.
    Requires model coefficients and feature names.
    """
    # Get coefficients from the model (assumes it's a statsmodels or lifelines Cox model)
    if hasattr(cph_model, 'params'):  # Statsmodels CoxPH
        coefficients = cph_model.params
        hazard_ratios = np.exp(coefficients)
        p_values = cph_model.pvalues
    elif hasattr(cph_model, 'summary'):  # Lifelines CoxPHFitter
        coefficients = cph_model.summary['coef']
        hazard_ratios = cph_model.summary['exp(coef)']
        p_values = cph_model.summary['p']
    else:
        raise ValueError("Model must have params/coef attribute")

    # Calculate point allocation based on coefficient magnitude
    # Points are scaled so that max coefficient gets 100 points
    max_coef_abs = max(abs(coefficients))
    scaling_factor = 100 / max_coef_abs

    point_scale = {}
    for feature in feature_names:
        if feature in coefficients.index:
            coef = coefficients[feature]
            points = int(round(coef * scaling_factor))
            point_scale[feature] = {
                'coefficient': coef,
                'hazard_ratio': hazard_ratios[feature],
                'points': abs(points),
                'direction': 'positive' if coef > 0 else 'negative',
                'p_value': p_values[feature]
            }

    return point_scale


def calculate_total_points(point_scale: Dict, patient_data: Dict) -> float:
    """
    Calculate total points for a patient based on nomogram scale.
    patient_data should contain feature values for each feature in point_scale.
    """
    total_points = 0.0
    contributing_factors = {}

    for feature, info in point_scale.items():
        if feature in patient_data:
            value = patient_data[feature]
            # For continuous variables, scale the contribution by the value
            # For binary variables, the points are added if value is True/1
            if isinstance(value, (int, float)):
                # Scale the points based on the value
                scaled_points = info['points'] * value if info['direction'] == 'positive' else -info['points'] * value
            elif isinstance(value, (bool, str)):
                # For binary variables, apply points if present/enabled
                scaled_points = info['points'] if bool(value) else 0
                scaled_points = scaled_points if info['direction'] == 'positive' else -scaled_points
            else:
                scaled_points = info['points'] if value else 0
                scaled_points = scaled_points if info['direction'] == 'positive' else -scaled_points

            total_points += scaled_points
            contributing_factors[feature] = {
                'value': value,
                'points': scaled_points
            }

    return total_points, contributing_factors


def plot_nomogram(nomogram_data: Dict, figsize: tuple = (12, 8)):
    """
    Create a visual nomogram plot using matplotlib.
    """
    features = list(nomogram_data.keys())
    points = [nomogram_data[f]['points'] for f in features]
    hr = [nomogram_data[f]['hazard_ratio'] for f in features]
    pvals = [nomogram_data[f]['p_value'] for f in features]

    fig, ax = plt.subplots(figsize=figsize)

    y_pos = np.arange(len(features))

    # Create horizontal bars showing points for each factor
    bars = ax.barh(y_pos, points, align='center', color='lightblue', edgecolor='black')

    ax.set_yticks(y_pos)
    ax.set_yticklabels(features)
    ax.invert_yaxis()  # labels read top-to-bottom
    ax.set_xlabel('Points')
    ax.set_title('Nomogram for Cox Regression Model')

    # Add point values to bars
    for i, bar in enumerate(bars):
        width = bar.get_width()
        ax.text(width, bar.get_y() + bar.get_height()/2., f'{width:.1f}',
                ha='left', va='center', fontweight='bold')

    # Add HR information as secondary axis
    ax2 = ax.twiny()
    ax2.set_xlim(ax.get_xlim())
    ax2.set_xlabel('Hazard Ratio (log scale)')
    ax2.set_xscale('log')

    plt.tight_layout()
    return fig


def create_survival_probability_calculator(nomogram_data: Dict, baseline_survival_times: np.ndarray,
                                         baseline_survival_probs: np.ndarray):
    """
    Create a calculator that estimates survival probability based on nomogram score.
    Uses the relationship between linear predictor and survival probability.
    """
    def calculate_survival_probability(total_points: float) -> Dict[float, float]:
        """
        Estimate survival probability at various time points based on total nomogram points.
        This is a simplified approach - in practice, this requires the baseline hazard function.
        """
        # This is a simplified implementation
        # In practice, you'd need to use the model's baseline hazard function
        # along with the linear predictor to get survival probabilities

        # As a placeholder, we return baseline survival adjusted by risk score
        risk_multiplier = total_points / 100  # normalize the risk score
        probabilities = {}

        for t_idx, time_point in enumerate(baseline_survival_times):
            if t_idx < len(baseline_survival_probs):
                baseline_prob = baseline_survival_probs[t_idx]
                # Adjust survival probability based on risk score
                # Higher risk scores decrease survival probability
                adjusted_prob = baseline_prob * np.exp(-risk_multiplier)
                probabilities[time_point] = max(0, min(1, adjusted_prob))  # Keep in [0,1]

        return probabilities

    return calculate_survival_probability


# Example usage functions for compatibility with the original interface
def plot(input_data, model_result, title: str = "Nomogram Visualization",
         save_path: Optional[str] = None):
    """
    Compatibility function for plotting nomogram.
    """
    # Try to extract feature names and model coefficients
    if hasattr(model_result, 'summary'):
        # Assume this is a lifelines CoxPHFitter object
        feature_names = model_result.summary.index.tolist()
        nomogram_data = create_cox_nomogram(model_result, feature_names, title)
    else:
        # Handle other formats
        warnings.warn("Model format not recognized, using input_data features")
        feature_names = input_data.columns.tolist()
        # This is a simplified approach without actual model
        nomogram_data = {}
        for f in feature_names:
            nomogram_data[f] = {'points': 10, 'hazard_ratio': 1.0, 'p_value': 0.05}

    fig = plot_nomogram(nomogram_data)
    if save_path:
        fig.savefig(save_path)
    return fig