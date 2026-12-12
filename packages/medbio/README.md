# medbio — 组学生物信息模块

> 对应资产库第二十八、三十五、三十九、八十四、九十五章。lncRNA/mRNA 组学分析工具层。

## 模块

| 模块 | 功能 | 对应资产库 |
|------|------|-----------|
| `diff_expression.py` | 差异表达（fold change + Welch t 检验） | 二十八/八十四 |
| `cerna.py` | ceRNA 网络（共享 miRNA 的 lncRNA-mRNA 竞争内源） | 八十四 |
| `wgcna.py` | WGCNA（软阈值 + TOM + 模块聚类） | 三十九 |
| `survival.py` | LASSO-Cox 预后签名 | 八十四 |
| `enrichment.py` | ssGSEA 简化富集分析 | 二十八 |
| `demo.py` | 端到端演示 | — |

## 快速开始

```python
from medbio.demo import demo()
```

## 依赖

numpy / scipy / scikit-learn（Cox 偏似然用 scipy 优化，无需 lifelines）
