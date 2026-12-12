import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter


def fit_and_plot(df: pd.DataFrame, duration: str = "survival_time",
                 event: str = "event", group: str = None,
                 figsize: tuple = (10, 6), filename: str = None) -> plt.Figure:
    """
    Fit Kaplan-Meier estimator and create survival curve plot.

    Parameters:
    - df: DataFrame with clinical data
    - duration: Name of the duration column
    - event: Name of the event column
    - group: Name of the grouping column for stratified analysis (optional)
    - figsize: Figure size tuple
    - filename: Filename to save the plot (optional)

    Returns:
    - Matplotlib figure object
    """
    # Check if required columns exist
    missing_cols = []
    if duration not in df.columns:
        missing_cols.append(duration)
    if event not in df.columns:
        missing_cols.append(event)
    if group and group not in df.columns:
        missing_cols.append(group)

    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")

    # Remove rows with missing duration or event
    df_clean = df.dropna(subset=[duration, event])

    if group:
        # Stratified analysis by group
        groups = sorted(df_clean[group].unique())

        fig, ax = plt.subplots(figsize=figsize)
        kmf = KaplanMeierFitter()

        for g in groups:
            mask = df_clean[group] == g
            T = df_clean.loc[mask, duration]
            E = df_clean.loc[mask, event]

            kmf.fit(T, E, label=f'Group {g}')
            kmf.plot_survival_function(ax=ax)
    else:
        # Single group analysis
        fig, ax = plt.subplots(figsize=figsize)
        kmf = KaplanMeierFitter()

        T = df_clean[duration]
        E = df_clean[event]

        kmf.fit(T, E, label='Overall')
        kmf.plot_survival_function(ax=ax)

    ax.set_xlabel('Time')
    ax.set_ylabel('Survival Probability')
    ax.set_title('Kaplan-Meier Survival Curve')
    ax.grid(True, alpha=0.3)
    ax.legend()

    plt.tight_layout()

    if filename:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(filename), exist_ok=True) if os.path.dirname(filename) else None
        plt.savefig(filename, dpi=300, bbox_inches='tight')
        print(f"Kaplan-Meier plot saved to {filename}")

    return fig

def median_survival(df: pd.DataFrame, duration: str = "survival_time",
                   event: str = "event", group: str = None) -> pd.DataFrame:
    """
    Calculate median survival time with confidence intervals.

    Parameters:
    - df: DataFrame with clinical data
    - duration: Name of the duration column
    - event: Name of the event column
    - group: Name of the grouping column for stratified analysis (optional)

    Returns:
    - DataFrame with median survival times
    """
    # Check if required columns exist
    missing_cols = []
    if duration not in df.columns:
        missing_cols.append(duration)
    if event not in df.columns:
        missing_cols.append(event)
    if group and group not in df.columns:
        missing_cols.append(group)

    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")

    # Remove rows with missing duration or event
    df_clean = df.dropna(subset=[duration, event])

    kmf = KaplanMeierFitter()

    if group:
        # Stratified analysis
        groups = sorted(df_clean[group].unique())
        results = []

        for g in groups:
            mask = df_clean[group] == g
            T = df_clean.loc[mask, duration]
            E = df_clean.loc[mask, event]

            kmf.fit(T, E)
            median = kmf.median_survival_time_

            # Get confidence interval
            ci_lower, ci_upper = kmf.confidence_interval_survival_function_.iloc[:, 0].quantile([0.025, 0.975])

            results.append({
                'group': g,
                'median_survival': median,
                'ci_lower': ci_lower,
                'ci_upper': ci_upper
            })
    else:
        # Overall analysis
        T = df_clean[duration]
        E = df_clean[event]

        kmf.fit(T, E)
        median = kmf.median_survival_time_

        # Get confidence interval
        if not kmf.confidence_interval_survival_function_.empty:
            ci_lower, ci_upper = kmf.confidence_interval_survival_function_.iloc[:, 0].quantile([0.025, 0.975])
        else:
            ci_lower, ci_upper = np.nan, np.nan

        results = [{
            'group': 'Overall',
            'median_survival': median,
            'ci_lower': ci_lower,
            'ci_upper': ci_upper
        }]

    return pd.DataFrame(results)

def survival_at_time(df: pd.DataFrame, times: list, duration: str = "survival_time",
                    event: str = "event", group: str = None) -> pd.DataFrame:
    """
    Calculate survival probability at specific time points.

    Parameters:
    - df: DataFrame with clinical data
    - times: List of time points to calculate survival probability for
    - duration: Name of the duration column
    - event: Name of the event column
    - group: Name of the grouping column for stratified analysis (optional)

    Returns:
    - DataFrame with survival probabilities at specified times
    """
    # Check if required columns exist
    missing_cols = []
    if duration not in df.columns:
        missing_cols.append(duration)
    if event not in df.columns:
        missing_cols.append(event)
    if group and group not in df.columns:
        missing_cols.append(group)

    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")

    # Remove rows with missing duration or event
    df_clean = df.dropna(subset=[duration, event])

    kmf = KaplanMeierFitter()

    if group:
        # Stratified analysis
        groups = sorted(df_clean[group].unique())
        results = []

        for g in groups:
            mask = df_clean[group] == g
            T = df_clean.loc[mask, duration]
            E = df_clean.loc[mask, event]

            kmf.fit(T, E)

            for t in times:
                surv_prob = kmf.survival_function_at_times(t).squeeze() if t in kmf.survival_function_.index else np.nan
                if np.isnan(surv_prob):
                    # If exact time not available, use closest time point
                    closest_time = kmf.survival_function_.index[np.argmin(np.abs(kmf.survival_function_.index - t))]
                    surv_prob = kmf.survival_function_.loc[closest_time].squeeze()

                results.append({
                    'group': g,
                    'time': t,
                    'survival_probability': surv_prob
                })
    else:
        # Overall analysis
        T = df_clean[duration]
        E = df_clean[event]

        kmf.fit(T, E)

        for t in times:
            surv_prob = kmf.survival_function_at_times(t).squeeze() if t in kmf.survival_function_.index else np.nan
            if np.isnan(surv_prob):
                # If exact time not available, use closest time point
                closest_time = kmf.survival_function_.index[np.argmin(np.abs(kmf.survival_function_.index - t))]
                surv_prob = kmf.survival_function_.loc[closest_time].squeeze()

            results.append({
                'group': 'Overall',
                'time': t,
                'survival_probability': surv_prob
            })

    return pd.DataFrame(results)
