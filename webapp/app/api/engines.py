"""计算引擎状态：目前只有 R 一路需要探测。

为什么要单独开一个接口
----------------------
图库里 16 张「R」卡在没装 R 的机器上点进去只会得到一句
``本机没找到 Rscript``——用户在看到报错之前无法分辨哪张卡依赖 R。
前端在渲染图库时拿一次引擎状态，就可以把不可用的卡标出来，
而不是等用户点进去踩一次。

响应刻意做得很轻：只给「能不能用 + 缺什么 + 版本」，
不在这里做任何安装动作，也不缓存到磁盘（R 装好了刷新页面就该变绿）。
"""
from __future__ import annotations

import time

from fastapi import APIRouter

router = APIRouter(prefix="/api/engines", tags=["engines"])


@router.get("")
def engines():
    """返回各计算引擎的可用性。

    ``def`` 而不是 ``async def``：探测要起子进程（约 1–4 秒），
    写成协程会卡住事件循环，其他请求会一起变慢。
    """
    t0 = time.time()
    out: dict = {"r": {"available": False, "detail": "", "version": None,
                       "rscript": None, "missing": [], "packages": {}}}
    try:
        from kunai_std.rbridge import COMMON_PACKAGES, r_status

        st = r_status()
        missing = [p for p in COMMON_PACKAGES if not st.packages.get(p)]
        out["r"] = {
            "available": bool(st.available),
            "detail": st.detail or "",
            "version": st.version,
            "rscript": st.rscript,
            "packages": dict(st.packages),
            "missing": missing,
        }
    except Exception as exc:  # 内核导入失败不该让整个图库打不开
        out["r"]["detail"] = f"{type(exc).__name__}: {exc}"
    out["probe_ms"] = int((time.time() - t0) * 1000)
    return out


@router.post("/refresh")
def refresh():
    """强制重新探测（用户刚装完 R / 装完包，不想重启服务）。"""
    try:
        from kunai_std.rbridge import r_status

        st = r_status(refresh=True)
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True, "available": st.available, "version": st.version,
            "missing": [k for k, v in st.packages.items() if not v]}
