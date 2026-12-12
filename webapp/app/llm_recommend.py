"""本地大模型的部署建议（前端「未连接模型」时直接展示）。

为什么写死在这里：医生拿到 8 张卡之后最常问的就是"装哪个、开几卡"，
把结论放在代码里，前端一打开就能看到命令行，不用去翻文档。
改动口径时只改这一处。
"""

from __future__ import annotations

# 按单卡 64GB HBM 估算（910B3）；若是 910B4（32GB/卡），把 TP 翻倍
HARDWARE = "8× Ascend 910B（按 64GB/卡计，合计约 512GB HBM）"

PRIMARY = {
    "model": "DeepSeek-R1-Distill-Qwen-32B",
    "served_name": "deepseek-r1-distill-qwen-32b",
    "tp": 2,
    "dtype": "bfloat16",
    "max_len": 32768,
    "vram": "FP16 约 64GB 权重 + KV cache，TP=2 时单副本占 2 卡",
    "why": "中文医学写作与统计问答的性价比拐点：比 14B 少胡说，比 70B 便宜一半以上，"
           "8 卡还能起 3–4 个副本做并发",
}

ALTERNATIVES = [
    {
        "model": "DeepSeek-R1-Distill-Llama-70B",
        "tp": 4,
        "when": "要最强推理、且写作以英文为主。中文表达明显不如 Qwen 版，"
                "医学中文润色不建议作为首选",
    },
    {
        "model": "DeepSeek-R1-Distill-Qwen-14B",
        "tp": 1,
        "when": "只是起草/改写，或要留给影像模型腾卡；单卡可跑，质量下降明显",
    },
]

COMMANDS = [
    "# 1) 起服务（vLLM-Ascend 镜像内，模型挂在 /models 下）",
    "export ASCEND_RT_VISIBLE_DEVICES=0,1",
    "vllm serve /models/DeepSeek-R1-Distill-Qwen-32B \\",
    "  --served-model-name deepseek-r1-distill-qwen-32b \\",
    "  --tensor-parallel-size 2 --max-model-len 32768 --port 8080",
    "",
    "# 2) 让 kunai 连上它（端口别用 8000，平台自己占着）",
    "set KUNAI_LLM_BASE_URL=http://<服务器IP>:8080/v1",
    "set KUNAI_LLM_MODEL=deepseek-r1-distill-qwen-32b",
    "",
    "# 3) 没有昇腾卡时，先用 Ollama 顶上（同款蒸馏权重）",
    "ollama pull deepseek-r1:32b",
]

NOTES = [
    "R1 蒸馏模型会先输出思维链，聊天里会看到较长的 think 段；平台温度默认 0.3，适合写作与统计问答。",
    "8 张卡建议拆成 2 个 TP=2 副本（各 16k 上下文）而不是 1 个 TP=8 副本：医学问答并发低但请求长，"
    "多副本来得实在。",
    "vLLM-Ascend 的版本要跟 CANN、驱动对齐，具体最低版本请以官方发布说明为准（此处未验证）。",
    "生产环境若要走 MindIE，接口同样是 OpenAI 兼容，环境变量不用改。",
]


def payload() -> dict:
    return {
        "hardware": HARDWARE,
        "primary": PRIMARY,
        "alternatives": ALTERNATIVES,
        "commands": COMMANDS,
        "notes": NOTES,
    }
