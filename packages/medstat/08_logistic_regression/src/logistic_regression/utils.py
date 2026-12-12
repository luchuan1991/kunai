def fmt_pvalue(p: float) -> str:
    """Format p-value according to reporting standards."""
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"

def fmt_ci(lower: float, upper: float) -> str:
    """Format confidence interval."""
    return f"{lower:.3f}–{upper:.3f}"

def fmt_or(or_val: float, ci_lower: float, ci_upper: float) -> str:
    """Format odds ratio with confidence interval."""
    return f"{or_val:.3f} ({ci_lower:.3f}-{ci_upper:.3f})"
