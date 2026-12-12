# -*- coding: utf-8 -*-
"""
矩形进化树（rectangular phylogram）—— 等价实现生信平台「微生物生信 > 矩形进化树」

输入：Newick 格式字符串（支持分支长度、内部节点标签、缺失末尾分号）
输出：标准 phylogram（叶末端按累积枝长定位，可直接读 branch length）
      以及叶对齐 cladogram 备选版
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np

NEWICK = ("(((((((A:4,B:4):6,C:5):8,D:6):3,E:21):10,((F:4,G:12):14,H:8):13):13,"
          "((I:5,J:2):30,(K:11,L:11):2):17):4,M:56)")


@dataclass
class Node:
    name: str = ""
    length: float = 0.0
    children: list["Node"] = field(default_factory=list)
    parent: "Node | None" = None
    # 计算字段
    depth: float = 0.0      # 到根的距离
    y: float = 0.0          # 叶序位置
    is_leaf: bool = False


class NewickParser:
    def __init__(self, text: str):
        self.s = text.strip().rstrip(";").strip()
        self.i = 0

    def parse(self) -> Node:
        node = self._subtree()
        return node

    def _subtree(self) -> Node:
        node = Node()
        if self.s[self.i] == "(":
            self.i += 1
            while True:
                child = self._subtree()
                child.parent = node
                node.children.append(child)
                if self.s[self.i] == ",":
                    self.i += 1
                    continue
                if self.s[self.i] == ")":
                    self.i += 1
                    break
                raise ValueError(f"Newick 解析失败，位置 {self.i}: {self.s[self.i:self.i+20]}")
        # 读标签
        start = self.i
        while self.i < len(self.s) and self.s[self.i] not in ",():":
            self.i += 1
        node.name = self.s[start:self.i].strip().strip("'\"")
        # 读枝长
        if self.i < len(self.s) and self.s[self.i] == ":":
            self.i += 1
            start = self.i
            while self.i < len(self.s) and self.s[self.i] not in ",()":
                self.i += 1
            try:
                node.length = float(self.s[start:self.i])
            except ValueError:
                node.length = 0.0
        return node


def annotate(root: Node) -> list[Node]:
    """后序：累计到根距离；叶按先序排序赋 y。"""
    leaves: list[Node] = []

    def walk(n: Node, d: float):
        n.depth = d + n.length
        if not n.children:
            n.is_leaf = True
            leaves.append(n)
        for c in n.children:
            walk(c, n.depth)

    walk(root, 0.0)
    for k, lf in enumerate(leaves):
        lf.y = -float(k)                      # 从上到下
    # 内部节点 y = 子节点 y 均值
    def set_y(n: Node):
        for c in n.children:
            set_y(c)
        if n.children:
            n.y = float(np.mean([c.y for c in n.children]))
    set_y(root)
    return leaves


def tree_height(root: Node) -> float:
    return max(n.depth for n in iter_nodes(root))


def iter_nodes(n: Node):
    yield n
    for c in n.children:
        yield from iter_nodes(c)


def count_leaves(n: Node) -> int:
    return sum(1 for x in iter_nodes(n) if x.is_leaf)


def assign_groups(root: Node, max_size: int = 5) -> dict[str, int]:
    """自顶向下切分出可着色的支系：叶数 > max_size 的节点继续细分。"""
    groups: list[Node] = []

    def split(n: Node):
        nl = count_leaves(n)
        if nl > max_size and len(n.children) >= 2:
            for c in n.children:
                split(c)
        else:
            groups.append(n)

    split(root)
    mapping: dict[str, int] = {}
    for gi, g in enumerate(groups):
        for x in iter_nodes(g):
            if x.is_leaf:
                mapping[x.name] = gi
    return mapping


def main():
    root = NewickParser(NEWICK).parse()
    leaves = annotate(root)
    H = tree_height(root)
    grp = assign_groups(root, max_size=5)
    print(f"叶节点数: {len(leaves)}  树高(最大根距): {H:.1f}  分组数: {len(set(grp.values()))}")
    for lf in leaves:
        print(f"  {lf.name}\t根距={lf.depth:.1f}\t末端枝长={lf.length:.1f}\tclade={grp[lf.name]}")
    # 保存中间结构，供绘图脚本使用
    out = Path(r"D:\kunai\data\进化树_output")
    out.mkdir(parents=True, exist_ok=True)
    (out / "tree_newick.txt").write_text(NEWICK + ";", encoding="utf-8")
    rows = [f"{lf.name}\t{lf.depth:.4f}\t{lf.length:.4f}\t{grp[lf.name]}" for lf in leaves]
    (out / "tip_distances.tsv").write_text("tip\tdepth_from_root\tterminal_branch\tclade\n" +
                                           "\n".join(rows), encoding="utf-8")
    print("\n输出:", out)


if __name__ == "__main__":
    main()
