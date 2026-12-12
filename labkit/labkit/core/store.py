"""SQLite 状态存储层.

一张 runs 表 + 一张 nodes 表, 覆盖 graph 与 loop 两层所需的全部状态.

设计要点:
  - WAL 模式: 允许读写并发, 长任务写状态时不阻塞查询
  - 幂等 upsert: 重复调度同一节点不会产生脏数据
  - 状态机: pending -> running -> success / failed / skipped
            任一 running 且心跳超时 -> 视为 broken, 可被续跑接管
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id       TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    spec_json    TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    created_at   REAL NOT NULL,
    updated_at   REAL NOT NULL,
    finished_at  REAL,
    workdir      TEXT,
    error        TEXT
);

CREATE TABLE IF NOT EXISTS nodes (
    run_id       TEXT NOT NULL,
    node_id      TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    attempt      INTEGER NOT NULL DEFAULT 0,
    started_at   REAL,
    finished_at  REAL,
    heartbeat_at REAL,
    output_json  TEXT,
    error        TEXT,
    log_path     TEXT,
    PRIMARY KEY (run_id, node_id),
    FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_nodes_status ON nodes(run_id, status);

CREATE TABLE IF NOT EXISTS artifacts (
    run_id    TEXT NOT NULL,
    node_id   TEXT NOT NULL,
    path      TEXT NOT NULL,
    kind      TEXT,
    bytes     INTEGER,
    sha256    TEXT,
    created_at REAL NOT NULL,
    PRIMARY KEY (run_id, node_id, path)
);
"""

NODE_TERMINAL = {"success", "failed", "skipped"}


class Store:
    """任务状态存储.

    所有写操作都带 updated_at, 便于诊断长任务卡在哪一步.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.tx() as conn:
            conn.executescript(SCHEMA)

    # ---------- runs ----------

    def create_run(self, name: str, spec: dict[str, Any], workdir: str | Path) -> str:
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        now = time.time()
        with self.tx() as conn:
            conn.execute(
                "INSERT INTO runs(run_id,name,spec_json,status,created_at,updated_at,workdir)"
                " VALUES(?,?,?,?,?,?,?)",
                (run_id, name, json.dumps(spec, ensure_ascii=False), "running",
                 now, now, str(workdir)),
            )
        return run_id

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.tx() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["spec"] = json.loads(d.pop("spec_json"))
        return d

    def update_run(self, run_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = time.time()
        cols = ", ".join(f"{k}=?" for k in fields)
        with self.tx() as conn:
            conn.execute(f"UPDATE runs SET {cols} WHERE run_id=?",
                         (*fields.values(), run_id))

    def find_resumable(self, name: str) -> dict[str, Any] | None:
        """找最近一个未完成的同名 run, 用于断点续跑."""
        with self.tx() as conn:
            row = conn.execute(
                "SELECT * FROM runs WHERE name=? AND status IN ('running','failed','interrupted')"
                " ORDER BY created_at DESC LIMIT 1",
                (name,),
            ).fetchone()
        return self.get_run(row["run_id"]) if row else None

    # ---------- nodes ----------

    def ensure_node(self, run_id: str, node_id: str) -> None:
        with self.tx() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO nodes(run_id,node_id,status) VALUES(?,?,'pending')",
                (run_id, node_id),
            )

    def node_state(self, run_id: str, node_id: str) -> dict[str, Any] | None:
        with self.tx() as conn:
            row = conn.execute(
                "SELECT * FROM nodes WHERE run_id=? AND node_id=?", (run_id, node_id)
            ).fetchone()
        return dict(row) if row else None

    def all_nodes(self, run_id: str) -> list[dict[str, Any]]:
        with self.tx() as conn:
            rows = conn.execute(
                "SELECT * FROM nodes WHERE run_id=? ORDER BY rowid", (run_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_running(self, run_id: str, node_id: str, log_path: str | None = None) -> None:
        now = time.time()
        with self.tx() as conn:
            conn.execute(
                "UPDATE nodes SET status='running', attempt=attempt+1, started_at=?,"
                " heartbeat_at=?, log_path=?, error=NULL WHERE run_id=? AND node_id=?",
                (now, now, log_path, run_id, node_id),
            )

    def heartbeat(self, run_id: str, node_id: str) -> None:
        with self.tx() as conn:
            conn.execute(
                "UPDATE nodes SET heartbeat_at=? WHERE run_id=? AND node_id=?",
                (time.time(), run_id, node_id),
            )

    def mark_done(self, run_id: str, node_id: str, status: str,
                  output: Any = None, error: str | None = None) -> None:
        now = time.time()
        with self.tx() as conn:
            conn.execute(
                "UPDATE nodes SET status=?, finished_at=?, heartbeat_at=?,"
                " output_json=?, error=? WHERE run_id=? AND node_id=?",
                (status, now, now,
                 json.dumps(output, ensure_ascii=False, default=str) if output is not None else None,
                 error, run_id, node_id),
            )

    def reset_node(self, run_id: str, node_id: str) -> None:
        """把节点退回 pending, 并清空运行时字段."""
        with self.tx() as conn:
            conn.execute(
                "UPDATE nodes SET status='pending', started_at=NULL, finished_at=NULL,"
                " heartbeat_at=NULL, output_json=NULL, error=NULL"
                " WHERE run_id=? AND node_id=?",
                (run_id, node_id),
            )

    def reclaim_stale(self, run_id: str, stale_seconds: int) -> list[str]:
        """把心跳超时的 running 节点退回 pending, 返回被接管的节点.

        这是断点续跑的关键: 进程被杀后 running 状态会永久残留,
        只有靠心跳判定才能区分"还在跑"与"已死".
        """
        cutoff = time.time() - stale_seconds
        with self.tx() as conn:
            rows = conn.execute(
                "SELECT node_id FROM nodes WHERE run_id=? AND status='running'"
                " AND (heartbeat_at IS NULL OR heartbeat_at < ?)",
                (run_id, cutoff),
            ).fetchall()
            ids = [r["node_id"] for r in rows]
            if ids:
                conn.executemany(
                    "UPDATE nodes SET status='pending' WHERE run_id=? AND node_id=?",
                    [(run_id, n) for n in ids],
                )
        return ids

    # ---------- artifacts ----------

    def record_artifact(self, run_id: str, node_id: str, path: Path,
                        kind: str = "", sha256: str = "") -> None:
        with self.tx() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO artifacts"
                "(run_id,node_id,path,kind,bytes,sha256,created_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (run_id, node_id, str(path), kind,
                 path.stat().st_size if path.exists() else 0, sha256, time.time()),
            )

    def artifacts(self, run_id: str) -> list[dict[str, Any]]:
        with self.tx() as conn:
            rows = conn.execute(
                "SELECT * FROM artifacts WHERE run_id=? ORDER BY created_at", (run_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ---------- report ----------

    def summary(self, run_id: str) -> dict[str, int]:
        with self.tx() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) n FROM nodes WHERE run_id=? GROUP BY status",
                (run_id,),
            ).fetchall()
        return {r["status"]: r["n"] for r in rows}
