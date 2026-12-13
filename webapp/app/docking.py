"""分子对接：AutoDock Vina + Meeko，全本地执行。

链路（每一步都真跑，没有模拟值）：

    PDB 文本 ──mk_prepare_receptor──> receptor.pdbqt（自动补氢、分配 Gasteiger 电荷、去水）
    口袋中心 ──原配体质心（HETATM 中最大的非水非离子残基）；无配体则退回全蛋白质心
    SMILES ──RDKit 3D 嵌入 + MMFF 优化──> Meeko ──> ligand.pdbqt
    vina --receptor --ligand --center --size --exhaustiveness ──> 结合能表

引擎是 AutoDock Vina 1.2.7 官方 Windows 预编译版，放在 `bin/vina.exe`。
找不到引擎时 `detect_engine()` 返回 ok=False，接口明确报错，不返回假结果。
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sysconfig
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[2]
VINA = ROOT / "bin" / "vina.exe"
MK_RECEPTOR = Path(sysconfig.get_path("scripts")) / "mk_prepare_receptor.exe"
if not MK_RECEPTOR.is_file():
    MK_RECEPTOR = Path(shutil.which("mk_prepare_receptor")
                       or ROOT / ".venv_pnp" / "Scripts" / "mk_prepare_receptor.exe")

MAX_LIGANDS = 8
DEFAULT_SIZE = 22.0
TIMEOUT_PER_LIGAND = 240

#: 结晶水、离子与常见冷冻保护剂，不当配体也不进对接
SKIP_RES = {
    "HOH", "WAT", "DOD", "SO4", "PO4", "GOL", "EDO", "PEG", "PG4", "ACT", "DMS",
    "CL", "NA", "K", "MG", "CA", "ZN", "MN", "FE", "CU", "NI", "CD", "HG", "IOD", "BR",
}


def detect_engine() -> dict:
    """引擎状态。没装就直说，别让用户以为在算。"""
    if not VINA.exists():
        return {"ok": False, "path": str(VINA),
                "hint": "把 AutoDock Vina 的 vina.exe 放到 bin/ 目录即可启用"}
    try:
        out = subprocess.run([str(VINA), "--version"], capture_output=True, text=True, timeout=20)
        ver = (out.stdout or out.stderr or "").strip().splitlines()[-1]
    except Exception as exc:
        return {"ok": False, "path": str(VINA), "hint": f"引擎无法执行：{type(exc).__name__}"}
    return {"ok": True, "path": str(VINA), "version": ver,
            "receptor_prep": MK_RECEPTOR.exists()}


def _xyz(line: str) -> tuple[float, float, float]:
    return float(line[30:38]), float(line[38:46]), float(line[46:54])


def pocket_from_pdb(pdb_text: str) -> dict:
    """定位口袋：优先取最大的非水非离子 HETATM 残基质心，否则退到蛋白质心。"""
    het: dict[tuple, list] = defaultdict(list)
    ca: list = []
    for ln in pdb_text.splitlines():
        if ln.startswith("ATOM") and ln[12:16].strip() == "CA":
            ca.append(_xyz(ln))
        elif ln.startswith("HETATM"):
            res = ln[17:20].strip()
            if res in SKIP_RES:
                continue
            het[(res, ln[21], ln[22:27])].append(_xyz(ln))

    def centroid(pts):
        n = len(pts)
        return [round(sum(p[i] for p in pts) / n, 3) for i in range(3)]

    if het:
        key = max(het, key=lambda k: len(het[k]))
        pts = het[key]
        if len(pts) >= 6:                      # 太小的残基（单个离子）不可靠
            span = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
            size = [round(min(max(s + 16.0, 18.0), 30.0), 1) for s in span]
            return {"center": centroid(pts), "size": size,
                    "source": "ligand", "resname": key[0], "n_atoms": len(pts)}
    if not ca:
        return {"center": [0.0, 0.0, 0.0], "size": [DEFAULT_SIZE] * 3,
                "source": "none", "resname": "", "n_atoms": 0}
    c = centroid(ca)
    return {"center": c, "size": [DEFAULT_SIZE] * 3, "source": "blind",
            "resname": "", "n_atoms": len(ca)}


def _ligand_pdbqt(smiles: str, workdir: Path, idx: int) -> tuple[Path | None, str]:
    from meeko import MoleculePreparation, PDBQTWriterLegacy

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None, "SMILES 无法解析"
    mol = Chem.AddHs(mol)
    if AllChem.EmbedMolecule(mol, randomSeed=42) != 0:
        if AllChem.EmbedMolecule(mol, randomSeed=7, useRandomCoords=True) != 0:
            return None, "无法生成 3D 构象"
    try:
        AllChem.MMFFOptimizeMolecule(mol, maxIters=500)
    except Exception:
        pass                                   # 优化失败也能对接，用初始构象
    try:
        setups = MoleculePreparation().prepare(mol)
        pdbqt, ok, err = PDBQTWriterLegacy.write_string(setups[0])
        if not ok:
            return None, f"配体准备失败：{err}"
    except Exception as exc:
        return None, f"配体准备异常：{type(exc).__name__}"
    fp = workdir / f"lig{idx}.pdbqt"
    fp.write_text(pdbqt, encoding="utf-8")
    return fp, ""


def _prepare_receptor(pdb_text: str, workdir: Path) -> tuple[Path | None, str]:
    """调 Meeko 的 mk_prepare_receptor。同一份 PDB 用 md5 缓存，重复跑不再等 20 秒。"""
    if not MK_RECEPTOR.exists():
        return None, "缺少受体准备工具 mk_prepare_receptor（pip install meeko）"
    digest = hashlib.md5(pdb_text.encode()).hexdigest()[:12]
    cache = ROOT / "var" / "cache" / "docking"
    cache.mkdir(parents=True, exist_ok=True)
    cached = cache / f"{digest}.pdbqt"
    if cached.exists():
        target = workdir / "receptor.pdbqt"
        shutil.copyfile(cached, target)
        return target, ""

    src = workdir / "receptor.pdb"
    src.write_text(pdb_text, encoding="utf-8")
    try:
        proc = subprocess.run(
            [str(MK_RECEPTOR), "--read_pdb", str(src), "-o", str(workdir / "receptor"),
             "-p", "-x", "--default_altloc", "A"],
            capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return None, "受体准备超时（PDB 过大）"
    out = workdir / "receptor.pdbqt"
    if not out.exists():
        tail = (proc.stderr or proc.stdout or "")[-300:]
        return None, f"受体准备失败：{tail.strip()[:200]}"
    shutil.copyfile(out, cached)
    return out, ""


def _parse_vina(out_pdbqt: Path) -> list[dict]:
    """从 Vina 输出里读每个 pose 的结合能与 RMSD。"""
    rows, cur = [], None
    text = out_pdbqt.read_text(encoding="utf-8", errors="ignore")
    for ln in text.splitlines():
        m = re.match(r"^MODEL\s+(\d+)", ln)
        if m:
            cur = {"mode": int(m.group(1)), "affinity": None, "rmsd_lb": 0.0, "rmsd_ub": 0.0}
            continue
        if cur is not None and "REMARK VINA RESULT" in ln:
            parts = ln.split()
            try:
                cur["affinity"] = float(parts[3])
                cur["rmsd_lb"] = float(parts[4])
                cur["rmsd_ub"] = float(parts[5])
            except (IndexError, ValueError):
                pass
        if ln.startswith("ENDMDL") and cur is not None:
            rows.append(cur)
            cur = None
    return rows


def run(pdb_text: str, ligands: list[str], center: list[float] | None = None,
        size: float | None = None, exhaustiveness: int = 8) -> dict:
    engine = detect_engine()
    if not engine["ok"]:
        raise RuntimeError(engine["hint"])

    ligands = [s.strip() for s in ligands if s and s.strip()][:MAX_LIGANDS]
    if not ligands:
        raise ValueError("至少需要一个配体")
    if len(pdb_text) < 500:
        raise ValueError("受体 PDB 内容过短，请确认文件完整")

    t0 = time.time()
    pocket = pocket_from_pdb(pdb_text)
    c = list(center) if center and len(center) == 3 else pocket["center"]
    box = [round(float(size), 1)] * 3 if size else pocket["size"]

    rows: list[dict] = []
    workdir = Path(tempfile.mkdtemp(prefix="dock_"))
    try:
        rec, err = _prepare_receptor(pdb_text, workdir)
        if rec is None:
            raise RuntimeError(err)
        rec_sec = round(time.time() - t0, 1)

        for i, smi in enumerate(ligands, start=1):
            lig, lerr = _ligand_pdbqt(smi, workdir, i)
            if lig is None:
                rows.append({"ligand": smi, "mode": None, "affinity": None,
                             "rmsd_lb": None, "rmsd_ub": None, "error": lerr})
                continue
            outp = workdir / f"out{i}.pdbqt"
            cmd = [str(VINA), "--receptor", str(rec), "--ligand", str(lig),
                   "--center_x", f"{c[0]:.3f}", "--center_y", f"{c[1]:.3f}",
                   "--center_z", f"{c[2]:.3f}",
                   "--size_x", f"{box[0]}", "--size_y", f"{box[1]}", "--size_z", f"{box[2]}",
                   "--exhaustiveness", str(int(exhaustiveness)),
                   "--num_modes", "9", "--energy_range", "3",
                   "--seed", "42", "--out", str(outp)]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True,
                                      timeout=TIMEOUT_PER_LIGAND)
            except subprocess.TimeoutExpired:
                rows.append({"ligand": smi, "mode": None, "affinity": None,
                             "rmsd_lb": None, "rmsd_ub": None, "error": "对接超时"})
                continue
            if not outp.exists():
                tail = (proc.stderr or proc.stdout or "未知错误")[-160:]
                rows.append({"ligand": smi, "mode": None, "affinity": None,
                             "rmsd_lb": None, "rmsd_ub": None, "error": tail.strip()})
                continue
            for r in _parse_vina(outp):
                rows.append({"ligand": smi, **r, "error": ""})
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    ok_rows = [r for r in rows if r["affinity"] is not None]
    best = {}
    for r in ok_rows:
        if r["ligand"] not in best or r["affinity"] < best[r["ligand"]]["affinity"]:
            best[r["ligand"]] = r

    return {
        "rows": rows,
        "n_ligands": len(ligands),
        "n_success": len(best),
        "best": list(best.values()),
        "pocket": {**pocket, "center_used": c, "size_used": box},
        "engine": engine,
        "elapsed": round(time.time() - t0, 1),
        "receptor_sec": rec_sec,
    }


def manifest() -> dict:
    return {
        "engine": detect_engine(),
        "max_ligands": MAX_LIGANDS,
        "default_size": DEFAULT_SIZE,
        "exhaustiveness_options": [4, 8, 16],
    }
