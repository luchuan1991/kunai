"""环境自检 API 路由。"""

from __future__ import annotations

from fastapi import APIRouter

from ..env_check import run_env_check

router = APIRouter(prefix="/api/env", tags=["env"])


@router.get("/check")
async def env_check():
    """返回环境体检报告（检测项 + 红黄绿状态 + 建议）。"""
    return run_env_check()

@router.get("/r")
async def r_engine():
    """R 引擎状态：版本 / 路径 / 核心包。轻量接口，页面抬头用。"""
    try:
        import sys
        from pathlib import Path

        root = Path(__file__).resolve().parents[3]
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from kunai_std.rbridge import doctor_report

        rep = doctor_report()
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {exc}"}
    core = ("survey", "mice", "cmprsk", "WeightIt", "lavaan", "lme4",
            "lmerTest", "glmnet", "metafor")
    pk = rep.get("packages") or {}
    return {"available": bool(rep.get("available")),
            "version": rep.get("version"),
            "rscript": rep.get("rscript"),
            "missing": [p for p in core if not pk.get(p)],
            "core": list(core)}
