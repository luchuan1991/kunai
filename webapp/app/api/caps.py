"""能力台 API：任意 registry 命令的参数、运行、日志、产物。

与 ``/api/gaps`` 的分工
----------------------
* gaps：13 条缺口，参数 schema 手写，面向「复现论文」；
* caps：185 个命令，参数由函数签名导出，面向「日常分析」。两者共用任务表与产物解析。

数据入口只有两个，其余一律拒绝：
1. 前端上传 → ``var/caps_data/<token>.csv``；
2. 仓库 ``_data/`` 下的已有文件（演示数据、示例 CSV）。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, File, HTTPException, Query, UploadFile, Depends
from ..auth_dep import current_user
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import cap_catalog, chart_catalog, gap_service
from ..config import IMAGING_DIR, VAR_DIR

router = APIRouter(prefix="/api/caps", tags=["caps"])

CAPS_DATA = VAR_DIR / "caps_data"
ALLOWED_SUFFIX = {".csv", ".xlsx", ".xls"}
MAX_BYTES = 80 * 1024 * 1024


class RunBody(BaseModel):
    entry: str
    params: dict = Field(default_factory=dict)
    data: str | None = None
    data2: str | None = None
    # 图库卡片「图形设置」：{"font_scale": 1.2, "theme": "nature"}
    style: dict = Field(default_factory=dict)


def _resolve_data(ref: str | None) -> str | None:
    """把 ``file_id`` 或 ``_data/`` 相对路径解析成真实路径（越界直接拒）。"""
    if not ref:
        return None
    if ref.startswith("cap:"):
        p = (CAPS_DATA / ref[4:]).resolve()
    else:
        repo = Path(gap_service.REPO_ROOT)
        src = Path(ref)
        candidate = (src if src.is_absolute() else repo / src).resolve()
        # data/ 也放开：自己下载/合并的数据（如 data/nhanes/）放这里，
        # 界面的「示例数据」下拉直接可选，不必再复制一份到 _data/demo。
        allowed = [(repo / "_data").resolve(), (repo / "data").resolve(), CAPS_DATA.resolve()]
        # 影像数据集可能已移出仓库（不进网盘）：data/imaging/... 相对引用改指实际位置
        img_root = IMAGING_DIR.resolve()
        rel = str(ref).replace("\\", "/")
        if not src.is_absolute() and rel.startswith("data/imaging/"):
            candidate = (img_root / rel[len("data/imaging/"):]).resolve()
        allowed.append(img_root)
        # 平台自己产出的两份数据也放开（只增两个具体目录，不是整个 var/）：
        # * var/uploads   —— 「科研工作台」上传的原始表。放开它，论文配图才能直接
        #                     读用户刚传的那份数据，不必再复制一份到 caps_data；
        # * var/analysis  —— 分析产物（如 predictions.xlsx）。ROC / 校准 / DCA
        #                     需要的「预测概率列」只存在于这里，不放开就得让用户
        #                     手工把它另存为文件再上传，等于白跑一次分析。
        # 两者都只由本应用写入，且仍受 resolve() + 前缀校验约束，不扩大越界面。
        allowed += [(VAR_DIR / "uploads").resolve(), (VAR_DIR / "analysis").resolve()]
        # 外部数据源（KUNAI_EXTERNAL_DATA）只读放开：临床原始表常放在项目外
        try:
            from kunai_std.core.config import load

            ext = load().external_data
            if ext:
                allowed.append(Path(ext).resolve())
        except Exception:  # noqa: BLE001
            pass
        if not any(str(candidate).startswith(str(a)) for a in allowed):
            raise HTTPException(403, "只允许读取 _data/、data/、外部数据源或已上传的数据文件")
        p = candidate
    if not p.exists():
        raise HTTPException(404, f"数据文件不存在：{ref}")
    return str(p)


@router.get("/env")
def env(refresh: bool = False):
    """解释器 / torch / 设备 —— 与 /api/gaps/env 同源（gap_service 里带 10 分钟缓存）。"""
    return {"ok": True, **gap_service.env_info(refresh=refresh)}


@router.get("/catalog")
def catalog(refresh: bool = False):
    from .. import hidden_items

    data = cap_catalog.catalog(refresh=refresh)
    # 只隐藏临床统计里的方法；其他研究线的同一命令不受影响。缓存里的目录保持完整。
    gone = set(hidden_items.hidden_ids().get("stats") or [])
    if not gone:
        return {"ok": True, **data}
    caps = [c for c in data["caps"] if not (c.get("line") == "stats" and c.get("entry") in gone)]
    lines = [{**ln, "count": sum(1 for c in caps if c["line"] == ln["key"])} for ln in data["lines"]]
    return {"ok": True, **{**data, "caps": caps, "lines": [ln for ln in lines if ln["count"]]}}


@router.get("/demo-files")
def demo_files(refresh: bool = False, chart: str = ""):
    """列出可直接选用的数据表：内置示例 / 已整理的外部数据 / data/ 下自备数据 / 外部原始表。

    ``ref`` 是传给 ``/run`` 的 ``data`` 参数；绝对路径仅限 ``KUNAI_EXTERNAL_DATA``
    指向的目录（只读），其余一律限定在 ``_data``、``data/`` 内。

    ``chart`` 是图库卡片 id。带上它时额外返回 ``plan``（该卡的示例表与字段回填值）：
    图库的示例下拉只该出现这张卡对得上的表，否则选一张列名不沾边的示例，
    点运行就是一句「找不到列」。统计页/表格页不带 ``chart``，行为不变。

    **必须带缓存**：data/ 与 _data/ 合计近 700 张表，早先每次请求都用 pandas 把每张
    表整份读两遍（一次取列名、一次数行数），实测 113 秒 —— 统计页的下拉在两分钟内
    一直是空的，用户以为"没数据可选"。现在按 路径+mtime+大小 缓存行列信息，
    命中直接返回；未命中的 Excel 走 openpyxl 只读模式数行（不解析单元格）。
    """
    repo = Path(gap_service.REPO_ROOT)
    # (标签, 目录, 是否给绝对路径, 是否递归子目录)
    sources: list[tuple[str, Path, bool, bool]] = [
        ("内置示例", repo / "_data" / "demo", False, False),
        ("外部数据 · 已整理", repo / "_data" / "external", False, False),
        # 自备数据：data/ 下按主题分目录（data/nhanes/…），递归一层才找得到
        ("本地数据 · data/", repo / "data", False, True),
    ]
    # 影像数据集移出仓库（不进网盘）后不在 data/ 下，单独补扫；给绝对路径，
    # _resolve_data 已把 IMAGING_DIR 列入白名单
    img_root = IMAGING_DIR.resolve()
    if img_root.is_dir() and not str(img_root).startswith(str((repo / "data").resolve())):
        sources.append(("本地数据 · data/imaging", img_root, True, True))
    try:
        from kunai_std.core.config import load

        ext = load().external_data
    except Exception:  # noqa: BLE001
        ext = None
    if ext and Path(ext).exists():
        for sub in ("clinical", "structured", "imaging/CT"):
            d = Path(ext) / sub
            if d.is_dir():
                sources.append((f"原始 · {sub}", d, True, False))

    cache = {} if refresh else _load_demo_cache()
    SKIP_DIRS = {"_raw", "_outputs", "__pycache__", ".git"}
    files, seen, changed = [], set(), False
    for label, folder, absolute, recursive in sources:
        if not folder.is_dir():
            continue
        # 临床表多数是 Excel，只扫 *.csv 会让 data/ 下的一堆 xlsx 在下拉里消失
        found = []
        for pat in ("*.csv", "*.xlsx", "*.xls"):
            found += list(folder.rglob(pat) if recursive else folder.glob(pat))
        found = sorted(found)
        for p in found:
            if p.name in seen or p.name.startswith(("_", ".")):
                continue
            if SKIP_DIRS & set(p.parts):
                continue
            key = str(p.resolve())
            try:
                st = p.stat()
            except OSError:
                continue
            hit = cache.get(key)
            if hit and hit.get("mtime") == st.st_mtime and hit.get("size") == st.st_size:
                rows, cols = hit.get("rows"), hit.get("columns")
            else:
                probed = _probe_table(p)
                if probed is None:
                    continue
                rows, cols = probed
                cache[key] = {"mtime": st.st_mtime, "size": st.st_size,
                              "rows": rows, "columns": cols}
                changed = True
            seen.add(p.name)
            ref = str(p.resolve()) if absolute else str(p.relative_to(repo)).replace("\\", "/")
            files.append({"ref": ref, "name": p.name, "rows": rows, "source": label,
                          "columns": cols})
    if changed:
        _save_demo_cache(cache)
    out: dict = {"ok": True, "files": files}
    if chart:
        plan = chart_catalog.demo_plan(chart)
        # 主表可能没进 files（文件名去重、或在 _data/demo 之外），补一条保证下拉有得选
        if plan.get("ref") and not any(f["ref"] == plan["ref"] for f in files):
            p = repo / plan["ref"]
            probed = _probe_table(p) if p.exists() else None
            files.insert(0, {"ref": plan["ref"], "name": plan.get("file") or p.name,
                             "rows": (probed or (0, []))[0], "source": "内置示例",
                             "columns": (probed or (0, []))[1]})
        out.update({"chart": chart, "plan": plan})
    return out


_DEMO_CACHE_PATH = VAR_DIR / "caps_files_cache.json"


def _load_demo_cache() -> dict:
    try:
        return json.loads(_DEMO_CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_demo_cache(cache: dict) -> None:
    try:
        _DEMO_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _DEMO_CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except OSError:  # 缓存写不进去不影响本次返回
        pass


def _probe_table(p: Path) -> tuple[int, list[str]] | None:
    """快速取 (行数, 列名)。失败返回 None，调用方跳过该文件。"""
    suffix = p.suffix.lower()
    if suffix == ".csv":
        try:
            # Excel 导出的表带 BOM，不按 utf-8-sig 读会让首列列名多一个不可见字符
            try:
                head = pd.read_csv(p, nrows=0, encoding="utf-8-sig")
                n = sum(1 for _ in open(p, encoding="utf-8-sig", errors="ignore")) - 1
            except UnicodeDecodeError:
                head = pd.read_csv(p, nrows=0, encoding="gbk")
                n = sum(1 for _ in open(p, encoding="gbk", errors="ignore")) - 1
            return max(0, n), [str(c) for c in head.columns]
        except Exception:  # noqa: BLE001
            return None
    if suffix == ".xlsx":
        try:
            from openpyxl import load_workbook

            wb = load_workbook(p, read_only=True, data_only=True)
            try:
                ws = wb.active
                rows = max(0, int(ws.max_row or 1) - 1)
                first = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
                cols = [str(c) if c is not None else f"列{i + 1}"
                        for i, c in enumerate(first)]
            finally:
                wb.close()
            if cols:
                return rows, cols
        except Exception:  # noqa: BLE001
            pass  # 落到 pandas 兜底
    try:
        head = pd.read_excel(p, nrows=3)
        n = max(0, len(pd.read_excel(p, header=None, usecols=[0])) - 1)
        return n, [str(c) for c in head.columns]
    except Exception:  # noqa: BLE001
        return None


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: dict = Depends(current_user)):
    name = Path(file.filename or "upload.csv").name
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_SUFFIX:
        raise HTTPException(400, f"只支持 {sorted(ALLOWED_SUFFIX)}")
    CAPS_DATA.mkdir(parents=True, exist_ok=True)
    token = re.sub(r"[^A-Za-z0-9_.-]", "_", name)[:40]
    target = CAPS_DATA / f"{token}-{pd.Timestamp.now().strftime('%H%M%S')}{suffix}"
    size = 0
    with open(target, "wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_BYTES:
                f.close()
                target.unlink(missing_ok=True)
                raise HTTPException(413, "文件超过 80 MB，请先在本地抽样")
            f.write(chunk)
    try:
        # CSV 走 utf-8-sig：Excel 导出的文件带 BOM，按 utf-8 读会把 \ufeff 粘在第一列
        # 列名上，前端下拉看不见这个字符，但列映射会因此对不上。
        if suffix in (".xlsx", ".xls"):
            df = pd.read_excel(target)
        else:
            try:
                df = pd.read_csv(target, encoding="utf-8-sig")
            except UnicodeDecodeError:
                df = pd.read_csv(target, encoding="gbk")
    except Exception as exc:
        raise HTTPException(400, f"读取失败：{exc}") from exc
    return {
        "ok": True, "file_id": f"cap:{target.name}", "filename": name, "size": size,
        "rows": int(df.shape[0]), "cols": int(df.shape[1]),
        "columns": [str(c) for c in df.columns],
        # 临床表几乎都有缺失值。NaN 不是合法 JSON，直接 to_dict 会让整个上传接口 500，
        # 所以先用 to_json 走一遍（它会把 NaN 写成 null）再解析回来。
        "preview": json.loads(df.head(5).astype(object).where(df.head(5).notna(), None)
                              .to_json(orient="records", force_ascii=False)),
        "dtypes": {str(c): str(t) for c, t in df.dtypes.items()},
    }


@router.get("/uploads")
def list_uploads(limit: int = Query(20, ge=1, le=100)):
    """最近上传的数据集：给工具页的「最近上传」下拉用。

    工具页（ID 转换、去重、插补）都在浏览器里算，结果要接着喂给下一张卡片时
    不必再走「下载到本地 → 重新选文件」；存成 cap 数据集后这里能直接列出来。
    """
    if not CAPS_DATA.exists():
        return {"ok": True, "files": []}
    items = []
    for p in sorted(CAPS_DATA.glob("*"), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_file() or p.suffix.lower() not in ALLOWED_SUFFIX:
            continue
        st = p.stat()
        items.append({
            "file_id": f"cap:{p.name}", "filename": p.name,
            "size": st.st_size, "mtime": int(st.st_mtime),
        })
        if len(items) >= limit:
            break
    return {"ok": True, "files": items}


@router.delete("/uploads")
def delete_upload(ref: str = Query(..., description="cap:xxx.csv"),
                 user: dict = Depends(current_user)):
    """删掉一份上传数据。只允许删 CAPS_DATA 里的文件，路径穿越一律挡掉。"""
    name = Path(ref.split("cap:", 1)[-1]).name
    target = CAPS_DATA / name
    if not target.is_file():
        raise HTTPException(404, f"文件不存在：{name}")
    target.unlink()
    return {"ok": True, "deleted": name}


@router.get("/raw")
def read_raw(ref: str = Query(..., description="cap:xxx.csv")):
    """读回已上传的表并转成 CSV 文本，供前端工具页直接复用。"""
    name = Path(ref.split("cap:", 1)[-1]).name      # 只取文件名，挡掉 ../ 之类
    target = CAPS_DATA / name
    if not target.is_file():
        raise HTTPException(404, f"文件不存在：{name}")
    try:
        if target.suffix.lower() in (".xlsx", ".xls"):
            df = pd.read_excel(target)
        else:
            try:
                df = pd.read_csv(target, encoding="utf-8-sig")
            except UnicodeDecodeError:
                df = pd.read_csv(target, encoding="gbk")
    except Exception as exc:
        raise HTTPException(400, f"读取失败：{exc}") from exc
    return {
        "ok": True, "file_id": f"cap:{name}", "filename": name,
        "rows": int(df.shape[0]), "columns": [str(c) for c in df.columns],
        "text": df.to_csv(index=False),
    }


@router.post("/run")
def run(body: RunBody, user: dict = Depends(current_user)):
    try:
        cap = cap_catalog.find(body.entry)
        if cap is None:
            raise HTTPException(404, f"未知能力：{body.entry}")
        params = dict(body.params)
        # 非 DataFrame 的「文件型」参数（expr、genes、ranks、panels…）也允许指向
        # 刚上传的文件：上传接口返回 ``cap:<name>``，这里统一翻成绝对路径。
        # 只处理 ``cap:`` 前缀，不去猜普通字符串是不是路径 —— 猜错会把基因名当文件。
        for key, val in list(params.items()):
            if isinstance(val, str) and val.startswith("cap:"):
                params[key] = _resolve_data(val)
            elif (isinstance(val, str) and val.lower().endswith((".csv", ".xlsx", ".xls"))
                  and ("/" in val or "\\" in val)):
                # 图库的自带示例写作 "_data/demo/xxx.csv"：服务的工作目录不是仓库根，
                # 直接交给 Path() 会找不到文件，这里统一按仓库相对路径解析一次。
                try:
                    params[key] = _resolve_data(val)
                except HTTPException:
                    pass
        params["__data__"] = _resolve_data(body.data)
        params["__data2__"] = _resolve_data(body.data2)
        if body.entry.startswith(cap_catalog.GAP_ENTRY_PREFIX):
            # 缺口条目改走 gap 驱动：参数按 gap_catalog 的类型/上下限校验，
            # 不能交给 cap_driver 按函数签名挑参数（用户填的轮数会被静默忽略）
            gap_id = body.entry[len(cap_catalog.GAP_ENTRY_PREFIX):]
            job = gap_service.start_job(gap_id, params, kind="gap", style=body.style)
        else:
            job = gap_service.start_job(body.entry, params, kind="cap", style=body.style)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True, "job": job}


@router.get("/jobs")
def jobs(kind: str | None = Query("cap", description="cap/gap/all")):
    return {"ok": True, "jobs": gap_service.list_jobs(kind=None if kind == "all" else kind)}


@router.get("/jobs/{job_id}")
def job_detail(job_id: str):
    try:
        return {"ok": True, "job": gap_service.get_job(job_id)}
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc


@router.post("/jobs/{job_id}/stop")
def job_stop(job_id: str, user: dict = Depends(current_user)):
    try:
        return {"ok": True, "job": gap_service.stop_job(job_id)}
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc


@router.get("/jobs/{job_id}/file")
def job_file(job_id: str, rel: str):
    try:
        path = gap_service.resolve_file(job_id, rel)
    except FileNotFoundError as exc:
        raise HTTPException(404, f"文件不存在：{rel}") from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc
    return FileResponse(path, filename=path.name)


@router.get("/jobs/{job_id}/zip")
def job_zip(job_id: str):
    try:
        path = gap_service.zip_job(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, "还没有产物") from exc
    except KeyError as exc:
        raise HTTPException(404, "任务不存在") from exc
    return FileResponse(path, filename=f"{job_id}.zip", media_type="application/zip")


@router.get("/jobs/{job_id}/report")
def job_report(job_id: str, format: str = "docx"):
    """下载本次运行的结果报告（Word 或独立 HTML）。"""
    from .. import stat_report
    try:
        path, filename, media = stat_report.build_report(job_id, format)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return FileResponse(path, filename=filename, media_type=media)
