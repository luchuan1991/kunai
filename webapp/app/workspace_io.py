"""工作区写入的唯一入口：智能体只能改**副本**，不能改平台本身。

为什么要单独一个模块
--------------------
沙箱已经限制了 cwd 与命令行参数，但那只管"执行"。智能体真正危险的动作是
**改文件**：把技能里的脚本直接改掉、往 `webapp/` 里写一个同名模块、
覆盖 `.env`。这些都不经过沙箱——只要有一个 helper 用 ``Path.write_text``
就绕过了所有防线。

所以写入只允许发生在两处：
1. ``agent_store.workspace(task_id)``（任务工作区，随便改）；
2. 从只读资产**复制**进工作区之后的副本。

复制源白名单：``skills/``、``examples/``、``packages/``、``solutions/`` 与用户自己的
技能目录。仓库其余部分、``var/``（账号库与密钥）、``config/`` 都不在名单里。

敏感文件三层拦截：路径白名单 → 文件名模式（.env / *.key / *.pem / 数据库）→ 符号链接。
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import agent_store

#: 允许作为复制源的目录（相对仓库根）。只读——复制走的是读取，不会改动它们。
COPYABLE_DIRS = ("skills", "examples", "packages", "solutions")

#: 单个文件与整棵目录的上限。防止把几百 MB 的数据集"复制"进任务工作区。
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_FILES = 2000

#: 文件名/后缀黑名单：密钥、凭据、数据库、环境文件。即便它们在白名单目录里也不复制。
_SENSITIVE_SUFFIX = {".key", ".pem", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3",
                     ".kdbx", ".env"}
_SENSITIVE_NAMES = {".env", ".env.local", "id_rsa", "id_ed25519", "credentials.json",
                    "accounts.db", "agent.db", "secret.key"}


class WorkspaceError(ValueError):
    """越界/敏感/超限的复制请求。调用方把它当成 400，不要重试。"""


def _repo_root() -> Path:
    return agent_store.REPO_ROOT


def _readable_roots() -> list[Path]:
    roots = [(_repo_root() / d).resolve() for d in COPYABLE_DIRS]
    # 用户自己安装的技能：同样只读地作为复制源
    try:
        roots.append(Path(agent_store.AGENT_DIR / "skills").resolve())
    except OSError:
        pass
    return roots


def _sensitive(p: Path) -> bool:
    name = p.name.lower()
    return name in _SENSITIVE_NAMES or p.suffix.lower() in _SENSITIVE_SUFFIX


def _resolve_source(src: str | Path) -> Path:
    """把用户给的相对/绝对路径解析成一个**在白名单内**的只读文件。"""
    raw = Path(src)
    p = raw if raw.is_absolute() else (_repo_root() / raw)
    try:
        p = p.resolve(strict=True)
    except OSError as exc:
        raise WorkspaceError(f"源文件不存在：{src}") from exc
    if p.is_symlink():
        # resolve 之后仍可能是链接链的一部分；再查一次最终目标是否越界即可
        p = p.resolve()
    roots = _readable_roots()
    if not any(p == r or p.is_relative_to(r) for r in roots):
        raise WorkspaceError("只能从技能/示例/包/方案目录复制，平台源码与数据目录不可复制")
    if _sensitive(p):
        raise WorkspaceError("该文件属于密钥或凭据，不允许复制进任务工作区")
    return p


def _resolve_dest(ws: Path, dest: str | Path | None) -> Path:
    """目标必须在工作区内；``..`` 与符号链接逃逸都会被 resolve 暴露出来。"""
    if dest is None or str(dest).strip() in ("", "."):
        return ws
    d = Path(dest)
    target = (ws / d) if not d.is_absolute() else d
    target = target.resolve()
    if target != ws and not target.is_relative_to(ws):
        raise WorkspaceError("目标路径越出任务工作区，已拒绝")
    return target


def copy_to_workspace(task_id: str, src: str | Path,
                      dest: str | Path | None = None) -> dict:
    """把只读资产复制进任务工作区，返回复制清单。

    目录会整棵复制，但受 ``MAX_FILES`` 与 ``MAX_FILE_BYTES`` 约束；
    目标是已存在的目录时，源文件按原名放进去。
    """
    ws = agent_store.workspace(task_id).resolve()
    source = _resolve_source(src)
    target = _resolve_dest(ws, dest)
    if target.is_dir():
        target = target / source.name
    if target == source:
        raise WorkspaceError("源与目标相同：平台资产不允许原地修改")

    copied: list[str] = []
    if source.is_dir():
        total = 0
        for f in sorted(source.rglob("*")):
            if f.is_symlink() or not f.is_file():
                continue
            if _sensitive(f):
                continue
            size = f.stat().st_size
            total += 1
            if total > MAX_FILES:
                raise WorkspaceError(f"目录文件数超过 {MAX_FILES}，请只复制需要的子目录")
            if size > MAX_FILE_BYTES:
                raise WorkspaceError(f"{f.name} 超过 {MAX_FILE_BYTES // 1024 // 1024}MB")
            rel = f.relative_to(source)
            out = target / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, out)
            copied.append(str(out.relative_to(ws)).replace("\\", "/"))
    else:
        if source.stat().st_size > MAX_FILE_BYTES:
            raise WorkspaceError(f"文件超过 {MAX_FILE_BYTES // 1024 // 1024}MB")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied.append(str(target.relative_to(ws)).replace("\\", "/"))
    return {"ok": True, "workspace": str(ws), "copied": copied, "count": len(copied)}
