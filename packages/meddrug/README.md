# meddrug — 药物 AI 工具包

对应资产库 **第三十一、三十五、三十六、三十七、七十一章**。核心零重依赖（仅 numpy），
RDKit/scikit-learn/scipy/networkx 为可选增强。

## 模块

| 模块 | 功能 | 资产库章节 |
|------|------|-----------|
| `fingerprint.py` | 分子指纹（ECFP/Morgan、MACCS）+ Tanimoto 相似性 | 三十六 |
| `qsar.py` | QSAR 构效关系建模（PLSR/Ridge，指纹→活性） | 三十六 |
| `network_pharmacology.py` | 网络药理学：成分-靶点-疾病网络、网络邻近性、RWR | 三十七 |
| `drug_repurpose.py` | 药物重定位：扰动谱相似性（CMap 范式） | 三十五 |
| `herb_compat.py` | 中西药配伍互斥（十八反/十九畏） | 三十七 |

## 快速开始

```bash
python -m meddrug.demo
```

```python
from meddrug import morgan_fingerprint, tanimoto
fp1 = morgan_fingerprint("CCO")   # 乙醇
fp2 = morgan_fingerprint("CCCCO") # 正丁醇
print(tanimoto(fp1, fp2))
```

## 依赖说明

- **核心**：numpy（必装）
- **分子指纹真实版**：RDKit（未装时退化为 SMILES n-gram 哈希，简化演示版）
- **QSAR/网络**：scikit-learn、scipy、networkx
