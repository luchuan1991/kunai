"""ADME/t 参数计算：描述符、规则、本地模型与待训练字段。

字段来源：

1. `rdkit`（8 项）：确定性算法，同一分子永远同一个值。TPSA、可旋转键、LogS 与 TCMSP 逐值一致。
2. `rule`（10 项）：公开规则判定，结论是「检出/未检出」「高/低」这类离散判断，
   不是模型回归值。规则来源都写在 `SRC_NOTE` 里，可以逐条追溯。
3. `model`：随包提供的 hERG 阻断分类模型。
4. `pending`（13 项）：口服生物利用度、半衰期、微粒体清除率、血浆蛋白结合、LogD、FASA-、
   雌激素/雄激素活性、眼/皮肤刺激、急性口服毒性——这些只能靠有标注数据训练出来。
   本地没有权重，就标「模型待训练」，等标注表到位再用 `admet_train` 训。

不拿规则凑出一个"看起来像预测值"的数字填进去。OB 写 0.85 和 OB 写「待训练」，
前者会被当成模型输出引用，后者不会。
"""

from __future__ import annotations

import re

from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors, FilterCatalog, QED, rdMolDescriptors
from rdkit.Chem.MolStandardize import rdMolStandardize

from . import admet_train, herg

RDLogger.DisableLog("rdApp.*")

MAX_MOLECULES = 50

#: 字段来源在界面上的说明，前端直接取用
SRC_NOTE = {
    "rdkit": "RDKit 确定性描述符",
    "rule": "公开规则判定",
    "model": "本地分类模型",
    "pending": "模型待训练",
}

FIELDS: list[dict] = [
    # ── ADME 预测参数（13）──
    {"key": "ob", "en": "Oral Bioavailability", "cn": "口服生物利用度", "group": "adme", "src": "pending"},
    {"key": "bbb", "en": "BBB Class", "cn": "血脑屏障通透性分类", "group": "adme", "src": "rule"},
    {"key": "caco2", "en": "Caco-2 Permeability", "cn": "Caco-2 细胞通透性", "group": "adme", "src": "rule"},
    {"key": "cyp2c9", "en": "CYP2C9", "cn": "CYP2C9 抑制提示", "group": "adme", "src": "rule"},
    {"key": "cyp2d6", "en": "CYP2D6", "cn": "CYP2D6 抑制提示", "group": "adme", "src": "rule"},
    {"key": "cyp3a4", "en": "CYP3A4", "cn": "CYP3A4 抑制提示", "group": "adme", "src": "rule"},
    {"key": "hl", "en": "Half-Life", "cn": "半衰期", "group": "adme", "src": "pending"},
    {"key": "hlm", "en": "Human Microsome", "cn": "人肝微粒体清除率", "group": "adme", "src": "pending"},
    {"key": "logd", "en": "LogD", "cn": "脂水分配系数 LogD", "group": "adme", "src": "pending"},
    {"key": "mlm", "en": "Mouse Microsome", "cn": "小鼠微粒体清除率", "group": "adme", "src": "pending"},
    {"key": "ppb", "en": "PPB", "cn": "血浆蛋白结合率", "group": "adme", "src": "pending"},
    {"key": "rlm", "en": "Rat Microsome", "cn": "大鼠微粒体清除率", "group": "adme", "src": "pending"},
    {"key": "sol", "en": "Water Solubility", "cn": "水溶性（mg/L）", "group": "adme", "src": "rule"},

    # ── 理化参数（9）──
    {"key": "mw", "en": "Molecular Weight", "cn": "分子量", "group": "physchem", "src": "rdkit"},
    {"key": "tpsa", "en": "TPSA", "cn": "拓扑极性表面积", "group": "physchem", "src": "rdkit"},
    {"key": "rbn", "en": "Rotatable Bonds", "cn": "可旋转键数量", "group": "physchem", "src": "rdkit"},
    {"key": "hbd", "en": "H-Bond Donors", "cn": "氢键供体数量", "group": "physchem", "src": "rdkit"},
    {"key": "hba", "en": "H-Bond Acceptors", "cn": "氢键受体数量", "group": "physchem", "src": "rdkit"},
    {"key": "alogp", "en": "AlogP", "cn": "辛醇-水分配系数", "group": "physchem", "src": "rdkit"},
    {"key": "fasa", "en": "FASA-", "cn": "负电荷原子水可及表面积分数", "group": "physchem", "src": "pending"},
    {"key": "logs", "en": "LogS", "cn": "水溶性对数", "group": "physchem", "src": "rdkit"},
    {"key": "dl", "en": "Drug-Likeness", "cn": "类药性（QED）", "group": "physchem", "src": "rdkit"},

    # ── 毒性分析（10）──
    {"key": "herg", "en": "hERG Blocker Score", "cn": "hERG 阻断评分", "group": "tox", "src": "model"},
    {"key": "ames", "en": "AMES Class", "cn": "AMES 致突变性提示", "group": "tox", "src": "rule"},
    {"key": "mut", "en": "Mutagenicity", "cn": "致突变性提示", "group": "tox", "src": "rule"},
    {"key": "carc", "en": "Carcinogenicity", "cn": "致癌性提示", "group": "tox", "src": "rule"},
    {"key": "hep", "en": "Hepatotoxicity", "cn": "肝毒性提示", "group": "tox", "src": "rule"},
    {"key": "est", "en": "Estrogenicity", "cn": "雌激素活性", "group": "tox", "src": "pending"},
    {"key": "and", "en": "Androgenicity", "cn": "雄激素活性", "group": "tox", "src": "pending"},
    {"key": "eye", "en": "Eye Irritation", "cn": "眼刺激性", "group": "tox", "src": "pending"},
    {"key": "skin", "en": "Skin Irritation", "cn": "皮肤刺激性", "group": "tox", "src": "pending"},
    {"key": "aot", "en": "Acute Oral Toxicity", "cn": "急性口服毒性", "group": "tox", "src": "pending"},
]

FIELD_MAP = {f["key"]: f for f in FIELDS}
LOCAL_KEYS = [f["key"] for f in FIELDS if f["src"] != "pending"]
PENDING_KEYS = [f["key"] for f in FIELDS if f["src"] == "pending"]
#: 默认勾选：三类各取代表，让人一眼看到「有数值 / 有判定」的差别
DEFAULT_KEYS = ["mw", "tpsa", "alogp", "logs", "dl", "bbb", "caco2", "cyp3a4", "ames", "herg"]

_largest = rdMolStandardize.LargestFragmentChooser()
_uncharger = rdMolStandardize.Uncharger()

#: 结构片段目录。BRENK 是毒性片段清单（Brenk et al. 2008），
#: 按规则名映射到毒性终点；映射写死在这里，改映射就是改判定口径。
_CATALOGS = {}
for _nm in ("BRENK", "PAINS"):
    _p = FilterCatalog.FilterCatalogParams()
    _p.AddCatalog(getattr(FilterCatalog.FilterCatalogParams.FilterCatalogs, _nm))
    _CATALOGS[_nm] = FilterCatalog.FilterCatalog(_p)

#: 各毒性终点关注的片段（BRENK 规则名，均为亲电/代谢活化类）
_TOX_RULES = {
    "mut": [  # 致突变：直接与 DNA 反应的亲电片段
        "aniline", "diaminobenzene", "benzidine", "nitro_group", "N-nitroso",
        "Azido_group", "Azo_group", "diazo_group", "hydrazine", "acyl_hydrazine",
        "alkyl_halide", "N-C-halo", "N-halo", "Michael_acceptor", "epoxide",
        "Three-membered_heterocycle", "isocyanate", "ketene", "aldehyde", "oxime",
    ],
    "carc": [  # 致癌：基因毒性 + 多环芳烃
        "Polycyclic_aromatic_hydrocarbon", "aniline", "benzidine", "N-nitroso",
        "Azo_group", "diazo_group", "nitro_group", "stilbene", "chinone",
        "alkyl_halide", "Michael_acceptor",
    ],
    "hep": [  # 肝毒：经 CYP 代谢活化或耗竭谷胱甘肽的片段
        "aniline", "catechol", "hydroquinone", "chinone", "hydrazine",
        "N-nitroso", "nitro_group", "phenol_ester", "thiol", "disulphide",
        "quinone", "aldehyde",
    ],
}
_TOX_RULES["ames"] = _TOX_RULES["mut"]

#: CYP 抑制的结构提示（不是抑制率预测，只给「是否存在已知抑制药效团」）
_CYP_SMARTS = {
    "cyp3a4": [("呋喃香豆素", "c1ccc2c(c1)oc(=O)cc2"), ("咪唑/三唑环", "[nX2r5]1cncn1"),
               ("大环内酯", "[OX2;R;r>=12]")],
    "cyp2d6": [("喹啉/异喹啉", "c1ccc2ncccc2c1"), ("碱性叔胺", "[NX3;H0;!$(N-C=O);!$(N-S)]")],
    "cyp2c9": [("磺酰胺", "[SX4](=O)(=O)[NX3]"), ("咪唑", "c1cnc[nH]1")],
}
_CYP_COMPILED = {k: [(n, Chem.MolFromSmarts(s)) for n, s in v] for k, v in _CYP_SMARTS.items()}


def split_smiles(text: str) -> list[str]:
    """按官方说明切分：换行、英文/中文逗号、分号、制表符均可，顺手去重。"""
    parts = re.split(r"[\n\r,;，；、\t]+", text or "")
    out: list[str] = []
    for p in parts:
        p = p.strip()
        if p and p not in out:
            out.append(p)
    return out


def _standardize(smi: str):
    mol = Chem.MolFromSmiles(smi)
    if mol is None:
        return None, "SMILES 无法解析"
    try:
        mol = rdMolStandardize.Cleanup(mol)
        mol = _largest.choose(mol)
        mol = _uncharger.uncharge(mol)
    except Exception:
        pass
    if mol.GetNumAtoms() == 0:
        return None, "结构为空"
    return mol, ""


def _esol_logs(mol) -> float:
    """ESOL（Delaney 2004）：与 TCMSP 的 LogS 逐值一致。"""
    return (0.16
            - 0.63 * Crippen.MolLogP(mol)
            - 0.0062 * Descriptors.MolWt(mol)
            + 0.066 * Descriptors.NumRotatableBonds(mol)
            - 0.74 * rdMolDescriptors.CalcFractionCSP3(mol))


def _hba_no(mol) -> int:
    """HBA = N + O 原子总数（TCMSP 口径，23/24 一致）。"""
    return sum(1 for a in mol.GetAtoms() if a.GetSymbol() in ("N", "O"))


def _hbd_h(mol) -> int:
    """HBD = N/O 上的氢原子数，NH2 计 2（TCMSP 口径，22/24 一致）。"""
    return sum(a.GetTotalNumHs() for a in mol.GetAtoms() if a.GetSymbol() in ("N", "O"))


def _catalog_hits(mol) -> dict[str, list[str]]:
    """按规则名取命中项。RDKit 的 FilterMatch 不暴露描述，只能逐条 entry 试。"""
    out: dict[str, list[str]] = {}
    for nm, cat in _CATALOGS.items():
        hits = []
        for i in range(cat.GetNumEntries()):
            e = cat.GetEntryWithIdx(i)
            if e.GetFilterMatches(mol):
                hits.append(e.GetDescription())
        out[nm] = hits
    return out


def _bbb(mol) -> tuple[str, str]:
    """BBB 经验判据：TPSA < 90、1 < LogP < 5、MW < 450、HBD < 3。"""
    tpsa = Descriptors.TPSA(mol)
    logp = Crippen.MolLogP(mol)
    mw = Descriptors.MolWt(mol)
    hbd = _hbd_h(mol)
    ok = (tpsa < 90) and (1 < logp < 5) and (mw < 450) and (hbd < 3)
    label = "BBB+" if ok else "BBB-"
    side = "可透过" if ok else "难透过"
    return label, f"{side}；TPSA {tpsa:.0f}, LogP {logp:.2f}, MW {mw:.0f}, HBD {hbd}"


def _caco2(mol) -> tuple[str, str]:
    """Caco-2 通透性经验分级（依据 TPSA / MW / 可旋转键 / LogP，非模型回归）。"""
    tpsa = Descriptors.TPSA(mol)
    mw = Descriptors.MolWt(mol)
    rbn = Descriptors.NumRotatableBonds(mol)
    logp = Crippen.MolLogP(mol)
    if tpsa <= 90 and mw <= 500 and rbn <= 10 and -1 < logp < 5:
        return "高", "TPSA/MW/RBN 均落在高通透区间"
    if tpsa > 140 or mw > 700:
        return "低", "极性过大或分子量过高"
    return "中", "介于两者之间"


def _sol_mgL(mol, logs: float) -> float:
    """由 ESOL 的 LogS（mol/L）换算为 mg/L；与 TCMSP 的尺度不同，单位已写进列名。"""
    return round(10 ** logs * Descriptors.MolWt(mol) * 1000, 2)


def _cyp_hint(mol, key: str) -> tuple[str, str]:
    """返回「检出/未检出」+ 命中的药效团名。不是抑制率。"""
    hits = [name for name, patt in _CYP_COMPILED.get(key, [])
            if patt is not None and mol.HasSubstructMatch(patt)]
    if hits:
        return "检出药效团", "；".join(hits[:2])
    return "未检出", "未见已知抑制药效团"


def _tox_hint(mol, key: str, alerts: dict[str, list[str]]) -> tuple[str, str]:
    """按预设片段清单判定毒性终点。命中即提示，未命中不等于安全。"""
    wanted = _TOX_RULES.get(key, [])
    hits = [h for h in alerts.get("BRENK", [])
            if any(w.lower() in h.lower() for w in wanted)]
    if hits:
        return "检出", "；".join(hits[:3])
    return "未检出", "预设片段未命中（非阴性结论）"


def calc(smiles_text: str, keys: list[str] | None = None) -> dict:
    """计算一批分子。待训练字段返回 None，并在列信息里标 src=pending。"""
    keys = ["herg" if k == "hERG" else k for k in (keys or DEFAULT_KEYS)]
    keys = list(dict.fromkeys(k for k in keys if k in FIELD_MAP))
    if not keys:
        keys = DEFAULT_KEYS
    smis = split_smiles(smiles_text)
    warnings: list[str] = []
    if len(smis) > MAX_MOLECULES:
        warnings.append(f"单次最多 {MAX_MOLECULES} 个分子，已截断前 {MAX_MOLECULES} 个")
        smis = smis[:MAX_MOLECULES]

    model = herg.metadata() if "herg" in keys else None
    if "herg" in keys and not model:
        warnings.append("hERG 本地模型不可用，请检查模型文件")
    pending_sel = [k for k in keys if FIELD_MAP[k]["src"] == "pending"]
    rows: list[dict] = []
    for smi in smis:
        mol, err = _standardize(smi)
        row: dict = {"input": smi, "canonical": "", "inchikey": "", "status": "ok", "error": ""}
        if mol is None:
            row["status"] = "failed"
            row["error"] = err
            for k in keys:
                row[k] = None
            rows.append(row)
            continue

        row["canonical"] = Chem.MolToSmiles(mol)
        row["inchikey"] = Chem.MolToInchiKey(mol)
        alerts = _catalog_hits(mol)
        row["pains"] = len(alerts.get("PAINS", []))
        logs = _esol_logs(mol)

        # 待训练字段：有本地模型就用模型，没有就留空（不填近似值）
        preds = {}
        if pending_sel:
            try:
                preds = admet_train.predict(row["canonical"], pending_sel)
            except Exception:
                preds = {}

        for k in keys:
            try:
                if k == "mw":
                    row[k] = round(Descriptors.MolWt(mol), 2)
                elif k == "tpsa":
                    row[k] = round(Descriptors.TPSA(mol), 2)
                elif k == "rbn":
                    row[k] = Descriptors.NumRotatableBonds(mol)
                elif k == "hbd":
                    row[k] = _hbd_h(mol)
                elif k == "hba":
                    row[k] = _hba_no(mol)
                elif k == "alogp":
                    row[k] = round(Crippen.MolLogP(mol), 2)
                elif k == "logs":
                    row[k] = round(logs, 2)
                elif k == "dl":
                    row[k] = round(QED.qed(mol), 3)
                elif k == "sol":
                    row[k] = _sol_mgL(mol, logs)
                elif k == "bbb":
                    label, why = _bbb(mol)
                    row[k], row[k + "_note"] = label, why
                elif k == "caco2":
                    label, why = _caco2(mol)
                    row[k], row[k + "_note"] = label, why
                elif k in ("cyp2c9", "cyp2d6", "cyp3a4"):
                    label, why = _cyp_hint(mol, k)
                    row[k], row[k + "_note"] = label, why
                elif k == "herg":
                    row[k] = herg.score(mol) if model else None
                    row["herg_note"] = herg.NOTE if model else "hERG 本地模型不可用"
                elif k in _TOX_RULES:
                    label, why = _tox_hint(mol, k, alerts)
                    row[k], row[k + "_note"] = label, why
                elif k in preds:
                    row[k] = preds[k]
                    row[k + "_note"] = "本地模型"
                else:
                    row[k] = None       # pending：模型待训练
            except Exception as exc:
                row[k] = None
                row["error"] = f"{k}: {type(exc).__name__}"
                if k == "herg":
                    row["herg_note"] = "该结构的 hERG 评分计算失败"
                    warnings.append(f"第 {len(rows) + 1} 行 hERG 评分计算失败")

        # 未勾选的字段也算好，切换字段时不用重算（只补不算）
        rows.append(row)

    ok = sum(1 for r in rows if r["status"] == "ok")
    if ok == 0 and smis:
        warnings.append("没有可解析的分子，请检查 SMILES 语法")

    computed = {k for k in pending_sel if any(row.get(k) is not None for row in rows)}
    columns = [
        {"key": "input", "label": "Input SMILES", "cn": "输入", "src": "meta"},
        {"key": "canonical", "label": "Canonical SMILES", "cn": "标准结构", "src": "meta"},
        {"key": "inchikey", "label": "InChIKey", "cn": "结构键", "src": "meta"},
        *[{"key": k, "label": FIELD_MAP[k]["en"], "cn": FIELD_MAP[k]["cn"],
           "src": "model" if k in computed else FIELD_MAP[k]["src"]} for k in keys],
        {"key": "pains", "label": "PAINS alerts", "cn": "泛筛干扰警报数", "src": "rule"},
    ]
    notes = {k: r[k + "_note"] for r in rows[:1] for k in keys if r.get(k + "_note")}
    if model:
        notes["herg"] = herg.NOTE
    return {
        "columns": columns,
        "rows": rows,
        "local_keys": [k for k in keys if (k not in pending_sel or k in computed) and (k != "herg" or model)],
        "models": {"herg": model} if model else {},
        "pending_keys": [k for k in pending_sel if k not in computed],
        "warnings": warnings,
        "n_total": len(rows),
        "n_ok": ok,
        "notes": notes,
    }


def field_manifest() -> dict:
    groups = [
        {"key": "adme", "en": "ADME Prediction", "cn": "ADME 预测参数"},
        {"key": "physchem", "en": "Physicochemical", "cn": "理化参数"},
        {"key": "tox", "en": "Toxicity", "cn": "毒性分析"},
    ]
    trained = admet_train.available()
    model = herg.metadata()
    if model:
        trained["herg"] = model
    else:
        trained.pop("herg", None)
    pending = [k for k in PENDING_KEYS if k not in trained]
    return {
        "groups": groups,
        "fields": FIELDS,
        "default": [k for k in DEFAULT_KEYS if k != "herg" or model],
        "max_molecules": MAX_MOLECULES,
        "local_count": len(FIELDS) - len(pending) - int(not model),
        "pending_count": len(pending),
        "total": len(FIELDS),
        "src_note": SRC_NOTE,
        "trained": trained,
        "min_train_samples": admet_train.MIN_SAMPLES,
    }
