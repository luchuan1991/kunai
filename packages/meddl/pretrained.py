# -*- coding: UTF-8 -*-
"""
meddl.pretrained — 预训练权重大本营（Model Hub）桥接

把 ``pretrain/`` 权重大本营接入 meddl：架构在 ``meddl.backbones``，
权重在 ``pretrain/``，本模块是二者之间的"接线"。

设计约定（对齐平台）：
  - 懒加载：``import meddl.pretrained`` 不触发 torch / backbones / MANIFEST，
    首次调用具体函数时才加载权重大本营，无 GPU / 未装 torch 环境亦可安全导入；
  - 全部能力转发自 ``pretrain.load_pretrained``，避免逻辑重复（单一实现）；
  - 离线优先：``load(key, ...)`` 从本地权重大本营加载，替代 meddl 的
    ``load_state_dict_from_url`` 运行时联网下载（见 backbones/models/utils.py）；
  - 彻底离线化：``patch_offline()`` 把 meddl 内部所有 ``pretrained=True`` 的
    官方 URL 请求重定向到本地 MANIFEST，本地没有的 URL 仍按原逻辑联网回退。

示例：
  from meddl import pretrained
  pretrained.hub_info()                 # 大本营概况（无需 torch）
  pretrained.verify("lenet")            # sha256 校验（无需 torch）
  model = pretrained.load("resnet50")   # torchvision 构建 + 本地权重加载
  model = pretrained.load("vit3d", image_size=224, image_patch_size=16,
                          frames=16, frame_patch_size=2, num_classes=4,
                          dim=192, depth=12, heads=3, mlp_dim=768)

  # 彻底离线化：此后 backbones 的 pretrained=True 全部走本地权重
  pretrained.patch_offline()
  from backbones.models.resnet import resnet50   # noqa: E402
  model = resnet50(pretrained=True)              # 本地加载，0 联网
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

# 定位 kunai 仓库根（E:/kunai）：本文件位于 packages/meddl/pretrained.py
_THIS = Path(__file__).resolve()
_KUNAI_ROOT = _THIS.parents[2] if _THIS.name == "pretrained.py" else None


def _locate_pretrain() -> Path | None:
    """权重目录可能已移出仓库（不进网盘），统一交给 kunai_paths.pretrain_dir 解析。"""
    if _KUNAI_ROOT is None:
        return None
    try:
        if str(_KUNAI_ROOT) not in sys.path:
            sys.path.insert(0, str(_KUNAI_ROOT))
        from kunai_paths import pretrain_dir
        return pretrain_dir()
    except Exception:  # noqa: BLE001 —— 找不到路径模块时回退旧约定
        return _KUNAI_ROOT / "pretrain"


_PRETRAIN_DIR = _locate_pretrain()

__all__ = [
    "load", "verify", "get_path", "get_meta", "list_models", "resolve",
    "hub_info", "patch_offline", "HUB_AVAILABLE", "HUB_DIR",
]

HUB_DIR = _PRETRAIN_DIR
HUB_AVAILABLE = bool(_PRETRAIN_DIR and _PRETRAIN_DIR.is_dir())


def _hub():
    """懒加载 pretrain.load_pretrained，失败时给出可操作提示。"""
    if not HUB_AVAILABLE:
        raise FileNotFoundError(
            f"未找到预训练权重大本营（{_PRETRAIN_DIR}）。"
            "可用 KUNAI_PRETRAIN_DIR 指定权重目录。"
        )
    if str(_PRETRAIN_DIR) not in sys.path:  # type: ignore[arg-type]
        sys.path.insert(0, str(_PRETRAIN_DIR))  # type: ignore[arg-type]
    try:
        import load_pretrained  # type: ignore
    except FileNotFoundError as e:
        raise FileNotFoundError(
            f"{e}\n请先运行 scripts/organize_pretrain.py 生成 MANIFEST.json 索引。"
        ) from e
    return load_pretrained


def load(key: str, map_location: str = "cpu", **model_kwargs: Any) -> Any:
    """构建模型并加载本地权重（离线优先，替代运行时联网下载）。"""
    return _hub().load(key, map_location=map_location, **model_kwargs)


def verify(key: str) -> bool:
    """sha256 完整性校验（无需 torch）。"""
    return _hub().verify(key)


def get_path(key: str) -> Path:
    """返回权重绝对路径（无需 torch）。"""
    return _hub().get_path(key)


def get_meta(key: str) -> dict:
    """返回权重元数据（无需 torch）。"""
    return _hub().get_meta(key)


def list_models(family: str | None = None, builder: str | None = None) -> list[dict]:
    """列出模型（无需 torch），可按 family / builder 过滤。"""
    return _hub().list_models(family=family, builder=builder)


def resolve(key: str) -> dict:
    """返回装配方案：builder / 建模函数 / 必需参数（无需 torch）。"""
    return _hub().resolve(key)


def hub_info() -> dict:
    """大本营概况（无需 torch）。"""
    return _hub().hub_info()


# ---------------------------------------------------------------------------
# 彻底离线化：patch_offline
# ---------------------------------------------------------------------------
_PATCHED: list[tuple[Any, str, Any]] = []  # (owner, attr_name, original) 便于恢复


def _make_local_first(hub) -> Callable:
    """构造"本地优先"的 load_state_dict_from_url 包装器。"""

    def local_first(url: str, model_dir: Any = None, map_location: Any = None,
                    progress: bool = True, check_hash: bool = False,
                    file_name: str | None = None, **kwargs: Any) -> Any:
        """URL 命中本地 MANIFEST 且文件在盘 → 本地加载；否则走原联网逻辑。"""
        key = URL_INDEX.get(url) or URL_INDEX.get(str(url).rsplit("/", 1)[-1])
        if key is not None:
            path = hub.get_path(key)
            if path.exists():
                # check_hash=True 时先校验收到的文件，避免静默返回错误权重
                if check_hash and not hub.verify(key):
                    raise RuntimeError(
                        f"本地权重 {path} sha256 与 MANIFEST 不一致，已拒绝离线加载。"
                    )
                import torch
                sd = torch.load(str(path), map_location=map_location or "cpu")
                sd = sd.get("state_dict", sd) if isinstance(sd, dict) else sd
                # 与 load_pretrained.load() 共用归一化（module. 前缀剥离 + densenet 键映射），
                # 保证离线化与直接加载的装配行为一致
                return hub.normalize_state_dict(sd, key)
        return _OFFLINE_ORIGINAL(url, model_dir=model_dir, map_location=map_location,
                                 progress=progress, check_hash=check_hash,
                                 file_name=file_name, **kwargs)

    return local_first


# 被替换前缓存"原函数"，供 local_first 回退与恢复使用
_OFFLINE_ORIGINAL: Callable | None = None
URL_INDEX: dict[str, str] = {}


def patch_offline() -> list[tuple[Any, str, Any]]:
    """
    让 meddl/backbones 所有 ``pretrained=True`` 调用"本地优先"。

    覆盖三种导入方式（meddl 内部实测均有）：
      from .utils import load_state_dict_from_url           （相对导入）
      from meddl.backbones.models.utils import ...           （绝对导入）
      from torch.hub import load_state_dict_from_url         （直连 torch.hub）

    做法：
      1. 替换 torch.hub.load_state_dict_from_url（覆盖直连导入 + 未来所有导入）；
      2. 替换两个 utils 模块（models/utils.py、survival2d/utils.py）；
      3. 扫描已导入的 backbones 模块，替换其命名空间中的同名引用。

    Returns:
        被打补丁的 [(owner, attr, original), ...]，可用于恢复。
    """
    global _OFFLINE_ORIGINAL, URL_INDEX

    hub = _hub()
    URL_INDEX = hub.URL_INDEX

    import torch.hub as torch_hub

    if _OFFLINE_ORIGINAL is None:
        _OFFLINE_ORIGINAL = torch_hub.load_state_dict_from_url
    local_first = _make_local_first(hub)

    targets: list[tuple[Any, str]] = []
    # 1) torch.hub（直连导入 + 未来导入全兜底）
    targets.append((torch_hub, "load_state_dict_from_url"))
    # 2) 两个 utils 模块（相对导入的源头）
    try:
        from backbones.models import utils as models_utils
        targets.append((models_utils, "load_state_dict_from_url"))
    except Exception:
        pass
    try:
        from backbones.models.survival2d import utils as surv_utils
        targets.append((surv_utils, "load_state_dict_from_url"))
    except Exception:
        pass
    # 3) 已导入的 backbones 模块命名空间（from .utils import ... 的绑定）
    for mod_name, mod in list(sys.modules.items()):
        if (mod_name.startswith("backbones") or mod_name.startswith("meddl.backbones")) \
                and hasattr(mod, "load_state_dict_from_url") \
                and getattr(mod, "load_state_dict_from_url") is _OFFLINE_ORIGINAL:
            targets.append((mod, "load_state_dict_from_url"))

    _PATCHED.clear()
    for owner, attr in targets:
        orig = getattr(owner, attr)
        _PATCHED.append((owner, attr, orig))
        setattr(owner, attr, local_first)
    return list(_PATCHED)


def unpatch_offline() -> None:
    """恢复所有被 patch_offline 替换的函数。"""
    for owner, attr, orig in reversed(_PATCHED):
        setattr(owner, attr, orig)
    _PATCHED.clear()
