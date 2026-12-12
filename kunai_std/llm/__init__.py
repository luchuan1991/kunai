"""大模型（llm）：本地端点调用、检索增强、出网与 PHI 双闸、提示词模板。

| 需求 | 入口 |
|------|------|
| 对话 | :func:`ask` / :class:`LLMClient` |
| 检索增强问答 | :class:`RagPipeline` / :func:`quick_ask` |
| 出网与隐私检查 | :func:`check_outbound` / :func:`redact` / :func:`assert_safe` |
| 提示词模板 | :func:`render` / :func:`list_templates` |

默认走内网 OpenAI 兼容端点（vLLM-Ascend / Ollama 均可），
不配置 ``KUNAI_LLM_BASE_URL`` 时除"仅检索"模式外都会明确报错，不会偷偷联网。
"""
from __future__ import annotations

from .client import LLMClient, LLMError, ask
from .guard import assert_safe, check_outbound, is_local_endpoint, redact, scan_phi
from .prompts import TEMPLATES, VERSION as PROMPT_VERSION, list_templates, render
from .rag import Document, RagPipeline, chunk_text, quick_ask

__all__ = [
    "LLMClient", "LLMError", "ask",
    "RagPipeline", "Document", "chunk_text", "quick_ask",
    "check_outbound", "redact", "assert_safe", "scan_phi", "is_local_endpoint",
    "render", "list_templates", "TEMPLATES", "PROMPT_VERSION",
]
