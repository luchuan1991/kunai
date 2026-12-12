"""T05：向后兼容回归测试（ARCH §3.3 的 8 条硬约束）。"""

from __future__ import annotations

import os
import subprocess
import sys
import warnings

import numpy as np
import pytest


def test_old_eight_exports_importable():
    from medcausal import (  # noqa: F401
        dml_estimate,
        evalue,
        ipw_estimate,
        mediation_analysis,
        mr_egger,
        mr_ivw,
        propensity_score,
        smd,
    )
    assert True


def test_propensity_score_front_params_unchanged():
    from medcausal import propensity_score

    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (200, 2))
    t = (rng.random(200) < 0.5).astype(float)
    ps = propensity_score(X, t)  # 旧调用 (X, treatment)
    assert ps.shape == (200,)


def test_ipw_estimate_returns_dict_and_clip_deprecated():
    from medcausal import ipw_estimate

    rng = np.random.default_rng(0)
    n = 300
    t = (rng.random(n) < 0.5).astype(float)
    ps = np.clip(rng.uniform(0.1, 0.9, n), 0.05, 0.95)
    y = rng.normal(0, 1, n)
    res = ipw_estimate(y, t, ps)  # 前 3 参不变
    assert isinstance(res, dict)
    assert "effect" in res and "ci_low" in res and "ci_high" in res
    with pytest.warns(FutureWarning):
        ipw_estimate(y, t, ps, clip=0.05)


def test_smd_unweighted_matches_legacy():
    from medcausal import smd

    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (400, 3))
    t = (rng.random(400) < 0.5).astype(float)
    got = smd(X, t)
    legacy = []
    for j in range(X.shape[1]):
        x1 = X[t == 1, j]
        x0 = X[t == 0, j]
        s = (np.mean(x1) - np.mean(x0)) / np.sqrt((np.var(x1) + np.var(x0)) / 2 + 1e-8)
        legacy.append(abs(s))
    assert np.allclose(got, legacy)


def test_dml_estimate_signature_and_return():
    from medcausal import dml_estimate

    rng = np.random.default_rng(0)
    n = 300
    X = rng.normal(0, 1, (n, 3))
    D = X[:, 0] + rng.normal(0, 0.5, n)
    y = 1.5 * D + X[:, 0] ** 2 + rng.normal(0, 0.5, n)
    res = dml_estimate(y, D, X)
    assert set(res.keys()) == {"effect", "se", "ci_low", "ci_high", "z", "p_value"}


def test_mediation_old_four_keys():
    from medcausal import mediation_analysis

    rng = np.random.default_rng(0)
    n = 500
    T = (rng.random(n) < 0.5).astype(float)
    M = 1.5 * T + rng.normal(0, 0.5, n)
    Y = 1.0 * T + 0.8 * M + rng.normal(0, 1, n)
    res = mediation_analysis(T, M, Y, n_bootstrap=50, random_state=42)
    for key in ["total_effect", "NDE", "NIE", "prop_mediated"]:
        assert key in res


def test_evalue_risk_ratio_alias_returns_float():
    from medcausal import evalue

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        ev = evalue(risk_ratio=1.5)
    assert isinstance(ev, float)


def test_mr_ivw_tuple_unpack():
    from medcausal import mr_ivw

    bg = np.array([0.3, 0.4, 0.5])
    sg = np.array([0.05, 0.05, 0.05])
    bx = np.array([0.2, 0.3, 0.4])
    sx = np.array([0.03, 0.03, 0.03])
    beta, se = mr_ivw(bg, sg, bx, sx)
    assert isinstance(beta, float) and isinstance(se, float)


def test_mr_egger_tuple_unpack():
    from medcausal import mr_egger

    bg = np.array([0.3, 0.4, 0.5])
    sg = np.array([0.05, 0.05, 0.05])
    bx = np.array([0.2, 0.3, 0.4])
    sx = np.array([0.03, 0.03, 0.03])
    slope, intercept = mr_egger(bg, sg, bx, sx)
    assert isinstance(slope, float) and isinstance(intercept, float)


def test_import_medcausal_no_new_deps():
    """import medcausal 不触发 pandas/statsmodels/econml/grf/rpy2 顶层加载。"""
    import medcausal

    root = os.path.dirname(os.path.dirname(os.path.abspath(medcausal.__file__)))
    env = dict(os.environ)
    env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
    code = (
        "import sys; import medcausal; "
        "bad = [m for m in ('econml','grf','rpy2','pandas','statsmodels') if m in sys.modules]; "
        "print(','.join(bad))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, encoding="utf-8", errors="replace", env=env)
    assert out.stdout.strip() == "", f"意外加载了重依赖：{out.stdout.strip()}"
