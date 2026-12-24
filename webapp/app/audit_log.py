# -*- coding: utf-8 -*-
"""审计留痕：一份可导出的「这份数据被处理过什么」记录。

## 为什么需要

脱敏动作目前只出现在上传那一次的响应里。三天后要写 Methods 的
「数据处理」段、或者审稿人问「你怎么保证没有个人信息进入分析」时，
没有人能回答——响应体早就不在了。

所以这里做一条**只追加、按月分文件**的流水：谁在什么时候对哪个 file_id 做了什么。

## 三条硬约束

1. **绝不写原始值。** 只记列名、动作、行数、哈希。日志本身若含 PHI，
   就等于把泄漏面从数据表挪到了日志（而且日志通常没人管权限）。
2. **不因日志失败而中断主流程。** 审计是旁路：写不进去只降级，
   绝不能让「上传成功但审计失败」变成「上传失败」。
3. **只追加，不改不删。** 需要更正时追加一条 `correction` 事件，
   而不是回头改历史——能改的历史不算历史。

文件：``var/audit/YYYY-MM.jsonl``（每行一个 JSON 对象，便于 grep 与流式读）。
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

_LOCK = threading.Lock()

#: 允许的事件类型。写成白名单而不是自由字符串：
#: 事件名一旦发散，导出时的分类统计就没法做，也没法在测试里枚举。
EVENTS = {
    "upload": "上传",
    "deidentify": "去标识化",
    "analysis": "分析运行",
    "manuscript_fill": "数值写入稿件",
    "model_select": "模型比选",
    "verify": "来源核对",
    "purge": "数据销毁",
    # 管理员在后台点开明文凭据：不记值，只记「谁看了谁的那一条」
    "credential_view": "凭据查看",
    # 智能体权限决策：只记规则、效果与目标，不记被访问的内容
    "agent_policy": "智能体权限决策",
    "agent_secret_blocked": "智能体输出含凭证被拦截",
    "agent_secret_redacted": "智能体输出已脱敏",
    "agent_model_route": "智能体模型路由",
}

#: 每条事件允许出现在 detail 里的字段（白名单，防止有人顺手把整行数据塞进来）
_DETAIL_KEYS = {
    "rows", "cols", "columns", "sha256", "size", "applied", "level", "level_after",
    "task", "run_id", "plan_id", "mode", "filled", "verdict", "source_id",
    "include_warn", "filename", "n_features", "n_events",
    "reason", "batch", "n_entries",
    "provider", "target_uid", "node_id", "kind", "target",
    # 智能体权限决策用：规则名、效果、动作、角色、任务与模型路由信息
    "rule", "effect", "action", "agent_role", "task_id", "patterns",
    "purpose", "model", "fallback", "own_key",
}


def _dir() -> Path:
    """审计目录。可用 ``KUNAI_AUDIT_DIR`` 覆盖（测试用临时目录，避免污染真实流水）。"""
    env = os.getenv("KUNAI_AUDIT_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "var" / "audit"


def _path(ts: datetime) -> Path:
    return _dir() / f"{ts.strftime('%Y-%m')}.jsonl"


def record(event: str, file_id: str, summary: str, *,
           detail: dict[str, Any] | None = None, actor: str = "local") -> dict[str, Any]:
    """追加一条事件。返回写入的对象（便于调用方回显）；失败时返回 ``{"ok": False}``。"""
    if event not in EVENTS:
        raise ValueError(f"未登记的事件类型：{event}")
    clean = {k: v for k, v in (detail or {}).items() if k in _DETAIL_KEYS}
    ts = datetime.now()
    entry = {
        "ts": ts.isoformat(timespec="seconds"),
        "event": event,
        "event_label": EVENTS[event],
        "file_id": str(file_id or ""),
        "actor": str(actor or "local"),
        "summary": str(summary or "")[:400],
        "detail": clean,
    }
    try:
        with _LOCK:
            p = _path(ts)
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as exc:  # noqa: BLE001 - 审计是旁路，不能拖垮主流程
        return {"ok": False, "reason": f"{type(exc).__name__}: {exc}", **entry}
    return {"ok": True, **entry}


def list_events(file_id: str | None = None, *, limit: int = 200,
                event: str | None = None) -> dict[str, Any]:
    """按 file_id 与事件类型过滤读取（新的在前）。

    ``event`` 给 ``purge`` 时就是一份「销毁记录」——数据保护里这个视角和
    「谁看过」同等重要，所以不另建一套存储，直接在同一条流水上过滤。
    """
    if event is not None and event not in EVENTS:
        raise ValueError(f"未登记的事件类型：{event}")
    base = _dir()
    if not base.is_dir():
        return {"ok": True, "events": [], "count": 0, "note": "还没有任何审计记录"}
    files = sorted(base.glob("*.jsonl"), reverse=True)
    out: list[dict[str, Any]] = []
    for p in files:
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue      # 半行（写入被中断）直接跳过，不让它拖垮整份读取
            if file_id and e.get("file_id") != file_id:
                continue
            if event and e.get("event") != event:
                continue
            out.append(e)
            if len(out) >= limit:
                break
        if len(out) >= limit:
            break
    return {"ok": True, "events": out, "count": len(out),
            "files": [p.name for p in files]}


def _human_ts(iso: str) -> str:
    """把 ``2026-11-29T10:13:38`` 写成 ``2026-11-29 10:13:38``。

    ISO 的 ``T`` 在表里连读会觉得是乱码；这一列本来就是给人看的，
    机器要读的时间另有 ``ts`` 字段（JSON 里原样保留）。
    """
    return str(iso or "").replace("T", " ", 1)


def residual_level(file_ids: Iterable[str]) -> dict[str, str]:
    """给定一批 file_id，返回各自**当前残留**的合规等级。

    取「最近一次带等级的事件」里的 ``level_after``（没有就取 ``level``）——
    不是取全场最大值。这两个差了整整一档：

    * 上传事件里的 ``level`` 描述的是**收到时的样子**（例如 ``block``：含姓名）；
    * ``deidentify`` 事件里的 ``level_after`` 描述的是**处理后的样子**（姓名删了，
      但精确日期还在 → ``warn``）。

    决定「到期是进回收站还是直接销毁」看的是后者：按 `block` 判会把一个
    仍有准标识的文件丢进回收站多躺 15 天，等于用「处理过」当「干净」。

    一次扫完所有月份文件（逐文件调 :func:`list_events` 会把流水重读 N 遍）。
    ``unknown`` 表示扫描失败过，按最谨慎处理。
    """
    want = {str(x) for x in file_ids if str(x)}
    if not want:
        return {}
    base = _dir()
    out: dict[str, str] = {}
    if not base.is_dir():
        return out
    for p in sorted(base.glob("*.jsonl")):        # 旧月份在前：后写的覆盖先写的
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            fid = str(e.get("file_id") or "")
            if fid not in want:
                continue
            det = e.get("detail") or {}
            eff = str(det.get("level_after") or det.get("level") or "")
            if eff:
                out[fid] = eff
    return out


def export_markdown(file_id: str, *, note: str = "") -> dict[str, Any]:
    """导出一份可直接放进补充材料的数据处理记录。"""
    got = list_events(file_id, limit=1000)
    ev = list(reversed(got["events"]))          # 正序：从上传到最近
    L: list[str] = [f"# 数据处理记录：`{file_id}`", ""]
    if not ev:
        L.append("> 该文件没有任何审计记录。可能是在启用审计之前上传的。")
        return {"ok": True, "markdown": "\n".join(L), "filename": _filename(file_id),
                "count": 0}

    first = _human_ts(ev[0]["ts"])
    if first == _human_ts(ev[-1]["ts"]):
        L.append(f"共 {len(ev)} 条记录，均在同一次处理中完成（{first}）。")
    else:
        L.append(f"共 {len(ev)} 条记录，时间跨度 {first} → {_human_ts(ev[-1]['ts'])}。")
    L.append("")
    L.append("| 时间 | 事件 | 说明 | 关键字段 |")
    L.append("|---|---|---|---|")
    for e in ev:
        det = e.get("detail") or {}
        bits = []
        if det.get("rows"):
            bits.append(f"{det['rows']} 行 × {det.get('cols', '?')} 列")
        if det.get("sha256"):
            bits.append(f"sha256 `{str(det['sha256'])[:12]}`")
        if det.get("task"):
            bits.append(f"任务 `{det['task']}`")
        if det.get("plan_id"):
            bits.append(f"路线 `{det['plan_id']}`")
        if det.get("level"):
            bits.append(f"合规等级 `{det['level']}`")
        if det.get("reason"):
            bits.append(f"原因：{str(det['reason'])[:30]}")
        L.append(f"| {_human_ts(e['ts'])} | {e.get('event_label', e['event'])} | {e['summary']} "
                 f"| {'；'.join(bits) or '—'} |")
    L.append("")

    n_redact = sum(1 for e in ev if e["event"] == "deidentify")
    if n_redact:
        # 说明必须**只写实际做过的动作**。写成通用模板会声称「出生日期已归并」，
        # 而这份数据根本没有出生日期列——Methods 里的假陈述比不说更糟。
        acts: dict[str, list[str]] = {}
        for e in ev:
            for a in (e.get("detail") or {}).get("applied") or []:
                if isinstance(a, dict) and a.get("action") and a.get("column"):
                    acts.setdefault(a["action"], []).append(str(a["column"]))
        parts: list[str] = []
        if acts.get("drop"):
            parts.append("直接标识（" + "、".join(sorted(set(acts["drop"]))) + "）整列移除")
        if acts.get("hash"):
            parts.append("研究内部标识（" + "、".join(sorted(set(acts["hash"])))
                         + "）以加盐 SHA-256 替换，保留可连接性但不可反查")
        if acts.get("year_band"):
            parts.append("出生日期（" + "、".join(sorted(set(acts["year_band"])))
                         + "）归并为出生年代")
        if acts.get("text_scrub"):
            parts.append("自由文本（" + "、".join(sorted(set(acts["text_scrub"])))
                         + "）中的明显 PHI 模式被替换，仍需人工复核")
        if parts:
            L.append("## 数据处理说明（可改写进 Methods）")
            L.append("")
            L.append(f"原始数据在导入时执行了 {n_redact} 次去标识化处理："
                     + "；".join(parts) + "。")
            L.append("")
            L.append("未列出的列未做自动修改。精确日期与自由文本若需对外共享，"
                     "须另行人工处理（日期位移或文本复核）。")
            L.append("")
            L.append("所有处理动作均留有记录（见上表），处理后的数据不再包含直接标识。")
            L.append("")
    if note:
        L.append(f"> {note}")
        L.append("")
    L.append("---")
    L.append("")
    L.append("> 本记录由系统自动生成，可作为数据处理的客观凭据；"
             "**不能替代伦理批件与知情同意材料**。")
    return {"ok": True, "markdown": "\n".join(L), "filename": _filename(file_id),
            "count": len(ev), "events": ev}


def _filename(file_id: str) -> str:
    day = datetime.now().strftime("%Y%m%d")
    safe = "".join(c for c in str(file_id) if c.isalnum())[:16] or "unknown"
    return f"数据处理记录_{safe}_{day}.md"


def stats() -> dict[str, Any]:
    """总量统计（用于界面上的「有没有在记」自检）。"""
    got = list_events(None, limit=100000)
    by: dict[str, int] = {}
    for e in got["events"]:
        by[e.get("event", "?")] = by.get(e.get("event", "?"), 0) + 1
    return {"ok": True, "total": got["count"], "by_event": by,
            "dir": str(_dir()), "files": got.get("files", [])}
