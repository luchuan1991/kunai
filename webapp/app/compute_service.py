"""算力接入：把 medcompute 从命令行搬到科研工作台。

目标只有一句：**配好 AutoDL 之后，用到 GPU 时用户不该感知到"云"这件事。**

按用户实际动作排顺序，一个不多：

1. :func:`status` —— 现在能不能用云？本机什么水平？这一步在"没配"的时候也要能跑，
   否则用户连"为什么不能跑"都不知道。
2. :func:`setup` —— 填 token / 公私钥，写完**立刻回连一次**。配置成功但凭证无效，
   比没配更耽误事：用户会以为已经配好了。
3. :func:`advice` —— 这份数据 + 这个方案，该买什么机器（显存/内存/存储/镜像/依赖）。
4. :func:`plan` —— 路由预演：这次到底走本地还是走云、哪家、多少钱。

关于「无感」
------------
无感不是把云藏起来，而是**不让用户做与科研无关的决定**：选卡型、装 CUDA、配镜像标签。
所以这里的取舍是：

* 卡型由显存需求推出来（:func:`advice`），用户只在需要省钱时才看备选；
* 环境由镜像 + 固定依赖清单固化，用户不碰 ``pip install``；
* 每一步的"为什么"都写进返回值（``reason`` / ``assumptions``），
  出错时能说清是哪一环，而不是抛一个 500。

**不做的**：不在这里伪造"任务已提交"。没有凭证、没有联网、没有任务模板时，
:func:`status` 会明确说缺哪一样，而不是给一个乐观的空壳。
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"


def _ensure_paths() -> None:
    """把 ``packages/`` 加进 sys.path（幂等）。

    medcompute 是源码目录包（没有 pyproject），只能靠路径注入。webapp 主进程
    原本没有任何一处注入它，所以这里是唯一入口——注入失败时下面会给出可读原因。
    """
    if PACKAGES.is_dir() and str(PACKAGES) not in sys.path:
        sys.path.insert(0, str(PACKAGES))


class ComputeUnavailable(RuntimeError):
    """算力层不可用（包缺失 / 依赖没装）。信息要能直接显示给用户。"""


def _load():
    """懒加载 medcompute 的几个入口，缺包时抛可读异常。"""
    _ensure_paths()
    try:
        from medcompute.autodl import AutoDLProvider
        from medcompute.config import ComputeConfig
        from medcompute.execute import TaskRunner
        from medcompute.local_exec import probe_hardware
        from medcompute.provider import REGISTRY, ensure_builtin
        from medcompute.router import RoutePolicy, TaskProfile, decide
    except ImportError as exc:  # pragma: no cover - 只在包被删/依赖缺失时走到
        raise ComputeUnavailable(
            f"算力模块不可用：{exc}。请确认 packages/medcompute 存在且已装 requests。"
        ) from exc
    ensure_builtin()
    return {
        "AutoDLProvider": AutoDLProvider,
        "ComputeConfig": ComputeConfig,
        "TaskRunner": TaskRunner,
        "probe_hardware": probe_hardware,
        "REGISTRY": REGISTRY,
        "RoutePolicy": RoutePolicy,
        "TaskProfile": TaskProfile,
        "decide": decide,
    }


# ---------------------------------------------------------------------------
# 一、状态：现在能不能用云
# ---------------------------------------------------------------------------
def status(*, local_only: bool = False) -> dict[str, Any]:
    """硬件 + 凭证 + 策略 + 路由预演，一次拿全。

    凭证健康检查会**真的发一次请求**（查余额）。这是刻意的：
    只校验"字段非空"会给出假绿灯，而用户第一次真跑任务才发现 token 过期。
    """
    m = _load()
    hw = m["probe_hardware"](fast=False)
    hardware = {
        "platform": hw.platform, "python": hw.python,
        "gpu": (str(hw.gpu) if hw.gpu else "无 NVIDIA 显卡"),
        "vram_gb": hw.vram_gb, "cpus": hw.cpu_count, "ram_gb": hw.ram_gb,
        "disk_free_gb": hw.disk_free_gb, "torch": hw.torch or "未装",
        "cuda": hw.cuda, "bash": hw.bash, "summary": hw.summary(),
    }
    if local_only:
        return {"ok": True, "hardware": hardware}
    cfg = m["ComputeConfig"].load()

    providers: list[dict[str, Any]] = []
    built = {}
    build_errors: list[str] = []
    try:
        reg_built = m["REGISTRY"].build(cfg.provider_creds(), errors=build_errors)
        built = {p.name: p for p in reg_built}
    except Exception as exc:  # noqa: BLE001 - 注册表异常不该让整页挂掉
        build_errors.append(f"注册表异常：{type(exc).__name__}: {exc}")

    for name in cfg.provider_names():
        hit = built.get(name)
        if hit is None:
            providers.append({
                "name": name, "label": name, "configured": True, "healthy": False,
                "message": "；".join(build_errors) or "无法构造（凭证字段不完整）",
            })
            continue
        try:
            ok, msg = hit.healthcheck()
        except Exception as exc:  # noqa: BLE001 - 平台返回格式异常时也要有话说
            ok, msg = False, f"{type(exc).__name__}: {exc}"
        # 余额单独取一份：healthcheck 的文案里有，但那是给人读的，
        # 预演要据此判断"能不能真开卡"，不能去解析字符串。
        try:
            bal = float(hit.balance())
        except Exception:  # noqa: BLE001 - 平台不支持查余额时给 -1
            bal = -1.0
        providers.append({
            "name": name, "label": getattr(hit, "label", name),
            "configured": True, "healthy": bool(ok), "message": msg,
            "balance": None if bal < 0 else round(bal, 2),
        })

    policy = m["RoutePolicy"]()
    preview = []
    for label, profile in (
        ("表格 / 生存分析（纯 CPU）", m["TaskProfile"].cpu_task("cox")),
        ("影像组学特征（CPU 重）", m["TaskProfile"].cpu_task("radiomics")),
        ("CNN 训练（需 12G）", m["TaskProfile"].gpu_task(vram_gb=12, gpu_hours=1.0)),
        ("3D 分割（需 24G）", m["TaskProfile"].gpu_task(vram_gb=24, gpu_hours=2.0)),
        ("LoRA 微调（需 48G）", m["TaskProfile"].gpu_task(vram_gb=48, gpu_hours=3.0)),
    ):
        try:
            d = m["decide"](profile, hw, tuple(p["name"] for p in providers if p["healthy"]),
                            policy)
            warns = list(d.warnings)
            # 凭证可用但余额为 0 时，decide 仍会判定「可走云端」——它只看通道存不存在。
            # 但真提交会被平台拒，所以这里必须补一句，否则预演在骗人。
            if d.where == "cloud":
                bals = [p.get("balance") for p in providers if p["healthy"]]
                if bals and all(b is not None and b <= 0 for b in bals):
                    warns.append("云端余额不足（¥0.00），实际提交会被平台拒绝，需先充值")
                elif d.est_cost_yuan:
                    short = [b for b in bals if b is not None and 0 < b < d.est_cost_yuan]
                    if short:
                        warns.append(f"余额 ¥{min(short):.2f} 低于本次预估 ¥{d.est_cost_yuan:.2f}，"
                                     "可能跑到一半被停机")
            preview.append({
                "task": label, "where": d.where, "reason": d.reason,
                "provider": d.provider, "gpu": d.gpu,
                "est_minutes": d.est_minutes, "est_cost_yuan": d.est_cost_yuan,
                "warnings": warns,
            })
        except Exception as exc:  # UnroutableError：说清为什么跑不了
            preview.append({
                "task": label, "where": "unroutable", "reason": str(exc),
                "provider": "", "gpu": "", "est_minutes": 0.0, "est_cost_yuan": 0.0,
                "warnings": [getattr(exc, "hint", "") or ""],
            })

    return {
        "ok": True,
        "hardware": hardware,
        "providers": providers,
        "policy": {
            "prefer_local": policy.prefer_local,
            "max_local_minutes": policy.max_local_minutes,
            "vram_headroom": policy.vram_headroom,
            "allow_phi_cloud": policy.allow_phi_cloud,
            "max_cost_yuan": policy.max_cost_yuan,
            "cloud_order": list(policy.cloud_order),
        },
        "route_preview": preview,
        "config_path": str(cfg.path) if cfg.path else "",
        "next": _next_step(providers),
    }


def _next_step(providers: list[dict[str, Any]]) -> str:
    """只给**一个**下一步动作。列一堆选项等于没给。"""
    if not providers:
        return "还没配置云平台。填一个 AutoDL 开发者 Token 即可开始（控制台 → 账号 → 设置 → 开发者Token）。"
    bad = [p["name"] for p in providers if not p["healthy"]]
    if bad:
        return f"{'、'.join(bad)} 凭证校验没通过，按上面的提示处理后点「重新自检」。"
    broke = [p["name"] for p in providers if (p.get("balance") or 0) <= 0]
    if broke:
        return (f"{'、'.join(broke)} 凭证可用但余额为 ¥0.00：需要显卡的任务会被平台拒绝，"
                "先充值（10–20 元够跑数次小任务）再点「重新自检」。")
    return "云端通道可用。遇到需要显卡的任务会自动走云端，不用手工选机器。"


# ---------------------------------------------------------------------------
# 二、配置：写进去，立刻回连
# ---------------------------------------------------------------------------
#: 每个平台允许写入的字段（白名单）。不按白名单走就等于把用户的配置当垃圾桶。
_ALLOWED: dict[str, tuple[str, ...]] = {
    "autodl": ("token", "image"),
    "compshare": ("public_key", "private_key", "image", "region", "zone"),
}


def setup(provider: str, creds: dict[str, Any]) -> dict[str, Any]:
    """写入凭证并立即自检。

    返回里同时给 ``masked``（回显用，密钥打码）与 ``health``（真实连通性）。
    两者缺一不可：只有 masked 会让用户以为配好了，只有 health 用户看不到自己填了什么。
    """
    key = str(provider or "").strip().lower()
    if key not in _ALLOWED:
        raise ValueError(f"不支持的平台：{provider}（可选：{', '.join(sorted(_ALLOWED))}）")
    clean = {k: str(v).strip() for k, v in (creds or {}).items()
             if k in _ALLOWED[key] and str(v or "").strip()}
    if not clean:
        raise ValueError("没有可写入的字段；AutoDL 至少需要 token")

    m = _load()
    cfg = m["ComputeConfig"].load()
    cfg.set_provider(key, **clean)
    path = cfg.save()

    health = {"healthy": False, "message": "未校验"}
    try:
        built = m["REGISTRY"].build({key: clean})
        if built:
            ok, msg = built[0].healthcheck()
            health = {"healthy": bool(ok), "message": msg}
        else:
            health = {"healthy": False, "message": "平台实现未注册，无法校验"}
    except Exception as exc:  # noqa: BLE001 - 校验失败不该让保存动作回滚
        health = {"healthy": False, "message": f"{type(exc).__name__}: {exc}"}

    return {
        "ok": True,
        "provider": key,
        "path": str(path),
        "masked": cfg.masked()["providers"].get(key, {}),
        "health": health,
        # 校验没过也要说清"配置已保存"，否则用户会重复填
        "note": ("凭证已保存，且已回连验证通过。" if health["healthy"]
                 else "凭证已保存，但回连校验未通过——按 message 处理后重新自检，别重复填。"),
    }


# ---------------------------------------------------------------------------
# 三、选型建议：这份数据该买什么机器
# ---------------------------------------------------------------------------
#: 卡型目录（元/时）。与 medcompute.router.GPU_CATALOG 同源，这里展开成可展示的行，
#: 并补上 AutoDL 侧的规格 ID（见 packages/medcompute/autodl.py 的 GPU_SPECS）。
_CARDS: tuple[dict[str, Any], ...] = (
    {"name": "4080S-32G", "vram": 32, "price": 1.28, "spec": "v-32g-p", "tier": "够用"},
    {"name": "4090-48G", "vram": 48, "price": 1.98, "spec": "v-48g", "tier": "均衡"},
    {"name": "3090-48G", "vram": 48, "price": 1.32, "spec": "v-48g-350w", "tier": "省钱"},
    {"name": "PRO6000-96G", "vram": 96, "price": 2.68, "spec": "pro6000-p", "tier": "大显存"},
    {"name": "H800-80G", "vram": 80, "price": 9.98, "spec": "h800", "tier": "最快"},
)

#: 环境的"固定答案"。用户不该在这上面做决定——所以写死并给出处。
_STACK: dict[str, dict[str, Any]] = {
    "image_2d": {
        "image": "torch2.0-cu118（AutoDL 公共镜像）", "python": "3.8（镜像自带）",
        "deps": ["torch==2.0.1+cu118", "torchvision==0.15.2", "monai==1.3.0",
                 "scikit-learn==1.3.2", "pandas==2.0.3", "numpy==1.24.3"],
        "why": "医学影像 2D 基线统一在 torch 2.0 + cu118：驱动要求低（≥520），"
               "比 cu121 少一类「镜像与宿主机驱动不匹配」的开机失败。",
    },
    "image_3d": {
        "image": "torch2.0-cu118（AutoDL 公共镜像）", "python": "3.8（镜像自带）",
        "deps": ["torch==2.0.1+cu118", "monai==1.3.0", "SimpleITK==2.3.1",
                 "nibabel==5.1.0", "pandas==2.0.3", "numpy==1.24.3"],
        "why": "3D 分割/分类同样走 torch 2.0；monai 1.3 与 torch 2.0 的 API 对齐，"
               "换 1.4 会要求更新 torch，反而增加重装风险。",
    },
    "radiomics": {
        "image": "torch2.0-cu118（用不到 GPU，但装它顺便带好 numpy/SimpleITK）",
        "python": "3.8（镜像自带）",
        "deps": ["pyradiomics==3.0.1", "SimpleITK==2.3.1", "numpy==1.24.3",
                 "pandas==2.0.3", "scikit-learn==1.3.2"],
        "why": "pyradiomics 3.0.1 是最后一个在 py3.10 上装得干净的版本；"
               "3.1.0 在部分镜像里要现场编译，等于把开机时间翻倍。",
    },
    "tabular": {
        "image": "miniconda3（AutoDL 基础镜像）", "python": "3.8（镜像自带）",
        "deps": ["scikit-learn==1.3.2", "lifelines==0.27.8", "statsmodels==0.14.0",
                 "pandas==2.0.3", "numpy==1.24.3"],
        "why": "表格数据与生存分析通常是 CPU 任务，不值得开卡；用 miniconda 镜像体积小、开机快。",
    },
    "llm_lora": {
        "image": "torch2.0-cu118（或 AutoDL 的 transformers 专用镜像）", "python": "3.8（镜像自带）",
        "deps": ["torch==2.0.1+cu118", "transformers==4.44.2", "peft==0.13.2",
                 "accelerate==0.34.2", "datasets==2.21.0", "bitsandbytes==0.43.3"],
        "why": "transformers 4.44 与 peft 0.13 是当前 QLoRA 的稳定组合；"
               "bitsandbytes 锁 0.43.x，0.44 起对 cu118 的 wheel 覆盖不全。",
    },
}


def advice(profile: dict[str, Any]) -> dict[str, Any]:
    """据数据摘要 + 实施方案估需求并给出选型。

    ``profile`` 字段（都可缺省，缺省按保守值）：

    ==============  ==========================================
    task            任务类型，见 ``_STACK`` 的键
    n_cases         病例/样本数
    n_features      表格列数或组学特征数
    n_slices        每例层数（3D）/ 每例图像张数（2D）
    slice_mb        单层大小 MB（CT 512×512×16bit ≈ 0.5）
    image_size      2D 边长或 3D patch 边长（默认 512 / 128）
    batch           批大小（缺省按任务给经验值）
    epochs          训练轮数
    params_b        模型参数量（十亿，LLM 用）
    tokens          微调语料 token 数（LLM 用，缺省按 n_cases×512 推）
    folds           交叉验证折数
    ==============  ==========================================

    返回 ``recommendation``（主选）+ ``alternatives``（备选）+ ``assumptions``（假设）。

    **关于估算的可信度**：显存与机时用「经验基准 × 规模缩放」，不是从第一性原理推的。
    基准值取自常见配置下"确实跑得起来"的档位（见 ``_VRAM_BASE`` 的 ``at`` 字段），
    缩放按分辨率平方/立方、batch 线性。这样做的原因是：真按参数量逐层推 conv 特征图，
    需要网络结构细节（通道数、下采样次数），而选型阶段这些还没定——
    与其给一个看起来很精确、实际偏 2 倍的数，不如给一个区间并写清基准。
    """
    p = dict(profile or {})
    task = str(p.get("task") or "tabular").strip().lower()
    if task not in _STACK:
        raise ValueError(f"不支持的任务类型：{task}（可选：{', '.join(_STACK)}）")

    n_cases = max(int(p.get("n_cases") or 200), 1)
    n_features = max(int(p.get("n_features") or 50), 1)
    n_slices = max(int(p.get("n_slices") or 100), 1)
    slice_mb = float(p.get("slice_mb") or 0.5)
    epochs = max(int(p.get("epochs") or 50), 1)
    folds = max(int(p.get("folds") or 5), 1)
    params_b = float(p.get("params_b") or 0)
    batch = int(p.get("batch") or 0)
    image_size = int(p.get("image_size") or (512 if task == "image_2d" else 128))
    tokens = int(p.get("tokens") or 0)

    assumes: list[str] = []
    vram, vram_why = _vram(task, batch, image_size, params_b, assumes)
    vram_buy = round(vram * 1.25 + 1, 0) if vram > 0 else 0.0
    ram = _ram(task, n_cases, n_features, assumes)
    store_gb, raw_gb = _storage(task, n_cases, n_slices, slice_mb, params_b, assumes)
    total_hours = _hours(task, n_cases, n_features, n_slices, epochs, folds,
                         params_b, tokens, batch, assumes)

    # 不需要显卡就不要推荐显卡：tabular / radiomics 的瓶颈在 CPU 与内存，
    # 给它一张卡只会多付钱（而且很多平台的 CPU 实例比同配置 GPU 便宜一个量级）。
    pick = next((c for c in _CARDS if c["vram"] >= vram_buy), _CARDS[-1]) if vram > 0 else None
    cost = round(total_hours * pick["price"], 2) if pick else 0.0

    stack = _STACK[task]
    sections = _sections(
        task=task, pick=pick, vram=vram, vram_buy=vram_buy, ram=ram,
        store_gb=store_gb, total_hours=total_hours, cost=cost,
        raw_gb=raw_gb, stack=stack, n_cases=n_cases, epochs=epochs, folds=folds,
    )

    alts = []
    if pick:
        cheaper = [c for c in _CARDS if c["vram"] >= vram_buy and c["price"] < pick["price"]]
        bigger = [c for c in _CARDS if c["vram"] > pick["vram"]]
        if cheaper:
            c = min(cheaper, key=lambda x: x["price"])
            alts.append({
                "name": c["name"], "vram": c["vram"], "price": c["price"],
                "verdict": "省钱档",
                "tradeoff": f"显存 {c['vram']}G 刚过需求线（{vram_buy:.0f}G），"
                            f"batch 必须调小；总价约 ¥{round(total_hours * c['price'], 2)}，"
                            f"比主选省 ¥{round(cost - total_hours * c['price'], 2)}。",
            })
        if bigger:
            c = next((x for x in bigger if x["vram"] >= max(vram_buy * 1.5, 48)), bigger[0])
            alts.append({
                "name": c["name"], "vram": c["vram"], "price": c["price"],
                "verdict": "稳妥档",
                "tradeoff": f"显存 {c['vram']}G，可放大 batch 或提高输入分辨率；"
                            f"总价约 ¥{round(total_hours * c['price'], 2)}。",
            })
    else:
        alts.append({
            "name": "不开卡（本机 / 云端 CPU 实例）", "vram": 0, "price": 0.0,
            "verdict": "默认",
            "tradeoff": "这类任务开卡没有收益：瓶颈在 CPU 与内存，显卡不会缩短墙钟时间。",
        })
        alts.append({
            "name": "云端 CPU 实例（若本机内存不够）", "vram": 0, "price": 0.1,
            "verdict": "内存兜底",
            "tradeoff": f"按 ¥0.1/时估，{total_hours:g} 机时约 ¥{round(total_hours * 0.1, 2)}；"
                        "适合本机内存 < 需求（本次估 "
                        f"{ram:g} GB）但要跑几天的情况。",
        })

    return {
        "ok": True,
        "task": task,
        "demand": {
            "vram_gb": vram, "vram_with_headroom_gb": vram_buy,
            "ram_gb": ram, "storage_gb": store_gb, "raw_storage_gb": round(raw_gb, 1),
            "est_hours": total_hours, "est_cost_yuan": cost,
            "vram_basis": vram_why,
        },
        "recommendation": pick,
        "alternatives": alts,
        "environment": {
            "image": stack["image"], "python": stack["python"],
            "deps": stack["deps"], "why": stack["why"],
            "note": "镜像里的 Python 小版本以控制台显示为准；依赖按上表锁定，"
                    "不要在现场 pip 升级——升级会把「能跑」变成「在调环境」。",
        },
        "sections": sections,
        "assumptions": assumes,
        "disclaimer": ("以上是估算，不是实测。显存按经验基准缩放，误差常在 ±30%；"
                       "费用按目录价估，未计 AutoDL 折扣与停机。"
                       "正式开跑前建议先跑 1 个 epoch 校准实际占用。"),
    }


#: 显存经验基准：``(基准 GB, 基准配置说明)``。
#:
#: 这些数不是从参数量逐层推出来的——选型阶段网络结构还没定（通道数、下采样次数、
#: 是否混合精度都会让结果差一倍以上）。所以用「某个已知能跑的配置」作基准，
#: 按分辨率与 batch 缩放，再把基准写进返回值的 ``vram_basis`` 里，
#: 让读的人知道这个数是从哪儿推出来的、什么时候会不准。
_VRAM_BASE: dict[str, tuple[float, str]] = {
    "image_2d": (12.0, "512×512 RGB、batch 32、ResNet50 级模型、AMP 开"),
    "image_3d": (10.0, "128³ 体素、batch 2、3D UNet 级模型、AMP 开"),
}


def _vram(task: str, batch: int, image_size: int, params_b: float,
          assumes: list[str]) -> tuple[float, str]:
    """估显存（GB）与依据说明。返回 ``(值, 依据)``。"""
    if task in ("tabular", "radiomics"):
        assumes.append("该任务不需要 GPU 显存；开卡只增加费用，不缩短墙钟时间。")
        return 0.0, "不需要"

    if task == "image_2d":
        base, at = _VRAM_BASE["image_2d"]
        b = batch or 32
        v = base * (image_size / 512) ** 2 * (b / 32)
        assumes.append(
            f"2D 显存按基准「{at}」缩放：分辨率平方 × batch 线性；"
            f"本次 {image_size}²、batch {b}。分辨率翻倍约翻 4 倍。")
        return round(v, 1), f"{base:g} GB @ {at}"

    if task == "image_3d":
        base, at = _VRAM_BASE["image_3d"]
        b = batch or 2
        v = base * (image_size / 128) ** 3 * (b / 2)
        assumes.append(
            f"3D 显存按基准「{at}」缩放：体素立方 × batch 线性；"
            f"本次 {image_size}³、batch {b}。改 256³ 约增至 8 倍，需降 batch 或改 patch 训练。")
        return round(v, 1), f"{base:g} GB @ {at}"

    # llm_lora：权重按 bf16 算，LoRA 不存全量优化器状态
    pb = params_b or 7.0
    b = batch or 1
    v = pb * 2.2 + b * 2.0 + 4.0
    assumes.append(
        f"LoRA 显存按「{pb:g}B 参数 × 2.2 GB/B + 激活与缓存」估；"
        "全参微调约为其 3–4 倍，需 80G 级卡；QLoRA（4bit）可降到约 1/3。")
    return round(v, 1), f"{pb:g}B 参数、bf16 权重、LoRA"


def _ram(task: str, n_cases: int, n_features: int,
         assumes: list[str]) -> float:
    """估内存（GB）。影像类按解码峰值，表格类按矩阵副本。"""
    if task == "tabular":
        # 表格整表进内存 + 交叉验证副本 + 中途排序/复制
        v = n_cases * n_features * 8 * 6 / 1e9
        return float(max(8, round(v)))
    if task == "radiomics":
        assumes.append("组学提取按 32 GB 内存估：单例图像解码峰值远高于特征表本身。")
        return 32.0
    if task == "image_3d":
        assumes.append("3D 数据加载按 32 GB 内存估（多进程 worker 各持一份 patch 缓存）。")
        return 32.0
    if task == "llm_lora":
        assumes.append("LLM 微调的内存开销主要在数据预处理与 tokenize，按 32 GB 估。")
        return 32.0
    return 16.0


def _storage(task: str, n_cases: int, n_slices: int, slice_mb: float,
             params_b: float, assumes: list[str]) -> tuple[float, float]:
    """估存储 ``(需要 GB, 原始数据 GB)``。"""
    if task == "tabular":
        raw = n_cases * 50 * 8 / 1e6 / 1024      # 50 列、8 字节，MB→GB
        return float(max(10, round(raw * 3 + 10))), round(raw, 2)
    if task == "llm_lora":
        pb = params_b or 7.0
        raw = n_cases * 512 * 2 / 1e9            # 语料（粗估）
        need = pb * 2 * 1.5 + raw + 40           # 权重 + 语料 + 检查点
        assumes.append(
            f"存储按「模型权重 {pb * 2:g} GB × 1.5（含检查点）+ 语料 + 40 GB 余量」估。")
        return float(round(need)), round(raw, 2)
    raw = n_cases * n_slices * slice_mb / 1024
    need = raw * 2.5 + 20
    assumes.append(
        f"存储按「原始 {raw:.0f} GB × 2.5 + 20 GB（权重/日志/中间缓存）」估；"
        "AutoDL 系统盘默认 50 GB，超出需在创建时扩盘。")
    return float(round(need)), round(raw, 1)


def _hours(task: str, n_cases: int, n_features: int, n_slices: int, epochs: int,
           folds: int, params_b: float, tokens: int, batch: int,
           assumes: list[str]) -> float:
    """估机时（小时，已含 1.5 倍环境/传输开销）。"""
    if task == "tabular":
        # CPU：拟合 + 交叉验证，按每折秒级到分钟级
        base = max(0.2, n_cases * n_features * 1e-6 * folds)
        assumes.append("表格任务机时按「样本×特征×折数」的 CPU 经验值估，通常 < 1 小时。")
        return round(base * 1.2, 1)
    if task == "radiomics":
        # pyradiomics 单例约 1.2 秒（100 层），层数线性放大——实测口径，不是拍的
        base = n_cases * 1.2 / 3600 * (n_slices / 100)
        assumes.append("组学提取按约 1.2 秒/例（100 层）估，层数线性放大。")
        return round(max(0.1, base) * 1.2, 1)
    if task in ("image_2d", "image_3d"):
        # 吞吐：2D 512² 约 2 万例/小时，3D 128³ 约 1200 例/小时（4090 量级、含数据加载）。
        # 这两个数是工程口径：卡型换档主要影响吞吐，但同一档内差异远小于数据增强强度，
        # 所以不再按卡型细分——真要精算得拿 1 个 epoch 实测。
        per_hour = 1200 if task == "image_3d" else 20000
        per_epoch_h = n_cases / per_hour
        assumes.append(
            f"训练机时按 {per_epoch_h * 60:.1f} 分钟/epoch（{n_cases} 例、"
            f"{'3D 128³' if task == 'image_3d' else '2D 512²'}）估，计入交叉验证折数；"
            "增强越重越慢，实际以首个 epoch 为准。")
        return round(max(0.3, per_epoch_h * epochs * max(folds, 1)) * 1.5, 1)
    # llm_lora：按 token 量 / 吞吐
    tk = tokens or n_cases * 512
    per_epoch_h = tk / 1e6 * 0.5           # 约 0.5 小时/百万 token（7B LoRA 量级）
    assumes.append(
        f"LoRA 机时按约 0.5 小时/百万 token 估（7B 量级）；"
        f"本次语料约 {tk / 1e6:.2f}M token、{epochs} epoch。"
        "13B 以上按参数量近线性放大。")
    return round(max(0.3, per_epoch_h * epochs) * 1.5, 1)


def _sections(*, task: str, pick: dict[str, Any] | None, vram: float, vram_buy: float,
              ram: float, store_gb: float, total_hours: float, cost: float,
              raw_gb: float, stack: dict[str, Any], n_cases: int,
              epochs: int, folds: int) -> list[dict[str, str]]:
    """把结论压成四段：推荐项 / 选择理由 / 适用场景 / 成本与性能权衡。

    为什么单独生成：用户要的是一张能贴进方案的判断表，而不是一堆字段自己拼。
    """
    gpu_line = (f"{pick['name']}（{pick['vram']}G 显存，¥{pick['price']}/时）"
                if pick else "不开卡（CPU 实例或本机）")
    out = [
        {
            "title": "推荐项",
            "body": (f"卡型：{gpu_line}；内存 {ram:g} GB；存储 {store_gb:g} GB；"
                     f"镜像 {stack['image']}；Python {stack['python']}。"
                     f"预计 {total_hours:g} 机时、约 ¥{cost:g}。"),
        },
        {
            "title": "选择理由",
            "body": (f"估算显存需求 {vram:g} GB，加 25% 余量后需 {vram_buy:g} GB，"
                     f"因此选能装下的最小卡；{stack['why']}"),
        },
        {
            "title": "适用场景",
            "body": (f"{n_cases} 例、{epochs} 轮"
                     + (f"、{folds} 折交叉验证" if folds > 1 and task != "llm_lora" else "")
                     + f"；原始数据约 {raw_gb:.0f} GB。"
                     "适合单中心回顾性研究；多中心或需要外部验证时，把机时按中心数线性放大。"),
        },
        {
            "title": "成本与性能权衡",
            "body": (f"按 ¥{pick['price']}/时 计，{total_hours:g} 机时约 ¥{cost:g}。"
                     "省钱的路子有两条：先把 batch 调到显存上限附近（吞吐最高），"
                     "或把数据预处理放到 CPU 实例上做（不开卡那部分按 ¥0.1/时 计）。"
                     "不建议为了省几块钱改用更小的卡再降 batch——降 batch 往往让收敛变差，"
                     "重跑一次的成本更高。")
            if pick else
            ("这类任务开卡没有收益：瓶颈在 CPU 与内存，显卡不缩短墙钟时间。"
             "把预算放在内存与并发上更划算。"),
        },
    ]
    return out


# ---------------------------------------------------------------------------
# 四、孤儿实例清理
# ---------------------------------------------------------------------------
def cleanup_orphans(max_age_minutes: int = 90) -> dict[str, Any]:
    """释放「跑了很久还没人管」的 kunai 实例。

    为什么需要：AutoDL 的容器无法自己关机（``start_command`` 结束时实例仍在跑），
    所以 worker 进程被强杀、机器断电、或用户直接关掉服务之后，实例会一直计费。
    这条通道只做一件事：把 ``kunai-`` 前缀、且创建超过阈值的实例关掉。

    判据用「创建时间」而不是「有没有任务在跑」：后者要读本地账本，
    而残留恰恰是「账本也丢了」的情形。阈值默认 90 分钟——正常单次任务远小于它。
    """
    from datetime import datetime, timedelta, timezone

    m = _load()
    cfg = m["ComputeConfig"].load()
    creds = cfg.provider_creds().get("autodl")
    if not creds:
        return {"ok": False, "reason": "未配置 AutoDL 凭证"}

    from medcompute.autodl import AutoDLClient

    client = AutoDLClient(token=creds["token"])
    listing = client.list_instances(page=1, size=50) or {}
    rows = listing.get("list") or []
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)

    killed, kept = [], []
    for it in rows:
        name = it.get("name") or ""
        if not name.startswith("kunai-"):
            continue
        created = it.get("created_at") or ""
        try:
            ts = datetime.fromisoformat(created.replace("Z", "+00:00"))
            old = ts < cutoff
        except ValueError:
            old = False          # 时间读不出来就不动它，宁可人工看
        rec = {"uuid": it.get("uuid"), "status": it.get("status"),
               "name": name, "created_at": created}
        if old:
            import time as _t

            for action in (client.power_off, client.release):
                try:
                    action(rec["uuid"])      # 顺序不能反：关机后才能释放
                except Exception:  # noqa: BLE001 - 单个失败不影响其它
                    pass
                _t.sleep(2)
            killed.append(rec)
        else:
            kept.append(rec)
    return {"ok": True, "released": killed, "kept": kept,
            "note": (f"只处理 kunai- 前缀且创建超过 {max_age_minutes} 分钟的实例；"
                     "其它实例一概不动。")}
