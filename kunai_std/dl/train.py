"""图像分类训练：设备自适应（NPU/CUDA/CPU）+ bf16 混合精度 + 早停。

在昇腾上的三个关键细节
--------------------
1. **bf16 而不是 fp16**：910B 对 bfloat16 支持最好，fp16 部分算子会回落。
2. **不锁页内存**：``pin_memory=True`` 在 NPU 上直接报错。
3. **每轮 synchronize**：NPU 是异步执行，不同步会导致计时失真、显存（HBM）不能及时释放。

训练与验证用同一套 :mod:`kunai_std.ml.evaluate` 的指标，避免"训练看一套、论文报一套"。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import contextlib

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.device import resolve
from ..core.result import Result


@dataclass
class TrainConfig:
    epochs: int = 10
    batch_size: int = 16
    lr: float = 1e-3
    weight_decay: float = 1e-4
    size: int = 224
    in_channels: int = 3
    backbone: str = "resnet18"
    pretrained: bool = False
    patience: int = 4
    workers: int = 0
    device: str = "auto"
    amp: bool = True
    seed: int = 42
    # ---- 即插即用装配（见 kunai_std.dl.pnp；默认全关，改一个就够做消融）----
    attn: str | None = None
    attn_every: int = 1
    conv: str | None = None
    stn: bool = False
    kernel_num: int = 4
    augment: str | None = None
    extra: dict = field(default_factory=dict)


def _binarize_probs(probs, n_classes: int):
    """返回正类概率（二分类取第 1 列；多分类返回矩阵）。"""
    if n_classes == 2:
        return probs[:, 1]
    return probs


def train_image_classifier(
    data_dir: str | Path,
    val_dir: str | Path | None = None,
    cfg: TrainConfig | None = None,
    run: RunContext | None = None,
) -> Result:
    """训练一个图像分类模型。

    参数
    ----
    data_dir
        训练集目录（``classA/``、``classB/`` 子目录）。若 ``val_dir`` 为空，
        则从 ``data_dir`` 按 8:2 随机划分验证集。
    """
    cfg = cfg or TrainConfig()
    import torch

    from ..core.io import style
    from ..ml.evaluate import metrics as eval_metrics
    from .data import make_loader, scan_folder
    from .models import build_model, count_params

    torch.manual_seed(cfg.seed)
    info = resolve(cfg.device)
    device = torch.device(info.spec)

    train_loader, classes = make_loader(
        data_dir, size=cfg.size, batch_size=cfg.batch_size,
        in_channels=cfg.in_channels, train=True, workers=cfg.workers,
        augment=cfg.augment,
    )
    if val_dir:
        val_loader, vclasses = make_loader(
            val_dir, size=cfg.size, batch_size=cfg.batch_size,
            in_channels=cfg.in_channels, train=False, workers=cfg.workers,
        )
        if vclasses != classes:
            raise ValueError(f"验证集类别 {vclasses} 与训练集 {classes} 不一致")
    else:
        full = scan_folder(data_dir)
        n_val = max(1, int(len(full) * 0.2))
        from .data import FolderIndex, ImageFolderDataset

        idx = torch.randperm(len(full)).tolist()
        va_i, tr_i = idx[:n_val], idx[n_val:]
        tr = FolderIndex([full.paths[i] for i in tr_i], [full.labels[i] for i in tr_i], classes)
        va = FolderIndex([full.paths[i] for i in va_i], [full.labels[i] for i in va_i], classes)
        train_loader = torch.utils.data.DataLoader(
            ImageFolderDataset(tr, cfg.size, cfg.in_channels, train=True, augment=cfg.augment),
            batch_size=cfg.batch_size, shuffle=True, num_workers=cfg.workers,
        )
        val_loader = torch.utils.data.DataLoader(
            ImageFolderDataset(va, cfg.size, cfg.in_channels, train=False),
            batch_size=cfg.batch_size, shuffle=False, num_workers=cfg.workers,
        )

    model = build_model(cfg.backbone, num_classes=len(classes),
                        in_channels=cfg.in_channels, pretrained=cfg.pretrained,
                        attn=cfg.attn, attn_every=cfg.attn_every, conv=cfg.conv,
                        stn=cfg.stn, kernel_num=cfg.kernel_num).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    loss_fn = torch.nn.CrossEntropyLoss()

    use_amp = cfg.amp and info.kind == "npu"
    amp_dtype = torch.bfloat16 if info.kind == "npu" else torch.float16

    def amp_ctx():
        """autocast 上下文；当前 torch_npu 不支持 npu 设备类型时退回空上下文。"""
        if not use_amp:
            return contextlib.nullcontext()
        try:
            return torch.autocast(device_type="npu", dtype=amp_dtype)
        except Exception:
            return contextlib.nullcontext()

    res = Result.create("图像分类训练", run, backbone=cfg.backbone, classes=len(classes),
                        n_train=len(train_loader.dataset), n_val=len(val_loader.dataset),
                        device=info.spec, params=count_params(model),
                        attn=cfg.attn or "none", conv=cfg.conv or "none",
                        stn=cfg.stn, augment=cfg.augment or "none")

    best_auc, best_epoch, patience_left = -1.0, 0, cfg.patience
    # AUC 对单调变换不变，任务一容易就会在第 1 轮饱和（随机特征的排序也可能完美），
    # 之后 loss 继续下降但 AUC 不再涨 → early stopping 把模型停在"几乎没训练"的状态。
    # 所以 best 用 (AUC, −logloss) 双指标：AUC 相等时取概率更准的那个。
    best_ll = float("inf")
    history = []
    ckpt = res.run.path("best.pth")

    for epoch in range(1, cfg.epochs + 1):
        t0 = time.time()
        model.train()
        running = 0.0
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            opt.zero_grad(set_to_none=True)
            with amp_ctx():
                out = model(x)
                loss = loss_fn(out, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)  # 防梯度爆炸
            opt.step()
            running += float(loss.detach()) * x.shape[0]
        train_loss = running / max(len(train_loader.dataset), 1)

        model.eval()
        probs, labels = [], []
        with torch.no_grad():
            for x, y in val_loader:
                out = model(x.to(device))
                probs.append(torch.softmax(out.float(), dim=1).cpu())
                labels.append(y)
        prob = torch.cat(probs).numpy()
        yv = torch.cat(labels).numpy()
        if info.kind == "npu":
            torch.npu.synchronize()
        elif info.kind == "cuda":
            torch.cuda.synchronize()

        if len(classes) == 2:
            m = eval_metrics(yv, prob[:, 1])
            auc = m["auc"]
            p1 = np.clip(prob[:, 1].astype(float), 1e-12, 1 - 1e-12)
            val_ll = float(-np.mean(yv * np.log(p1) + (1 - yv) * np.log(1 - p1)))
        else:
            pred = prob.argmax(axis=1)
            auc = float((pred == yv).mean())
            val_ll = float(-np.mean(np.log(np.clip(prob[np.arange(len(yv)), yv],
                                                   1e-12, 1))))

        history.append({"epoch": epoch, "train_loss": round(train_loss, 4),
                        "val_auc": round(float(auc), 4),
                        "val_logloss": round(val_ll, 4),
                        "seconds": round(time.time() - t0, 1)})
        res.add_text(f"epoch {epoch}: loss={train_loss:.4f}, val_auc={auc:.4f}, "
                     f"val_logloss={val_ll:.4f}")

        # 选模指标：AUC 为主，−logloss 破平局。
        #
        # 为什么不能直接比浮点 AUC：AUC 是秩统计量，易分任务首轮就 1.0，之后每轮
        # 也是 1.0，差值只在 1e-16 级抖动。用 "auc > best + 1e-9" 判改进，抖动方向
        # 随机会出现"第 2 轮算改进、第 3 轮不算"的怪象；用 "abs(auc-best)<=1e-9" 判
        # 平局又要求抖动恰好落在容差内，同样不稳定。两者组合的结果是：选模卡在
        # epoch 1，模型停在近乎初始化的权重上（AUC 满分、概率全塌）。
        #
        # 稳妥做法：先量化再比较。AUC 取 1e-6 精度，logloss 取 1e-6 精度，
        # 量化后相等才是平局，平局才看 logloss。这样任何微小的浮点抖动都不会
        # 影响选哪一个 epoch，同时 1e-3 量级的真实改善照样被接受。
        auc_q = round(float(auc), 6)
        ll_q = round(float(val_ll), 6)
        best_auc_q = round(float(best_auc), 6)
        best_ll_q = round(float(best_ll), 6) if np.isfinite(best_ll) else None
        improved = (auc_q > best_auc_q) or (auc_q == best_auc_q
                                            and (best_ll_q is None or ll_q < best_ll_q))
        if improved:
            best_ll = val_ll
            best_auc, best_epoch = float(auc), epoch
            patience_left = cfg.patience
            torch.save({"model": model.state_dict(), "classes": classes,
                        "backbone": cfg.backbone, "in_channels": cfg.in_channels,
                        "size": cfg.size, "epoch": epoch,
                        "attn": cfg.attn, "attn_every": cfg.attn_every,
                        "conv": cfg.conv, "stn": cfg.stn, "kernel_num": cfg.kernel_num}, ckpt)
        else:
            patience_left -= 1
            if patience_left <= 0:
                res.add_text(f"早停于 epoch {epoch}（best epoch {best_epoch}）")
                break

    res.add_table("history", pd.DataFrame(history))
    res.add_metric("best_val_auc", round(best_auc, 4))
    res.add_metric("best_val_logloss", round(best_ll, 4) if np.isfinite(best_ll) else None)
    res.add_metric("best_epoch", best_epoch)
    # 概率塌陷：AUC 很高但所有样本被判成同一类 → 排序对、绝对风险全错，
    # 直接拿去定阈值会一个阳性都抓不到（实测 40 张全部 P=0）
    if len(classes) == 2 and len(prob):
        share = float((prob[:, 1] >= 0.5).mean())
        if best_auc >= 0.9 and (share <= 1e-9 or share >= 1 - 1e-9):
            res.warn(
                f"概率塌陷：验证集 AUC={best_auc:.3f}，但 {share * 100:.0f}% 被判为同一类"
                f"（最高概率仅 {float(prob[:, 1].max()):.2e}）。这是「排序对、概率全错」的典型形态——"
                "多半是某个 AUC 很早饱和、训练随即 early stop 在近乎初始化的权重上。"
                "处理：把轮数加大、学习率降到 1e-4 量级，或换更强的增广；"
                "并把 val_logloss 当作与 AUC 并列的选模指标。"
            )
    res.add_metric("checkpoint", str(ckpt.name))

    if history:
        plt = style()
        fig, ax = plt.subplots()
        h = pd.DataFrame(history)
        ax.plot(h["epoch"], h["val_auc"], marker="o", color="#2f54eb", label="验证 AUC")
        ax.set_xlabel("epoch")
        ax.set_ylabel("AUC")
        ax.set_title(f"训练曲线（{cfg.backbone}）")
        ax.legend(frameon=False)
        res.add_figure(fig, "curve")
        plt.close(fig)

    res.add_text(
        f"设备 {info.spec}（{info.name}），混合精度 {'bf16' if use_amp else '关闭'}。"
        "昇腾上 batch 可开到 4090 的数倍，显存不是瓶颈，数据加载才是。"
    )
    res.save()
    return res


def load_checkpoint(path: str | Path, device: str = "auto"):
    """加载训练好的 checkpoint，返回 (model, classes, meta)。

    按 checkpoint 里记录的装配配置（``attn`` / ``conv`` / ``stn``）重建同一结构，
    否则注入过的模型会报 missing/unexpected keys —— 这是"训练能用、推理炸了"
    最常见的原因。
    """
    import torch

    info = resolve(device)
    ckpt = torch.load(path, map_location=torch.device(info.spec))
    from .models import build_model

    model = build_model(ckpt["backbone"], num_classes=len(ckpt["classes"]),
                        in_channels=ckpt.get("in_channels", 3),
                        attn=ckpt.get("attn"), attn_every=ckpt.get("attn_every", 1),
                        conv=ckpt.get("conv"), stn=ckpt.get("stn", False),
                        kernel_num=ckpt.get("kernel_num", 4))
    model.load_state_dict(ckpt["model"])
    model.to(torch.device(info.spec)).eval()
    return model, ckpt["classes"], ckpt
