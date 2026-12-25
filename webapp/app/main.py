"""FastAPI 应用工厂。"""

from datetime import datetime
import os
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
import re

from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .api.scripts import router as scripts_router
from .api.platform import router as platform_router
from .api.knowledge import router as knowledge_router
from .api.skills import router as skills_router
from .api.skill_executor import router as skill_executor_router
from .api.clinical_workflow import router as clinical_workflow_router
from .api.radiomics import router as radiomics_router
from .api.advisor import router as advisor_router
from .api.compute import router as compute_router
from .api.cleanup import router as cleanup_router
from .api.tcm import router as tcm_router
from .api.workbench import router as workbench_router
from .api.env import router as env_router
from .api.projects import router as projects_router
from .api.tutorials import router as tutorials_router
from .api.mindmap import router as mindmap_router
from .api.cases import router as cases_router
from .api.syndrome import router as syndrome_router
from .api.qa import router as qa_router
from .api.gaps import router as gaps_router
from .api.caps import router as caps_router
from .api.hd import router as hd_router
from .api.harness import router as harness_router
from .api.engines import router as engines_router
from .api.code import router as code_router
from .api.solutions import router as solutions_router
from .api.tools import router as tools_router
from .api.charts import router as charts_router
from .api.kegg import router as kegg_router
from .api.ksea import router as ksea_router
from .api.ppi import router as ppi_router
from .api.lollipop import router as lollipop_router
from .api.disease import router as disease_router
from .api.localdb import router as localdb_router
from .api.heritage import router as heritage_router
from .api.go_enrich import router as go_enrich_router
from .api.infercnv import router as infercnv_router
from .api.rds import router as rds_router
from .api.kegg_enrich import router as kegg_enrich_router
from .api.kegg_gene import router as kegg_gene_router
from .api.go_gene import router as go_gene_router
from .api.cibersort import router as cibersort_router
from .api.go import router as go_router
from .api.microbiome import router as microbiome_router
from .api.chat import router as chat_router
from .api.llm_profiles import router as llm_profiles_router
from .api.wb_ext import router as wb_ext_router
from .api.datasets import router as datasets_router
from .api.papers import router as papers_router
from .clinical import router as clinical_router
from .api.draw import router as draw_router
from .api.account import router as account_router
from .api.account import admin as admin_router
from .api.desktop import router as desktop_router
from .api.admin_console import router as admin_console_router
from .api.hidden_items import router as hidden_items_router
from .api.tickets import router as tickets_router
from .api.tickets import admin as tickets_admin_router
from .api.tickets import inv as my_invites_router
from .api.invoices import router as invoices_router
from .api.invoices import admin as invoices_admin_router
from .api.agent import router as agent_router
from .api.rewards import router as rewards_router
from .api.billing import router as billing_router
from .api.studio_cloud import router as studio_cloud_router
from .api.tools_platform import router as tools_platform_router
from .api.repro import router as repro_router
from .api.feed import router as feed_router
from .api.export import router as export_router
from .api.notify import router as notify_router
from .api.market import router as market_router
from .config import ALLOWED_ORIGINS, APP_NAME, PACKAGES_DIR, SCRIPTS_DIR, STATIC_DIR


def _prewarm_catalog() -> None:
    """后台预热能力目录：首次访问要导出 185 个命令的签名，别让第一位用户等 10 秒。"""
    try:
        from . import cap_catalog

        cap_catalog.catalog()
    except Exception:
        pass


def _prewarm_localdb() -> None:
    """服务可用前预热常用本地库，避免首次打开时构建索引或反序列化。

    - 病案库 `/api/tools/local/cases`：冷启动要 import pandas 并首次查 8.3 万行方剂，
      实测 11.8 s；预热后 0.08 s。
    - 方剂检索 `/api/tools/formula-db/*`：两库合并缓存 8.4 万行，首次反序列化 2–3 s。
    - 中药属性库 `/api/db/herbs/*`：首次导入 HERB v2 并建 SQLite 约 2.3 s。
    在应用 ready 前完成，失败不阻断服务。
    """
    try:
        from . import local_case

        local_case.stats()
    except Exception:
        pass
    try:
        from . import formula_db

        formula_db.stats()
    except Exception:
        pass
    try:
        from . import localdb

        localdb.ensure_herbs()
    except Exception:
        pass


def _require_login() -> bool:
    import os as _os

    return _os.getenv("KUNAI_REQUIRE_LOGIN", "0").strip() in ("1", "true", "yes")


def _cookie_user(request) -> dict | None:
    from . import accounts as _accounts

    return _accounts.resolve_session(request.cookies.get("kunai_session"))


def create_app() -> FastAPI:
    # 门户文档使用 /docs，Swagger UI 保留在 /api-docs 供交互式调试。
    app = FastAPI(title=APP_NAME, version="0.2.0",
                  docs_url="/api-docs", redoc_url="/api-redoc")
    from fastapi.exceptions import RequestValidationError
    from fastapi.exception_handlers import request_validation_exception_handler
    from fastapi.responses import JSONResponse
    from . import llm_config
    from kunai_std.llm import vault

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith(("/api/my/llm", "/api/chat/")):
            return JSONResponse({"detail": "模型请求参数无效，请检查字段格式"}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception):
        """未捕获异常也回 JSON：前端 api() 只解析 JSON，纯文本 500 会变成「返回不是 JSON」。"""
        from starlette.responses import PlainTextResponse

        if request.url.path.startswith("/api/"):
            return JSONResponse(
                {"ok": False, "error": f"服务器内部错误（{type(exc).__name__}）"},
                status_code=500,
            )
        return PlainTextResponse("Internal Server Error", status_code=500)

    @app.exception_handler(vault.KeyProtectionError)
    async def key_error(request: Request, exc: vault.KeyProtectionError):
        return JSONResponse({"detail": str(exc)}, status_code=503)

    llm_config.public()  # Migrate legacy settings before serving requests.
    import threading

    threading.Thread(target=_prewarm_catalog, name="cap-catalog-warm", daemon=True).start()

    # 账号库与智能体库：建表 + 目录种子。必须同步做——第一个请求就可能要登录。
    # 失败不阻断启动（本地单人使用时这两块可以缺席），但要在日志里说清楚，
    # 否则用户只会看到"登录按钮点了没反应"。
    try:
        from . import accounts as _accounts
        from . import agent_catalog as _agent_catalog

        from . import rewards as _rewards

        from . import billing as _billing

        _accounts.init_db()
        _rewards.init_db()
        _billing.init_db()
        from . import membership as _membership
        from . import user_llm as _user_llm

        _membership.ensure_schema()
        _user_llm.init_db()
        # 技能简介：历史条目 description 可能为空，启动时后台补一次；
        # 只补空值，不覆盖作者写过的简介。后台线程，不拖慢首屏。
        from . import skill_market as _skill_market

        threading.Thread(target=_skill_market.backfill_summaries, daemon=True,
                         name="skill-summary-backfill").start()
        # GPU 节点（用户/管理员自己登记的 SSH 机器）：表很小，启动时建完再走
        from . import gpu_nodes as _gpu_nodes

        _gpu_nodes.init_db()
        from . import avatars as _avatars

        _avatars.init_db()
        from . import user_model as _user_model

        _user_model.init_db()
        from . import studio_cloud as _studio_cloud

        _studio_cloud.init_db()
        from . import tool_platform as _tool_platform

        _tool_platform.init_db()
        from .repro import wechat as _wx
        from . import feed as _feed

        _wx.init_db()
        _feed.init_db()
        from . import export_gateway as _exp

        _exp.init_db()
        from . import notify as _notify

        _notify.init_db()
        from . import tickets as _tickets

        _tickets.init_db()
        from . import ticket_files as _tfiles

        _tfiles.init_db()
        from . import invoices as _invoices

        _invoices.init_db()
        from . import skill_market as _mk

        _mk.init_db()
        _mk.sync_builtin()      # 把磁盘上已有的技能补登记，否则市场显示 0 个
        _accounts.ensure_admin_seed()
        _agent_catalog.seed()          # 目录 = 现有科研工具箱（cap_catalog + static/tools）
    except Exception as _exc:  # noqa: BLE001
        print(f"[kunai] 账号/智能体库初始化失败：{type(_exc).__name__}: {_exc}")

    # 存储治理：按配置周期把过期运行数据移进回收站，控制 var/ 无限膨胀。
    # 设 KUNAI_CLEANUP_DISABLE=1 可关（测试环境用），配置里 enabled=false 也会跳过。
    try:
        from .cleanup import start_scheduler

        start_scheduler()
    except Exception:  # noqa: BLE001 - 定时清理起不来不该阻断整个应用
        pass
    # 这两个库要占 GIL 与 SQLite 连接，放线程里会和首批请求抢，实测第二个请求被拖到 10 s；
    # 改成同步预热：启动多花 10 s（服务还没 ready，用户看不见），首个请求就快。
    _prewarm_localdb()

    # 传输层压缩：前端 70 个脚本 + 图库目录（270 KB JSON）走 gzip 后大约降到四分之一，
    # 局域网/远程访问时的首屏差别很明显；localhost 下压缩耗时可以忽略（1 MB 阈值以下不动）。
    try:
        from starlette.middleware.gzip import GZipMiddleware

        app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    except Exception:  # noqa: BLE001 - 没有 starlette 压缩组件也不能拖垮启动
        pass

    # 不为临床 API 默认开放跨域访问；如需独立前端，请在配置中逐项白名单域名。
    if ALLOWED_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=ALLOWED_ORIGINS,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-Kunai-API-Key", "X-Kunai-Actor"],
        )

    app.include_router(scripts_router)
    app.include_router(platform_router)
    app.include_router(knowledge_router)
    app.include_router(skills_router)
    app.include_router(skill_executor_router)
    app.include_router(clinical_workflow_router)
    app.include_router(radiomics_router)
    app.include_router(advisor_router)
    app.include_router(compute_router)
    app.include_router(workbench_router)
    app.include_router(cleanup_router)
    app.include_router(tcm_router)
    app.include_router(env_router)
    app.include_router(projects_router)
    app.include_router(tutorials_router)
    app.include_router(mindmap_router)
    app.include_router(cases_router)
    app.include_router(syndrome_router)
    app.include_router(qa_router)
    # 缺口线（G1–G13）：与 webapp/gap_console.py 共用 gap_service，行为一致
    app.include_router(gaps_router)
    # 能力台：185 个 registry 命令（统计/ML/DL/LLM/…）的统一入口
    app.include_router(caps_router)
    app.include_router(hd_router)
    # 研究助手：规则推荐 → 一键运行
    app.include_router(harness_router)
    app.include_router(engines_router)
    # 代码口：只读浏览 kunai_std（方法目录）
    app.include_router(code_router)
    # 方案工作台：多方案 / 参数网格队列 / 数据分发 / 指标汇总 / 论文生成
    app.include_router(solutions_router)
    # 影像工具箱：36 个批处理工具
    app.include_router(tools_router)
    # 科研工作台扩展：工作区校验 / 资料库 / 只读分享 / 提示词增强
    app.include_router(wb_ext_router)
    # 科研作图：图表模板库（把 viz/统计/组学里能出图的命令按「图」重新组织）
    app.include_router(charts_router)
    app.include_router(kegg_router)
    app.include_router(ksea_router)
    app.include_router(ppi_router)
    app.include_router(lollipop_router)
    app.include_router(disease_router)
    app.include_router(localdb_router)
    # 中医传承辅助平台术语与化合物（TcmHeritage 解密库，2026-12 接入）
    app.include_router(heritage_router)
    app.include_router(kegg_gene_router)
    app.include_router(kegg_enrich_router)
    app.include_router(infercnv_router)
    app.include_router(go_enrich_router)
    app.include_router(rds_router)
    app.include_router(go_gene_router)
    app.include_router(cibersort_router)
    app.include_router(go_router)
    app.include_router(microbiome_router)
    # 对话式科研助手：本地大模型流式对话（不落盘，只连本机端点）
    app.include_router(chat_router)
    # 多厂商模型配置：同时启用多家、按用途路由（仅管理员）
    app.include_router(llm_profiles_router)
    # 公开数据集目录：条目骨架 + 磁盘落位检测（只读）
    app.include_router(datasets_router)
    # 论文复现：经典论文条目 + 对应流水线（只读）
    app.include_router(papers_router)
    app.include_router(clinical_router)
    # 多用户账号（登录/会话/邀请/计划申请/工单）+ 管理员（技能审核、发放算力）
    app.include_router(account_router)
    app.include_router(admin_router)
    # 桌面端发布物：清单 / 下载（release/dist 下有产物才列出，没有的端置灰）
    app.include_router(desktop_router)
    # 管理后台：用户资产、资源分配、收款退款、套餐变更、群发通知
    app.include_router(admin_console_router)
    # 管理员隐藏的内置卡片：各模块列表按它过滤，可恢复
    app.include_router(hidden_items_router)
    # 工单：用户提问 / 客服回复 / 状态流转（用户侧与管理员侧各一套）
    app.include_router(tickets_router)
    app.include_router(tickets_admin_router)
    # 用户自助邀请（与管理员邀请分开，避免权限串味）
    app.include_router(my_invites_router)
    # 发票：用户申请开票 / 管理员回填发票号
    app.include_router(invoices_router)
    app.include_router(invoices_admin_router)
    # 科研智能体：任务 / 步骤 / SSE 进度 / 产物 / 实验室目录
    app.include_router(agent_router)
    # 签到 / 邀请码 / 算力·GPU·模型额度发放
    app.include_router(rewards_router)
    # 订阅：月付/年付、订单、核销
    app.include_router(billing_router)
    app.include_router(studio_cloud_router)
    # 会员卡（月/季/年）、积分充值与调整、带卡种的邀请链接；写操作全部仅管理员
    from . import membership
    from .api.membership import router as membership_router
    app.include_router(membership_router)
    # 课题组席位：管理员建组/扩容，所有者管理成员；成员共享组长会员卡权益
    from .api.teams import router as teams_router
    app.include_router(teams_router)
    # 用户自己的大模型 Key（按用户加密存储）
    from .api.user_llm import router as user_llm_router
    app.include_router(user_llm_router)
    # GPU 节点：用户/管理员登记自己的 AutoDL SSH 机器（凭据加密存储）
    from .api.gpu import router as gpu_router
    app.include_router(gpu_router)
    # 头像：12 个预设随机分配 + 用户自己上传
    from .api.avatar import router as avatar_router
    app.include_router(avatar_router)
    # 用户选择的模型（工作台输入区的下拉）
    from .api.model_pref import router as model_pref_router
    app.include_router(model_pref_router)
    # 科研工具开放平台：提交→审核→发布→可见性→分组
    app.include_router(tools_platform_router)
    # 论文复现（含微信 webhook）
    app.include_router(repro_router)
    # 研究画像 / 论文推荐 / 推送 / 一键复现
    app.include_router(feed_router)
    # 微信网页登录（OAuth2，静默授权）
    # 受控导出：方剂 / 靶点 / 医案 → CSV / XLSX
    app.include_router(export_router)
    # 站内通知
    app.include_router(notify_router)
    # 技能市场：浏览 / 上传 / GitHub 拉取 / 审核 / 安装
    app.include_router(market_router)
    # Figure 工作台：示意图与模型结构图（场景 JSON 由前端持有，后端只算结构）
    app.include_router(draw_router)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    # 法律条款页（用户协议 / 隐私 / 使用政策 / 付费条款）必须能匿名访问——
    # 门户和注册页都链到它，要求登录才能看条款等于不让人看条款。
    _legal = STATIC_DIR / "legal"
    if _legal.is_dir():
        app.mount("/legal", StaticFiles(directory=str(_legal)), name="legal")

    # 匿名可读的接入指南，通过同源 /openapi.json 生成接口索引。
    @app.get("/docs", include_in_schema=False)
    async def dev_docs():
        return FileResponse(STATIC_DIR / "docs.html",
                            headers={"Cache-Control": "no-cache, must-revalidate"})

    # 面向临床科研用户与学生的使用手册，匿名可读（门户首页链到这里）。
    @app.get("/manual", include_in_schema=False)
    async def user_manual():
        return FileResponse(STATIC_DIR / "manual.html",
                            headers={"Cache-Control": "no-cache, must-revalidate"})

    @app.get("/invite.html", include_in_schema=False)
    @app.get("/portal.html", include_in_schema=False)
    def portal(request: Request):
        invite = request.query_params.get("invite", "")
        if request.url.path == "/portal.html" and invite and membership.invite_offer(invite):
            return RedirectResponse("/invite.html?" + urlencode({"invite": invite}), status_code=302,
                                    headers={"Cache-Control": "no-store"})
        # 门户原来是 FileResponse 直出静态文件，里面的 <link href="/assets/portal.css">
        # 没有版本号。后果：改完样式用户仍看到旧版（浏览器吃启发式缓存），
        # 而 JS 因为文件小、缓存策略不同反而生效了——表现就是「样式没了但功能还在」，
        # 极容易误判成 CSS 写错。这里改成渲染时拼 mtime 版本号，改文件即换 URL。
        page = "invite.html" if request.url.path.endswith("/invite.html") else "portal.html"
        html = (STATIC_DIR / page).read_text(encoding="utf-8")
        for asset in ("portal.css", "site-shell.css", "portal.js", "portal_art.js", "invite.css", "invite.js"):
            bare = f'/assets/{asset}"'
            versioned = f'/assets/{asset}?v={_file_version(f"assets/{asset}")}"'
            html = html.replace(bare, versioned)
        return HTMLResponse(html, headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        })
    # 前端 index.html 用 /assets/* 引资源，这里单独挂一次，避免和 /static 前缀打架
    _assets = STATIC_DIR / "assets"
    if _assets.exists():
        app.mount("/assets", StaticFiles(directory=str(_assets)), name="assets")

    # ---- 静态资源防缓存 -------------------------------------------------
    # 踩过的坑：改完前端后用户仍看到旧页面（旧版只有 13 条缺口，没有临床统计入口），
    # 因为 index.html / app.js 命中浏览器启发式缓存。这里给每个资源拼 mtime 版本号，
    # 让「改了文件就一定换 URL」，同时首页本身 no-cache，保证引用的是最新版本号。
    def _file_version(rel: str) -> str:
        try:
            return str((STATIC_DIR / rel).stat().st_mtime_ns)
        except OSError:
            return "missing"

    @app.get("/")
    def root(request: Request):
        # 登录门槛在这一层解决：未登录（且开启了强制登录）一律送回门户，
        # 而不是让前端去"先渲染再跳"——后者会把整张功能地图闪给陌生人看。
        if _require_login() and not _cookie_user(request):
            return RedirectResponse("/portal.html?next=/", status_code=302)
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        # assets/xxx.js → /assets/xxx.js?v=<mtime>
        # 源文件里写的是相对路径（这样直接双击 index.html 也能加载样式），
        # 服务端统一改成绝对路径以便挂载与长缓存。
        #
        # 正则必须吃掉**已有的 ?v=...**：index.html 里手写的 `app.js?v=20261127q`
        # 若只匹配到引号前的文件名，`?(?:[^"]*)?` 不写就会整条不匹配、替换静默失效，
        # 浏览器于是长期吃那句手写的旧版本号（踩过：改了 app.js 用户仍看到旧页面）。
        html = re.sub(r'(src|href)="(?:/)?assets/([^"?]+)(?:\?[^"]*)?"',
                      lambda m: f'{m.group(1)}="/assets/{m.group(2)}?v={_file_version("assets/" + m.group(2))}"', html)
        # /static/tools/… 的算法与数据文件同样拼版本号（按文件 mtime，改谁换谁）
        html = re.sub(r'(src|href)="/static/(tools/[^"?]+)(?:\?[^"]*)?"',
                      lambda m: f'{m.group(1)}="/static/{m.group(2)}?v={_file_version(m.group(2))}"', html)
        return HTMLResponse(html, headers={"Cache-Control": "no-cache, must-revalidate"})

    # 鉴权中间件。**必须挂在静态缓存之前**：中间件按注册顺序"由外到内"，
    # 后注册的先执行 call_next 的外层逻辑。放反了会让 401 响应也带上长缓存头，
    # 浏览器把"请先登录"缓存一天，用户登录后仍然看到 401。
    from .security import guard as _security_guard

    app.middleware("http")(_security_guard)

    @app.middleware("http")
    async def _static_cache(request, call_next):
        resp = await call_next(request)
        path = request.url.path
        if (resp.status_code in (200, 304) and "v" in request.query_params
                and path.startswith(("/assets/", "/static/tools/"))):
            # URL 里已有 mtime，内容变了 URL 就变，可以长缓存
            resp.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        elif path in ("/", "/index.html"):
            resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp

    @app.get("/api/health")
    async def health():
        from .sandbox import driver_status

        return {
            "status": "ok",
            "scripts_dir": str(SCRIPTS_DIR),
            "packages_dir": str(PACKAGES_DIR),
            "timestamp": datetime.now().isoformat(),
            "login_required": _require_login(),
            "sandbox": driver_status(),
        }

    # 公众号「网页授权域名 / JS接口安全域名」验证文件：微信要求 https://域名/MP_verify_xxx.txt
    # 直接可读。文件放在 KUNAI_WXPAY_JSAPI_VERIFY_DIR（默认 KUNAI_VAR_DIR/wxpay_verify）。
    @app.get("/MP_verify_{token}.txt", include_in_schema=False)
    def wechat_verify_file(token: str):
        if not re.fullmatch(r"[A-Za-z0-9]{1,64}", token):
            raise HTTPException(status_code=404)
        verify_dir = Path(os.getenv("KUNAI_WXPAY_JSAPI_VERIFY_DIR", "").strip()
                          or Path(os.getenv("KUNAI_VAR_DIR", "/data/kunai/var")) / "wxpay_verify")
        path = verify_dir / f"MP_verify_{token}.txt"
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="text/plain",
                            headers={"Cache-Control": "no-store"})

    return app


app = create_app()
