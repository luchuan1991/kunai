"""分析工作台 API 路由（FastAPI）。

端点：上传 / 任务列表 / 运行 / 结果 / 产物下载 / zip 打包 / 示例数据。
响应沿用现有代码库约定（成功返回业务 JSON 含 ``ok: true``，失败抛 HTTPException）。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile, Depends
from ..auth_dep import current_user
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..analysis_artifacts import resolve_artifact, zip_artifacts
from ..analysis_service import (
    get_result,
    inspect_file,
    load_upload,
    list_tasks,
    run_analysis,
    save_upload,
)
from ..config import STATIC_DIR
from .. import (analysis_artifacts, audit_log, backfill, data_guard, fig_plan, gap_fix,
                manuscript, manuscript_fill, model_select, research_pack)
# 复用「科研作图」引擎的参数解析与任务启动（同一套 allowlist 与任务表），
# 不另写一份 —— 两份实现迟早会在权限校验上分叉。
from . import caps as caps_api
from ..paper_plan import plans as paper_plans
from ..paper_plan import summary as paper_summary
from ..provenance import build_flow_graph, read_provenance
from ..report_service import generate_report
from ..wb_trace import build as build_trace
from ..advisor import recommend as advisor_recommend

router = APIRouter(prefix="/api/workbench", tags=["workbench"])

def _uid_of(user: dict | None) -> int:
    """会话 → user_id。匿名（本地单用户）为 0，对应历史数据目录 u0。"""
    return int((user or {}).get("id") or 0)



class RunRequest(BaseModel):
    file_id: str
    task_id: str
    params: dict = Field(default_factory=dict)
    actor: str = "local"


class ReportRequest(BaseModel):
    style: str | None = None
    palette: str | None = None


class PlanRequest(BaseModel):
    """论文路线请求。``overrides`` 与 advisor 同口径（可指定哪列是结局/时间）。

    ``data_name`` 是上传时的原始文件名——``save_upload`` 只落 ``<file_id>.<ext>``，
    原名不入库（不信任用户文件名、也不留 PII 线索）。方案包要显示文件名时
    由前端带回来，避免为此额外建一张元数据表。
    """
    file_id: str
    overrides: dict = Field(default_factory=dict)
    plan_id: str | None = None
    data_name: str = ""


@router.post("/paper-plan")
async def paper_plan(req: PlanRequest, user: dict = Depends(current_user)):
    """按数据画像推荐「能出什么论文」：设计 + 必需图表 + 工作流 + 缺口。

    与 ``/api/advisor/recommend`` 的分工：那边给分析路线，这边给**到论文的路径**。
    """
    preview = inspect_file(req.file_id, _uid_of(user))
    # 复用 advisor 的画像，保证两条链路对同一份数据的口径完全一致
    rec = advisor_recommend(preview["columns"], preview["rows"], req.overrides or {})
    profile = rec["profile"]
    return {
        "ok": True,
        "file_id": req.file_id,
        "profile": profile,
        "plans": paper_plans(profile),
        "summary": paper_summary(profile),
    }


@router.post("/trace")
async def trace(req: PlanRequest, user: dict = Depends(current_user)):
    """思维链路：画像 → 打分 → 路线 → 工作流 → 作图 → 技能 → 合规。

    返回的是**确定性溯源**（每条带 source），不是模型隐式推理。
    ``plan_id`` 为空时取匹配度最高的路线。
    """
    preview = inspect_file(req.file_id, _uid_of(user))
    rec = advisor_recommend(preview["columns"], preview["rows"], req.overrides or {})
    return build_trace(rec["profile"], req.plan_id)


@router.get("/gaps")
async def gap_catalog():
    """缺口目录：每条缺口的严重度、原理、判定门槛与三类补齐路径。

    单独开一个端点而不是塞进 paper-plan：探索阶段（还没上传数据）就能先看到
    「做这类研究普遍会缺什么」，有助于用户提前判断要不要投入。
    """
    return gap_fix.catalog()


@router.get("/manuscript/plans")
async def manuscript_plans():
    """可生成稿件骨架的论文路线清单（无需上传数据即可预览）。"""
    return manuscript.catalog()


@router.post("/manuscript")
async def manuscript_scaffold(req: PlanRequest, user: dict = Depends(current_user)):
    """稿件骨架：题目 / 摘要 / 方法分节 / 表格 / 图注 / 检查表 / 常见拒稿点。

    ``plan_id`` 必填——不指定路线就没法决定用哪套报告规范。
    返回的 ``markdown`` 字段可直接复制到 Word / Overleaf。

    注意：骨架**不含任何数据、结论或参考文献**，所有数字位都是 ``【待填】``。
    AI 代写而不核对原始数据属于学术不端，这一点写在 disclaimer 里。
    """
    if not req.plan_id:
        raise HTTPException(status_code=422, detail="请指定 plan_id（论文路线）")
    preview = inspect_file(req.file_id, _uid_of(user))
    rec = advisor_recommend(preview["columns"], preview["rows"], req.overrides or {})
    out = manuscript.scaffold(req.plan_id, rec["profile"])
    if out is None:
        raise HTTPException(
            status_code=404,
            detail=f"没有这条路线：{req.plan_id}。可用："
                   + ", ".join(p["id"] for p in manuscript.catalog()["plans"]),
        )
    out["file_id"] = req.file_id
    return out


class ModelSelectRequest(BaseModel):
    """模型比选请求。

    两种模式由参数决定：给 ``time`` + ``event`` 走生存（Cox 正则族），
    否则用 ``outcome`` 走二分类。

    ``features`` 必须由调用方列出——系统不替用户决定「哪些列能进模型」，
    因为那是方法学声明的一部分（选了什么变量，比选了什么算法更容易被质疑）。
    """
    file_id: str
    features: list[str] = Field(min_length=1, max_length=60)
    outcome: str | None = None
    time: str | None = None
    event: str | None = None
    seed: int = Field(default=42, ge=0, le=100000)


@router.get("/columns")
async def file_columns(file_id: str, user: dict = Depends(current_user)):
    """列出某上传文件的列与行数。

    比选模型要用户自己指定结局列与特征列——**系统不替他决定哪些变量进模型**，
    那是方法学声明的一部分。所以先给一份列清单，让选择可见、可改。
    """
    try:
        preview = inspect_file(file_id, _uid_of(user))
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 上传不存在/损坏都归为 404
        raise HTTPException(status_code=404, detail=f"读不到该文件：{exc}") from exc
    return {"ok": True, "file_id": file_id,
            "columns": preview.get("columns", []),
            "rows": preview.get("rows", 0)}


@router.get("/model-zoo")
async def model_zoo():
    """候选模型族与判读阈值。

    单列一个端点，是为了让用户先看清「到底比了什么、门槛是多少」，
    而不是跑完只看到一个胜者。
    """
    return model_select.zoo()


@router.post("/model-select")
async def model_select_endpoint(req: ModelSelectRequest, user: dict = Depends(current_user)):
    """小网格搜索 + 嵌套交叉验证，并给判读与（必要时）重设计方向。

    **这不是"自动挑一个最好模型"**：外层合并表现不达门槛时，
    ``recommendation`` 为 ``null``，只返回 ``redesign``——因为把 0.55 的模型
    包装成「最优」比不给结论更有害。

    主模型选择最终仍需作者确认：它是要写进 Methods 的方法学声明。
    """
    if not (req.outcome or (req.time and req.event)):
        raise HTTPException(status_code=422,
                            detail="请提供 outcome（二分类）或 time + event（生存）")
    df = load_upload(req.file_id, _uid_of(user))
    try:
        out = model_select.select(df, req.features, outcome=req.outcome,
                                 time=req.time, event=req.event, seed=req.seed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    out["file_id"] = req.file_id
    if out.get("ok"):
        audit_log.record(
            "model_select", req.file_id,
            f"模型比选（{out['mode']}）：{len(out['results'])} 个候选，判读 {out['verdict']['label']}",
            detail={"mode": out["mode"], "verdict": out["verdict"]["code"],
                    "n_features": out["data"]["n_features"],
                    "n_events": out["data"]["events"]})
    return out


@router.post("/manuscript/fill")
async def manuscript_fill_endpoint(req: PlanRequest, user: dict = Depends(current_user)):
    """把已跑分析的真实数值填进稿件，并生成 AI 使用声明。

    与 ``POST /manuscript``（纯骨架）的区别：这里读 ``var/analysis/`` 的产物，
    把能唯一确定位置的数值填进表格与结果段，每项打 ``⟨Mn⟩`` 溯源标记。

    **填错的风险被刻意压到最低**：
    * sha256 与登记值不符的条目不填（产物可能被改动）；
    * 表头认不出用途、或需要按顺序猜组别的列不填——猜错方向比空白危险；
    * 只转录产物字符串，不计算、不修约、不换算。

    ``plan_id`` 必填：不同路线的表格列结构不同，猜不到就该报错而不是给个空壳。
    """
    if not req.plan_id:
        raise HTTPException(status_code=422, detail="请指定 plan_id（论文路线）")
    preview = inspect_file(req.file_id, _uid_of(user))
    rec = advisor_recommend(preview["columns"], preview["rows"], req.overrides or {})
    out = manuscript_fill.fill(req.file_id, req.plan_id,
                               profile=rec["profile"], plan_label=req.data_name or "")
    if not out.get("ok"):
        raise HTTPException(status_code=404, detail=out.get("reason") or "无法生成")
    out["file_id"] = req.file_id
    audit_log.record(
        "manuscript_fill", req.file_id,
        f"把 {out['stats']['filled']} 项数值写入「{out['plan']['label']}」稿件骨架",
        detail={"plan_id": req.plan_id, "filled": out["stats"]["filled"],
                "rows": out["stats"]["cells_filled"]})
    return out


@router.post("/figures")
async def figures(req: PlanRequest, user: dict = Depends(current_user)):
    """配图方案：路线里的每张图，**这份数据到底能不能出**。

    四种状态要分清（前端按状态给不同按钮）：

    * ``auto``    有专用引擎且输入齐了 → 一键出图
    * ``blocked`` 有引擎但缺输入（多数是还没跑预测建模）→ 说清缺什么
    * ``prefill`` 没有专用引擎，但列能绑上 → 跳科研作图页并预填字段
    * ``manual``  卡片是工具页 / 需要矩阵文件 → 只能人工

    绝不把「能不能出」判成「大概能」：判不了就落 ``blocked`` 并写明原因。
    """
    try:
        return fig_plan.build(req.file_id, req.plan_id, req.overrides, uid=_uid_of(user))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/figures/run")
async def figures_run(req: PlanRequest, user: dict = Depends(current_user)):
    """一键出图：只跑 ``auto`` 的引擎，按引擎去重（ROC/校准/DCA 同源，跑一次）。

    返回任务 id，前端轮询 ``/api/caps/jobs/{id}`` 取产物。
    这里**不等待完成**——出图要几秒到几十秒，同步等会把请求拖死。
    """
    try:
        report = fig_plan.build(req.file_id, req.plan_id, req.overrides, uid=_uid_of(user))
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc

    todo = fig_plan.runnable(report)
    if not todo:
        raise HTTPException(422, "这条路线里没有可一键出图的图："
                                 "先把「需要先跑预测建模」的那几张补上，或用「带数据去作图」手动作图")

    jobs = []
    for item in todo:
        body = caps_api.RunBody(entry=item["entry"], params=item["fills"],
                               data=item.get("data"), style={})
        started = caps_api.run(body, user=user)
        job = started.get("job") or {}
        jobs.append({
            "family": item["family"],
            "charts": item["charts"],
            "job_id": job.get("id"),
            "outs": item.get("outs") or [],
            "title": job.get("title") or item["family"],
        })
    return {"ok": True, "plan": report.get("plan"), "jobs": jobs,
            "stats": report.get("stats")}


@router.post("/backfill")
async def backfill_results(req: PlanRequest, user: dict = Depends(current_user)):
    """结果回填：提取**已跑分析的真实数值**，连出处一起交给用户。

    严格边界：**只读产物、不改稿件**。返回一张带 run_id 与产物 sha256 的清单，
    写不写、写哪个由作者决定。没有跑过的分析这里就是空的，会明说"尚未运行"，
    绝不根据画像推断一个"大概的 AUC"。

    ``sha256`` 与 ``provenance.json`` 登记值不符的条目会被标 ``trusted: false``
    （产物可能被手改），前端据此提示"先查明再使用"。
    """
    out = backfill.collect(req.file_id)
    if req.plan_id:
        # 带上路线名，便于清单标头与文件名
        out["plan_id"] = req.plan_id
        out["markdown"] = backfill.to_markdown(out, req.plan_id)
        out["filename"] = backfill.filename_for(req.plan_id)
    return out


@router.post("/research-pack")
async def research_pack_endpoint(req: PlanRequest, user: dict = Depends(current_user)):
    """研究方案包：画像 + 处理记录 + 路线候选 + 缺口路径 + 稿件骨架 + 思维链路，合成一份 Markdown。

    ``plan_id`` 可选——不指定时取匹配度最高的路线（探索阶段的常见用法）。

    返回 ``markdown`` 与建议 ``filename``，由前端触发下载。
    处理记录一节照 ``file_id`` 的审计流水写，**没记录的动作不出现**；
    包里不含任何数据、结论或参考文献，只组合前面几层已经过测试的确定性内容。
    """
    preview = inspect_file(req.file_id, _uid_of(user))
    rec = advisor_recommend(preview["columns"], preview["rows"], req.overrides or {})
    out = research_pack.build(
        rec["profile"], req.plan_id,
        data_name=req.data_name, file_id=req.file_id,
    )
    if not out.get("ok"):
        # 「数据不足以定路线」不是服务端错误，是业务状态：给 422 并说清怎么改
        raise HTTPException(status_code=422, detail=out.get("message", "无法生成方案包"))
    return out


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: dict = Depends(current_user)):
    """上传并**当场做数据合规扫描**。

    ``guard`` 字段说明检出了什么、自动做了什么（删列 / 哈希 / 世代化）。
    这不是提示而是执行：带姓名和住院号的表在落盘时就已经被处理，
    下游的分析、回填、稿件都不可能再拿到这些列。

    ``retention`` 说明这份数据**到期会怎样**（进回收站可恢复 / 直接销毁）。
    用户在提交那一刻就该知道，而不是等数据没了去存储页找原因。
    """
    content = await file.read()
    uid = int((user or {}).get("id") or 0)
    info = save_upload(file.filename or "upload.csv", content, uid=uid)
    preview = inspect_file(info["file_id"], uid)
    preview["filename"] = info["filename"]
    preview["size"] = info["size"]
    guard = info.get("guard") or {}
    preview["guard"] = guard
    # 残留等级看「处理后的样子」：level_after 缺失时才退回 level
    preview["retention"] = analysis_artifacts.retention_policy(
        guard.get("level_after") or guard.get("level") or "clean")
    return preview


class GuardRequest(BaseModel):
    file_id: str


class DeidentifyRequest(BaseModel):
    """把当前上传做一次去标识化，生成一个新的 file_id。

    ``include_warn=True`` 时连 warn 级动作一起做（截断/清洗）——这会改变分析口径，
    所以默认 **False**：合规不应悄悄改掉随访时间。
    """
    file_id: str
    include_warn: bool = False


@router.post("/guard")
async def guard_scan(req: GuardRequest, user: dict = Depends(current_user)):
    """重新扫描某个上传表的数据合规情况（只读，不改文件）。

    上传时已经自动处理过 ``block`` 级标识，这里通常只会看到 warn/info；
    但用户可能对同一份数据反复确认，所以要有一个"再看一眼"的入口。
    """
    df = load_upload(req.file_id, int((user or {}).get("id") or 0))
    report = data_guard.scan(df)
    report["file_id"] = req.file_id
    return report


@router.post("/deidentify")
async def deidentify(req: DeidentifyRequest, user: dict = Depends(current_user)):
    """生成去标识副本，返回**新** file_id。

    刻意不覆盖原文件：一旦覆盖，用户就没有"我到底交出去了什么"的对照物。
    新文件的报告里逐条写清哪列被删、哪列被哈希。
    """
    from ..analysis_service import save_upload

    df = load_upload(req.file_id, int((user or {}).get("id") or 0))
    report = data_guard.scan(df)
    findings = [f for f in report["findings"]
                if f["severity"] == "block" or (req.include_warn and f["severity"] == "warn")]
    objs = [data_guard.Finding(**{k: f[k] for k in
                                  ("rule", "label", "column", "severity", "why", "action",
                                   "hits", "ratio")},
                               sample=f.get("sample_masked", ""),
                               fix_hint=f.get("fix_hint", ""))
            for f in findings]
    cleaned, applied = data_guard.apply_plan(df, objs, only_severity=None)
    payload = cleaned.to_csv(index=False).encode("utf-8-sig")
    info = save_upload(f"deid_{req.file_id}.csv", payload, guard=False,
                       uid=int((user or {}).get("id") or 0))
    audit_log.record(
        "deidentify", info["file_id"],
        f"由 {req.file_id} 生成去标识副本，处理 {len(applied)} 项",
        detail={"applied": applied, "level": report["level"],
                "level_after": data_guard.scan(cleaned)["level"],
                "include_warn": req.include_warn})
    after = data_guard.scan(cleaned)
    return {
        "ok": True,
        "file_id": info["file_id"],
        "source_file_id": req.file_id,
        "before": report,
        "after": after,
        "applied": applied,
        "include_warn": req.include_warn,
        "note": ("已生成去标识副本（新 file_id）。原文件未改动，便于对照。"
                 "warn 级项目（精确日期、自由文本）仍建议人工复核后再共享。"),
    }


@router.get("/audit")
async def audit_events(file_id: str | None = None, limit: int = 200):
    """某文件的处理流水（新的在前）。``file_id`` 省略时返回最近的全部事件。

    记的是「谁在什么时候对哪个文件做了什么」，不含任何原始取值——
    日志若含 PHI，等于把泄漏面从数据表挪到了没人管权限的日志文件。
    """
    return audit_log.list_events(file_id, limit=max(1, min(limit, 500)))


@router.get("/audit/export")
async def audit_export(file_id: str):
    """导出可放进补充材料的数据处理记录（Markdown）。"""
    return audit_log.export_markdown(file_id)


@router.get("/tasks")
async def tasks():
    return list_tasks()


@router.post("/run")
async def run(req: RunRequest, user: dict = Depends(current_user)):
    uid = int((user or {}).get("id") or 0)
    return run_analysis(req.file_id, req.task_id, req.params, actor=req.actor, uid=uid)


@router.get("/result/{task_id}")
async def result(task_id: str, user: dict = Depends(current_user)):
    # get_result 内部用 build_manifest；带 uid 才不会把别人的结果给出去
    res = get_result(task_id, uid=_uid_of(user))
    return res


@router.get("/artifact/{task_id}/{name}")
async def artifact(task_id: str, name: str, user: dict = Depends(current_user)):
    path = resolve_artifact(task_id, name, _uid_of(user))
    if path is None:
        raise HTTPException(status_code=404, detail="产物不存在")
    return FileResponse(path, filename=path.name)


@router.get("/zip/{task_id}")
async def zip_download(task_id: str, user: dict = Depends(current_user)):
    path = zip_artifacts(task_id, _uid_of(user))
    if path is None:
        raise HTTPException(status_code=404, detail="无可打包的产物")
    return FileResponse(path, filename=f"{task_id}.zip")


@router.get("/provenance/{run_id}")
async def provenance(run_id: str, user: dict = Depends(current_user)):
    """返回某次运行的完整 provenance 快照（去标识化，不含原始数据）。"""
    from ..analysis_artifacts import owned_run_dir

    try:
        owned_run_dir(run_id, _uid_of(user))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    snapshot = read_provenance(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="溯源快照不存在或已被清理")
    return snapshot


@router.get("/provenance/{run_id}/graph")
async def provenance_graph(run_id: str):
    """返回「输入 → 任务/方法 → 参数 → 产物」数据流图（nodes/links）。"""
    snapshot = read_provenance(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="溯源快照不存在或已被清理")
    return build_flow_graph(snapshot)


@router.post("/report/{run_id}")
async def report(run_id: str, req: ReportRequest | None = None,
                 user: dict = Depends(current_user)):
    """为一次已完成的运行生成 report.html + report.docx（期刊风格）。"""
    return generate_report(run_id, style=req.style, palette=req.palette)


@router.get("/sample")
async def sample():
    path = STATIC_DIR / "sample" / "demo_clinical.csv"
    if not path.exists():
        raise HTTPException(status_code=404, detail="示例数据不存在")
    return FileResponse(path, filename="demo_clinical.csv", media_type="text/csv")


# 允许按名下载的示例文件白名单（防穿越；manifest.json 中的 files[].name 应在此登记）。
_SAMPLE_WHITELIST = {"demo_clinical.csv", "demo_formula_herb.csv", "manifest.json"}


@router.get("/sample/{name}")
async def sample_named(name: str):
    """按名下载 ``static/sample/<name>``（白名单 + 落点校验，拒绝目录穿越）。"""
    safe_name = Path(name).name
    if safe_name != name or safe_name not in _SAMPLE_WHITELIST:
        raise HTTPException(status_code=404, detail="示例数据不存在")
    base = (STATIC_DIR / "sample").resolve()
    path = (base / safe_name).resolve()
    if path.parent != base or not path.is_file():
        raise HTTPException(status_code=404, detail="示例数据不存在")
    media_type = "application/json" if path.suffix.lower() == ".json" else "text/csv"
    return FileResponse(path, filename=safe_name, media_type=media_type)
