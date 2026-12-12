"""国产大模型服务商预设：用户填一个 API Key 就能用。

设计取舍
--------
- 只收录**提供 OpenAI 兼容接口**的服务商，平台不用为每家写一套适配；
- 模型名只是常用几个，用户可自己改（各家模型迭代很快，写死会很快过期）；
- base_url 里不带 /v1 的由前端补齐，后端统一按 `{base}/chat/completions` 调；
- 密钥不写进代码、不打日志，落盘在 var/llm_settings.json（本机明文，见 llm_config.py）。

标注「待验证」的条目：模型名与端点按官方文档写到当前认知，若调不通优先核对官方最新文档。
"""

from __future__ import annotations

PROVIDERS = [
    {
        "id": "deepseek",
        "name": "DeepSeek（深度求索）",
        "base_url": "https://api.deepseek.com/v1",
        "models": ["deepseek-flash", "deepseek-v4-pro"],
        "key_url": "https://platform.deepseek.com/api_keys",
        "note": "deepseek-flash 即官方 V4.1 Flash（2026-09-10 起）；原生支持图片输入。旧名 deepseek-v4-pro 已路由到 V4.1 Flash。",
    },
    {
        "id": "dashscope",
        "name": "通义千问（阿里云百炼）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-plus", "qwen-max", "qwen-vl-max", "qwen-turbo"],
        "key_url": "https://bailian.console.aliyun.com/",
        "note": "中文医学语料覆盖好；要看截图就选 qwen-vl-max（视觉版），qwen-plus 只吃文字。",
    },
    {
        "id": "zhipu",
        "name": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": ["glm-4-plus", "glm-4v-plus", "glm-4-flash", "glm-4-long"],
        "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "note": "glm-4-long 适合整篇论文/标书长文；要看截图选 glm-4v-plus；glm-4-flash 有免费额度。",
    },
    {
        "id": "moonshot",
        "name": "Kimi（月之暗面）",
        "base_url": "https://api.moonshot.cn/v1",
        "models": ["moonshot-v1-32k", "moonshot-v1-128k", "moonshot-v1-8k"],
        "key_url": "https://platform.moonshot.cn/console/api-keys",
        "note": "128k 上下文适合把整篇参考文献丢进去做综述梳理。",
    },
    {
        "id": "ark",
        "name": "豆包（火山方舟）",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "models": ["doubao-pro-32k", "doubao-vision-pro-32k", "doubao-lite-32k"],
        "key_url": "https://console.volcengine.com/ark",
        "note": "模型名通常要填「推理接入点 ID」（ep- 开头），不是模型名——这点与别家不同。",
    },
    {
        "id": "hunyuan",
        "name": "腾讯混元",
        "base_url": "https://api.hunyuan.cloud.tencent.com/v1",
        "models": ["hunyuan-turbo", "hunyuan-pro"],
        "key_url": "https://console.cloud.tencent.com/hunyuan/api-key",
        "note": "腾讯云账号下的 API Key；企业内网走腾讯云更稳。",
    },
    {
        "id": "qianfan",
        "name": "百度文心（千帆 v2）",
        "base_url": "https://qianfan.baidubce.com/v2",
        "models": ["ernie-4.0-8k", "ernie-3.5-8k"],
        "key_url": "https://console.bce.baidu.com/qianfan/ais/console/applicationConsole/application",
        "note": "千帆 v2 才是 OpenAI 兼容口；老 v1 的 AK/SK 换 token 方式这里不支持。",
    },
    {
        "id": "minimax",
        "name": "MiniMax",
        "base_url": "https://api.minimax.chat/v1",
        "models": ["abab6.5s-chat"],
        "key_url": "https://platform.minimaxi.com/user-center/basic-information/interface-key",
        "note": "长文能力一般，适合短问答；不建议用于整篇论文润色。",
    },
    {
        "id": "custom",
        "name": "自定义（OpenAI 兼容）",
        "base_url": "",
        "models": [],
        "key_url": "",
        "note": "内网 vLLM / MindIE / Ollama 端点填这里，例如 http://10.0.0.8:8080/v1。",
    },
]

BY_ID = {p["id"]: p for p in PROVIDERS}
DEFAULT_PROVIDER = "deepseek"


def list_providers() -> list[dict]:
    return PROVIDERS


def get(pid: str) -> dict | None:
    return BY_ID.get(pid)
