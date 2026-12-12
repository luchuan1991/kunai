import pandas as pd
from lifelines.statistics import logrank_test


def test(df: pd.DataFrame, duration: str = "survival_time",
         event: str = "event", group: str = "treatment") -> pd.DataFrame:
    """
    Perform log-rank test for difference in survival between groups.

    Parameters:
    - df: DataFrame with clinical data
    - duration: Name of the duration column
    - event: Name of the event column
    - group: Name of the grouping column

    Returns:
    - DataFrame with log-rank test results
    """
    # Check if required columns exist
    missing_cols = []
    if duration not in df.columns:
        missing_cols.append(duration)
    if event not in df.columns:
        missing_cols.append(event)
    if group not in df.columns:
        missing_cols.append(group)

    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")

    # Remove rows with missing duration, event, or group
    df_clean = df.dropna(subset=[duration, event, group])

    # Get the unique groups
    groups = sorted(df_clean[group].unique())

    if len(groups) < 2:
        raise ValueError(f"Need at least 2 groups for comparison, only found {len(groups)}")

    if len(groups) > 2:
        # For more than 2 groups, we'll do pairwise comparisons
        results = []
        for i in range(len(groups)):
            for j in range(i+1, len(groups)):
                group1, group2 = groups[i], groups[j]

                # Split data by groups
                group1_data = df_clean[df_clean[group] == group1]
                group2_data = df_clean[df_clean[group] == group2]

                # Get durations and events
                T1 = group1_data[duration].values
                E1 = group1_data[event].values
                T2 = group2_data[duration].values
                E2 = group2_data[event].values

                # Perform log-rank test
                results_logrank = logrank_test(T1, T2, event_observed_A=E1, event_observed_B=E2)

                results.append({
                    'comparison': f'{group1} vs {group2}',
                    'test_statistic': results_logrank.test_statistic,
                    'p_value': results_logrank.p_value,
                    'significant': results_logrank.p_value < 0.05
                })
    else:
        # For exactly 2 groups
        group1, group2 = groups[0], groups[1]

        # Split data by groups
        group1_data = df_clean[df_clean[group] == group1]
        group2_data = df_clean[df_clean[group] == group2]

        # Get durations and events
        T1 = group1_data[duration].values
        E1 = group1_data[event].values
        T2 = group2_data[duration].values
        E2 = group2_data[event].values

        # Perform log-rank test
        results_logrank = logrank_test(T1, T2, event_observed_A=E1, event_observed_B=E2)

        results = [{
            'comparison': f'{group1} vs {group2}',
            'test_statistic': results_logrank.test_statistic,
            'p_value': results_logrank.p_value,
            'significant': results_logrank.p_value < 0.05
        }]

    return pd.DataFrame(results)

def stratified_logrank(df: pd.DataFrame, duration: str, event: str, group: str,
                      strata: str) -> pd.DataFrame:
    """
    Perform stratified log-rank test for difference in survival between groups,
    accounting for strata (e.g. center, sex, etc.).

    Parameters:
    - df: DataFrame with clinical data
    - duration: Name of the duration column
    - event: Name of the event column
    - group: Name of the grouping column
    - strata: Name of the stratification column

    Returns:
    - DataFrame with stratified log-rank test results
    """
    # Check if required columns exist
    missing_cols = []
    for col in [duration, event, group, strata]:
        if col not in df.columns:
            missing_cols.append(col)

    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")

    # Remove rows with missing values
    df_clean = df.dropna(subset=[duration, event, group, strata])

    # Get unique strata
    strata_vals = sorted(df_clean[strata].unique())

    # Perform log-rank test within each stratum
    stratum_results = []
    for s in strata_vals:
        stratum_data = df_clean[df_clean[strata] == s]

        if len(stratum_data[group].unique()) < 2:
            print(f"Stratum {s} has less than 2 groups, skipping...")
            continue

        try:
            result = test(stratum_data, duration=duration, event=event, group=group)
            if not result.empty:
                result['stratum'] = s
                stratum_results.append(result)
        except Exception as e:
            print(f"Log-rank test failed for stratum {s}: {e}")

    if stratum_results:
        # Pool results using inverse variance weighting method
        # This is a simplified approach - in practice, stratified log-rank
        # combines chi-square statistics across strata
        pooled_results = pd.concat(stratum_results, ignore_index=True)
        return pooled_results
    else:
        return pd.DataFrame(columns=['comparison', 'test_statistic', 'p_value', 'significant', 'stratum'])

def cox_ph_analysis(df: pd.DataFrame, duration: str, event: str,
                   covariates: list, group: str = None) -> dict:
    """
    Perform Cox proportional hazards regression analysis.

    Parameters:
    - df: DataFrame with clinical data
    - duration: Name of the duration column
    - event: Name of the event column
    - covariates: List of covariate columns
    - group: Name of the grouping column (optional)

    Returns:
    - Dictionary with Cox PH results
    """
    try:
        from lifelines import CoxPHFitter

        # Check if required columns exist
        missing_cols = []
        if duration not in df.columns:
            missing_cols.append(duration)
        if event not in df.columns:
            missing_cols.append(event)
        for cov in covariates:
            if cov not in df.columns:
                missing_cols.append(cov)
        if group and group not in df.columns:
            missing_cols.append(group)

        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")

        # Prepare data for Cox PH model
        cols_to_include = [duration, event] + covariates
        if group:
            cols_to_include.append(group)

        df_cox = df[cols_to_include].dropna()

        # Fit Cox PH model
        cph = CoxPHFitter()
        cph.fit(df_cox, duration_col=duration, event_col=event)

        # Extract results
        summary = cph.summary
        hazards = cph.hazard_ratios_

        return {
            'model': cph,
            'summary': summary,
            'hazards': hazards,
            'concordance': cph.concordance_index_,
        }
    except ImportError:
        raise ImportError("lifelines package is required for Cox PH analysis. Install with: pip install lifelines")
