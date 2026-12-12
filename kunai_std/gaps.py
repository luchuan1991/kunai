"""缺口线总入口：G1–G13 十三条能力的统一注册表与一键验收。

为什么再包一层
--------------
十三条线分散在 dl/vl/gen/gnn/fed/omics/drug/agent/tcm/stats 里，命令行如果各挂各的，
医生记不住。这里给一个统一入口：

    kunai-std gap list                    # 看 13 个缺口、对应论文、验收线
    kunai-std gap g10 --demo              # 单条跑（G10 舌面融合）
    kunai-std gap verify                  # 13 条全部在小数据上跑一遍，出一张验收表
    kunai-std gap verify --device npu:0   # 昇腾上跑（自动切 hccl，可选 bf16）

``verify`` 是这套补全工作的**交付证据**：同一条命令能把「不能做」变成「能跑通」，
而且每一步都有指标、有产物目录、有可复现的种子。

设备与精度
----------
``--device`` 透传给各条线；不给则按 ``KUNAI_DEVICE`` 或 ``auto``（npu → cuda → cpu）。
``--amp`` 在 NPU/CUDA 上用 bfloat16 混合精度（910B 首选），CPU 上是空操作。
"""
from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pandas as pd

from .core.result import Result


#: 最近一次构造 Config 时被丢掉的参数（驱动/前端据此提示「没生效的参数」）
_LAST_IGNORED: list[str] = []


def _mk(cls, device: str | None = None, amp: bool = False, **kw: Any):
    """构造各条线的 Config，并统一注入 device/amp。

    前端会把整个参数表单一次传进来，里面可能混有该条线不认识的键（例如给 G5 传了
    ``epochs``）。这里按 dataclass 字段过滤，**不因为一个多余参数就整条报错**；
    被丢掉的键由 :func:`run_gap` 记进日志，前端能看到「哪些参数没生效」。
    """
    fields = {f.name for f in dataclasses.fields(cls)}
    clean = {k: v for k, v in kw.items() if k in fields}
    _LAST_IGNORED[:] = sorted(set(kw) - set(clean))
    cfg = cls(**clean)
    if device and hasattr(cfg, "device") and device != "auto":
        cfg.device = device
    if hasattr(cfg, "amp"):
        cfg.amp = bool(amp)
    return cfg


def _build(cls, device: str | None, amp: bool, base: dict, extra: dict):
    """把「包装函数的默认值」和「表单透传的额外参数」合并后构造 Config。

    直接用 ``cls(rounds=epochs or 6, **kw)`` 会踩 ``TypeError: got multiple values for
    keyword argument 'rounds'`` —— 前端表单里的 ``rounds`` 与包装函数写死的默认值冲突。
    多写这一层，冲突键由表单值覆盖默认值，符合直觉。
    """
    return _mk(cls, device, amp, **{**base, **extra})


def g1(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G1 自监督预训练（Q01）。"""
    from .dl.pretrain import SSLConfig, ssl_pretrain

    base = {"epochs": epochs or 8, "seed": seed}
    return ssl_pretrain(demo=demo, cfg=_build(SSLConfig, device, amp, base, kw))


def g2(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G2 影像报告生成（Q02）。"""
    from .vl.finetune import VLConfig, train_report_model

    base = {"epochs": epochs or 12, "seed": seed}
    return train_report_model(demo=demo, cfg=_build(VLConfig, device, amp, base, kw))


def g3(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G3 条件扩散生成（Q03）。"""
    from .gen.train import GenConfig, train_diffusion

    base = {"steps": max(30, (epochs or 60) * 2), "seed": seed}
    return train_diffusion(demo=demo, cfg=_build(GenConfig, device, amp, base, kw))


def g4(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G4 异构图 GNN 冷启动（Q04）。"""
    from .gnn.train import GNNConfig, train_gnn

    base = {"epochs": epochs or 100, "seed": seed}
    return train_gnn(demo=demo, cfg=_build(GNNConfig, device, amp, base, kw))


def g5(demo: bool = True, epochs: int | None = None, seed: int = 42, algo: str = "fedavg",
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G5 联邦学习（Q05）。"""
    from .fed.run import FedConfig, fed_run

    base = {"rounds": epochs or 6, "seed": seed, "algo": algo}
    return fed_run(demo=demo, cfg=_build(FedConfig, device, amp, base, kw))


def g6(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G6 bulk 反卷积（Q06）。"""
    from .omics.deconv import DeconvConfig, deconvolve

    base = {"softmax_steps": 120, "seed": seed}
    return deconvolve(demo=demo, cfg=_build(DeconvConfig, device, amp, base, kw))


def g7(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G7 分子图冷启动（Q07）。"""
    from .drug.graph import DrugConfig, drug_graph

    base = {"epochs": epochs or 60, "seed": seed}
    return drug_graph(demo=demo, cfg=_build(DrugConfig, device, amp, base, kw))


def g8(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G8 可训练智能体路由（Q08）。"""
    from .agent.train import AgentTrainConfig, train_router

    base = {"epochs": epochs or 200, "seed": seed}
    return train_router(demo=demo, cfg=_build(AgentTrainConfig, device, amp, base, kw))


def g9(demo: bool = True, epochs: int | None = None, seed: int = 42,
       device: str | None = None, amp: bool = False, **kw) -> Result:
    """G9 证候层级评测（Q09）。"""
    from .tcm.syndrome_bench import SyndromeConfig, syndrome_bench

    base = {"epochs": epochs or 20, "seed": seed}
    return syndrome_bench(demo=demo, cfg=_build(SyndromeConfig, device, amp, base, kw))


def g10(demo: bool = True, epochs: int | None = None, seed: int = 42,
        device: str | None = None, amp: bool = False, **kw) -> Result:
    """G10 舌面三路融合（Q10）。"""
    from .tcm.tongue_fusion import TongueConfig, tongue_fusion

    base = {"epochs": epochs or 50, "seed": seed}
    return tongue_fusion(demo=demo, cfg=_build(TongueConfig, device, amp, base, kw))


def g11(demo: bool = True, epochs: int | None = None, seed: int = 42,
        device: str | None = None, amp: bool = False, **kw) -> Result:
    """G11 分割-组学一致性（Q11）。"""
    from .dl.seg_nnunet import SegConfig, seg_nnunet

    base = {"epochs": epochs or 10, "seed": seed, "bootstrap": 60}
    return seg_nnunet(demo=demo, cfg=_build(SegConfig, device, amp, base, kw))


def g12(demo: bool = True, epochs: int | None = None, seed: int = 42, procs: int = 2,
        device: str | None = None, amp: bool = False, **kw) -> Result:
    """G12 DDP 等价性与加速比（Q12）。"""
    from .dl.distributed import DDPConfig, ddp_check

    base = {"steps": epochs or 40, "procs": procs, "seed": seed}
    return ddp_check(cfg=_build(DDPConfig, device, amp, base, kw))


def g13(demo: bool = True, epochs: int | None = None, seed: int = 42,
        device: str | None = None, amp: bool = False, **kw) -> Result:
    """G13 前瞻性验证设计（Q13，非代码缺口）。"""
    from .stats.rct_plan import RCTConfig, rct_plan

    return rct_plan(_build(RCTConfig, device, amp, {}, kw))


#: 缺口注册表：id → (标题, 通用问题, 模块, 验收线, 依赖)
GAPS: dict[str, dict] = {
    "g1": {"id": "G1", "title": "自监督预训练", "q": "Q01", "fn": g1,
           "module": "kunai_std/dl/pretrain.py", "needs": "torch",
           "accept": "线性探测 AUC ≥ 随机初始化 +3 点"},
    "g2": {"id": "G2", "title": "视觉-语言报告生成", "q": "Q02", "fn": g2,
           "module": "kunai_std/vl/finetune.py", "needs": "torch",
           "accept": "CIDEr/ROUGE 不劣于基线；幻觉率不升；盲评表产出"},
    "g3": {"id": "G3", "title": "条件扩散生成", "q": "Q03", "fn": g3,
           "module": "kunai_std/gen/train.py", "needs": "torch",
           "accept": "FID-lite + 下游增广增益 + 真假判别 AUC 三项齐全"},
    "g4": {"id": "G4", "title": "图神经网络冷启动", "q": "Q04", "fn": g4,
           "module": "kunai_std/gnn/train.py", "needs": "torch",
           "accept": "同分布 AUPRC 超手工基线；冷启动如实报"},
    "g5": {"id": "G5", "title": "联邦学习（单机多进程）", "q": "Q05", "fn": g5,
           "module": "kunai_std/fed/run.py", "needs": "numpy",
           "accept": "留一中心掉点 ≤2；通信量可计"},
    "g6": {"id": "G6", "title": "bulk 反卷积", "q": "Q06", "fn": g6,
           "module": "kunai_std/omics/deconv.py", "needs": "numpy",
           "accept": "PCC ≥0.7；跨平台下降 ≤0.1"},
    "g7": {"id": "G7", "title": "分子图表示学习", "q": "Q07", "fn": g7,
           "module": "kunai_std/drug/graph.py", "needs": "torch",
           "accept": "骨架切分 AUROC + ECE 校准 + Top-K 富集"},
    "g8": {"id": "G8", "title": "可训练智能体路由", "q": "Q08", "fn": g8,
           "module": "kunai_std/agent/train.py", "needs": "torch",
           "accept": "准确率超固定流水线 ≥8 点；归因一致率可报"},
    "g9": {"id": "G9", "title": "证候层级评测", "q": "Q09", "fn": g9,
           "module": "kunai_std/tcm/syndrome_bench.py", "needs": "torch",
           "accept": "macro-F1 超规则基线；层级一致率产出"},
    "g10": {"id": "G10", "title": "舌面三路深度融合", "q": "Q10", "fn": g10,
            "module": "kunai_std/tcm/tongue_fusion.py", "needs": "torch",
            "accept": "AUC + 区域归因 + 跨设备 ICC 三件套齐全"},
    "g11": {"id": "G11", "title": "分割-组学一致性", "q": "Q11", "fn": g11,
            "module": "kunai_std/dl/seg_nnunet.py", "needs": "torch",
            "accept": "Dice + 自动/人工掩膜下游 AUC 差与 95%CI"},
    "g12": {"id": "G12", "title": "DDP 等价性与加速比", "q": "Q12", "fn": g12,
            "module": "kunai_std/dl/distributed.py", "needs": "torch",
            "accept": "MSE 差 ≈0（等价）；加速比如实报"},
    "g13": {"id": "G13", "title": "前瞻性验证设计", "q": "Q13", "fn": g13,
            "module": "kunai_std/stats/rct_plan.py", "needs": "scipy",
            "accept": "样本量 + 序贯边界 + 报告清单；明确不执行试验"},
}

#: verify 时每条的「关键指标」取值函数
_KEY = {
    "g1": lambda m: f"AUC {m.get('ssl_auc', float('nan')):.3f} vs 随机 {m.get('random_auc', float('nan')):.3f}",
    "g2": lambda m: f"BLEU-4 {m.get('BLEU-4', float('nan')):.3f}，幻觉率 {m.get('幻觉率', float('nan')):.2f}",
    "g3": lambda m: f"FID {m.get('FID-lite', float('nan')):.3f}，ΔAUC {m.get('AUC_增量', float('nan')):+.3f}",
    "g4": lambda m: f"冷启动 {m.get('AUPRC_GNN', float('nan')):.3f} / 同分布 {m.get('AUPRC_同分布_结构', float('nan')):.3f}",
    "g5": lambda m: f"掉点 {m.get('掉点', float('nan')):.3f}",
    "g6": lambda m: f"PCC {m.get('PCC', float('nan')):.3f}",
    "g7": lambda m: f"AUROC {m.get('AUROC', float('nan')):.3f}，ECE {m.get('ECE', float('nan')):.3f}",
    "g8": lambda m: f"准确率 {m.get('准确率_路由', float('nan')):.3f}（+{m.get('增量_对单Agent', float('nan')):.2f}）",
    "g9": lambda m: f"macro-F1 {m.get('macro_F1_模型', float('nan')):.3f}（+{m.get('增量', float('nan')):.2f}）",
    "g10": lambda m: f"AUC {m.get('AUC', float('nan')):.3f}，ICC {m.get('跨设备ICC', float('nan')):.2f}",
    "g11": lambda m: f"Dice {m.get('Dice(平均)', float('nan')):.2f}，ΔAUC {m.get('AUC差', float('nan')):+.3f}",
    "g12": lambda m: f"MSE差 {m.get('MSE差', float('nan')):.4f}，加速比 {m.get('加速比', float('nan')):.2f}×",
    "g13": lambda m: f"n={m.get('含脱落样本量', 'NA')}，事件 {m.get('预期事件数', 'NA')}",
}


def run_gap(gid: str, **kwargs) -> Result:
    """按编号执行单条缺口。``gid`` 形如 ``g10``/``G10``。

    返回的 Result 里会带一条 ``忽略的参数``（若有）：前端据此提示哪些表单字段
    本条线不支持，而不是静默丢掉。
    """
    key = gid.lower()
    if key not in GAPS:
        raise KeyError(f"未知缺口 {gid}，可选：{', '.join(GAPS)}")
    _LAST_IGNORED.clear()
    res = GAPS[key]["fn"](**kwargs)
    if _LAST_IGNORED:
        res.add_metric("忽略的参数", ", ".join(_LAST_IGNORED))
        res.warn(f"以下参数本条线不支持，已忽略：{', '.join(_LAST_IGNORED)}")
    return res


def verify_gaps(gids: list[str] | None = None, epochs: int | None = None,
                out_csv: str | Path | None = None, device: str | None = None,
                amp: bool = False) -> pd.DataFrame:
    """13 条全部在小数据上跑一遍，返回验收表（同时落盘 CSV）。"""
    rows = []
    for key in (gids or list(GAPS)):
        info = GAPS[key]
        row = {"缺口": info["id"], "能力": info["title"], "通用问题": info["q"],
               "代码位置": info["module"], "验收线": info["accept"]}
        try:
            res = info["fn"](demo=True, epochs=epochs, device=device, amp=amp)
            row["状态"] = "通过"
            row["关键指标"] = _KEY[key](res.metrics)
            row["产物目录"] = str(res.run.dir)
        except Exception as exc:
            row["状态"] = "失败"
            row["关键指标"] = f"{type(exc).__name__}: {exc}"[:120]
            row["产物目录"] = ""
        rows.append(row)
    df = pd.DataFrame(rows)
    if out_csv:
        Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_csv, index=False, encoding="utf-8-sig")
    return df
