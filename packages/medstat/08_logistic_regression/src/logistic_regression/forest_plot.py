import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import Config


def plot(result_df: pd.DataFrame, title: str = "Forest Plot",
         figsize: tuple = Config.FIGURE_SIZE, save_path: str = None) -> plt.Figure:
    """
    Create a forest plot from logistic regression results.

    Parameters:
    - result_df: DataFrame with 'feature', 'OR', 'CI_lower', 'CI_upper' columns
    - title: Plot title
    - figsize: Figure size
    - save_path: Path to save the plot

    Returns:
    - Matplotlib figure object
    """
    if result_df.empty or 'feature' not in result_df.columns:
        print("No results to plot or invalid data")
        return None

    fig, ax = plt.subplots(figsize=figsize)

    # Extract values
    features = result_df['feature'].astype(str)
    or_values = result_df['OR']
    ci_lower = result_df['CI_lower']
    ci_upper = result_df['CI_upper']

    # Create y positions
    y_pos = np.arange(len(features))

    # Plot points and error bars
    ax.scatter(or_values, y_pos, s=100, alpha=0.7, color='blue', zorder=3)
    ax.errorbar(or_values, y_pos,
                xerr=[or_values - ci_lower, ci_upper - or_values],
                fmt='none', ecolor='black', capsize=5, alpha=0.7, zorder=2)

    # Add reference line at OR=1
    ax.axvline(x=1, color='red', linestyle='--', alpha=0.6,
               label='No effect (OR=1)', zorder=1)

    # Format the plot
    ax.set_yticks(y_pos)
    ax.set_yticklabels(features)
    ax.set_xlabel('Odds Ratio (95% CI)')
    ax.set_title(title)
    ax.grid(axis='x', alpha=0.3, zorder=1)
    ax.legend()

    plt.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=Config.DPI, bbox_inches='tight')

    return fig
