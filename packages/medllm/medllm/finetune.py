"""LoRA/QLoRA 微调封装（可选重依赖）。

对应资产库第六十四章。封装 transformers + peft 的 LoRA/QLoRA 微调，
未安装重依赖时给出友好提示（核心功能不依赖此模块）。

用法：
    from medllm.finetune import lora_config
    cfg = lora_config(r=8, target="q_proj,v_proj")
"""


def lora_config(r: int = 8, lora_alpha: int = 16, target_modules: str = "q_proj,v_proj",
                dropout: float = 0.05, use_qlora: bool = False) -> dict:
    """生成 LoRA/QLoRA 配置字典（不依赖 peft，直接返回参数）。

    供下游 peft.LoraConfig 使用，也便于无 peft 环境时查看配置。
    """
    cfg = {
        "r": r,
        "lora_alpha": lora_alpha,
        "lora_dropout": dropout,
        "target_modules": [m.strip() for m in target_modules.split(",")],
        "task_type": "CAUSAL_LM",
    }
    if use_qlora:
        cfg.update({
            "quantization": "4-bit",
            "bnb_4bit_quant_type": "nf4",       # 4-bit NormalFloat
            "bnb_4bit_use_double_quant": True,  # 双重量化
            "bnb_4bit_compute_dtype": "float16",
        })
    return cfg


def finetune_llm(model_name: str, data_path: str, r: int = 8, use_qlora: bool = False):
    """LoRA/QLoRA 微调（需 transformers + peft 已安装）。

    数据格式：Alpaca（instruction/input/output）JSON。
    """
    try:
        import transformers
        import peft
    except ImportError as e:
        raise ImportError(
            "LoRA 微调需要 transformers + peft，请先安装：\n"
            "pip install transformers peft accelerate bitsandbytes"
        ) from e

    cfg = lora_config(r=r, use_qlora=use_qlora)
    # 此处为骨架，实际训练需接入 Trainer 与数据集加载
    print(f"[medllm.finetune] 准备微调 {model_name}，LoRA 配置：{cfg}")
    return cfg
