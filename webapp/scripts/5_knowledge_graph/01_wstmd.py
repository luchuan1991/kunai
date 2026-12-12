"""WSTMD — 中医知识引导的弱监督多任务检测（KG 侧接入 medkg）。

演示两部分：
1. KG 链路（接入 medkg）：病案文本 → NER → 关系抽取 → 建图 → 多跳推理
2. WSTMD 网络骨架：知识嵌入 + 弱监督检测头（多任务学习部分，需 torch）
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _paths  # noqa: F401  加入平台核心库路径

from medkg.ner import TCMNER
from medkg.relation_extraction import RelationExtractor
from medkg.kg_build import KnowledgeGraph
from medkg.graphrag import GraphRAG

# 1. KG 完整链路（接入 medkg）
text = "患者月经后期，腰酸，夜尿多，舌淡胖，脉沉细。辨证肾阳虚，治以右归丸加减。"

ner = TCMNER()
entities = ner.extract(text)
print("【实体识别】", entities)

rex = RelationExtractor()
triples = rex.extract(entities)
print("【关系抽取】", triples)

kg = KnowledgeGraph()
kg.add_triples(triples)
print(f"【建图】节点 {kg.stats['nodes']} 个，边 {kg.stats['edges']} 条")

rag = GraphRAG(kg)
result = rag.reason("右归丸", "腰酸")
print("【多跳推理：右归丸 → 腰酸】")
print(rag.format_for_llm(result))


# 2. WSTMD 网络骨架（弱监督检测头，需 torch）
try:
    import torch
    import torch.nn as nn

    class WSTMD(nn.Module):
        """Weakly Supervised TCM Knowledge-guided Multi-task Detector."""

        def __init__(self, num_classes=10, kg_dim=200):
            super().__init__()
            self.backbone = nn.Sequential(
                nn.Conv2d(3, 64, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d(1))
            self.fc_backbone = nn.Linear(64, 512)
            self.kg_proj = nn.Linear(kg_dim, 512)
            self.classifier = nn.Linear(512, num_classes)
            self.detector = nn.Sequential(nn.Linear(512, 256), nn.ReLU(), nn.Linear(256, 4))

        def forward(self, x, kg_embedding):
            feat = self.fc_backbone(self.backbone(x).flatten(1))
            fused = feat + 0.3 * self.kg_proj(kg_embedding)
            return self.classifier(fused), torch.sigmoid(self.detector(fused))

    model = WSTMD(num_classes=5)
    x = torch.randn(2, 3, 224, 224)
    kg_emb = torch.randn(2, 200)
    cls_out, det_out = model(x, kg_emb)
    print(f"\n【WSTMD】分类输出 {cls_out.shape}，检测输出 {det_out.shape}")
    print(f"  参数量: {sum(p.numel() for p in model.parameters()):,}")
except ImportError:
    print("\n【WSTMD】弱监督检测头需安装 torch（pip install torch）后运行。")
