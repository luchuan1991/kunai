"""工具—工作流一致性：不许有「做完但没人用得上」的工具。

两件事：
1) 每个本地工具都必须至少出现在一条研究链路（科研工作台）或一套研究方案模板里；
2) 链路与模板里写的每个 `#/xxx` 都必须是真实存在的路由。

这两条是「不要重复、要符合工作流」的机器化版本：新增工具忘了接入，
或者模板里链了一个不存在的页面，测试直接红。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "static" / "assets"
WORK = (ROOT / "pages_work.js").read_text(encoding="utf-8")
CHAT = (ROOT / "pages_chat.js").read_text(encoding="utf-8")
APP = (ROOT / "app.js").read_text(encoding="utf-8")


def _local_tools() -> list[tuple[str, str]]:
    """从 pages_work 的 local 映射表里取「工具 id → 路由」。"""
    m = re.search(r"const routes = \{(.*?)\n  \};", WORK, re.S)
    assert m, "没找到本地工具路由映射表"
    return re.findall(r"([a-z_0-9]+):\s*'([^']+)'", m.group(1))


def test_every_tool_reaches_a_workflow():
    tools = _local_tools()
    assert len(tools) >= 24, tools
    assert len(dict(tools)) == len(tools), "分析工具标识重复"
    heads = set(re.findall(r"head === '([a-z0-9-]+)'", APP))
    assert not {route for _, route in tools} - heads
    orphans = []
    for tid, route in tools:
        n = len(re.findall(r"#/" + re.escape(route) + r"(?![a-z-])", WORK + CHAT))
        if n == 0:
            orphans.append(f"{tid} → #/{route}")
    assert not orphans, "这些工具在链路与模板里都没人引用：" + "；".join(orphans)


def test_all_links_resolve():
    heads = set(re.findall(r"head === '([a-z0-9-]+)'", APP))
    hrefs = set(re.findall(r"href=\"#/([a-z0-9-]+)\"", WORK + CHAT))
    hrefs |= set(re.findall(r"h: '#/([a-z0-9-]+)'", WORK))
    missing = sorted(h for h in hrefs if h not in heads)
    assert not missing, f"这些链接没有对应路由：{missing}"


def test_workbench_modes_have_prompt_keys():
    """模式必须带提示词 key：否则选了模式，助手那边拿不到该领域的规则。

    这条是被 rad 模式漏 key 的 bug 逼出来的 —— 当时选了「影像组学」，
    后端 rad_mech 规则一条都没生效。
    """
    # 只看工作台那组模式：页头还有「对话 / 写作润色 / 文献检索」三个切换项，
    # 它们本来就不带提示词 key，混进来会误报
    block = re.search(r"const WB_MODES = \[(.*?)\n\];", CHAT, re.S)
    assert block, "没找到 WB_MODES"
    modes = re.findall(r"\{ k: '([a-z]+)', cn: '([^']+)'(.*?)\}", block.group(1), re.S)
    assert modes
    no_key = [cn for _, cn, rest in modes if 'prompt:' not in rest]
    assert not no_key, f"这些模式没带 prompt key：{no_key}"
