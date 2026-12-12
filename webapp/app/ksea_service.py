"""KSEA 激酶底物富集（磷酸化蛋白质组）：底物库快照 + 打分。

为什么要放在后端
----------------
底物库是 PhosphoSitePlus(实验证据) + NetworKIN(预测) 的合并表，24 万行、压缩后 3.2 MB，
塞进前端既慢又难更新；打分本身是纯统计，放在后端便于复核，前端只负责排版出图。

口径（对齐 KSEAapp::KSEA.Scores，Casado et al. 2013 Sci Signal 6:rs6）
-------------------------------------------------------------------
    log2FC   = log2(|FC|)                        FC 为倍数变化，对照作分母
    mS       = 该激酶所有底物位点 log2FC 的均值
    m        = 该激酶匹配到的底物位点数
    μ, σ     = 全部输入位点 log2FC 的均值与样本标准差
    Enrich   = mS / |μ|
    z        = (mS − μ)·√m / σ
    p        = Φ(−|z|)                          单尾
    FDR      = Benjamini–Hochberg

与 KSEAapp 的两处差异（都不改变结论方向，只影响可读性）
  * 位点匹配用 (gene, site) 精确匹配；KSEAapp 同此。
  * 同一 (激酶, 底物基因, 位点, 来源) 出现多次时取 log2FC 均值后再计数，
    避免同一注释被 PSP 与 NetworKIN 双计数。

数据来源
--------
KSData 快照来自 KSEAapp 官方仓库 casecpb/KSEA 的
PSP&NetworKIN_Kinase_Substrate_Dataset_July2016.csv（PSP 9,757 条 + NetworKIN 230,992 条）。
PSP 版权归 Cell Signaling Technology，NetworKIN 归 EMBL，仅限学术使用。
"""

from __future__ import annotations

import csv
import gzip
import math
from pathlib import Path

SNAPSHOT = Path(__file__).resolve().parent / "data" / "ksea_ks_substrate.csv.gz"

MAX_ROWS = 20000          # 单次请求的输入行上限，防止误传整张表把服务拖死
_cache: dict = {"index": None, "mtime": 0.0, "stats": None}


# --------------------------------------------------------------------------- #
# 底物库
# --------------------------------------------------------------------------- #
def _load_index() -> tuple[dict, dict]:
    """读快照建索引：(底物基因, 位点) → [(激酶, 来源, NetworKIN 分数)]。

    24 万行建一次约 0.5 s，按 mtime 缓存，重建快照后不用重启服务。
    """
    if not SNAPSHOT.exists():
        raise FileNotFoundError(
            "KSEA 底物库快照不存在：" + str(SNAPSHOT)
            + "。可用 KSEAapp 的 PSP&NetworKIN_Kinase_Substrate_Dataset 重新生成。"
        )
    mt = SNAPSHOT.stat().st_mtime
    if _cache["index"] is not None and _cache["mtime"] == mt:
        return _cache["index"], _cache["stats"]

    index: dict[tuple[str, str], list] = {}
    n_psp = n_nk = 0
    kinases = set()
    with gzip.open(SNAPSHOT, "rt", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            gene = (row.get("SUB_GENE") or "").strip().upper()
            site = (row.get("SUB_MOD_RSD") or "").strip().upper()
            kin = (row.get("GENE") or "").strip()
            src = (row.get("Source") or "").strip()
            if not (gene and site and kin):
                continue
            raw = (row.get("networkin_score") or "").strip().lower()
            try:
                score = float("inf") if raw in ("inf", "infinity", "") else float(raw)
            except ValueError:
                score = float("inf")
            if src == "PhosphoSitePlus":
                n_psp += 1
            elif src == "NetworKIN":
                n_nk += 1
            kinases.add(kin)
            index.setdefault((gene, site), []).append((kin, src, score))

    stats = {
        "ready": True,
        "rows": n_psp + n_nk,
        "pspRows": n_psp,
        "networkinRows": n_nk,
        "kinases": len(kinases),
        "sites": len(index),
        "source": "PhosphoSitePlus + NetworKIN (KSEAapp 快照, 2016-07)",
    }
    _cache.update({"index": index, "mtime": mt, "stats": stats})
    return index, stats


def info() -> dict:
    """前端启动时调用：底物库是否就绪、覆盖多少条。"""
    try:
        _, st = _load_index()
        return st
    except FileNotFoundError as e:
        return {"ready": False, "message": str(e)}


# --------------------------------------------------------------------------- #
# 统计
# --------------------------------------------------------------------------- #
def _phi_neg_abs(z: float) -> float:
    """Φ(−|z|)：标准正态单尾概率，erfc 实现，避免 scipy 依赖。"""
    return 0.5 * math.erfc(abs(z) / math.sqrt(2.0))


def _bh(pvals: list[float]) -> list[float]:
    """Benjamini–Hochberg，与 R 的 p.adjust(method='fdr') 等价。"""
    n = len(pvals)
    if not n:
        return []
    order = sorted(range(n), key=lambda i: pvals[i])
    out = [0.0] * n
    prev = 1.0
    for rank in range(n, 0, -1):
        i = order[rank - 1]
        val = min(prev, pvals[i] * n / rank)
        out[i] = val
        prev = val
    return out


def _to_float(v) -> float | None:
    """宽松转 float：兼容 2.84E-05 这类科学计数法与空值。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _expand_sites(rows: list[dict]) -> list[dict]:
    """把一行多残基（S102;T105）拆成多行，并算出 log2FC。"""
    out: list[dict] = []
    for r in rows:
        gene = str(r.get("gene") or "").strip()
        site = str(r.get("site") or "").strip()
        if not gene or not site:
            continue
        fc = _to_float(r.get("fc"))
        if fc is None or fc == 0:
            continue
        l2 = math.log2(abs(fc))
        if not math.isfinite(l2):
            continue
        pv = _to_float(r.get("p"))
        for one in [s.strip() for s in site.split(";") if s.strip()]:
            out.append({
                "gene": gene.upper(),
                "geneRaw": gene,
                "site": one.upper(),
                "peptide": str(r.get("peptide") or ""),
                "protein": str(r.get("protein") or ""),
                "p": pv,
                "fc": fc,
                "log2FC": l2,
            })
    return out


def score(rows: list[dict], database: str = "PSP+NK", networkin_cutoff: float = 2.0,
          min_substrates: int = 5, p_cutoff: float = 0.05) -> dict:
    """主入口：输入磷酸化位点表，返回激酶打分 + 激酶-底物连接表。"""
    if len(rows) > MAX_ROWS:
        raise ValueError(f"输入 {len(rows)} 行，超过单次上限 {MAX_ROWS} 行，请先过滤显著位点")
    index, _ = _load_index()

    sites = _expand_sites(rows)
    if not sites:
        raise ValueError("没有可用的位点：请确认 Gene / Residue.Both / FC 三列非空且 FC 不为 0")

    l2 = [s["log2FC"] for s in sites]
    n = len(l2)
    mu = sum(l2) / n
    sd = math.sqrt(sum((v - mu) ** 2 for v in l2) / (n - 1)) if n > 1 else 0.0

    use_psp_only = database.strip().lower() in ("psp", "phosphositeplus")

    # --- 逐位点查底物库 ---
    hits: dict[tuple, dict] = {}
    matched_sites = 0
    for s in sites:
        ann = index.get((s["gene"], s["site"]))
        if not ann:
            continue
        matched_sites += 1
        for kin, src, nk in ann:
            if use_psp_only and src != "PhosphoSitePlus":
                continue
            if not use_psp_only and src == "NetworKIN" and nk < networkin_cutoff:
                continue
            key = (kin, s["gene"], s["site"], src)
            if key in hits:
                hits[key]["l2"].append(s["log2FC"])
            else:
                hits[key] = {"l2": [s["log2FC"]], "fc": s["fc"],
                             "peptide": s["peptide"], "p": s["p"]}

    if not hits:
        raise ValueError("没有位点匹配到底物库：检查基因名是否为 HGNC symbol、位点是否写成 S123 这种格式")

    # --- 按 (激酶, 底物, 位点, 来源) 取均值，再按激酶聚合 ---
    per_kin: dict[str, list[float]] = {}
    links: list[dict] = []
    for (kin, sub, site, src), v in hits.items():
        mean_l2 = sum(v["l2"]) / len(v["l2"])
        per_kin.setdefault(kin, []).append(mean_l2)
        links.append({
            "kinase": kin, "substrate": sub, "site": site, "source": src,
            "log2FC": round(mean_l2, 4), "p": v["p"],
            "peptide": v["peptide"],
        })
    links.sort(key=lambda x: (x["kinase"], x["substrate"], x["site"]))

    scores: list[dict] = []
    for kin, vals in per_kin.items():
        m = len(vals)
        mS = sum(vals) / m
        z = (mS - mu) * math.sqrt(m) / sd if sd > 0 else 0.0
        scores.append({
            "kinase": kin, "mS": round(mS, 4), "m": m,
            "enrichment": round(mS / abs(mu), 4) if mu else 0.0,
            "z": round(z, 4), "p": _phi_neg_abs(z),
        })
    fdr = _bh([s["p"] for s in scores])
    for s, q in zip(scores, fdr):
        s["fdr"] = q
        s["significant"] = s["p"] < p_cutoff
    scores.sort(key=lambda x: x["z"], reverse=True)

    kept = [s for s in scores if s["m"] >= min_substrates]
    return {
        "meta": {
            "nRows": len(rows), "nSites": n, "nGenes": len({s["gene"] for s in sites}),
            "nMatchedSites": matched_sites, "matchRate": round(matched_sites / n, 4),
            "meanLog2FC": round(mu, 4), "sdLog2FC": round(sd, 4),
            "nKinases": len(scores), "nKinasesKept": len(kept),
            "database": database, "networkinCutoff": networkin_cutoff,
            "minSubstrates": min_substrates, "pCutoff": p_cutoff,
        },
        "scores": scores,
        "links": links,
    }
_DEMO_RAW = [
    ('A1L390', 'PLEKHG3', 'IWEGMESSGGSPGK', 'S827', 0.001663, 0.534067),
    ('O00161', 'SNAP23', 'TTWGDGGENSPCNVVSK', 'S110', 0.006876, 0.745470),
    ('O00401', 'WASL', 'VIYDFIEK', 'Y256', 0.018314, 0.563474),
    ('O00499', 'BIN1', 'SPSPPDGSPAATPEIR', 'S298', 0.027303, 1.500294),
    ('O00629', 'KPNA4', 'NVPHEDICEDSDIDGDYR', 'S60', 0.025559, 0.664193),
    ('O14974', 'PPP1R12A', 'TGSYGALAEITASK', 'S445', 0.025145, 1.334763),
    ('O15155', 'BET1', 'SLSIEIGHEVK', 'S50', 0.026843, 1.812935),
    ('O15173', 'PGRMC2', 'LLKPGEEPSEYTDEEDTK', 'S208', 0.026718, 1.439951),
    ('O15320', 'CTAGE5', 'SNSELEDEILCLEK', 'S139', 0.018756, 1.611766),
    ('O15446', 'CD3EAP', 'QEQINTEPLEDTVLSPTK', 'S285', 0.002045, 0.586672),
    ('O43493', 'TGOLN2', 'SSAEAQTPEDTPNK', 'S71', 0.004627, 0.173970),
    ('O43493', 'TGOLN2', 'TESGEETDLISPPQEEVK', 'T296', 0.018115, 0.373346),
    ('O60934', 'NBN', 'IPNYQLSPTK', 'S432', 0.001805, 0.602797),
    ('O75376', 'NCOR1', 'MPIEDSSPEK', 'S1196', 0.025291, 0.637073),
    ('O75400', 'PRPF40A', 'SDSPESDAEREK', 'S888', 0.000439, 0.718616),
    ('O94782', 'USP1', 'VEESSEISPEPK', 'S475', 0.002366, 0.326455),
    ('O95235', 'KIF20A', 'EHSLQVSPSLEK', 'S532', 0.011023, 0.606635),
    ('O95425', 'SVIL', 'SFDEQNVPK', 'S707', 0.014532, 1.478505),
    ('O95835', 'LATS1', 'SNSFNNPLGNR', 'S464', 0.026766, 0.652623),
    ('P02545', 'LMNA', 'SNEDQSMGNWQIK', 'S463', 0.026761, 0.752165),
    ('P05412', 'JUN', 'LASPELER', 'S73', 0.022369, 1.755361),
    ('P05787', 'KRT8', 'LESGMQNMSIHTK', 'S410', 0.021249, 0.373419),
    ('P06241', 'FYN', 'LIEDNEYTAR', 'Y420', 0.005843, 0.449689),
    ('P08621', 'SNRNP70', 'GGGGDMAEPSEAGDAPPDDGPPGELGPDGPDGPEEK', 'S320', 0.013098, 0.432987),
    ('P08651', 'NFIC', 'NWTEDMEGGISSPVK', 'S323', 0.010997, 0.758028),
    ('P10244', 'MYBL2', 'EEENSEEELAAATTSK', 'S241', 0.018291, 0.573485),
    ('P10451', 'SPP1', 'ANDESNEHSDVIDSQELSK', 'S254', 0.010844, 1.727579),
    ('P10451', 'SPP1', 'ISHELDSASSEVN', 'S310', 0.026586, 1.537963),
    ('P10588', 'NR2F6', 'AAEDDSASPPGAASDAEPGDEERPGLQVDCVVCGDK', 'S40', 0.000793, 0.407655),
    ('P11388', 'TOP2A', 'TQMAEVLPSPR', 'S1213', 0.010010, 0.562005),
]


def demo() -> list[dict]:
    """示例输入：30 条真实磷酸化位点（取自平台对照数据的头 30 行）。"""
    return [{"protein": a, "gene": b, "peptide": c, "site": d, "p": e, "fc": f}
            for a, b, c, d, e, f in _DEMO_RAW]
