"""medcausal — 因果推断模块（0.2.0）。

覆盖：纵向 MSM+序贯 IPTW、倾向得分（PSM/IPTW/SMD/重叠诊断）、DML、
AIPW、因果中介、E-value、孟德尔随机化七件套、交错 DiD、CATE。

统一导出（旧 8 个导出不变 + 新增导出）。
"""

from medcausal.propensity import (
    check_overlap,
    ipw_estimate,
    ipw_weights,
    propensity_score,
    psm_match,
    smd,
)
from medcausal.dml import dml_estimate
from medcausal.mediation import mediation_analysis
from medcausal.evalue import evalue, evalue_from_ci, evalue_hr, evalue_smd, interpret
from medcausal.mr import (
    mr_cochran_q,
    mr_egger,
    mr_fstat,
    mr_ivw,
    mr_leave_one_out,
    mr_presso,
    mr_steiger,
    mr_weighted_median,
)
from medcausal.msm import (
    all_exposure_contrasts,
    check_balance,
    check_positivity,
    compute_iptw_weights,
    ess,
    exposure_contrast,
    exposure_histories,
    msm_iptw,
    weighted_msm,
)
from medcausal.aipw import aipw_estimate
from medcausal.did import (
    callaway_santanna,
    did_diagnostics,
    sun_abraham,
    twfe_did,
)
from medcausal.cate import cate_estimate

__version__ = "0.2.0"

__all__ = [
    # 旧 8 个导出（不变）
    "propensity_score",
    "ipw_estimate",
    "smd",
    "dml_estimate",
    "mediation_analysis",
    "evalue",
    "mr_ivw",
    "mr_egger",
    # propensity 新增
    "ipw_weights",
    "psm_match",
    "check_overlap",
    # evalue 新增
    "evalue_smd",
    "evalue_hr",
    "evalue_from_ci",
    "interpret",
    # mr 新增
    "mr_weighted_median",
    "mr_cochran_q",
    "mr_presso",
    "mr_leave_one_out",
    "mr_steiger",
    "mr_fstat",
    # msm（新）
    "exposure_histories",
    "compute_iptw_weights",
    "weighted_msm",
    "exposure_contrast",
    "all_exposure_contrasts",
    "check_positivity",
    "check_balance",
    "ess",
    "msm_iptw",
    # aipw / did / cate（新）
    "aipw_estimate",
    "twfe_did",
    "callaway_santanna",
    "sun_abraham",
    "did_diagnostics",
    "cate_estimate",
]
