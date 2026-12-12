"""kunai 主仓功能清点与迁移对照：把 17 个包 / 40 方案 / 90 技能 / 56 条路由映射到 kunai_std。

用途
----
回答一个必须回答的问题：**"kunai 的东西到底迁完了没有？"**
本模块扫真实目录（不写死数字），逐项给出处置，并生成
``docs/PARITY_KUNAI.md``——数字随仓库变化自动更新，不会变成过期宣传稿。

处置口径
--------
* **已迁移**：本库有等价实现，可直接替代
* **等价替代**：用其他能力线组合实现
* **部分迁移**：核心可用，缺口写明
* **不迁移**：属部署/商业/外部资源，不是算法能力
"""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

import pandas as pd

from .core.config import load

#: 包 → (处置, kunai_std 入口, 说明)
PACKAGE_MAP: dict[str, tuple[str, str, str]] = {
    "medstat": ("已迁移", "stats（11 项）+ longitudinal",
                "18 个子项目中的核心统计方法；重复测量另见 longitudinal"),
    "medml": ("已迁移", "ml（划分/编码/筛选/训练/评价/解释）",
              "sklearn/xgb/lgbm 可选；默认 logit_np 零依赖"),
    "meddl": ("部分迁移", "dl（分类训练/推理/特征/GradCAM）+ dl.pnp + dl.segmentation",
              "分割流水线已补（2D U-Net+Dice/HD95+批量勾画，需 torch）；"
              "仍缺 backbone 全库、检测专用流水线与分布式训练"),
    "medllm": ("部分迁移", "llm + agent",
               "RAG/技能加载/提示模板/JSON 智能体；缺微调与语义熵的完整实现"),
    "medkg": ("等价替代", "kg（建图/查询/GraphRAG）",
              "纯 dict 图 + Cypher 导出；未接 Neo4j 驱动"),
    "medcausal": ("部分迁移", "causal（E-value/IV/IPTW/DiD/中介）",
                  "缺孟德尔随机化、CCW、剂量反应等高级方法"),
    "meduncertainty": ("已迁移", "uncertainty（ECE/温度/保形/选择性预测）",
                       "EDL 需模型 logits，暂未提供训练接口"),
    "medbio": ("部分迁移", "omics（DEG/WGCNA/签名/ssGSEA/ORA/GSEA）",
               "富集分析已补（内置 KEGG/GO/Reactome/Hallmark，离线可用）；"
               "仍缺 ceRNA 全链与单细胞流程"),
    "meddrug": ("部分迁移", "drug（指纹/QSAR/网络药理/配伍）",
                "指纹为 SMILES 子结构哈希，非 ECFP4；无分子生成"),
    "medspectra": ("已迁移", "spectra（SG/SNV/MSC/PLSR/CIELAB）",
                   "缺 MIR 光谱库与自动寻峰"),
    "medtools": ("部分迁移", "radiomics.datasets + radiomics.tools",
                 "NIfTI/DICOM/图片读写、脱敏、可视化；缺批量转换 CLI 的格式全集"),
    "medradiomics": ("部分迁移", "radiomics（step0–6 + 工具箱）",
                     "主链路已迁；缺 WSI 病理、数字孪生、报告 NER 训练"),
    "medlongitudinal": ("已迁移", "longitudinal（LMM/GEE/轨迹/ITS）",
                        "缺联合模型（joint model）与多状态模型"),
    "medreport": ("部分迁移", "radiomics.report（MD/HTML/Word）",
                  "模板化报告；缺期刊级排版与图表自动编号"),
    "medtcm": ("部分迁移", "tcm（舌象/脉波/证候/体质）",
               "可测量量已定义；缺舌体分割模型与脉象仪对接"),
    "fig4sci": ("部分迁移", "viz（拼图/桑基/瀑布/网络/热图/雨云/KM 风险表）",
                "出版图表已补：多面板拼图 + 600dpi TIFF 导出 + 六类缺图；"
                "仍缺 3D 渲染与交互式图表"),
}


#: 能力线 → 吸收的包（显式，避免用子串匹配造成误判）
LINE_PACKAGES: dict[str, list[str]] = {
    "stats": ["medstat"],
    "ml": ["medml"],
    "dl": ["meddl"],
    "llm": ["medllm"],
    "kg": ["medkg"],
    "agent": ["medllm"],
    "radiomics": ["medradiomics", "medtools"],
    "causal": ["medcausal"],
    "uncertainty": ["meduncertainty"],
    "longitudinal": ["medlongitudinal", "medstat"],
    "omics": ["medbio"],
    "spectra": ["medspectra"],
    "drug": ["meddrug"],
    "tcm": ["medtcm"],
    "viz": ["fig4sci", "medreport"],
}


#: 方案关键词 → 依赖的能力线
SOLUTION_RULES: list[tuple[tuple[str, ...], str]] = [
    (("survival", "生存"), "stats.survival_analysis + radiomics.run_pipeline"),
    (("classification", "分类", "multiclass", "多分类"), "ml.train_classifier / ml.train_multiclass"),
    (("habitat", "生境"), "radiomics.roi.habitat_partition"),
    (("pathology", "病理", "弱监督"), "dl + omics（部分，WSI 未迁）"),
    (("multimodal", "多模态", "fusion", "融合"), "radiomics.table（特征级融合）+ dl.extract_features"),
    (("segmentation", "勾画", "自动"), "dl（分割需外部模型）"),
    (("text", "文本", "报告"), "llm.rag"),
    (("structured", "结构化"), "ml + stats"),
    (("cluster", "聚类"), "ml + stats"),
    (("omics", "组学"), "omics"),
]


def _repo_root() -> Path:
    env = os.getenv("KUNAI_HOME", "").strip()
    if env and Path(env).is_dir():
        return Path(env)
    return load().home


def scan(root: str | Path | None = None) -> dict:
    """扫描主仓目录，返回计数与明细（缺目录时给 0，不报错）。"""
    root = Path(root) if root else _repo_root()
    out: dict = {"root": str(root), "exists": root.is_dir(), "packages": [], "solutions": [],
                 "skills": [], "webapp_routes": 0}
    pkg_dir = root / "packages"
    if pkg_dir.is_dir():
        for d in sorted(pkg_dir.iterdir()):
            if not d.is_dir() or d.name.startswith("__"):
                continue
            py = list(d.rglob("*.py"))
            out["packages"].append({"name": d.name, "files": len(py),
                                    "lines": sum(len(p.read_text(encoding="utf-8", errors="ignore")
                                                     .splitlines()) for p in py[:400])})
    sol_dir = root / "solutions"
    if sol_dir.is_dir():
        out["solutions"] = sorted(d.name for d in sol_dir.iterdir() if d.is_dir())
    sk_dir = root / "skills"
    if sk_dir.is_dir():
        out["skills"] = sorted(d.name for d in sk_dir.iterdir()
                               if d.is_dir() and (d / "SKILL.md").is_file())
    api = root / "webapp" / "app" / "api"
    if api.is_dir():
        out["webapp_routes"] = sum(p.read_text(encoding="utf-8", errors="ignore").count("@router.")
                                   for p in api.rglob("*.py"))
    return out


def package_table(info: dict | None = None) -> pd.DataFrame:
    """包级对照表。"""
    info = info or scan()
    rows = []
    for pkg in info["packages"]:
        disp, entry, note = PACKAGE_MAP.get(
            pkg["name"], ("未映射", "-", "未在对照表中登记，需人工确认"))
        rows.append({"包": pkg["name"], "文件": pkg["files"], "行数": pkg["lines"],
                     "处置": disp, "kunai_std 入口": entry, "说明": note})
    return pd.DataFrame(rows).sort_values(["处置", "包"]).reset_index(drop=True)


def solution_table(info: dict | None = None) -> pd.DataFrame:
    """方案级对照：按关键词推断依赖的能力线。"""
    info = info or scan()
    rows = []
    for name in info["solutions"]:
        low = name.lower()
        line = next((entry for keys, entry in SOLUTION_RULES if any(k in low for k in keys)),
                    "stats + ml（通用组合）")
        rows.append({"方案": name, "复现方式": line, "处置": "等价替代"})
    return pd.DataFrame(rows)


def coverage(info: dict | None = None) -> dict:
    info = info or scan()
    tbl = package_table(info)
    cnt = Counter(tbl["处置"])
    total_pkgs = len(tbl)
    usable = cnt.get("已迁移", 0) + cnt.get("等价替代", 0)
    return {
        "root": info["root"],
        "packages": total_pkgs,
        "disposition": dict(cnt),
        "usable_ratio": round(usable / total_pkgs, 3) if total_pkgs else 0.0,
        "solutions": len(info["solutions"]),
        "skills": len(info["skills"]),
        "webapp_routes": info["webapp_routes"],
    }


def write_markdown(path: str | Path | None = None, root: str | Path | None = None) -> Path:
    """生成对照表 Markdown。"""
    info = scan(root)
    cov = coverage(info)
    out = Path(path) if path else Path(__file__).parent / "docs" / "PARITY_KUNAI.md"
    out.parent.mkdir(parents=True, exist_ok=True)

    from .core.registry import LINES, by_line

    lines = [
        "# kunai 主仓 → kunai_std 迁移对照",
        "",
        f"扫描目录：`{cov['root']}`",
        "",
        "## 总览",
        "",
        f"| 资产 | 数量 | 处置 |",
        f"|---|---:|---|",
        f"| Python 包 | {cov['packages']} | 已迁移 {cov['disposition'].get('已迁移', 0)}、"
        f"等价替代 {cov['disposition'].get('等价替代', 0)}、部分迁移 {cov['disposition'].get('部分迁移', 0)} |",
        f"| 论文方案 | {cov['solutions']} | 不逐个复制，由 {len(LINES)} 条能力线组合复现 |",
        f"| 科研技能 | {cov['skills']} | 直接可用（`agent.skills` 按 SKILL.md 加载） |",
        f"| 门户路由 | {cov['webapp_routes']} | 部分承担（脚本/产物/报告），鉴权与审计属部署层 |",
        "",
        f"**包级可直接替代比例：{cov['usable_ratio']:.0%}**（已迁移 + 等价替代）。"
        "其余为部分迁移，缺口逐条写在表内。",
        "",
        f"## 能力线覆盖（{len(LINES)} 条）",
        "",
        "| 能力线 | 吸收的包 | 本机验证 | 说明 |",
        "|---|---|---|---|",
    ]
    for key, cn in LINES.items():
        caps = by_line(key)
        ready = sum(1 for c in caps if c.available()[0])
        absorbed = LINE_PACKAGES.get(key, [])
        lines.append(f"| {cn} | {', '.join(absorbed) if absorbed else '-'} | "
                     f"{ready}/{len(caps)} 项就绪 | 见 `kunai-std list` |")
    lines += [
        "",
        "> 「就绪」指依赖已满足、可调用；深度学习需 torch，大模型需内网推理服务。",
        "",
        "## 包级对照",
        "",
    ]
    tbl = package_table(info)
    lines += ["| 包 | 文件 | 行数 | 处置 | kunai_std 入口 | 说明 |", "|---|---:|---:|---|---|---|"]
    for _, r in tbl.iterrows():
        lines.append(f"| `{r['包']}` | {r['文件']} | {r['行数']} | {r['处置']} | "
                     f"`{r['kunai_std 入口']}` | {r['说明']} |")

    lines += ["", "## 方案（论文流水线）", ""]
    stbl = solution_table(info)
    if stbl.empty:
        lines.append("_未找到 solutions 目录_")
    else:
        lines += ["| 方案 | 复现方式 |", "|---|---|"]
        for _, r in stbl.iterrows():
            lines.append(f"| `{r['方案']}` | {r['复现方式']} |")

    lines += ["", "## 技能与门户", "",
              f"- 技能：{cov['skills']} 个目录含 `SKILL.md`，`kunai-std agent skills` 可直接列出；"
              "技能正文由 `agent.get_skill()` 读取，不执行其中任何代码。",
              f"- 门户：{cov['webapp_routes']} 条路由中，脚本执行/任务/产物浏览/报告可由 `Result` 与 CLI 承担；"
              "临床控制平面（API Key、RBAC、SHA-256 审计）保留在部署层，不进本库。",
              "", "## 结论", "",
              "1. **算法能力**已按 14 条能力线归一，统计/机器学习/影像组学/纵向/因果/不确定性/组学/"
              "光谱/药物/中医均可本地运行（核心零重依赖）。",
              "2. **深度学习与大模型**依赖 torch / 推理服务，代码就绪但需在目标机器验证。",
              "3. **不迁移**的部分是病理 WSI、数字孪生、分子生成、商业授权与安装链——"
              "它们需要外部资源或运行环境，不属于「把代码标准化」能解决的范围。",
              ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def summary_text(root: str | Path | None = None) -> str:
    cov = coverage(scan(root))
    return (f"包 {cov['packages']} 个（可直接替代 {cov['usable_ratio']:.0%}）、"
            f"方案 {cov['solutions']} 个、技能 {cov['skills']} 个、路由 {cov['webapp_routes']} 条")
