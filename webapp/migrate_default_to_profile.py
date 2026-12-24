"""一次性迁移：把 llm_config 的平台默认配置导入为多厂商 profile。

为什么需要
----------
移除旧「平台大模型 Key」面板后，``var/llm_settings.json`` 里的 Key 就成了
看不见也改不了的配置。迁移把它变成新面板里一条可见、可改、可停用的 profile。

安全口径
--------
* 密钥只在本进程内解密再加密，不落中间文件、不打印。
* 迁移后**不删除** ``llm_settings.json``：它仍是 profiles 解析失败时的兜底，
  删掉会让"profiles 文件损坏"直接变成"平台不能对话"。
* 幂等：profile 已存在且已有 Key 时跳过，不覆盖用户后来的修改。
"""
from __future__ import annotations

import sys
from pathlib import Path

WEBAPP = Path(__file__).resolve().parent
sys.path.insert(0, str(WEBAPP))

from app import llm_config, llm_profiles  # noqa: E402


def main() -> int:
    cfg = llm_config.connection()
    provider = (cfg.get("provider") or "").strip()
    key = cfg.get("api_key") or ""
    if key == "EMPTY":
        key = ""
    if not provider or not key:
        print("平台默认配置没有可用密钥，无需迁移。")
        return 0

    existing = {p["id"] for p in llm_profiles.public()["profiles"]}
    if provider in existing:
        print(f"profile「{provider}」已存在，跳过迁移（不覆盖已有配置）。")
        return 0

    llm_profiles.save_profile(
        provider,
        provider=provider,
        base_url=cfg.get("base_url") or "",
        model=cfg.get("model") or "",
        api_key=key,
        purposes=["reasoning", "writing"],
        enabled=True,
        label=f"{provider}（由平台默认导入）",
    )

    got = llm_profiles.resolve("writing", profile_id=provider)
    ok = bool(got.get("ok")) and got.get("api_key") == key
    print(f"已导入 profile「{provider}」· 端点 {cfg.get('base_url')} · 模型 {cfg.get('model')}")
    print("密钥回读校验：", "通过" if ok else "失败——请在新面板里重新填写 Key")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
