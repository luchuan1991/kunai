"""大模型客户端：只依赖标准库（urllib），对接任何 OpenAI 兼容端点。

为什么不用 openai SDK
--------------------
医院内网经常禁止外网 pip，SDK 又多一层版本耦合。``/v1/chat/completions`` 与
``/v1/embeddings`` 是事实标准，用 urllib 发 JSON 即可，零依赖、可审计、易替换。

环境变量
--------
``KUNAI_LLM_BASE_URL``  例 ``http://127.0.0.1:8100/v1``（vLLM-Ascend / Ollama 均兼容）
``KUNAI_LLM_MODEL``     例 ``qwen2.5-14b``
``KUNAI_LLM_API_KEY``   本地服务通常为 ``EMPTY``
``KUNAI_LLM_TIMEOUT``   默认 60 秒
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field


class LLMError(RuntimeError):
    """调用失败（网络、鉴权、超时、返回格式异常）。"""


@dataclass
class LLMClient:
    base_url: str = ""
    model: str = ""
    api_key: str = field(default="EMPTY", repr=False)
    timeout: int = 60
    max_retries: int = 2
    temperature: float = 0.2
    history: list[dict] = field(default_factory=list)

    @classmethod
    def from_env(cls, **overrides) -> LLMClient:
        cfg = {
            "base_url": os.getenv("KUNAI_LLM_BASE_URL", "").rstrip("/"),
            "model": os.getenv("KUNAI_LLM_MODEL", ""),
            "api_key": os.getenv("KUNAI_LLM_API_KEY", "EMPTY"),
            "timeout": int(os.getenv("KUNAI_LLM_TIMEOUT", "60")),
        }
        if overrides.get("base_url") and overrides["base_url"].rstrip("/") != cfg["base_url"]:
            cfg["api_key"] = "EMPTY"
        cfg.update({k: v for k, v in overrides.items() if v is not None})
        client = cls(**cfg)
        if not client.base_url:
            raise LLMError(
                "未配置 KUNAI_LLM_BASE_URL。本地大模型先按 kunai/README §4.9 起服务，"
                "再 export KUNAI_LLM_BASE_URL=http://127.0.0.1:8100/v1"
            )
        return client

    # -- 内部 -------------------------------------------------------------
    def _post(self, path: str, payload: dict) -> dict:
        url = f"{self.base_url}{path}"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        last: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                req = urllib.request.Request(url, data=body, headers=headers, method="POST")
                from .vault import open_model
                with open_model(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                last = LLMError(f"HTTP {exc.code}")
                if exc.code in (400, 401, 403, 404):  # 配置问题，重试无意义
                    raise last from exc
            except Exception as exc:  # 网络/超时
                last = LLMError(type(exc).__name__)
            time.sleep(1.5 * (attempt + 1))
        raise LLMError(f"调用模型失败：{last}")

    # -- 对外 -------------------------------------------------------------
    def chat(
        self,
        messages: list[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> str:
        """标准对话接口，返回助手文本。"""
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "stream": False,
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        data = self._post("/chat/completions", payload)
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise LLMError("返回格式异常") from exc
        self.history.append({"messages": messages, "answer": text})
        return text

    def ask(self, question: str, system: str | None = None, **kwargs) -> str:
        """单轮提问的语法糖。"""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": question})
        return self.chat(messages, **kwargs)

    def embed(self, texts: list[str]) -> list[list[float]]:
        """向量化。服务不支持时抛 LLMError，调用方应回退关键词检索。"""
        data = self._post("/embeddings", {"model": self.model, "input": texts})
        try:
            items = sorted(data["data"], key=lambda d: d.get("index", 0))
            return [d["embedding"] for d in items]
        except (KeyError, TypeError) as exc:
            raise LLMError("嵌入接口返回格式异常（该服务可能不支持 /embeddings）") from exc

    def health(self) -> dict:
        """检查端点是否可用（用于自检）。"""
        url = f"{self.base_url}/models"
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310
                data = json.loads(resp.read().decode("utf-8"))
            ids = [m.get("id") for m in data.get("data", [])]
            return {"ok": True, "models": ids, "configured": self.model,
                    "model_present": (self.model in ids) if ids else None}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "url": url}


def ask(question: str, system: str | None = None, **kwargs) -> str:
    """便捷函数：按环境变量建客户端并提问。"""
    return LLMClient.from_env().ask(question, system=system, **kwargs)
