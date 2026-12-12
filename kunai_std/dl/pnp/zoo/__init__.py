"""上游模块全集（82 个）：External-Attention-pytorch 原样迁入 + 依赖分级。

与 `pnp` 主注册表的分工
------------------------
* `kunai_std.dl.pnp`（13 项）：**本库自实现**、有形状/数值测试、可直接装配到骨干；
* `kunai_std.dl.pnp.zoo`（82 项）：**上游代码原样迁入**，覆盖更广（含 24 个骨干），
  但质量与依赖由上游决定，只做"能用/不能用"的实测标注，不做二次担保。

用法
----
::

    import kunai_std as ks

    ks.dl.pnp.zoo.summary()                 # {'attention': 38, 'backbone': 29, ...}
    ks.dl.pnp.zoo.table("attention")        # 注意力 38 项的清单
    ks.dl.pnp.zoo.get("attention/ECA", channels=512)   # 直接构造上游类
    ks.dl.pnp.zoo.find("halo")              # 模糊查名字

依赖标记
--------
* 空：只需 torch（`zoo/_compat.py` 已把 timm 工具函数垫平）
* `einops`：`pip install einops`
* `timm`：必须真 timm（用到了 timm 内部 builder / 整模型），本库**不假装兼容**

代码来源与许可证见 :mod:`.NOTICE.md`（MIT, Copyright (c) 2021 xmu-xiaoma666）。
"""
from __future__ import annotations

import importlib
import importlib.util
import json
from pathlib import Path

__all__ = [
    "ZOO", "SERIES", "list_zoo", "table", "summary", "available", "get", "load",
    "find", "classes",
]

_HERE = Path(__file__).resolve().parent
ZOO: dict[str, dict] = json.loads((_HERE / "_manifest.json").read_text(encoding="utf-8"))

#: 系列 → 中文名（顺序即展示顺序）
SERIES = {
    "attention": "注意力",
    "backbone": "骨干网络",
    "conv": "卷积/动态卷积",
    "mlp": "MLP 结构",
    "rep": "重参数化",
}


def list_zoo(series: str | None = None, needs: str | None = None) -> list[dict]:
    """按系列 / 依赖过滤，返回清单（每项含 key/series/cls/needs/module）。"""
    items = []
    for key, spec in ZOO.items():
        if series and spec["series"] != series:
            continue
        if needs and needs not in spec["needs"]:
            continue
        items.append({"key": key, **spec})
    return items


def table(series: str | None = None):
    """清单转 DataFrame（列：key/系列/主类/依赖/自测块）。"""
    import pandas as pd

    rows = [
        {
            "key": s["key"], "系列": SERIES.get(s["series"], s["series"]),
            "主类": s["cls"] or "（函数式）",
            "依赖": ",".join(s["needs"]) or "仅 torch",
            "自测块": "有" if s["has_selftest"] else "无",
        }
        for s in list_zoo(series=series)
    ]
    return pd.DataFrame(rows)


def summary() -> dict:
    """各系列数量与依赖分布（一眼看清 82 个里有多少真能跑）。"""
    out: dict[str, object] = {}
    for series, cn in SERIES.items():
        items = list_zoo(series=series)
        out[series] = {
            "名称": cn,
            "总数": len(items),
            "仅 torch": sum(1 for i in items if not i["needs"]),
            "需 einops": sum(1 for i in items if "einops" in i["needs"]),
            "需 timm": sum(1 for i in items if "timm" in i["needs"]),
        }
    out["总计"] = len(ZOO)
    return out


def available(key: str) -> tuple[bool, str]:
    """检查该模块能否导入（只查依赖，不真跑前向）。"""
    spec = _spec(key)
    missing = [p for p in spec["needs"] if importlib.util.find_spec(p) is None]
    if missing:
        return False, f"缺依赖：{', '.join(missing)}"
    return True, "就绪"


def load(key: str):
    """导入并返回模块对象（不实例化）。"""
    return importlib.import_module(_spec(key)["module"])


def classes(key: str) -> list[str]:
    """该文件里定义的全部类名（上游文件常有多个辅助类）。"""
    return list(_spec(key)["classes"])


def get(key: str, **kwargs):
    """构造主类实例。``key`` 形如 ``attention/ECA``、``backbone/swin_transformer``。"""
    spec = _spec(key)
    if not spec["cls"]:
        raise ValueError(f"{key} 没有主类（函数式模块），请用 load('{key}') 取模块")
    return getattr(load(key), spec["cls"])(**kwargs)


def find(*keywords: str) -> list[str]:
    """按关键字模糊查 key（大小写不敏感）。"""
    kws = [k.lower() for k in keywords]
    return [k for k in ZOO if all(kw in k.lower() for kw in kws)]


def _spec(key: str) -> dict:
    if key in ZOO:
        return ZOO[key]
    # 允许省略系列前缀：'ECA' → 'attention/ECA'
    hits = [k for k in ZOO if k.split("/")[-1].lower() == key.lower()]
    if len(hits) == 1:
        return ZOO[hits[0]]
    if len(hits) > 1:
        raise KeyError(f"{key} 有歧义，候选：{hits}")
    raise KeyError(f"未知模块 {key}，用 find('关键字') 查，或 list_zoo() 看全集")
