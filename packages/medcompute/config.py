"""凭证与策略配置。

存放位置：``~/.kunai/compute.json``（用户目录，不进仓库）。
环境变量优先级高于文件，方便 CI / 临时切换账号。

文件长这样::

    {
      "providers": {
        "compshare": {"public_key": "...", "private_key": "...", "image": "compshareImage-xxx"}
      },
      "llm": {"provider": "deepseek", "api_key": "sk-..."},
      "policy": {"prefer_local": true, "allow_phi_cloud": false}
    }

安全约定
--------
- 文件权限尽量收到 600（Windows 上尽力而为，不保证）；
- :meth:`ComputeConfig.masked` 给界面展示用，绝不把明文密钥打到日志。
"""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CONFIG_ENV = "KUNAI_COMPUTE_CONFIG"


def default_path() -> Path:
    override = os.environ.get(CONFIG_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / ".kunai" / "compute.json"


#: 环境变量 → (平台, 字段)
ENV_KEYS: dict[str, tuple[str, str]] = {
    "AUTODL_TOKEN": ("autodl", "token"),
    "COMPSHARE_PUBLIC_KEY": ("compshare", "public_key"),
    "COMPSHARE_PRIVATE_KEY": ("compshare", "private_key"),
    "COMPSHARE_IMAGE": ("compshare", "image"),
    "COMPSHARE_REGION": ("compshare", "region"),
    "COMPSHARE_ZONE": ("compshare", "zone"),
    "DEEPSEEK_API_KEY": ("llm", "api_key"),
}


@dataclass
class ComputeConfig:
    """一份完整配置。"""

    providers: dict[str, dict[str, Any]] = field(default_factory=dict)
    llm: dict[str, Any] = field(default_factory=dict)
    policy: dict[str, Any] = field(default_factory=dict)
    path: Path | None = None

    # ------------------------------------------------------------------ 读写

    @classmethod
    def load(cls, path: str | Path | None = None) -> "ComputeConfig":
        p = Path(path).expanduser() if path else default_path()
        data: dict[str, Any] = {}
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
        cfg = cls(
            providers=dict(data.get("providers") or {}),
            llm=dict(data.get("llm") or {}),
            policy=dict(data.get("policy") or {}),
            path=p,
        )
        cfg._apply_env()
        return cfg

    def _apply_env(self) -> None:
        for env, (section, key) in ENV_KEYS.items():
            value = os.environ.get(env)
            if not value:
                continue
            if section == "llm":
                self.llm.setdefault("api_key", value)
            else:
                self.providers.setdefault(section, {})[key] = value
        provider = os.environ.get("KUNAI_LLM_PROVIDER")
        if provider:
            self.llm.setdefault("provider", provider)

    def save(self, path: str | Path | None = None) -> Path:
        p = Path(path).expanduser() if path else (self.path or default_path())
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {"providers": self.providers, "llm": self.llm, "policy": self.policy}
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            p.chmod(stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass
        self.path = p
        return p

    # ------------------------------------------------------------------ 便捷

    def set_provider(self, name: str, **creds: Any) -> None:
        self.providers.setdefault(name, {}).update({k: v for k, v in creds.items() if v})

    def provider_names(self) -> list[str]:
        """已填齐凭证的平台（按文件里的顺序）。"""
        ready: list[str] = []
        for name, creds in self.providers.items():
            if not creds:
                continue
            if name == "compshare" and not (creds.get("public_key") and creds.get("private_key")):
                continue
            if name == "autodl" and not creds.get("token"):
                continue
            ready.append(name)
        return ready

    def provider_creds(self) -> dict[str, dict[str, Any]]:
        return {n: self.providers[n] for n in self.provider_names()}

    def masked(self) -> dict[str, Any]:
        """脱敏后的配置，用于界面展示与日志。

        只遮密钥类字段；地址、模型名、能力开关照原样显示——否则界面上看到
        ``http****ns`` 这种既看不出问题、也没保护到任何东西。
        """
        secret_keys = ("key", "token", "secret", "password")

        def _mask_value(key: str, value: Any) -> Any:
            if not any(s in key.lower() for s in secret_keys):
                return value
            if isinstance(value, str) and len(value) > 8:
                return value[:4] + "****" + value[-2:]
            if isinstance(value, str) and value:
                return "****"
            return value

        llm_masked = {
            "provider": self.llm.get("provider", ""),
            "model": self.llm.get("model", ""),
            "api_key": _mask_value("api_key", self.llm.get("api_key", "")),
        }
        custom = self.llm.get("custom")
        if isinstance(custom, dict):
            llm_masked["custom"] = {k: _mask_value(k, v) for k, v in custom.items()}

        return {
            "providers": {
                name: {k: _mask_value(k, v) for k, v in creds.items()}
                for name, creds in self.providers.items()
            },
            "llm": llm_masked,
            "policy": dict(self.policy),
        }
