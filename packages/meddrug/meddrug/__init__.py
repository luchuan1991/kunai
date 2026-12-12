"""meddrug — 药物 AI 工具包。

模块：
- fingerprint: 分子指纹与相似性
- qsar: QSAR 构效关系建模
- network_pharmacology: 网络药理学
- drug_repurpose: 药物重定位
- herb_compat: 中西药配伍互斥
"""

from .fingerprint import (
    morgan_fingerprint,
    maccs_fingerprint,
    tanimoto,
    tanimoto_matrix,
)
from .herb_compat import check_incompatibility, EIGHTEEN_INCOMPATIBILITIES, NINETEEN_FEARS

__all__ = [
    "morgan_fingerprint",
    "maccs_fingerprint",
    "tanimoto",
    "tanimoto_matrix",
    "check_incompatibility",
    "EIGHTEEN_INCOMPATIBILITIES",
    "NINETEEN_FEARS",
]
