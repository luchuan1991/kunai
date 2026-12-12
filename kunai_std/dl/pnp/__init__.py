"""即插即用模块库（13 个）：一份清单、一个注册表、一条装配命令。

清单来源
--------
`Plug-and-Play` 清单（GAM/STN/SE/ODConv/FAN/CA/ASFF/CEDNet/SimAM/Triplet/SQR/MedAugment/SAN-SAW），
论文与源码地址逐条核对过：**有两处与二手清单不一致，已按 arXiv 原文更正**

* 第 8 项清单写作 "CFNet（2023）"，arXiv:2302.06052 实为 **CEDNet**（级联编码-解码，清华），
  故本库命名为 :class:`~kunai_std.dl.pnp.fusion.CEDFusion`；
* 第 5 项 FAN 的 arXiv:2204.12451 是 **"Understanding The Robustness in Vision Transformers"**，
  FAN 是其提出的网络族名（Fully Attentional Networks），注意力通道处理只是其中一块，
  本库抽成 2D 可插拔的 :class:`~kunai_std.dl.pnp.attention.FANChannelAttention`。

13 个模块一览
-------------
======== =========== ========================= ============================== ========
key      类别        类                         论文                            装配
======== =========== ========================= ============================== ========
gam      注意力      GAM                       arXiv:2112.05561               挂卷积后
stn      空间变换    SpatialTransformer2d      NeurIPS 2015 (Jaderberg)       前置
se       注意力      SEAttention               CVPR 2018                      挂卷积后
odconv   动态卷积    ODConv2d                  ICLR 2022                      替换卷积
fan      注意力      FANChannelAttention       arXiv:2204.12451               挂卷积后
ca       注意力      CoordAttention            CVPR 2021 (arXiv:2103.02907)   挂卷积后
asff     多尺度融合  ASFF                      arXiv:1911.09516               替换 neck
cednet   多尺度融合  CEDFusion                 arXiv:2302.06052               替换 neck
simam    注意力      SimAM                     ICML 2021                      挂卷积后
triplet  注意力      TripletAttention          arXiv:2010.03045               挂卷积后
sqr      训练策略    SelectiveQueryRecollection arXiv:2212.07593              接检测头
medaugment 数据增强 MedAugment                arXiv:2306.17466               接 dataloader
sansaw   域泛化      SANSAW                    arXiv:2204.00822               挂分割瓶颈
======== =========== ========================= ============================== ========

为什么注册表只有元数据，不 import torch
----------------------------------------
``kunai_std`` 承诺"裸环境（只有 numpy）也能 import 并跑统计线"。
所以本包的 ``__init__`` 只放元数据与工厂函数，真正含 torch 的模块
在 ``get()`` / ``kuai_std.dl.pnp.GAM`` 被访问时才导入。

三种用法
--------
::

    import kunai_std as ks

    # 1) 清单（命令行 / 论文方法段都能直接用）
    ks.dl.pnp.table()

    # 2) 装配到现成骨干（一步搞定）
    model = ks.dl.pnp.enhance(backbone, attn="ca", conv="odconv", stn=True, in_channels=1)

    # 3) 单独用某个模块
    attn = ks.dl.pnp.get("gam", channels=256)
    y = attn(x)
"""
from __future__ import annotations

from dataclasses import dataclass

from . import zoo

__all__ = [
    "PnpSpec", "SPECS", "ATTENTION_KEYS", "list_modules", "table", "get", "build_attn",
    "enhance", "describe", "catalog", "zoo",
]


@dataclass(frozen=True)
class PnpSpec:
    """一个模块的元数据。``channel_arg`` 是"通道数"在该模块构造器里的形参名。"""

    key: str
    family: str
    title: str
    cls: str
    module: str
    channel_arg: str | None
    paper: str
    code: str
    assembly: str
    cost: str
    note: str


SPECS: dict[str, PnpSpec] = {
    s.key: s
    for s in (
        PnpSpec("gam", "注意力", "GAM 全局注意力", "GAM", "attention", "channels",
                "arXiv:2112.05561", "无官方代码（社区实现）", "挂卷积后", "低",
                "通道 + 空间双分支；通道分支用了 (B,H,W,C) 排列上的 MLP"),
        PnpSpec("stn", "空间变换", "STN 空间变换网络", "SpatialTransformer2d", "spatial",
                "in_channels", "NeurIPS 2015 (Jaderberg et al.)",
                "github.com/northBeggar/Plug-and-Play", "前置", "低",
                "可学习仿射/透视校正；恒等初始化，不破坏预训练权重"),
        PnpSpec("se", "注意力", "SE 通道注意力", "SEAttention", "attention", "channels",
                "CVPR 2018 (Hu et al.)", "github.com/hujie-frank/SENet", "挂卷积后", "极低",
                "最便宜的通道重标定，C=256 只多 8.6k 参数，适合当对照组"),
        PnpSpec("odconv", "动态卷积", "ODConv 全维动态卷积", "ODConv2d", "conv", "in_channels",
                "ICLR 2022 (OpenReview DmpCfq6Mg39)", "github.com/OSVAI/ODConv", "替换卷积", "高",
                "参数量 = 标准卷积 × kernel_num；只在 ≤512 通道、小分辨率上开"),
        PnpSpec("fan", "注意力", "FAN 注意力通道处理", "FANChannelAttention", "attention", "dim",
                "arXiv:2204.12451 (NVlabs FAN)", "github.com/NVlabs/FAN", "挂卷积后", "低",
                "提升对噪声/模糊/压缩的鲁棒性，对应「多中心扫描仪差异」场景"),
        PnpSpec("ca", "注意力", "CA 坐标注意力", "CoordAttention", "attention", "inp",
                "CVPR 2021 (arXiv:2103.02907)", "github.com/houqb/CoordAttention", "挂卷积后", "低",
                "保留位置信息，适合「位置即病理」的场景（肺结节分叶、眼底分区）"),
        PnpSpec("asff", "多尺度融合", "ASFF 自适应空间特征融合", "ASFF", "fusion", None,
                "arXiv:1911.09516", "github.com/GOATmessi7/ASFF", "替换 neck", "中",
                "逐像素 softmax 权重，检测/分割常用；整图分类收益有限"),
        PnpSpec("cednet", "多尺度融合", "CEDNet 级联多尺度融合", "CEDFusion", "fusion", None,
                "arXiv:2302.06052 (CEDNet, 非 CFNet)", "github.com/zhanggang001/CEDNet",
                "替换 neck", "中", "高层特征回头引导低层，逐级融合而非末端一次融合"),
        PnpSpec("simam", "注意力", "SimAM 无参注意力", "SimAM", "attention", None,
                "ICML 2021 (PMLR v139)", "github.com/ZjjConan/SimAM", "挂卷积后", "零参数",
                "零可学习参数，小样本过拟合风险最低，缺省首选"),
        PnpSpec("triplet", "注意力", "Triplet 三重注意力", "TripletAttention", "attention", None,
                "arXiv:2010.03045", "github.com/landskape-ai/triplet-attention", "挂卷积后", "中",
                "三平面交叉注意力，比 SE 慢（3 次 7×7 卷积）"),
        PnpSpec("sqr", "训练策略", "SQR 选择性查询回收", "SelectiveQueryRecollection", "query", "dim",
                "arXiv:2212.07593", "无官方代码（MMDetection 系复现多）", "接检测头", "极低",
                "逐层监督 DETR 类检测器，小目标 + 少标注收益明显"),
        PnpSpec("medaugment", "数据增强", "MedAugment 医学增强", "MedAugment", "augment", None,
                "arXiv:2306.17466", "github.com/NUS-Tim/MedAugment", "接 dataloader", "零参数",
                "禁用竖直翻转等破坏解剖先验的操作；子策略搜索未包含"),
        PnpSpec("sansaw", "域泛化", "SAN-SAW 语义感知归一化 + 白化", "SANSAW", "spatial",
                "num_classes", "arXiv:2204.00822 (CVPR 2022 Oral)",
                "github.com/leolyj/SAN-SAW", "挂分割瓶颈", "中高",
                "多中心分割去扫描仪差异；白化要做 C×C Cholesky，建议 C≤128"),
    )
}

#: 可注入注意力的名字（与 :mod:`.inject` 一致）
ATTENTION_KEYS = ("se", "gam", "ca", "simam", "triplet", "fan")

#: 类名 → (子模块名, 属性名)，供 ``ks.dl.pnp.GAM`` 这种写法用
_CLASS_MAP = {s.cls: (s.module, s.cls) for s in SPECS.values()}


def list_modules(family: str | None = None) -> list[PnpSpec]:
    """返回模块清单（可按 ``family`` 过滤：注意力/动态卷积/多尺度融合/…）。"""
    items = list(SPECS.values())
    return [s for s in items if s.family == family] if family else items


def table():
    """清单转 DataFrame（写论文方法段、给医生看都合适）。"""
    import pandas as pd

    rows = [
        {
            "key": s.key, "类别": s.family, "模块": s.title, "类名": s.cls,
            "论文": s.paper, "装配": s.assembly, "开销": s.cost, "备注": s.note,
        }
        for s in SPECS.values()
    ]
    return pd.DataFrame(rows)


def get(key: str, channels: int | None = None, **kwargs):
    """按 key 构造模块实例。

    Args:
        key: :data:`SPECS` 里的键（``se`` / ``gam`` / ``odconv`` …）。
        channels: 通道数。会自动映射到该模块构造器的对应形参
            （SE 用 ``channels``、CA 用 ``inp``、ODConv 用 ``in_channels``…）。
        **kwargs: 其余构造参数，如 ``reduction=8``、``kernel_num=2``。
    """
    import importlib

    key = key.lower().strip()
    if key not in SPECS:
        raise KeyError(f"未知模块 {key}，可选：{sorted(SPECS)}")
    spec = SPECS[key]
    mod = importlib.import_module(f"{__name__}.{spec.module}")
    cls = getattr(mod, spec.cls)
    if channels is not None and spec.channel_arg:
        kwargs.setdefault(spec.channel_arg, channels)
    return cls(**kwargs)


def build_attn(key: str, channels: int):
    """构造"输入输出同形状"的注意力模块（注入用）。"""
    if key not in ATTENTION_KEYS:
        raise KeyError(f"{key} 不是可注入的注意力，可选：{ATTENTION_KEYS}")
    return get(key, channels=channels)


def enhance(model, **kwargs):
    """装配入口，见 :func:`kunai_std.dl.pnp.inject.enhance_model`。"""
    from .inject import enhance_model

    return enhance_model(model, **kwargs)


def describe(model) -> dict:
    """统计模型里装了什么（参数量、注意力层数、动态卷积层数）。"""
    from .inject import describe as _describe

    return _describe(model)


def catalog():
    """把本库自实现（13 项）与上游迁入（82 项）合成一张表，按来源标注。

    写论文方法段时用它核对"我到底用了哪个实现"：
    ``来源`` 列区分 `本库自实现` 与 `上游原样迁入`，后者带 MIT 版权与原始路径。
    """
    import pandas as pd

    mine = table().rename(columns={"类别": "系列", "模块": "主类"})
    mine["key"] = "pnp/" + mine["key"]
    mine["来源"] = "本库自实现"
    mine["依赖"] = "仅 torch"
    mine["自测块"] = "有"

    upstream = zoo.table()
    upstream["key"] = "zoo/" + upstream["key"]
    upstream["来源"] = "上游原样迁入（MIT）"

    cols = ["key", "来源", "系列", "主类", "依赖", "自测块"]
    return pd.concat([mine[cols], upstream[cols]], ignore_index=True)


def __getattr__(name: str):
    """``ks.dl.pnp.GAM`` 这类访问触发懒导入（保持"无 torch 也能 import"）。"""
    if name in _CLASS_MAP:
        import importlib

        mod_name, attr = _CLASS_MAP[name]
        return getattr(importlib.import_module(f"{__name__}.{mod_name}"), attr)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
