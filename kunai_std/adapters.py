"""扁平参数适配器：把「带 cfg 数据类」的重命令包装成前端能直接填的形状。

为什么需要这一层
----------------
前端表单只能表达「标量 / 下拉 / 列名 / 路径」，表达不了 ``cfg=TrainConfig(...)``。
适配器把 cfg 字段拍平成关键字参数，函数体只做组装再调原函数：

* 前端不需要认识 dataclass，签名即表单；
* 默认值与各 Config 保持一致（唯一来源仍是 Config）；
* 适配器可测：``webapp/tests/test_cap_catalog.py`` 校验签名与 Config 字段一致。

约定：只搬运参数，不写业务逻辑（逻辑留在原函数，避免两套实现分叉）。
"""
from __future__ import annotations

from pathlib import Path


# ---------------------------------------------------------------------------
# 深度学习
# ---------------------------------------------------------------------------
def dl_train(data_dir: str | Path, val_dir: str | Path | None = None,
             epochs: int = 10, batch_size: int = 16, lr: float = 1e-3,
             size: int = 224, in_channels: int = 3, backbone: str = "resnet18",
             pretrained: bool = False, patience: int = 4, workers: int = 0,
             device: str = "auto", amp: bool = True, seed: int = 42,
             attn: str | None = None, conv: str | None = None,
             stn: bool = False, augment: str | None = None):
    """图像分类训练（目录即数据集：``classA/``、``classB/``）。"""
    from .dl.train import TrainConfig, train_image_classifier

    cfg = TrainConfig(epochs=epochs, batch_size=batch_size, lr=lr, size=size,
                      in_channels=in_channels, backbone=backbone, pretrained=pretrained,
                      patience=patience, workers=workers, device=device, amp=amp, seed=seed,
                      attn=attn, conv=conv, stn=stn, augment=augment)
    return train_image_classifier(data_dir, val_dir=val_dir, cfg=cfg)


def dl_predict(checkpoint: str | Path, data_dir: str | Path,
               batch_size: int = 16, device: str = "auto"):
    """批量推理：加载 ckpt，输出每例概率。"""
    from .dl.predict import predict_folder

    return predict_folder(checkpoint, data_dir, batch_size=batch_size, device=device)


def dl_features(data_dir: str | Path, backbone: str = "resnet18", in_channels: int = 3,
                size: int = 224, batch_size: int = 16, device: str = "auto",
                checkpoint: str | Path | None = None,
                attn: str | None = None, conv: str | None = None, stn: bool = False):
    """深度特征提取：冻结 backbone，导出每例特征向量。"""
    from .dl.features import extract_features

    return extract_features(data_dir, backbone=backbone, in_channels=in_channels, size=size,
                            checkpoint=checkpoint, batch_size=batch_size, device=device,
                            attn=attn, conv=conv, stn=stn)


def dl_gradcam(checkpoint: str | Path, image: str | Path,
               class_idx: int | None = None, device: str = "auto",
               mask: str | Path | None = None, top_frac: float = 0.1,
               size: int | None = None):
    """单图 Grad-CAM 热力图；给了病灶掩膜就同时算定位命中指标。"""
    from .dl.gradcam import gradcam

    return gradcam(checkpoint, image, class_idx=class_idx, device=device,
                   mask=mask, top_frac=top_frac, size=size)


def dl_seg_train(root: str | Path, epochs: int = 40, batch_size: int = 8,
                 lr: float = 3e-4, patch_size: int = 256, in_channels: int = 1,
                 base_channels: int = 32, depth: int = 4, device: str = "auto",
                 amp: bool = True, seed: int = 42):
    """2D U-Net 分割训练（目录：``images/`` + ``masks/``）。"""
    from .dl.segmentation import SegConfig, train_segmenter

    cfg = SegConfig(epochs=epochs, batch_size=batch_size, lr=lr, patch_size=patch_size,
                    in_channels=in_channels, base_channels=base_channels, depth=depth,
                    device=device, amp=amp, seed=seed)
    return train_segmenter(root, cfg=cfg)


def dl_seg_predict(root: str | Path, checkpoint: str | Path, out_dir: str | Path | None = None):
    """批量自动勾画。"""
    from .dl.segmentation import segment_folder

    return segment_folder(root, checkpoint, out_dir=out_dir)


# ---------------------------------------------------------------------------
# 影像组学
# ---------------------------------------------------------------------------
def radiomics_run(root: str | Path, out: str | Path | None = None,
                  clinical: str | Path | None = None, outcome: str | None = None,
                  time: str | None = None, event: str | None = None, label: int = 1,
                  engine: str = "auto", model: str = "logit_np", task: str = "auto",
                  max_features: int = 20, normalize: str = "zscore",
                  bin_width: float = 25.0, crop_margin: float = 5.0,
                  save_preprocessed: bool = False):
    """影像组学全流程（组学 → 筛选 → 建模 → 报告）。"""
    import kunai_std.radiomics as rx

    cfg = rx.RadiomicsConfig(root=str(root), out=str(out) if out else None,
                             clinical=str(clinical) if clinical else None,
                             outcome=outcome, time=time, event=event, label=label,
                             engine=engine, model=model, task=task,
                             max_features=max_features, normalize=normalize,
                             bin_width=bin_width, crop_margin=crop_margin,
                             save_preprocessed=save_preprocessed)
    return rx.run_pipeline(cfg)


def radiomics_extract(image: str | Path, mask: str | Path, label: int = 1,
                      bin_width: float = 25.0,
                      classes: str = "firstorder,shape,glcm"):
    """单例特征提取：返回一张「特征名 → 值」的表。"""
    import pandas as pd

    import kunai_std.radiomics as rx

    img = rx.read_nifti(str(image))
    msk = rx.read_nifti(str(mask))
    cfg = rx.ExtractConfig(label=label, bin_width=bin_width,
                           feature_classes=tuple(c.strip() for c in classes.split(",") if c.strip()))
    feats = rx.extract_case(img, msk, cfg)
    from .core.result import Result

    res = Result.create("单例影像组学特征", n_features=len(feats))
    res.add_table("特征", pd.DataFrame([feats]))
    res.add_metric("特征数", len(feats))
    res.save()
    return res


#: 适配器清单：name → 元信息（line 用于前端分组）
def stats_merge(df, df2=None, on: str | None = None, how: str = "concat",
                dedup_on: str | None = None, keep: str = "first"):
    """两份表合并（纵向追加 / 按键连接）。

    为什么需要适配器：``merge_datasets`` 的第一个参数是 ``frames``（DataFrame 列表），
    前端只能上传"数据 + 第二份数据"两份文件，驱动也只会注入 ``df`` / ``df2``。
    直接把 frames 暴露给表单，用户会看到"选列名"的多选框，选完必然报错。
    """
    if df is None or df2 is None:
        raise ValueError("需要两份数据：主表 + 第二份（左边上传主表，右边上传第二份）")
    on_list = [x.strip() for x in str(on).replace("，", ",").split(",") if x.strip()] if on else None
    dedup_list = ([x.strip() for x in str(dedup_on).replace("，", ",").split(",") if x.strip()]
                  if dedup_on else None)
    from .stats.merge import merge_datasets

    return merge_datasets([df, df2], on=on_list, how=how,
                          dedup_on=dedup_list, keep=keep)


def cox_pred_val(df, df2=None, time: str | None = None, event: str | None = None,
                 xs: list[str] | None = None, categorical: list[str] | None = None,
                 split_ratio: float = 0.3, seed: int = 42,
                 times: str | None = None, n_boot: int = 200,
                 digits: int = 3, plot: bool = True):
    """Cox 模型评价与验证的网页端适配器。

    原始函数 ``validate_cox_prediction(train, valid, ...)`` 的前两个参数是 **DataFrame**，
    网页端只能给"一份数据 + 可选第二份"，直接暴露会渲染成两个文本框，填列名必然报错。
    这里改成：默认按比例把当前数据随机拆成训练/验证；上传了第二份数据则用它作外部验证集。
    """
    import numpy as np
    import pandas as pd

    from .stats.predflow import validate_cox_prediction

    if df is None or len(df) == 0:
        raise ValueError("需要一份生存数据（含随访时间与事件列）")
    if not time or not event or not xs:
        raise ValueError("随访时间、事件指示、自变量都必须填")

    def _split_times(frame: pd.DataFrame) -> tuple[float, ...] | None:
        if times and str(times).strip():
            vals = []
            for x in str(times).replace("，", ",").split(","):
                try:
                    vals.append(float(x))
                except ValueError:
                    continue
            return tuple(vals) if vals else None
        # 不指定时按数据的时间分位取三个时点：写死 12/36/60 在随访只有 6–48 月的数据上
        # 会算出空的风险集（AUC 直接是 nan）
        q = pd.to_numeric(frame[time], errors="coerce").dropna()
        if q.empty:
            return None
        picks = sorted({float(round(float(q.quantile(p)), 1)) for p in (0.25, 0.5, 0.75)})
        return tuple(v for v in picks if v > 0) or None

    if df2 is not None and len(df2) > 0:
        train, valid = df, df2
        split_note = f"训练集用当前数据（{len(df)} 例），验证集用第二份数据（{len(df2)} 例）"
    else:
        rng = np.random.default_rng(int(seed))
        idx = rng.permutation(len(df))
        n_val = max(20, int(round(len(df) * float(split_ratio))))
        n_val = min(n_val, max(len(df) - 20, 1))
        valid = df.iloc[idx[:n_val]].reset_index(drop=True)
        train = df.iloc[idx[n_val:]].reset_index(drop=True)
        split_note = (f"未提供第二份数据，已按 {1 - float(split_ratio):.0%}/"
                      f"{float(split_ratio):.0%} 随机拆分为训练 {len(train)} / 验证 {len(valid)} 例"
                      f"（seed={seed}）")

    res = validate_cox_prediction(
        train, valid, time=time, event=event, xs=list(xs),
        categorical=list(categorical) if categorical else None,
        times=_split_times(df), n_boot=int(n_boot), digits=int(digits), plot=bool(plot),
    )
    res.add_text(split_note + "。注意：没有独立的测试集时，验证集只用于评价，不能反过来挑变量。")
    res.save()
    return res


def dl_list_modules(family: str | None = None):
    """即插即用模块清单（按类别过滤），返回中文表。

    原来的入口直接指向 ``list_modules``：参数是 ``family``，而前端把这个名字
    当成 GLM 的「分布族」（gaussian/binomial/poisson/cox），选任何一个都筛不出东西；
    返回的又是 ``list[PnpSpec]``，网页上只剩一行被截断的字符串。
    """
    import pandas as pd

    from .dl.pnp import SPECS

    items = list(SPECS.values())
    if family in ("全部", "all", "-"):
        family = None
    if family:
        items = [s for s in items if s.family == family]
        if not items:
            raise ValueError(
                f"family={family!r} 没有对应模块，可选：" 
                f"{sorted({s.family for s in SPECS.values()})}"
            )
    return pd.DataFrame([{
        "键": s.key, "类别": s.family, "模块": s.title, "类名": s.cls,
        "论文": s.paper, "装配": s.assembly, "开销": s.cost, "备注": s.note,
    } for s in items])


def dl_enhance(backbone: str = "resnet18", num_classes: int = 2, in_channels: int = 3,
               attn: str | None = None, conv: str | None = None, stn: bool = False):
    """给骨干装即插即用模块，报告**参数量变化**与装配情况。

    原入口 ``pnp.enhance(model, ...)`` 要传一个已构造的 ``nn.Module``，网页端
    既传不了模块对象，前端下拉里给的是 rf/xgb/lgbm（表格模型名），选完必然报错。
    这里改成"按名字建骨干 → 装配 → 报差异"，才是这个入口真正想回答的问题：
    加这个注意力模块，代价是多少参数。
    """
    import pandas as pd

    from .dl.models import build_model
    from .dl.pnp import describe

    if not any([attn, conv, stn]):
        raise ValueError("至少要选一项装配：attn（注意力）/ conv（动态卷积）/ stn（空间变换）")
    base = build_model(backbone, num_classes=num_classes, in_channels=in_channels)
    n0 = sum(p.numel() for p in base.parameters())
    mod = build_model(backbone, num_classes=num_classes, in_channels=in_channels,
                      attn=attn, conv=conv, stn=stn)
    n1 = sum(p.numel() for p in mod.parameters())
    d = describe(mod)
    return {
        "装配对比": pd.DataFrame([
            {"项目": "骨干", "取值": backbone},
            {"项目": "装配项", "取值": "、".join(
                x for x in (f"注意力={attn}" if attn else "",
                            f"动态卷积={conv}" if conv else "",
                            "空间变换 STN" if stn else "") if x)},
            {"项目": "原始参数量", "取值": n0},
            {"项目": "装配后参数量", "取值": n1},
            {"项目": "增量", "取值": n1 - n0},
            {"项目": "相对增幅", "取值": f"{(n1 - n0) / max(n0, 1) * 100:.3f}%"},
            {"项目": "注意力层数", "取值": d["attention_convs"]},
            {"项目": "动态卷积层数", "取值": d["odconv"]},
            {"项目": "STN 层数", "取值": d["stn"]},
        ]),
    }


ADAPTERS: dict[str, dict] = {
    "dl_list_modules": {"line": "dl", "desc": "即插即用模块清单（可按类别过滤）",
                        "fn": dl_list_modules},
    "dl_enhance": {"line": "dl", "desc": "给骨干装注意力/动态卷积/STN，报告参数代价",
                   "fn": dl_enhance},
    "dl_train": {"line": "dl", "desc": "图像分类训练（cfg 已拍平：轮数/backbone/bf16…）", "fn": dl_train},
    "dl_predict": {"line": "dl", "desc": "批量推理 → 概率", "fn": dl_predict},
    "dl_features": {"line": "dl", "desc": "深度特征提取 → 特征表", "fn": dl_features},
    "dl_gradcam": {"line": "dl", "desc": "单图 Grad-CAM 热力图", "fn": dl_gradcam},
    "dl_seg_train": {"line": "dl", "desc": "2D U-Net 分割训练", "fn": dl_seg_train},
    "dl_seg_predict": {"line": "dl", "desc": "批量自动勾画", "fn": dl_seg_predict},
    "radiomics_run": {"line": "radiomics", "desc": "影像组学全流程（组学+建模+报告）", "fn": radiomics_run},
    "radiomics_extract": {"line": "radiomics", "desc": "单例组学特征提取", "fn": radiomics_extract},
    "stats_merge": {"line": "stats", "desc": "两份表合并（纵向追加 / 按键连接）", "fn": stats_merge},
    "cox_pred_val": {"line": "stats", "desc": "Cox 模型评价与验证（自动拆分训练/验证）",
                     "fn": cox_pred_val},
}


def get(name: str):
    item = ADAPTERS.get(name)
    if item is None:
        raise KeyError(f"未知适配器：{name}")
    return item["fn"]
