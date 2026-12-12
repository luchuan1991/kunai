"""本地服务（serving）：把方案编排暴露成 HTTP 接口 + 运行记录查询。

| 需求 | 入口 |
|------|------|
| 起服务 | ``python -m kunai_std.serving --port 8848`` |
| 只要逻辑层（测试/嵌入） | :class:`Api` |
| 方案与记录持久化 | :class:`Store` |

默认只监听本机，不做鉴权。患者数据场景请勿直接暴露到院内网。
"""
from __future__ import annotations

from .api import Api
from .server import main, make_server
from .store import Store

__all__ = ["Api", "Store", "make_server", "main"]
