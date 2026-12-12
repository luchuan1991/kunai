"""ceRNA 网络构建。

对应资产库第八十四章。基于"共享 miRNA"的竞争内源 RNA（ceRNA）假说：
两个 lncRNA/mRNA 共享越多 miRNA 结合位点，越可能互为 ceRNA（竞争关系）。

简化实现：给定 lncRNA/mRNA 的 miRNA 靶向关系，构建共享 miRNA 的 ceRNA 对。

用法：
    from medbio.cerna import build_cerna_network
    network = build_cerna_network(targets)
    # targets: {基因名: {miRNA1, miRNA2, ...}}
    # 返回：[(基因A, 基因B, 共享miRNA数), ...]
"""

from typing import Dict, List, Set, Tuple


def build_cerna_network(targets: Dict[str, Set[str]],
                        min_shared: int = 2) -> List[Tuple[str, str, int]]:
    """构建 ceRNA 网络：共享 >= min_shared 个 miRNA 的基因对。

    targets: 基因 -> 其被靶向的 miRNA 集合
    min_shared: 最少共享 miRNA 数（默认 2，减少假阳性）
    返回：[(基因A, 基因B, 共享miRNA数), ...] 按共享数降序。
    """
    genes = list(targets.keys())
    edges = []
    for i in range(len(genes)):
        for j in range(i + 1, len(genes)):
            a, b = genes[i], genes[j]
            shared = targets[a] & targets[b]
            if len(shared) >= min_shared:
                edges.append((a, b, len(shared)))
    edges.sort(key=lambda x: -x[2])
    return edges
