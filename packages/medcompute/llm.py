"""国产大模型统一调用层。

约束来自使用场景，不是技术偏好：

1. **只用国产 API**——医学文本不出境，这是硬线；
2. **一个接口多家可切**——都是 OpenAI 兼容协议，换服务商只改 base_url + key；
3. **调用前必须过脱敏**——LLM 的输入就是病历原文，这是最容易漏的一环。

所以 :class:`LLMClient` 把「脱敏」做进调用链默认路径，而不是留给调用方自觉：
``scrub=True`` 时每个 message 的 content 都会先过 :class:`~.desensitize.Desensitizer`，
并回报命中了多少处标识符。

已核验的接口地址（2026-11）
--------------------------
- DeepSeek 官方：``https://api.deepseek.com/v1``
- 硅基流动：``https://api.siliconflow.cn/v1``（一个 Key 接多家模型）
- 阿里百炼：``https://dashscope.aliyuncs.com/compatible-mode/v1``
- 共绩算力：``https://api.suanli.cn/v1``
- 优云智算模型广场：``https://api.modelverse.cn/v1``
- 蓝耘元生代：``https://maas-api.lanyun.net/v1``（model 需带 ``/maas/`` 前缀）
- 火山方舟：``https://ark.cn-beijing.volces.com/api/v3``（model 填推理接入点 ID）
- 智谱：``https://open.bigmodel.cn/api/paas/v4``

模型名各平台迭代很快，:data:`PRESETS` 里的默认值只求「大概率可用」，
调用前用 :meth:`LLMClient.test` 探一次，失败就显式报错而不是静默降级。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import requests

from .desensitize import Desensitizer


class LLMError(RuntimeError):
    """大模型调用失败。``kind`` 取值：auth / balance / network / model / unknown。"""

    def __init__(self, message: str, kind: str = "unknown", provider: str = "", raw: dict | None = None):
        super().__init__(f"[{provider or '-'}/{kind}] {message}")
        self.kind = kind
        self.provider = provider
        self.raw = raw or {}

    def actionable(self) -> str:
        return {
            "auth": "API Key 无效或已过期，请到服务商控制台重新生成",
            "balance": "账户余额或 Token 额度不足，请充值",
            "model": "模型名不被该服务商支持，请到模型广场复制准确 ID",
            "network": "网络不通，请检查代理设置",
        }.get(self.kind, "请查看服务商错误详情")


@dataclass(frozen=True)
class LLMPreset:
    """一家国产大模型服务商。"""

    key: str
    label: str
    base_url: str
    default_model: str
    models: tuple[str, ...] = ()
    env: tuple[str, ...] = ()
    note: str = ""

    def api_key(self) -> str:
        for name in self.env:
            value = os.environ.get(name)
            if value:
                return value
        return ""


def normalize_base_url(url: str) -> str:
    """把用户各种贴法统一成「不带 /chat/completions 的 base」。

    实测用户会贴这三种，都得能吃下：

    - ``https://api.example.com/v1/chat/completions``  ← 界面示例里就是这种
    - ``https://api.example.com/v1/``
    - ``https://api.example.com``
    """
    base = (url or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/completions"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return base.rstrip("/")


PRESETS: dict[str, LLMPreset] = {
    "deepseek": LLMPreset(
        key="deepseek", label="DeepSeek 官方",
        base_url="https://api.deepseek.com/v1",
        default_model="deepseek-chat",
        models=("deepseek-chat", "deepseek-reasoner"),
        env=("DEEPSEEK_API_KEY",),
        note="单价最低（V4-Flash 约 1/2 元每百万 token），多源聚合与写作润色首选",
    ),
    "siliconflow": LLMPreset(
        key="siliconflow", label="硅基流动",
        base_url="https://api.siliconflow.cn/v1",
        default_model="deepseek-ai/DeepSeek-V3",
        models=("deepseek-ai/DeepSeek-V3", "Qwen/Qwen3-235B-A22B", "Qwen/Qwen3-8B"),
        env=("SILICONFLOW_API_KEY",),
        note="一个 Key 接多家模型，凌晨有折扣",
    ),
    "dashscope": LLMPreset(
        key="dashscope", label="阿里百炼",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        default_model="qwen-plus",
        models=("qwen-plus", "qwen-max", "qwen-turbo"),
        env=("DASHSCOPE_API_KEY",),
        note="模型最全，夜间折扣，企业发票最正规",
    ),
    "suanli": LLMPreset(
        key="suanli", label="共绩算力 MaaS",
        base_url="https://api.suanli.cn/v1",
        default_model="deepseek/deepseek-v4-flash",
        models=("deepseek/deepseek-v4-flash", "deepseek/deepseek-v4-pro"),
        env=("SUANLI_API_KEY", "GONGJI_API_KEY"),
        note="与算力同一个账户，余额通用",
    ),
    "modelverse": LLMPreset(
        key="modelverse", label="优云智算 模型广场",
        base_url="https://api.modelverse.cn/v1",
        default_model="deepseek-ai/DeepSeek-V3",
        models=("deepseek-ai/DeepSeek-V3", "Qwen/Qwen3-235B-A22B"),
        env=("COMPSHARE_MODEL_KEY", "MODELVERSE_API_KEY"),
        note="注意：与 CompShare 的 API 公钥/私钥不是同一套凭证",
    ),
    "lanyun": LLMPreset(
        key="lanyun", label="蓝耘元生代",
        base_url="https://maas-api.lanyun.net/v1",
        default_model="/maas/deepseek-ai/DeepSeek-V3.2",
        models=("/maas/deepseek-ai/DeepSeek-V3.2", "/maas/qwen/Qwen3-32B"),
        env=("LANYUN_API_KEY",),
        note="支持批量推理，价格约为实时价的 50%",
    ),
    "ark": LLMPreset(
        key="ark", label="火山方舟",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        default_model="",
        models=(),
        env=("ARK_API_KEY",),
        note="model 必须填推理接入点 ID（ep-xxxx），不是模型名",
    ),
    "zhipu": LLMPreset(
        key="zhipu", label="智谱 GLM",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        default_model="glm-4-plus",
        models=("glm-4-plus", "glm-4-flash"),
        env=("ZHIPU_API_KEY",),
        note="glm-4-flash 有免费额度，适合先跑通链路",
    ),
    #: 兜底：任何 OpenAI 兼容服务（含院内网关、本地 vLLM、Ollama、中转站）
    "custom": LLMPreset(
        key="custom", label="自定义（OpenAI 兼容）",
        base_url="",
        default_model="",
        env=("KUNAI_LLM_KEY", "OPENAI_API_KEY"),
        note="填接口地址 + Key + 模型名即可；地址可以带 /chat/completions，会自动去掉",
    ),
}

#: 推荐接入顺序：便宜 → 稳 → 备用
DEFAULT_ORDER: tuple[str, ...] = (
    "deepseek", "siliconflow", "dashscope", "suanli", "modelverse", "lanyun", "ark", "zhipu",
)


@dataclass
class LLMReply:
    """一次模型回复。"""

    text: str
    provider: str = ""
    model: str = ""
    usage: dict = field(default_factory=dict)
    scrubbed: int = 0          # 发送前替换掉的标识符个数
    raw: dict = field(default_factory=dict)


class LLMClient:
    """OpenAI 兼容的国产大模型客户端（零重依赖，只用 requests）。

    Example
    -------
    >>> c = LLMClient("deepseek", api_key="sk-...")
    >>> r = c.chat([{"role": "user", "content": "用一句话解释 COX 回归"}])
    >>> r.scrubbed, r.text[:20]
    (0, 'COX 回归是...')
    """

    def __init__(
        self,
        provider: str = "deepseek",
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout: int = 120,
        desensitizer: Desensitizer | None = None,
        scrub: bool = True,
        tool_call: bool = True,
        vision: bool = False,
        reasoning: bool = False,
        max_input_tokens: int = 0,
        max_output_tokens: int = 0,
    ):
        if provider not in PRESETS:
            raise KeyError(f"未知大模型服务商：{provider}（可用：{sorted(PRESETS)}）")
        self.preset = PRESETS[provider]
        self.provider = provider
        self.api_key = api_key or (self.preset.api_key() if provider != "custom" and not base_url else "")
        self.model = model or os.environ.get("KUNAI_LLM_MODEL") or self.preset.default_model
        self.base = normalize_base_url(base_url or self.preset.base_url)
        self.timeout = timeout
        self.desensitizer = desensitizer or Desensitizer()
        self.scrub_enabled = scrub
        #: 能力声明——决定哪些请求参数可以发（不是所有兼容网关都吃 tools / image_url）
        self.tool_call = tool_call
        self.vision = vision
        self.reasoning = reasoning
        self.max_input_tokens = max_input_tokens
        self.max_output_tokens = max_output_tokens
        self._s = requests.Session()

        if provider == "custom":
            missing = [
                name for name, value in
                (("接口地址", self.base), ("模型名称", self.model), ("API Key", self.api_key))
                if not value
            ]
            if missing:
                raise LLMError(f"自定义服务商缺少：{'、'.join(missing)}", "auth", self.provider)

    # ------------------------------------------------------------------ 调用

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        scrub: bool | None = None,
        strict: bool = False,
        tools: list[dict] | None = None,
    ) -> LLMReply:
        """发一轮对话。

        Parameters
        ----------
        scrub
            ``None`` 跟构造参数走；``True`` 强制脱敏；``False`` 关闭（仅限公开数据）。
        strict
            ``True`` 时，检测到身份证/手机号/病历号而调用方要求不脱敏，直接拒绝发送。
        tools
            OpenAI 格式的工具定义。模型未开启「工具调用」能力时会明确报错，
            而不是把请求发出去被网关静默忽略。
        """
        if not self.api_key:
            raise LLMError(
                f"未配置 {self.preset.label} 的 API Key（环境变量 {'/'.join(self.preset.env)}）",
                "auth", self.provider,
            )
        if not self.model:
            raise LLMError(f"{self.preset.label} 必须显式指定 model（如推理接入点 ID）", "model", self.provider)
        if not self.base:
            raise LLMError(f"{self.preset.label} 缺少接口地址（填到 /v1 为止即可）", "auth", self.provider)
        if tools and not self.tool_call:
            raise LLMError("该模型未开启「工具调用」，无法传 tools 参数", "model", self.provider)
        if not self.vision and self._has_image(messages):
            raise LLMError("该模型未开启「图片输入」，消息里不能带 image_url", "model", self.provider)
        if self.max_output_tokens and max_tokens > self.max_output_tokens:
            max_tokens = self.max_output_tokens

        do_scrub = self.scrub_enabled if scrub is None else scrub
        hits = 0
        if do_scrub:
            messages, hits = self._scrub_messages(messages)
        elif strict:
            for msg in messages:
                report = self.desensitizer.scan(self._text_of(msg))
                if report.high_risk:
                    raise LLMError(
                        f"输入含高风险标识符（{report}），已阻止发送。请开启脱敏或换本地模型",
                        "auth", self.provider,
                    )

        body: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        from kunai_std.llm.vault import endpoint
        endpoint(self.base)
        try:
            resp = self._s.post(
                f"{self.base}/chat/completions",
                allow_redirects=False, json=body,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise LLMError("模型网络请求失败", "network", self.provider) from None

        if resp.status_code == 401:
            raise LLMError("鉴权失败", "auth", self.provider, raw={"status": 401})
        if resp.status_code in (402, 429):
            raise LLMError("模型余额或调用频率受限", "balance", self.provider, raw={"status": resp.status_code})
        if resp.status_code >= 300:
            kind = "model" if "model" in resp.text.lower() else "unknown"
            raise LLMError(f"模型返回 HTTP {resp.status_code}", kind, self.provider, raw={"status": resp.status_code})

        try:
            data = resp.json()
        except ValueError as exc:
            raise LLMError(f"响应不是合法 JSON：{exc}", "unknown", self.provider) from exc

        choices = data.get("choices") or []
        text = ""
        if choices:
            text = (choices[0].get("message") or {}).get("content", "") or ""
        return LLMReply(
            text=text,
            provider=self.provider,
            model=data.get("model", self.model),
            usage=data.get("usage", {}) or {},
            scrubbed=hits,
            raw=data,
        )

    def complete(self, prompt: str, system: str = "", **kw) -> LLMReply:
        """单轮便捷方法。"""
        messages: list[dict] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages, **kw)

    def test(self) -> tuple[bool, str]:
        """探一次连通性，返回 (是否可用, 说明)。对应界面上的「测试连接」按钮。

        只发 8 个 token 的探针，成本可忽略；失败要把原因说到能改配置为止。
        """
        import time

        t0 = time.time()
        try:
            reply = self.complete("回复两个字：可用", max_tokens=8, temperature=0)
        except LLMError as exc:
            return False, f"{exc}；{exc.actionable()}"
        ms = int((time.time() - t0) * 1000)
        caps = "、".join(k for k, v in self.capabilities().items() if v and k != "自定义协议") or "纯文本"
        return True, (
            f"连接成功（{ms} ms）｜模型 {reply.model or self.model}｜"
            f"能力 {caps}｜地址 {self.base}"
        )

    def capabilities(self) -> dict[str, bool]:
        """能力清单，给界面打勾用。"""
        return {
            "工具调用": self.tool_call,
            "图片输入": self.vision,
            "思考模式": self.reasoning,
            "自定义协议": self.provider == "custom",
        }

    def limits(self) -> dict[str, int]:
        return {
            "输入": self.max_input_tokens,
            "输出": self.max_output_tokens,
        }

    # ---------------------------------------------------------------- 内部

    @staticmethod
    def _text_of(msg: dict) -> str:
        """取消息里的纯文本部分（vision 消息的 content 是列表）。"""
        content = msg.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(
                part.get("text", "") for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        return ""

    @classmethod
    def _has_image(cls, messages: list[dict]) -> bool:
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list) and any(
                isinstance(p, dict) and p.get("type") in ("image_url", "image") for p in content
            ):
                return True
        return False

    def _scrub_messages(self, messages: list[dict]) -> tuple[list[dict], int]:
        """逐条脱敏文本内容，返回 (新消息列表, 命中总数)。不改原列表。

        vision 消息（content 是列表）只洗其中的 text 片段，图片本身不动——
        图片里的 PHI 需要 OCR + 人工复核，不在这一层的责任范围。
        """
        out: list[dict] = []
        hits = 0
        for msg in messages:
            new = dict(msg)
            content = new.get("content")
            if isinstance(content, str):
                hits += self.desensitizer.scan(content).total
                new["content"] = self.desensitizer.scrub(content)
            elif isinstance(content, list):
                parts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text = str(part.get("text", ""))
                        hits += self.desensitizer.scan(text).total
                        parts.append({**part, "text": self.desensitizer.scrub(text)})
                    else:
                        parts.append(part)
                new["content"] = parts
            out.append(new)
        return out, hits


def available_providers() -> list[LLMPreset]:
    """按推荐顺序列出服务商（自定义永远排最后）。"""
    return [PRESETS[k] for k in DEFAULT_ORDER if k in PRESETS] + [PRESETS["custom"]]


def build_client(config: dict | None = None) -> LLMClient:
    """从 kunai 配置里挑一家能用的服务商。

    优先配置里指定的；没指定就按 :data:`DEFAULT_ORDER` 找第一个有 Key 的。
    ``provider="custom"`` 时从 ``config["custom"]`` 读地址/模型/能力开关。
    """
    config = config or {}
    prefer = config.get("provider", "")

    if prefer == "custom":
        custom = config.get("custom") or {}
        return LLMClient(
            "custom",
            api_key=custom.get("api_key") or None,
            model=custom.get("model") or config.get("model") or None,
            base_url=custom.get("base_url") or None,
            tool_call=bool(custom.get("tool_call", True)),
            vision=bool(custom.get("vision", False)),
            reasoning=bool(custom.get("reasoning", False)),
            max_input_tokens=int(custom.get("max_input_tokens", 0) or 0),
            max_output_tokens=int(custom.get("max_output_tokens", 0) or 0),
        )

    if prefer and prefer in PRESETS:
        return LLMClient(prefer, api_key=config.get("api_key") or None, model=config.get("model") or None)
    for key in DEFAULT_ORDER:
        preset = PRESETS[key]
        if preset.api_key() or config.get("api_key"):
            return LLMClient(key, api_key=config.get("api_key") or None)
    raise LLMError(
        "没有可用的国产大模型 Key，请设置 DEEPSEEK_API_KEY 或在配置里填 llm.api_key",
        "auth",
    )
