"""账号迁移应保留密码、会话和余额，并能在并发启动时恢复。"""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import accounts
from app.api.account import router


@pytest.fixture
def account_db(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "ACCOUNTS_DIR", tmp_path)
    monkeypatch.setattr(accounts, "DB_PATH", tmp_path / "account.db")
    monkeypatch.setattr(accounts, "_PHONE_SALT", None)
    accounts.init_db()
    user = accounts.create_user("13800001111", "测试", "fixture-password")
    token = accounts.issue_session(user["id"])
    with closing(sqlite3.connect(accounts.DB_PATH)) as conn:
        yield conn, user, token


@pytest.mark.parametrize("interrupted", [True, False])
def test_concurrent_startup_preserves_login(account_db, interrupted):
    conn, user, token = account_db
    if interrupted:
        # 旧迁移完成复制后原表被移除，另一初始化线程创建了空表。
        conn.execute("CREATE TABLE _users_new AS SELECT * FROM users")
        conn.execute("DROP TABLE users")
        conn.executescript(accounts.SCHEMA)
    else:
        conn.execute("CREATE UNIQUE INDEX old_phone ON users(phone_hash)")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: accounts.init_db(), range(8)))
    version = conn.execute("PRAGMA schema_version").fetchone()
    accounts.init_db()
    assert conn.execute("PRAGMA schema_version").fetchone() == version
    assert not conn.execute("PRAGMA table_info(_users_new)").fetchall()
    assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    assert accounts.resolve_session(token)["id"] == user["id"]
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        response = client.post("/api/account/login", json={
            "phone": "13800001111", "password": "fixture-password",
        })
        assert response.status_code == 200
        assert response.json()["user"]["compute"] == user["compute"]
    for email in ("a@example.com", "b@example.com"):
        accounts.create_user("", "测试", "fixture-password", email=email)


def test_conflicting_migration_keeps_both_tables(account_db):
    conn, user, token = account_db
    with conn:
        conn.execute("CREATE TABLE _users_new AS SELECT * FROM users")
        conn.execute("UPDATE _users_new SET compute = compute + 1")
    with pytest.raises(sqlite3.DatabaseError, match="数据冲突"):
        accounts.init_db()
    assert accounts.resolve_session(token)["compute"] == user["compute"]
    assert conn.execute("SELECT compute FROM _users_new").fetchone()[0] == user["compute"] + 1
