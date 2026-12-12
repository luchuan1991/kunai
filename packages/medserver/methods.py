"""方法卡注册表：后端唯一的知识源，前端只能看到白名单字段。

这是「代码保护」里最容易被忽略、但实际最有效的一层
--------------------------------------------------
把方法清单写在 Python 里，前端 resource 里就一定有它；前端代码是可读的，
一旦反编译，你的方法体系、参数空间、阈值全部暴露。

反过来，清单由服务端下发、实现留在服务端，前端的 JS 里就只剩
「拉清单 → 渲染表单 → 提交」，抄走前端等于抄走一个空壳。

:meth:`MethodCard.public_view` 用**白名单**而不是黑名单：后加字段默认不下发，
不会因为忘记排除 ``impl`` 而泄露实现路径。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Engine = Literal["local", "cloud", "llm"]


class MethodNotFound(KeyError):
    """客户端请求了不存在或无权限的方法卡。"""


@dataclass(frozen=True)
class Field:
    """方法卡的一个输入项。前端据此渲染表单，不做任何业务校验。"""

    name: str
    label: str
    type: Literal["file", "number", "text", "select", "bool"] = "text"
    required: bool = True
    default: Any = None
    options: tuple[str, ...] = ()
    hint: str = ""

    def public_view(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "type": self.type,
            "required": self.required,
            "default": self.default,
            "options": list(self.options),
            "hint": self.hint,
        }


@dataclass(frozen=True)
class MethodCard:
    id: str
    title: str
    category: str
    engine: Engine
    feature: str                      # 授权模块名，如 meddl / medstat
    inputs: tuple[Field, ...] = ()
    min_gpu_gb: float = 0.0           # 0 表示纯 CPU
    est_minutes: float = 1.0
    description: str = ""
    visibility: Literal["public", "licensed"] = "licensed"
    impl: str = field(default="", repr=False)   # 内部实现引用，永不下发

    def public_view(self) -> dict[str, Any]:
        """下发给前端的字段。**只加白名单，不加例外。**"""
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "engine": self.engine,
            "feature": self.feature,
            "min_gpu_gb": self.min_gpu_gb,
            "est_minutes": self.est_minutes,
            "description": self.description,
            "inputs": [f.public_view() for f in self.inputs],
        }


class MethodRegistry:
    def __init__(self) -> None:
        self._cards: dict[str, MethodCard] = {}

    def register(self, card: MethodCard) -> None:
        if card.id in self._cards:
            raise ValueError(f"方法卡重复注册：{card.id}")
        self._cards[card.id] = card

    def get(self, method_id: str, features: tuple[str, ...] | None = None) -> MethodCard:
        card = self._cards.get(method_id)
        if card is None:
            raise MethodNotFound(method_id)
        if features is not None and card.feature and card.feature not in features:
            raise MethodNotFound(method_id)
        return card

    def list(self, features: tuple[str, ...] | None = None) -> list[MethodCard]:
        out = []
        for card in self._cards.values():
            if features is not None and card.feature and card.feature not in features:
                continue
            out.append(card)
        return sorted(out, key=lambda c: (c.category, c.id))

    def get_or_none(self, method_id: str) -> MethodCard | None:
        """不过滤权限的查找，供后端内部（任务执行）使用。"""
        return self._cards.get(method_id)

    def ids(self) -> list[str]:
        return list(self._cards)


REGISTRY = MethodRegistry()


def _register_builtin() -> None:
    """内置方法卡。实现路径写 ``impl``，只在服务端可见。"""
    cards = [
        MethodCard(
            id="cox.multivariable",
            title="多因素 Cox 回归",
            category="生存分析",
            engine="local",
            feature="medstat",
            description="含 PH 假定检验、时依协变量、列线图",
            inputs=(
                Field("data", "数据文件（csv）", "file", hint="须含 time / status 列"),
                Field("time", "随访时间列", "text", default="time"),
                Field("status", "结局列", "text", default="status"),
                Field("vars", "自变量（逗号分隔）", "text"),
            ),
            impl="kunai.medstat.survival.cox_multivariable",
        ),
        MethodCard(
            id="radiomics.extract",
            title="影像组学特征提取",
            category="影像组学",
            engine="local",
            feature="medradiomics",
            est_minutes=6.0,
            description="IBSI 合规特征集，CPU 可跑",
            inputs=(
                Field("images", "影像目录（DICOM/NIfTI）", "file"),
                Field("masks", "ROI 掩膜目录", "file"),
                Field("bin_width", "灰度离散化宽度", "number", default=25),
            ),
            impl="kunai.medradiomics.pipeline.extract_batch",
        ),
        MethodCard(
            id="dl.resnet_train",
            title="ResNet 影像分类训练",
            category="深度学习",
            engine="cloud",
            feature="meddl",
            min_gpu_gb=12,
            est_minutes=40.0,
            description="无本地显卡时自动走云端算力",
            inputs=(
                Field("dataset", "数据集目录", "file"),
                Field("epochs", "训练轮数", "number", default=50),
                Field("backbone", "骨干网络", "select", default="resnet50",
                      options=("resnet18", "resnet50", "efficientnet_b0")),
            ),
            impl="kunai.meddl.vision.train_classifier",
        ),
        MethodCard(
            id="multimodal.fusion",
            title="三模态预后融合",
            category="多模态",
            engine="cloud",
            feature="meddl",
            min_gpu_gb=24,
            est_minutes=60.0,
            description="病理 + 转录组 + 病历交叉注意力融合",
            inputs=(
                Field("pathology", "病理特征矩阵", "file"),
                Field("omics", "转录组矩阵", "file"),
                Field("clinical", "病历表", "file"),
            ),
            impl="kunai.meddl.multimodal.cross_attention",
        ),
        MethodCard(
            id="llm.entity_extract",
            title="病历实体抽取",
            category="大模型",
            engine="llm",
            feature="medllm",
            est_minutes=0.5,
            description="证候/方药/剂量结构化，结果需人工终审",
            inputs=(
                Field("text", "病历文本", "text"),
                Field("schema", "目标字段（逗号分隔）", "text", default="证候,方药,剂量"),
            ),
            impl="kunai.medllm.extract.structured",
        ),
    ]
    for card in cards:
        REGISTRY.register(card)


_register_builtin()
