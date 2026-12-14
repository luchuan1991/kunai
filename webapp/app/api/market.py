"""技能市场 API：浏览、上传、从 GitHub 拉取、审核、安装、卸载。

前缀 `/api/market`（不是 `/api/skill`：那个已被 skill_executor 占用，
撞上去老路由会先吃掉请求）。

三条引入路径在接口层是三个端点，但**入库后完全一致**：
都落到 `skills/<name>/` + 市场表记录，之后的审核、安装、卸载走同一套逻辑。
"""

from __future__ import annotations

import shutil
from collections import Counter
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from .. import accounts, skill_market as mk
from ..auth_dep import admin_guard, current_user

router = APIRouter(prefix="/api/market", tags=["market"])


def _uid(user: dict) -> int:
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, "请先登录")
    return uid


def _is_admin(user: dict) -> bool:
    return (user or {}).get("role") == "admin"


# ---------------------------------------------------------------------------
# 浏览
# ---------------------------------------------------------------------------
@router.get("/skills")
def list_skills(q: str = "", category: str = "", discipline: str = "",
                status: str = "", limit: int = 500,
                user: dict = Depends(current_user),
                cards: Literal["", "preview", "all"] = ""):
    """市场列表。默认只返回已上架的；管理员可传 status=all 看全部。"""
    uid = _uid(user)
    adm = _is_admin(user)
    # 非管理员：默认取"已上架 + 自己的全部"。
    # 之前强制 st="approved"，导致提交者看不到自己刚提交的待审项——
    # list_skills 里那句"提交者可见"就被 SQL 的 WHERE 提前筛掉了，永远不生效。
    st = status if adm else (status or "visible")
    if not adm and st == "all":
        st = "visible"
    # category 参数既接受原始英文（兼容老链接），也接受中文分类名。
    # 中文分类不是数据库字段，是运行时归并出来的，所以中文筛选只能在内存里做：
    # 传英文时走 SQL（快），传中文时先全量取再过滤（119 条，内存过滤可忽略）。
    from .. import skill_categories as sc

    is_cn = category in sc.ORDER
    installed = mk.installed_by(uid)
    data = mk.list_skills(q, "" if is_cn else category, discipline, st, uid, adm, limit,
                          hydrate=False, installed=installed)
    # 管理员隐藏的技能对所有人（含管理员）都不再列出，在「已删除内容」里恢复
    from .. import hidden_items

    data["rows"] = hidden_items.drop("skills", data["rows"], key="name")
    for r in data["rows"]:
        r["installed"] = r["name"] in installed
        r["mine"] = int(r["submitted_by"] or 0) == uid
        # 中文分类挂到每一行，前端卡片与侧栏用同一个口径，不再各算一遍
        r["cat_cn"] = sc.classify(r.get("name", ""), r.get("category", ""),
                                  r.get("discipline", ""))
        clinical = sc.CLINICAL.get(r["name"])
        if clinical:
            stage, label, tag = clinical
            r.update(stage=stage, display_name=label, workflow_tags=[stage, tag])
    # 分类计数总是基于**当前查询的全集**（未按分类过滤），
    # 否则点进某个分类后，侧栏其他分类的数字会全部变成 0。
    base = data["rows"]
    if is_cn:
        data["rows"] = [r for r in data["rows"] if r["cat_cn"] == category]
    elif category:
        base = hidden_items.drop("skills", mk.list_skills(q, "", discipline, st, uid, adm, limit,
                                 hydrate=False, installed=installed)["rows"], key="name")
    data["total"] = len(data["rows"])
    # 分类按用途+技术领域统一归并（含数据的 discipline 一起传，
    # 否则像 qiskit 这种名字无关键词、只有学科标签的会掉进「其他」）
    cnt = Counter(r.get("cat_cn") or sc.classify(r["name"], r["category"], r["discipline"])
                  for r in base)
    data["categories_cn"] = [
        {"key": k, "name": k, "desc": sc.describe(k), "n": cnt[k]}
        for k in sc.ORDER if cnt.get(k)
    ]
    if cards:
        # 先按权限和合并规则计算全集，再截取首屏。后续完整快照可覆盖并发安装或审核。
        rows = data["rows"]
        counts = {
            "installed": sum(r["installed"] for r in rows),
            "pending": sum(r["status"] == "uploaded" for r in rows),
            "mine": sum(r["mine"] and r["source"] in ("upload", "github", "agent") for r in rows),
        }
        batch = rows[:12] if cards == "preview" else rows
        mk.populate_cards(batch)
        fields = ("name", "title", "description", "category", "cat_cn", "source", "status",
                  "version", "installs", "installed", "mine", "present", "stage", "display_name",
                  "workflow_tags", "review_note", "variants")
        return {"ok": True, "is_admin": adm, "total": len(rows), "tab_counts": counts,
                "categories_cn": data["categories_cn"],
                "rows": [{k: r[k] for k in fields if k in r} for r in batch]}
    mk.populate_cards(data["rows"])
    data["stats"] = mk.stats()
    data["is_admin"] = adm
    return {"ok": True, **data}


@router.post("/admin/sync-disk")
def sync_from_disk(admin: dict = Depends(admin_guard)):
    """把实验室（磁盘扫描）看到的全部技能同步进市场。

    两个页面原来数量对不上：实验室 383（扫磁盘），市场 119（只收录可安装的）。
    用户看到"同一个技能库两个数量"，第一反应是数据坏了。
    管理员点一下这里就能重新对齐，之后新装的技能也会进来。
    """
    try:
        r = mk.sync_all_from_disk()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, detail=f"同步失败：{exc}") from exc
    return {"ok": True, **r}


class MergeReq(BaseModel):
    canonical: str
    members: list[str] = Field(default_factory=list)


@router.get("/admin/groups")
def skill_groups(admin: dict = Depends(admin_guard)):
    """合并现状 + B 档提案。提案只读，不写库。"""
    return {"ok": True, "groups": mk.groups_view(), "proposals": mk.propose_groups()}


@router.post("/admin/groups/auto")
def skill_groups_auto(admin: dict = Depends(admin_guard)):
    """A 档：规范化名称相同 / 简介几乎一致 / 同来源目录——只认这三条。"""
    return {"ok": True, **mk.auto_merge_duplicates()}


@router.post("/admin/groups/merge")
def skill_groups_merge(req: MergeReq, admin: dict = Depends(admin_guard)):
    try:
        out = mk.merge_group(req.canonical, req.members, tier="manual")
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return {"ok": True, **out}


@router.post("/admin/groups/unmerge")
def skill_groups_unmerge(name: str, admin: dict = Depends(admin_guard)):
    return {"ok": True, **mk.unmerge(name)}


@router.get("/stats")
def market_stats(user: dict = Depends(current_user)):
    return {"ok": True, **mk.stats()}


@router.get("/detail/{name}")
def detail(name: str, user: dict = Depends(current_user)):
    uid = _uid(user)
    rec = mk.get(name)
    if not rec:
        # 磁盘上有这个技能、但市场表里没有（例如只是摆在 skills/ 下、
        # 或者 OpenScience 目录里带过来的）：照样给详情。
        # 「实验室」抽屉与「技能市场」共用同一个详情弹窗，如果这里 404，
        # 用户在工作台点技能名就会看到"技能不存在"，而侧栏实验室同一条
        # 技能却能打开——两处不一致会让人以为平台有两个库。
        md_probe = mk.md_path(name)
        if not md_probe:
            raise HTTPException(404, "技能不存在")
        rec = {"name": name, "title": name, "description": "", "status": "approved",
               "category": "", "discipline": "", "version": "", "license": "",
               "author": "", "invoke": "/" + name, "installs": 0,
               "submitted_by": 0, "examples": "[]", "source": "shelf"}
    # 未上架且不是自己的、又不是管理员 → 当作不存在（不回 403，避免探测）
    if (rec["status"] not in ("approved", "installed")
            and int(rec["submitted_by"] or 0) != uid and not _is_admin(user)):
        raise HTTPException(404, "技能不存在")
    rec["installed"] = name in mk.installed_by(uid)
    rec["mine"] = int(rec["submitted_by"] or 0) == uid
    # 合并组：代表项带上全部成员，成员带上自己属于哪一组。
    # 用户点开详情要能知道"还有别的实现"，而不是以为市场里只剩一个。
    rec["variants"] = mk.variants_of(name)
    rec["canonical"] = mk.canonical_of(name)
    # 用 md_path 而不是拼 SKILLS_DIR：OpenScience 那批技能在
    # packages/medllm/skills/<分类>/<name>/ 下，拼老路径永远读不到正文。
    md = mk.md_path(name)
    rec["present"] = md is not None
    rec["readme"] = md.read_text(encoding="utf-8", errors="ignore")[:8000] if md else ""
    lic = (rec.get("license") or "").strip()
    if lic.lower() in ("", "unknown"):
        rec["license"] = ""          # 前端显示「未声明」，不留英文 Unknown
    # 包结构：左侧文件树 + 每个文件正文。用户要能看到 SKILL.md 之外的
    # scripts/*.py、references/*.md，否则点开详情只知道"有个技能"，
    # 不知道它到底怎么干活。
    try:
        rec["package"] = mk.package_tree(name)
    except Exception as exc:      # noqa: BLE001
        rec["package"] = {"root": "", "total": 0, "bytes": 0, "files": [],
                          "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True, "skill": rec}


@router.get("/categories")
def categories(user: dict = Depends(current_user)):
    _uid(user)
    data = mk.list_skills(is_admin=_is_admin(user))
    return {"ok": True, "categories": data["categories"]}


# ---------------------------------------------------------------------------
# 路径一：上传 zip
# ---------------------------------------------------------------------------
@router.post("/upload")
async def upload_zip(file: UploadFile = File(...),
                     title: str = Form(""), description: str = Form(""),
                     category: str = Form("通用"), discipline: str = Form("通用"),
                     user: dict = Depends(current_user)):
    """上传技能包 → 入库待审。

    解压前做三道检查（在 skill_market._safe_members 里）：路径穿越、文件大小、
    文件类型白名单。任一不过整包拒绝——**不做"跳过坏文件继续装"**：
    一个包里混进 `../../etc/passwd`，说明来源本身可疑。
    """
    uid = _uid(user)
    raw = await file.read()
    try:
        rec = mk.ingest_zip(raw, file.filename or "skill.zip", uid, {
            "title": title.strip(), "description": description.strip(),
            "category": category.strip() or "通用",
            "discipline": discipline.strip() or "通用", "source": "upload",
        })
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "skill": rec,
            "note": "已入库，等待管理员审核。审核通过后会出现在技能市场中。"}


# ---------------------------------------------------------------------------
# 路径二：从 GitHub 拉取
# ---------------------------------------------------------------------------
class GitHubReq(BaseModel):
    url: str
    path: str = ""            # 仓库内的子目录（可选）
    category: str = "通用"
    discipline: str = "通用"


@router.post("/github/preview")
def github_preview(req: GitHubReq, user: dict = Depends(current_user)):
    """拉取前先看：仓库能不能访问、里面有几个技能、每个的头部信息。

    为什么要预览：一个仓库可能有几十个技能，用户不该"点一下就全装进来"。
    先列清单让他勾选，这是"受控"与"批发"的区别。
    """
    _uid(user)
    try:
        owner, repo, sub = mk.parse_github(req.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    sub = (req.path or sub).strip("/")

    info = mk.github_list(owner, repo, sub)
    return {"ok": True, "owner": owner, "repo": repo, "path": sub,
            "skills": info["skills"], "default_branch": info["branch"],
            "note": info.get("note", "")}


class GitHubInstallReq(BaseModel):
    url: str
    path: str = ""
    names: list[str] = Field(default_factory=list)   # 空 = 该目录下全部
    category: str = "通用"
    discipline: str = "通用"


@router.post("/github/install")
def github_install(req: GitHubInstallReq, user: dict = Depends(current_user)):
    """从 GitHub 拉取并入库（状态 uploaded，仍需审核）。

    不直接装进运行时：远程内容是他人代码，必须过审核这一关。
    """
    uid = _uid(user)
    try:
        owner, repo, sub = mk.parse_github(req.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    sub = (req.path or sub).strip("/")
    try:
        res = mk.github_ingest(owner, repo, sub, req.names, uid,
                               category=req.category or "通用",
                               discipline=req.discipline or "通用")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **res,
            "note": f"已入库 {len(res['ingested'])} 个技能，等待管理员审核。"}


# ---------------------------------------------------------------------------
# 审核
# ---------------------------------------------------------------------------
class ReviewReq(BaseModel):
    decision: str
    note: str = ""


@router.post("/admin/{name}/review")
def review(name: str, req: ReviewReq, admin: dict = Depends(admin_guard)):
    try:
        rec = mk.review(name, req.decision, int(admin["id"]), req.note)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "skill": rec}


@router.delete("/admin/{name}")
def delete_skill(name: str, admin: dict = Depends(admin_guard)):
    """下架并删除。同时删磁盘目录——否则市场删了、实验室还在，用户会困惑。"""
    rec = mk.get(name)
    if not rec:
        raise HTTPException(404, "技能不存在")
    target = mk.SKILLS_DIR / name
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("DELETE FROM market_skills WHERE name=?", (name,))
        conn.execute("DELETE FROM skill_installs WHERE skill_name=?", (name,))
        conn.commit()
    return {"ok": True, "removed": name}


# ---------------------------------------------------------------------------
# 安装 / 卸载
# ---------------------------------------------------------------------------
@router.post("/install/{name}")
def install(name: str, user: dict = Depends(current_user)):
    """装到当前用户的运行时。

    这里只登记"谁装了什么"，真正的文件已经在 skills/ 下。
    运行时目录（WORKBUDDY_SKILLS_DIR）的同步由 skill_executor 负责——
    两处都写文件会出现"装了两遍、卸载只删一处"。
    """
    uid = _uid(user)
    rec = mk.get(name)
    if not rec:
        raise HTTPException(404, "技能不存在")
    if rec["status"] not in ("approved", "installed"):
        raise HTTPException(403, "技能未上架，不能安装")
    if not mk.md_path(name):
        raise HTTPException(409, "技能文件缺失，请联系管理员重新入库")
    mk.mark_installed(uid, name)
    return {"ok": True, "name": name, "version": rec.get("version") or ""}


@router.post("/uninstall/{name}")
def uninstall(name: str, user: dict = Depends(current_user)):
    uid = _uid(user)
    mk.mark_uninstalled(uid, name)
    return {"ok": True, "name": name}


@router.get("/installed")
def installed(user: dict = Depends(current_user)):
    uid = _uid(user)
    names = mk.installed_by(uid)
    rows = []
    for n in sorted(names):
        rec = mk.get(n) or {}
        rows.append({"name": n, "title": rec.get("title") or n,
                     "version": rec.get("version") or "",
                     "present": mk.md_path(n) is not None})
    return {"ok": True, "total": len(rows), "rows": rows}
