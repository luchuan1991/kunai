"""缺口线（G1–G13）前端目录：参数表单的唯一定义处。

为什么参数表放在 webapp 而不是自动反射
------------------------------------
config 的字段名不等于医生看得懂的名字：``holdout_node_frac`` 要显示成
「留出新节点比例」，``procs`` 要说明「0=顺序执行」。反射能拿到类型，拿不到这些语义。
所以这里手写一份目录，**字段名必须与各 Config dataclass 对齐**（`tests/test_gap_catalog.py`
会逐条校验，写错就报错，不靠人记）。

参数分级
--------
``advanced`` 为 True 的字段默认折叠在「高级参数」里，避免一屏 20 个输入框把医生劝退。
"""
from __future__ import annotations

#: 每条线的参数。字段名 = 各 Config 的真实字段名（tests 会校验）
CATALOG: list[dict] = [
    {
        "id": "g1", "code": "G1", "title": "自监督预训练", "question": "Q01",
        "module": "kunai_std/dl/pretrain.py", "needs": "torch",
        "accept": "线性探测 AUC ≥ 随机初始化 +3 点",
        "desc": "无标注图像池 → 通用表征。前端跑通「冻结特征 + 线性探测」的完整对照，"
                "产出损失曲线与 AUC 对照表。",
        "outputs": ["损失曲线", "线性探测 AUC 对照（SSL vs 随机）"],
        "quick": {"epochs": 6, "size": 32},
        "params": [
            {"key": "epochs", "label": "训练轮数", "type": "int", "default": 8,
             "min": 1, "max": 300, "help": "演示数据 8 轮够；真实图像建议 100+"},
            {"key": "size", "label": "图块边长", "type": "int", "default": 32,
             "min": 16, "max": 224, "help": "32 是演示尺寸，真实病理图块常用 224"},
            {"key": "batch_size", "label": "批大小", "type": "int", "default": 24,
             "min": 4, "max": 512, "advanced": True},
            {"key": "steps_per_epoch", "label": "每轮步数", "type": "int", "default": 8,
             "min": 1, "max": 2000, "advanced": True},
            {"key": "lr", "label": "学习率", "type": "float", "default": 0.002,
             "min": 0.00001, "max": 0.1, "advanced": True},
            {"key": "temperature", "label": "对比温度", "type": "float", "default": 0.2,
             "min": 0.02, "max": 1.0, "advanced": True},
            {"key": "amp", "label": "混合精度（bf16）", "type": "bool", "default": False,
             "help": "NPU/CUDA 上开 bf16（910B 首选）；CPU 上自动无效"},
        ],
    },
    {
        "id": "g2", "code": "G2", "title": "影像报告生成", "question": "Q02",
        "module": "kunai_std/vl/finetune.py", "needs": "torch",
        "accept": "BLEU/ROUGE 不劣于基线、幻觉率不升、盲评表产出",
        "desc": "冻结视觉编码器 + 注意力解码器，图像 → 结构化报告；"
                "带解剖实体一致性闸门与 PHI 检查。",
        "outputs": ["自动指标表（BLEU-4/ROUGE-L/CIDEr-lite）", "20 例医师盲评表", "训练损失曲线"],
        "quick": {"epochs": 8, "size": 32},
        "params": [
            {"key": "epochs", "label": "训练轮数", "type": "int", "default": 12,
             "min": 1, "max": 200, "help": "演示数据 12 轮 BLEU-4≈0.66"},
            {"key": "freeze_encoder", "label": "冻结视觉主干", "type": "bool", "default": True,
             "help": "只训投影层+解码器，可训练参数 <20%（Q02 的预算约束）"},
            {"key": "size", "label": "图像边长", "type": "int", "default": 48,
             "min": 16, "max": 224, "advanced": True},
            {"key": "batch_size", "label": "批大小", "type": "int", "default": 16,
             "min": 2, "max": 128, "advanced": True},
            {"key": "lr", "label": "学习率", "type": "float", "default": 0.002,
             "min": 0.00001, "max": 0.1, "advanced": True},
        ],
    },
    {
        "id": "g3", "code": "G3", "title": "条件扩散生成", "question": "Q03",
        "module": "kunai_std/gen/train.py", "needs": "torch",
        "accept": "FID-lite + 下游增广增益 + 真假判别三项齐全",
        "desc": "小样本合成：条件 DDPM 生成图像，评估「下游可用性」而不是只看像不像。",
        "outputs": ["真实/合成样本对照图", "FID-lite/SSIM", "下游增广增益表", "真假判别 AUC"],
        "quick": {"steps": 60, "n_synth": 32, "size": 24},
        "params": [
            {"key": "steps", "label": "训练步数", "type": "int", "default": 120,
             "min": 10, "max": 5000, "help": "演示 120 步即可出结果；真实数据建议 5000+"},
            {"key": "timesteps", "label": "扩散步数 T", "type": "int", "default": 60,
             "min": 10, "max": 1000, "advanced": True},
            {"key": "n_synth", "label": "合成样本数", "type": "int", "default": 64,
             "min": 8, "max": 1000},
            {"key": "size", "label": "图像边长", "type": "int", "default": 32,
             "min": 16, "max": 128, "advanced": True},
            {"key": "task", "label": "任务类型", "type": "select", "default": "synth",
             "choices": ["synth", "sr"], "help": "synth=无条件合成；sr=低分辨率超分（条件通道）",
             "advanced": True},
            {"key": "amp", "label": "混合精度（bf16）", "type": "bool", "default": False,
             "help": "NPU/CUDA 上开 bf16（910B 首选）；CPU 上自动无效"},
        ],
    },
    {
        "id": "g4", "code": "G4", "title": "图神经网络冷启动", "question": "Q04",
        "module": "kunai_std/gnn/train.py", "needs": "torch",
        "accept": "同分布 AUPRC 超手工基线；冷启动如实报",
        "desc": "证候-方剂-靶点异构图上的 R-GCN 链接预测，按节点切分做真冷启动，"
                "并输出可回溯到三元组的推理路径。",
        "outputs": ["双场景 AUPRC 对照（冷启动 / 同分布）", "Top-10 推理路径表", "训练损失曲线"],
        "params": [
            {"key": "epochs", "label": "训练轮数", "type": "int", "default": 100,
             "min": 10, "max": 1000},
            {"key": "holdout_node_frac", "label": "留出新节点比例", "type": "float",
             "default": 0.2, "min": 0.05, "max": 0.5,
             "help": "留出的方剂节点在训练图里完全不可见"},
            {"key": "target_relation", "label": "目标关系", "type": "select",
             "default": "作用于", "choices": ["作用于", "主治", "表现为"]},
            {"key": "layers", "label": "GNN 层数", "type": "int", "default": 2,
             "min": 1, "max": 4, "advanced": True},
            {"key": "dim", "label": "隐层维度", "type": "int", "default": 32,
             "min": 8, "max": 256, "advanced": True},
        ],
    },
    {
        "id": "g5", "code": "G5", "title": "联邦学习（单机多进程）", "question": "Q05",
        "module": "kunai_std/fed/run.py", "needs": "numpy",
        "accept": "留一中心掉点 ≤2；通信量可计",
        "desc": "数据不出域的联合训练：FedAvg / FedDG / GRACE 三种聚合，"
                "以「留一中心」衡量对未见中心的泛化。",
        "outputs": ["留一中心 AUC 对照表", "掉点与通信量", "柱状图"],
        "params": [
            {"key": "algo", "label": "聚合算法", "type": "select", "default": "fedavg",
             "choices": ["fedavg", "feddg", "grace"],
             "help": "feddg=共享特征统计量；grace=聚合后本地个性化"},
            {"key": "rounds", "label": "联邦轮数", "type": "int", "default": 6,
             "min": 1, "max": 100},
            {"key": "clients", "label": "中心数", "type": "int", "default": 3,
             "min": 2, "max": 10},
            {"key": "procs", "label": "并行进程数", "type": "int", "default": 0,
             "min": 0, "max": 8, "help": "0=顺序执行；>1 用进程池真并发"},
            {"key": "local_epochs", "label": "本地迭代", "type": "int", "default": 60,
             "min": 5, "max": 500, "advanced": True},
        ],
    },
    {
        "id": "g6", "code": "G6", "title": "bulk 反卷积", "question": "Q06",
        "module": "kunai_std/omics/deconv.py", "needs": "numpy",
        "accept": "PCC ≥0.7；跨平台下降 ≤0.1",
        "desc": "从 bulk 表达推细胞组成：NNLS / 泊松 IRLS / softmax 三条路线对照，"
                "并单独报跨平台一致性。",
        "outputs": ["方法对照表（PCC/RMSE）", "真值-估计散点图", "细胞比例估计表"],
        "params": [
            {"key": "method", "label": "方法", "type": "select", "default": "all",
             "choices": ["all", "nnls", "poisson", "softmax"]},
            {"key": "softmax_steps", "label": "softmax 优化步数", "type": "int", "default": 120,
             "min": 20, "max": 2000},
            {"key": "irls_iters", "label": "泊松 IRLS 轮数", "type": "int", "default": 6,
             "min": 1, "max": 50, "advanced": True},
        ],
    },
    {
        "id": "g7", "code": "G7", "title": "分子图学习", "question": "Q07",
        "module": "kunai_std/drug/graph.py", "needs": "torch",
        "accept": "骨架切分 AUROC + ECE 校准 + Top-K 富集",
        "desc": "D-MPNN-lite 在分子图上做活性预测，按骨架切分（新骨架）评估，"
                "并做温度缩放校准。",
        "outputs": ["冷启动 AUROC/AUPRC/ECE 表", "校准曲线", "Top-50 富集", "训练损失"],
        "quick": {"epochs": 30},
        "params": [
            {"key": "epochs", "label": "训练轮数", "type": "int", "default": 60,
             "min": 5, "max": 500},
            {"key": "layers", "label": "消息传递层数", "type": "int", "default": 2,
             "min": 1, "max": 4},
            {"key": "dim", "label": "原子嵌入维度", "type": "int", "default": 32,
             "min": 8, "max": 256, "advanced": True},
            {"key": "lr", "label": "学习率", "type": "float", "default": 0.003,
             "min": 0.00001, "max": 0.1, "advanced": True},
        ],
    },
    {
        "id": "g8", "code": "G8", "title": "可训练智能体路由", "question": "Q08",
        "module": "kunai_std/agent/train.py", "needs": "torch",
        "accept": "准确率超固定流水线 ≥8 点；归因一致率可报",
        "desc": "冻结底座 + 门控路由：学「何时用哪个工具、如何聚合证据」，"
                "与单 Agent、固定流水线对照。",
        "outputs": ["三方案准确率对照", "归因样例表", "准确率柱状图"],
        "quick": {"epochs": 120},
        "params": [
            {"key": "epochs", "label": "训练步数", "type": "int", "default": 200,
             "min": 20, "max": 3000},
            {"key": "lr", "label": "学习率", "type": "float", "default": 0.005,
             "min": 0.00001, "max": 0.1},
            {"key": "dim", "label": "证据编码维度", "type": "int", "default": 16,
             "min": 4, "max": 128, "advanced": True},
        ],
    },
    {
        "id": "g9", "code": "G9", "title": "证候层级评测", "question": "Q09",
        "module": "kunai_std/tcm/syndrome_bench.py", "needs": "torch",
        "accept": "macro-F1 超规则基线；层级一致率产出",
        "desc": "TCM-SD 式评测管线：DCKA-lite 双通道 vs 关键词规则基线，"
                "同时报 macro-F1 与层级一致率。",
        "outputs": ["评测对照表", "各类 F1 表", "混淆矩阵"],
        "quick": {"epochs": 10},
        "params": [
            {"key": "epochs", "label": "训练轮数", "type": "int", "default": 20,
             "min": 1, "max": 200},
            {"key": "emb", "label": "字向量维度", "type": "int", "default": 48,
             "min": 8, "max": 256, "advanced": True},
            {"key": "hidden", "label": "隐藏层维度", "type": "int", "default": 48,
             "min": 8, "max": 256, "advanced": True},
            {"key": "lr", "label": "学习率", "type": "float", "default": 0.002,
             "min": 0.00001, "max": 0.1, "advanced": True},
        ],
    },
    {
        "id": "g10", "code": "G10", "title": "舌面三路深度融合", "question": "Q10",
        "module": "kunai_std/tcm/tongue_fusion.py", "needs": "torch",
        "accept": "AUC + 区域归因 + 跨设备 ICC 三件套齐全",
        "desc": "手工特征 + 舌象深度 + 面象深度三路注意力融合，"
                "输出区域归因与跨设备一致性（这是中医图像 AI 的差异化增量）。",
        "outputs": ["融合 AUC/准确率", "三路权重与区域归因图", "跨设备 ICC"],
        "quick": {"epochs": 15, "n_subject": 100},
        "params": [
            {"key": "epochs", "label": "训练轮数", "type": "int", "default": 50,
             "min": 1, "max": 500},
            {"key": "n_subject", "label": "受试者例数", "type": "int", "default": 150,
             "min": 40, "max": 2000, "help": "演示数据；真实数据用 --data 传入"},
            {"key": "size", "label": "图像边长", "type": "int", "default": 48,
             "min": 16, "max": 256, "advanced": True},
            {"key": "lr", "label": "学习率", "type": "float", "default": 0.003,
             "min": 0.00001, "max": 0.1, "advanced": True},
            {"key": "amp", "label": "混合精度（bf16）", "type": "bool", "default": False,
             "help": "NPU/CUDA 上开 bf16（910B 首选）；CPU 上自动无效"},
        ],
    },
    {
        "id": "g11", "code": "G11", "title": "分割-组学一致性", "question": "Q11",
        "module": "kunai_std/dl/seg_nnunet.py", "needs": "torch",
        "accept": "Dice + 自动/人工掩膜下游 AUC 差与 95%CI",
        "desc": "3D 分割训练 + 「自动掩膜提的组学特征」对下游模型的影响评估，"
                "重点在一致性表而不是 Dice 本身。",
        "outputs": ["Dice 分布", "分割-组学一致性表（含 95%CI）", "训练损失"],
        "quick": {"epochs": 5, "bootstrap": 40},
        "params": [
            {"key": "epochs", "label": "训练轮数", "type": "int", "default": 10,
             "min": 1, "max": 200},
            {"key": "n_case", "label": "病例数", "type": "int", "default": 14,
             "min": 8, "max": 500},
            {"key": "size", "label": "体数据边长", "type": "int", "default": 24,
             "min": 16, "max": 128, "advanced": True},
            {"key": "bootstrap", "label": "Bootstrap 次数", "type": "int", "default": 200,
             "min": 20, "max": 2000, "advanced": True},
            {"key": "engine", "label": "分割引擎", "type": "select", "default": "auto",
             "choices": ["auto", "nnunet"], "advanced": True,
             "help": "auto：装了 nnunetv2 就用官方包，否则用内置 3D U-Net"},
            {"key": "amp", "label": "混合精度（bf16）", "type": "bool", "default": False,
             "help": "NPU/CUDA 上开 bf16（910B 首选）；CPU 上自动无效"},
        ],
    },
    {
        "id": "g12", "code": "G12", "title": "DDP 等价性与加速比", "question": "Q12",
        "module": "kunai_std/dl/distributed.py", "needs": "torch",
        "accept": "MSE 差 ≈0（等价）；加速比如实报",
        "desc": "多进程 DDP 与单进程严格等价性验证（同批样本、梯度平均），"
                "并测量加速比；昇腾上自动切 hccl。",
        "outputs": ["单卡 vs DDP 对照表", "MSE 差与加速比"],
        "params": [
            {"key": "procs", "label": "进程数", "type": "int", "default": 2,
             "min": 2, "max": 8},
            {"key": "steps", "label": "训练步数", "type": "int", "default": 40,
             "min": 5, "max": 2000},
            {"key": "batch", "label": "批大小", "type": "int", "default": 32,
             "min": 4, "max": 512, "advanced": True},
        ],
    },
    {
        "id": "g13", "code": "G13", "title": "前瞻性验证设计", "question": "Q13",
        "module": "kunai_std/stats/rct_plan.py", "needs": "scipy",
        "accept": "样本量 + 序贯边界 + 报告清单；明确不执行试验",
        "desc": "样本量、O'Brien-Fleming 序贯边界、TRIPOD/CONSORT 核对清单。"
                "只做设计辅助，不执行试验。",
        "outputs": ["样本量估算表", "序贯监测边界", "报告与偏倚核对清单"],
        "drop": ["seed"],   # 纯确定性计算，给「随机种子」会让医生以为能改结果
        "params": [
            {"key": "auc", "label": "预期 AUC", "type": "float", "default": 0.80,
             "min": 0.55, "max": 0.99},
            {"key": "prevalence", "label": "患病率", "type": "float", "default": 0.20,
             "min": 0.01, "max": 0.9},
            {"key": "looks", "label": "中期分析次数", "type": "int", "default": 3,
             "min": 1, "max": 10},
            {"key": "half_width", "label": "AUC 的 95%CI 半宽", "type": "float",
             "default": 0.05, "min": 0.01, "max": 0.2, "advanced": True},
        ],
    },
]

#: 通用参数（所有线都追加在表单末尾）
COMMON_PARAMS: list[dict] = [
    {"key": "device", "label": "运行设备", "type": "select", "default": "auto",
     "choices": ["auto", "cpu", "npu:0", "cuda:0"],
     "help": "auto 顺序：npu → cuda → cpu（有昇腾优先用昇腾）"},
    {"key": "seed", "label": "随机种子", "type": "int", "default": 42,
     "min": 1, "max": 999999, "advanced": True},
]

#: 快速预设：演示用（秒级），与「完整」预设并用
PRESETS: dict[str, dict[str, dict]] = {
    "quick": {"epochs": 3, "rounds": 2, "steps": 30, "n_subject": 60, "n_case": 10,
              "softmax_steps": 40, "bootstrap": 40, "procs": 2},
    "full": {},
}


def get_catalog() -> list[dict]:
    """返回带通用参数与预设的完整目录。"""
    out = []
    for gap in CATALOG:
        item = dict(gap)
        drop = set(gap.get("drop", []))
        item["params"] = [p for p in list(gap["params"]) + list(COMMON_PARAMS)
                          if p["key"] not in drop]
        out.append(item)
    return out


def find(gap_id: str) -> dict | None:
    for gap in get_catalog():
        if gap["id"] == gap_id.lower():
            return gap
    return None


def coerce_params(gap_id: str, raw: dict) -> dict:
    """按目录把前端传来的字符串/数字强制成正确类型，并夹到安全范围。

    越界不报错而是夹住：医生把轮数敲成 99999 时，宁可按上限跑，也别让浏览器等一小时。
    """
    spec = find(gap_id)
    if spec is None:
        raise KeyError(f"未知缺口：{gap_id}")
    out: dict = {}
    for p in spec["params"]:
        key = p["key"]
        if key not in raw or raw[key] in (None, ""):
            continue
        val = raw[key]
        try:
            if p["type"] == "int":
                val = int(float(val))
                if "min" in p:
                    val = max(int(p["min"]), val)
                if "max" in p:
                    val = min(int(p["max"]), val)
            elif p["type"] == "float":
                val = float(val)
                if "min" in p:
                    val = max(float(p["min"]), val)
                if "max" in p:
                    val = min(float(p["max"]), val)
            elif p["type"] == "bool":
                val = bool(val) if not isinstance(val, str) else val.lower() in (
                    "1", "true", "yes", "on")
            elif p["type"] == "select":
                choices = p.get("choices") or []
                if choices and val not in choices:
                    val = p["default"]
            else:
                val = str(val)
        except (TypeError, ValueError):
            val = p["default"]
        out[key] = val
    return out
