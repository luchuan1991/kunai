"""关系抽取（Relation Extraction）。

对应资产库第八十六章「关系抽取」。规则 + 共现实现（零重依赖）。
从 (实体, 类型) 列表抽取三元组关系：
  - 证型 + 症状 → 证-症（hasSymptom）
  - 方剂 + 证型/症状 → 方-证/方-症
  - 症状 + 舌象/脉象 → 同属一个证候的证据（共现）

用法：
    from medkg import RelationExtractor
    rex = RelationExtractor()
    triples = rex.extract(entities)
    # [("肾阳虚","证-症","腰酸"), ("右归丸","方-证","肾阳虚"), ...]
"""

from typing import List, Tuple


class RelationExtractor:
    """规则 + 共现的关系抽取。"""

    # 关系抽取规则：(主语类型, 关系, 宾语类型)
    _RULES = [
        ("证型", "证-症", "症状"),
        ("证型", "证-舌象", "舌象"),
        ("证型", "证-脉象", "脉象"),
        ("方剂", "方-证", "证型"),
        ("方剂", "方-症", "症状"),
        ("证型", "证-证", "证型"),   # 多证型共现
    ]

    def extract(self, entities: List[Tuple[str, str]]) -> List[Tuple[str, str, str]]:
        """从实体列表抽取三元组 (主语, 关系, 宾语)。"""
        triples = []
        by_type = {}
        for name, etype in entities:
            by_type.setdefault(etype, []).append(name)

        for subj_type, rel, obj_type in self._RULES:
            for s in by_type.get(subj_type, []):
                for o in by_type.get(obj_type, []):
                    if s == o:      # 排除自环
                        continue
                    triples.append((s, rel, o))
        return triples
