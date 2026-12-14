"""分析工具示例。快照保留数据库查询记录，所有统计、聚合和出图仍走正常入口。"""
import gzip
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
SMILES = "CC(=O)Nc1ccc(O)cc1\nCC(=O)Oc1ccccc1C(=O)O\nCn1c(=O)c2c(ncn2C)n(C)c1=O"


def snapshot(name: str) -> dict:
    if name not in {"target", "disease", "ppi"}:
        raise ValueError("未知示例库")
    path = Path(__file__).parent / "data" / f"example_{name}.json.gz"
    try:
        with gzip.open(path, "rt", encoding="utf-8") as src:
            return json.load(src)
    except (OSError, ValueError, EOFError) as exc:
        raise ValueError("本地示例库缺失或损坏，请检查安装数据") from exc


def example(tool: str) -> dict:
    if tool in {"admet", "absorbed", "pbpk"}:
        return {"smiles": SMILES, "source": "本地示例 · 3 个化合物"}
    if tool == "target-calc":
        db = snapshot("target")
        return {"smiles": db["smiles"], "source": db["source"]}
    if tool == "disease-target":
        db = snapshot("disease")
        return {"name": db["name"], "symbols": list(db["reverse"]),
                "genes": snapshot("ppi")["genes"], "source": db["source"]}
    if tool in {"enrich", "ppi"}:
        db = snapshot("ppi")
        return {"genes": db["genes"], "source": db["source"] if tool == "ppi" else "本地示例 · 40 个人类基因"}
    if tool == "docking":
        pdb = (DATA / "_derived/pdb/3PTB.pdb").read_text(encoding="utf-8")
        return {"pdb": pdb, "ligand": "NC(=N)c1ccccc1", "source": "RCSB 3PTB · 原配体回对接示例"}
    if tool == "drug-target":
        sequence = (Path(__file__).parent / "data/P35354.fasta").read_text(encoding="utf-8")
        return {"smiles": SMILES.splitlines()[0], "sequence": sequence,
                "source": "UniProt P35354 · 已知作用记录与序列特征"}
    if tool == "formula":
        return {"herbs": "党参, 川芎, 当归, 炙甘草, 熟地黄, 白芍, 茯苓, 阿胶, 黄芪",
                "source": "HERB · 九味方组成示例"}
    if tool == "virtual-ko":
        return {"sample": "sample1", "gene": "NOS2", "source": "内置单细胞样本 · 网络模拟"}
    if tool == "scrna":
        return {"dataset": "builtin:单细胞流程", "source": "内置 10x 数据 · 抽样上限 1,500 个细胞"}
    if tool == "consilia":
        # 固定的合成表涵盖剂量、两类证候和共现关系，支持各页签共用一批样本。
        import random
        rng = random.Random(42)
        lines = ["药物,疾病,证候"]
        groups = [("示例甲", "证型一", ["黄芪", "党参", "白术", "茯苓"]),
                  ("示例乙", "证型二", ["当归", "白芍", "川芎", "熟地黄"])]
        for disease, syndrome, main in groups:
            for _ in range(24):
                herbs = rng.sample(main, 3) + rng.sample(["甘草", "陈皮", "山药", "茯神"], 2)
                values = "、".join(f"{h}{rng.randint(3, 12)}g" for h in herbs)
                lines.append(f"{values},{disease},{syndrome}")
        return {"source": "48 条合成医案 · 剂量仅为统计测试值", "csv": "\n".join(lines)}
    raise KeyError(tool)

