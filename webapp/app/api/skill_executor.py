"""Skill 执行器 API 路由。

把 webapp 里「只能浏览」的科研 skill 变成「能在本机 WorkBuddy 里真正跑起来」的入口。
本模块**不接入任何大模型、不做任何推理**，只做三件确定性的事：

1. 生成调用指令（机制 C，核心主线）：确定性字符串模板拼接 ``/技能名 + 诉求 + 材料``；
2. 文件上传（新增）：材料文件落盘到 ``~/.workbuddy/kunai_uploads/``，指令以【材料文件】附本机绝对路径；
3. 一键安装（机制 B）：把 skill 目录「合并覆盖」到 ``~/.workbuddy/skills/<name>/``。

- POST /api/skill/execute           : 生成调用指令 + workbuddy:// 深链
- POST /api/skill/upload            : 上传材料文件（multipart/form-data）
- POST /api/skill/install/preflight : 安装前同名冲突探测（只读，不落盘）
- POST /api/skill/install           : 执行安装（合并覆盖；目标已存在且未确认返回 409）
"""
from __future__ import annotations

import os
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, UploadFile, Depends
from ..auth_dep import current_user
from pydantic import BaseModel, Field

from ..config import KUNAI_UPLOADS_DIR, MAX_UPLOAD_MB, WORKBUDDY_SKILLS_DIR
from .skills import KUNAI_SKILLS_DIR, OPENSCIENCE_SKILLS_DIR

router = APIRouter(prefix="/api", tags=["skill-executor"])

# skill_path 每个分段的白名单：仅允许目录 slug 常见字符，杜绝路径穿越。
_SEG_RE = re.compile(r"[A-Za-z0-9._-]+")


def _is_safe_segment(seg: str) -> bool:
    """校验单个路径分段：拒绝空串、``.``、``..``，并要求仅含白名单字符。

    白名单 ``[A-Za-z0-9._-]`` 本身会放行 ``.`` / ``..``（点号在字符类内），
    必须在此显式拒绝，避免 ``../``、``kunai/..`` 等路径穿越语义。
    """
    if not seg or seg in (".", ".."):
        return False
    return bool(_SEG_RE.fullmatch(seg))

# 上传文件类型白名单（小写扩展名，不含点）。
ALLOWED_EXTENSIONS = {
    "pdf", "doc", "docx", "txt", "md", "csv", "xls", "xlsx",
    "ppt", "pptx", "png", "jpg", "jpeg", "gif", "webp", "bmp", "tif", "tiff",
}

# 安装复制时排除的开发垃圾（与 §7-6 一致；合并覆盖只涉及这些名字，绝不触碰 skills 根目录元数据）。
_IGNORE_NAMES = {"__pycache__", ".git", ".DS_Store"}

# 深链 prompt 长度上限（约浏览器可承载范围），超长时降级为不带材料文本。
_DEEP_LINK_PROMPT_LIMIT = 1500


def _ignore(directory: str, names: list[str]) -> set[str]:
    """copytree 的 ignore 回调：排除 ``__pycache__`` / ``.git`` / ``.DS_Store``。"""
    return {n for n in names if n in _IGNORE_NAMES}


def _scan_dir(root: Path) -> dict[str, Any]:
    """扫描目录，返回文件相对路径、顶层条目名、总字节数（与 ``_ignore`` 规则一致）。"""
    file_paths: list[Path] = []
    top_dirs: list[str] = []
    top_files: list[str] = []
    total_size = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _IGNORE_NAMES]
        filenames = [f for f in filenames if f not in _IGNORE_NAMES]
        rel_dir = Path(dirpath).relative_to(root)
        if rel_dir == Path("."):
            top_dirs = sorted(dirnames)
            top_files = sorted(filenames)
        for fn in filenames:
            fp = rel_dir / fn
            file_paths.append(fp)
            try:
                total_size += (root / fp).stat().st_size
            except OSError:
                pass
    top_entries = [d + "/" for d in top_dirs] + top_files
    return {
        "files": file_paths,
        "top_entries": top_entries,
        "total_size": total_size,
    }


def _sanitize_filename(original: str) -> str:
    """清洗上传文件名：去掉路径分量，白名单外字符替换为下划线。"""
    name = Path(original or "upload").name
    cleaned = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]", "_", name)
    return cleaned or "upload"


# ---------------------------------------------------------------------------
# Pydantic 请求 / 响应模型
# ---------------------------------------------------------------------------
class UploadedFileRef(BaseModel):
    """已上传材料文件的引用（来自 /api/skill/upload 返回）。"""

    name: str
    local_path: str


class ExecuteRequest(BaseModel):
    skill_path: str
    goal: str
    material: str = ""
    files: list[UploadedFileRef] = Field(default_factory=list)


class ExecuteResponse(BaseModel):
    skill_name: str
    skill_path: str
    command: str
    deep_link: str
    template_version: str


class UploadResponse(BaseModel):
    ok: bool
    filename: str
    local_path: str
    size_bytes: int
    content_type: str


class InstallPreflightRequest(BaseModel):
    skill_path: str


class InstallPreflightResponse(BaseModel):
    skill_name: str
    source_dir: str
    target_dir: str
    exists: bool
    action: str
    files_count: int
    total_size_bytes: int
    top_entries: list[str]
    existing_entries: list[str]
    overwritten_entries: list[str]
    existing_size_bytes: int


class InstallRequest(BaseModel):
    skill_path: str
    overwrite: bool = False


class InstallResponse(BaseModel):
    ok: bool
    action: str
    skill_name: str
    target_dir: str
    files_copied: int
    overwritten_count: int
    total_size_bytes: int


# ---------------------------------------------------------------------------
# 服务类
# ---------------------------------------------------------------------------
class SkillExecutorService:
    """skill 执行器核心逻辑：路径解析 + 指令/深链拼接 + 上传 + 安装。"""

    def __init__(self, skill_path: str) -> None:
        self.skill_path = skill_path
        self.name = ""
        self.source_dir: Path | None = None
        self.target_dir: Path | None = None

    def resolve(self) -> None:
        """解析 ``skill_path`` → ``(name, source_dir, target_dir)``。

        规则与 ``app/api/skills.py`` 完全一致：
        - ``kunai/<name>`` → KUNAI_SKILLS_DIR / name
        - ``<category>/<name>`` → OPENSCIENCE_SKILLS_DIR / category / name
        - ``<category>`` → OPENSCIENCE_SKILLS_DIR / category（SKILL.md 直接在分类目录下）
        每个分段白名单校验，校验 SKILL.md 存在。
        """
        path = (self.skill_path or "").strip()
        if path.startswith("kunai/"):
            name = path[len("kunai/"):]
            if not _is_safe_segment(name):
                raise HTTPException(status_code=400, detail="非法 skill 路径")
            self.name = name
            self.source_dir = KUNAI_SKILLS_DIR / name
        else:
            raw_parts = path.split("/")
            parts = [p for p in raw_parts if p]
            # 空分段（如 "a//b"、"a/"、"/a"）显式拒绝，避免歧义与穿越
            if len(parts) != len(raw_parts):
                raise HTTPException(status_code=400, detail="非法 skill 路径")
            if len(parts) == 2:
                category, name = parts
                source_dir = OPENSCIENCE_SKILLS_DIR / category / name
            elif len(parts) == 1:
                category = name = parts[0]
                source_dir = OPENSCIENCE_SKILLS_DIR / category
            else:
                raise HTTPException(status_code=400, detail="非法 skill 路径")
            if not _is_safe_segment(category) or not _is_safe_segment(name):
                raise HTTPException(status_code=400, detail="非法 skill 路径")
            self.name = name
            self.source_dir = source_dir

        if self.source_dir is None or not (self.source_dir / "SKILL.md").exists():
            raise HTTPException(status_code=404, detail=f"未找到 skill: {self.skill_path}")

        self.target_dir = WORKBUDDY_SKILLS_DIR / self.name

    def build_command(self, goal: str, material: str, files: list[UploadedFileRef]) -> str:
        """确定性字符串模板拼接调用指令（§7-3，template_version="v2"）。"""
        command = f"/{self.name} {goal.strip()}"
        if material.strip():
            command += f"\n\n【任务材料】\n{material.strip()}"
        if files:
            command += "\n\n【材料文件】\n" + "\n".join(
                f"- {f.name}: {f.local_path}" for f in files
            )
        return command

    def build_deep_link(
        self, command: str, goal: str, material: str, files: list[UploadedFileRef]
    ) -> str:
        """按 §1.4 拼接 ``workbuddy://chat`` 深链；超长时降级为不带材料文本。"""
        if len(command) > _DEEP_LINK_PROMPT_LIMIT:
            prompt = f"/{self.name} {goal.strip()}"
            if files:
                prompt += "\n\n【材料文件】\n" + "\n".join(
                    f"- {f.name}: {f.local_path}" for f in files
                )
        else:
            prompt = command
        return (
            f"workbuddy://chat?skill={quote(self.name, safe='')}"
            f"&prompt={quote(prompt, safe='')}&source=kunai-webapp"
        )

    async def save_upload(self, upload_file: UploadFile) -> UploadResponse:
        """校验类型/大小 → 清洗文件名 → 流式写入 KUNAI_UPLOADS_DIR（唯一前缀防覆盖）。"""
        original = upload_file.filename or "upload"
        suffix = Path(original).suffix.lower().lstrip(".")
        if suffix not in ALLOWED_EXTENSIONS:
            allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
            raise HTTPException(status_code=400, detail=f"文件类型不支持：仅支持 {allowed}")

        clean = _sanitize_filename(original)
        KUNAI_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        unique_name = f"{stamp}_{uuid.uuid4().hex[:8]}_{clean}"
        dest = KUNAI_UPLOADS_DIR / unique_name
        max_bytes = MAX_UPLOAD_MB * 1024 * 1024
        size = 0
        try:
            with dest.open("wb") as out:
                while True:
                    chunk = await upload_file.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise HTTPException(
                            status_code=413, detail=f"文件超过 {MAX_UPLOAD_MB}MB 上限"
                        )
                    out.write(chunk)
        except HTTPException:
            dest.unlink(missing_ok=True)
            raise
        except Exception as exc:  # 写盘失败等
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail=f"文件保存失败：{exc}") from exc

        return UploadResponse(
            ok=True,
            filename=clean,
            local_path=str(dest),
            size_bytes=size,
            content_type=upload_file.content_type or "",
        )

    def preflight(self) -> InstallPreflightResponse:
        """探测目标目录冲突，返回将被覆盖的同名条目（只读，不落盘）。"""
        if self.source_dir is None or self.target_dir is None:
            self.resolve()

        src = _scan_dir(self.source_dir)
        exists = self.target_dir.exists()
        if exists:
            dst = _scan_dir(self.target_dir)
            existing_set = set(dst["top_entries"])
            overwritten = [e for e in src["top_entries"] if e in existing_set]
            return InstallPreflightResponse(
                skill_name=self.name,
                source_dir=str(self.source_dir),
                target_dir=str(self.target_dir),
                exists=True,
                action="upgrade",
                files_count=len(src["files"]),
                total_size_bytes=src["total_size"],
                top_entries=src["top_entries"],
                existing_entries=dst["top_entries"],
                overwritten_entries=overwritten,
                existing_size_bytes=dst["total_size"],
            )
        return InstallPreflightResponse(
            skill_name=self.name,
            source_dir=str(self.source_dir),
            target_dir=str(self.target_dir),
            exists=False,
            action="install",
            files_count=len(src["files"]),
            total_size_bytes=src["total_size"],
            top_entries=src["top_entries"],
            existing_entries=[],
            overwritten_entries=[],
            existing_size_bytes=0,
        )

    def install(self, overwrite: bool) -> InstallResponse:
        """合并覆盖安装：``copytree(dirs_exist_ok=True)`` 只覆盖同名、保留多出、不删除不备份。"""
        if self.source_dir is None or self.target_dir is None:
            self.resolve()

        existed_before = self.target_dir.exists()
        if existed_before and not overwrite:
            raise HTTPException(status_code=409, detail="目标已存在，需二次确认后覆盖")

        src = _scan_dir(self.source_dir)
        overwritten_count = 0
        if existed_before:
            for rel in src["files"]:
                if (self.target_dir / rel).is_file():
                    overwritten_count += 1

        try:
            self.target_dir.mkdir(parents=True, exist_ok=True)
            shutil.copytree(
                self.source_dir, self.target_dir, dirs_exist_ok=True, ignore=_ignore
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"安装失败：{exc}") from exc

        return InstallResponse(
            ok=True,
            action="upgrade" if existed_before else "install",
            skill_name=self.name,
            target_dir=str(self.target_dir),
            files_copied=len(src["files"]),
            overwritten_count=overwritten_count,
            total_size_bytes=src["total_size"],
        )


# ---------------------------------------------------------------------------
# 端点
# ---------------------------------------------------------------------------
@router.post("/skill/execute", response_model=ExecuteResponse)
async def skill_execute(req: ExecuteRequest, user: dict = Depends(current_user)) -> ExecuteResponse:
    if not req.goal.strip():
        raise HTTPException(status_code=422, detail="诉求不能为空")
    svc = SkillExecutorService(req.skill_path)
    svc.resolve()
    command = svc.build_command(req.goal, req.material, req.files)
    deep_link = svc.build_deep_link(command, req.goal, req.material, req.files)
    return ExecuteResponse(
        skill_name=svc.name,
        skill_path=req.skill_path,
        command=command,
        deep_link=deep_link,
        template_version="v2",
    )


@router.post("/skill/upload", response_model=UploadResponse)
async def skill_upload(file: UploadFile = File(...),
                       user: dict = Depends(current_user)) -> UploadResponse:
    svc = SkillExecutorService("")
    return await svc.save_upload(file)


@router.post("/skill/install/preflight", response_model=InstallPreflightResponse)
async def skill_install_preflight(req: InstallPreflightRequest, user: dict = Depends(current_user)) -> InstallPreflightResponse:
    svc = SkillExecutorService(req.skill_path)
    svc.resolve()
    return svc.preflight()


@router.post("/skill/install", response_model=InstallResponse)
async def skill_install(req: InstallRequest, user: dict = Depends(current_user)) -> InstallResponse:
    svc = SkillExecutorService(req.skill_path)
    svc.resolve()
    return svc.install(req.overwrite)
