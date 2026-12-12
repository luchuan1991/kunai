"""中医命名实体识别（NER）。

对应资产库第八十六章「中医 NER 方案」。规则 + 词典实现（零重依赖），
可后续接入 LLM（Qwen）零样本抽取或 TCMNER 预训练模型增强。

用法：
    from medkg import TCMNER
    ner = TCMNER()
    entities = ner.extract("患者月经后期，腰酸，舌淡胖，脉沉细，右归丸加减")
    # [("月经后期","症状"), ("腰酸","症状"), ("舌淡胖","舌象"),
    #  ("脉沉细","脉象"), ("右归丸","方剂")]
"""

from typing import List, Tuple


class TCMNER:
    """规则 + 词典的中医命名实体识别。"""

    def __init__(self, custom_lexicon: dict = None):
        # 内置词典：证型/症状/舌象/脉象/方剂关键词
        self._lexicon = {
            "证型": [
                "肾阳虚", "肾阴虚", "气阴两虚", "脾肾阳虚", "湿热内蕴",
                "瘀血证", "湿阻证", "痰热腑实", "肝郁气滞", "血瘀证",
            ],
            "症状": [
                "腰酸", "乏力", "水肿", "泡沫尿", "尿少", "畏寒", "口干",
                "纳差", "便溏", "月经后期", "月经量少", "痛经", "夜尿多",
            ],
            "舌象": [
                "舌淡", "舌红", "舌胖", "舌暗", "舌有齿痕", "舌淡胖",
                "苔白", "苔黄", "苔腻", "苔薄", "苔厚腻", "舌下络脉瘀",
            ],
            "脉象": [
                "脉沉", "脉细", "脉弦", "脉数", "脉滑", "脉弱", "脉沉细",
                "脉沉弦", "脉涩",
            ],
            "方剂": [
                "右归丸", "左归丸", "四君子汤", "真武汤", "参芪地黄汤",
                "五苓散", "桃红四物汤", "三芪祛湿方", "通腑泄热导痰汤",
            ],
        }
        if custom_lexicon:
            for k, v in custom_lexicon.items():
                self._lexicon.setdefault(k, []).extend(v)

    def extract(self, text: str) -> List[Tuple[str, str]]:
        """从文本抽取 (实体, 类型) 列表。长词优先，避免子串误匹配。"""
        result = []
        for etype, words in self._lexicon.items():
            # 按长度降序匹配，避免"脉沉"先于"脉沉细"命中
            for w in sorted(words, key=len, reverse=True):
                if w in text:
                    result.append((w, etype))
                    # 已匹配的词从文本中移除，避免重复
                    text = text.replace(w, "▁" * len(w), 1)
        return result
