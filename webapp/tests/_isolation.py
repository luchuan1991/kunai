"""账号/订阅/工具平台类测试的公共隔离装置。

为什么需要它
------------
这几个模块都在断"第一个注册的是管理员""普通用户不能越权"，而它们共用
同一个 SQLite 账号库。谁先跑、谁先注册，直接决定断言真假——典型症状是
单跑全绿、合跑必红，且报错指向业务代码而不是测试。

做法：**每个模块一个独立 var 目录**，在模块导入 app 之前就把路径指过去，
并把 accounts / agent_store 的模块级常量一起改掉（它们在导入期就定格了）。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

WEBAPP = Path(__file__).resolve().parent.parent
REPO = WEBAPP.parent
for p in (str(WEBAPP), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

# 平台包（medtcm 等）不在 site-packages，靠 kunai_runtime 注入 sys.path
try:
    import kunai_runtime  # noqa: F401
except Exception:  # noqa: BLE001
    pass


def isolate(tmp: Path) -> None:
    """把账号与智能体的落盘位置指到一个干净目录。"""
    from app import accounts, agent_store
    from app import config as cfg

    from app import llm_config
    llm_config.SETTINGS = tmp / "llm_settings.json"
    cfg.VAR_DIR = tmp
    cfg.UPLOADS_DIR = tmp / "uploads"
    cfg.ANALYSIS_DIR = tmp / "analysis"
    cfg.PROJECTS_DIR = tmp / "projects"

    accounts.ACCOUNTS_DIR = tmp / "accounts"
    accounts.DB_PATH = tmp / "accounts" / "account.db"
    accounts._PHONE_SALT = None

    agent_store.AGENT_DIR = tmp / "agent"
    agent_store.DB_PATH = tmp / "agent" / "agent.db"
    agent_store.WORKSPACE_ROOT = tmp / "agent" / "workspaces"


@pytest.fixture()
def fresh(tmp_path):
    """每个用例一份干净库。需要"从零开始"的用例用它，不要靠删文件。"""
    isolate(tmp_path)
    from app import accounts

    accounts.init_db()
    return tmp_path


def make_var_dir(prefix: str) -> Path:
    d = Path(tempfile.mkdtemp(prefix=prefix))
    os.environ["KUNAI_VAR_DIR"] = str(d)
    return d



def provision(client, *, json):
    """为旧手机号、双身份及后台建号测试准备账号，再走实际的密码登录接口。"""
    from httpx import Response
    from app import accounts

    try:
        accounts.create_user(phone=json.get("phone", ""), email=json.get("email", ""),
                             nickname=json.get("nickname", ""), password=json["password"],
                             invite=json.get("invite", ""))
    except ValueError as exc:
        return Response(400, json={"detail": str(exc)})
    return client.post("/api/account/login", json={
        "phone": json.get("phone") or json["email"], "password": json["password"]})
