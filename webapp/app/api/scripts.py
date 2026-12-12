"""脚本相关 API 路由：列出 / 读取 / 执行教学脚本。"""

from fastapi import APIRouter, HTTPException, Depends
from ..auth_dep import current_user

from ..runner import list_scripts, read_script, run_script

router = APIRouter(prefix="/api", tags=["scripts"])


@router.get("/scripts")
async def api_list_scripts():
    return list_scripts()


@router.get("/scripts/{script_id:path}")
async def api_read_script(script_id: str):
    try:
        return read_script(script_id)
    except FileNotFoundError:
        raise HTTPException(404, f"脚本不存在: {script_id}")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/scripts/{script_id:path}/run")
async def api_run_script(script_id: str, user: dict = Depends(current_user)):
    try:
        result = run_script(script_id)
        if result.get("status") == "disabled":
            raise HTTPException(403, result["message"])
        return result
    except FileNotFoundError:
        raise HTTPException(404, f"脚本不存在: {script_id}")
    except ValueError as e:
        raise HTTPException(400, str(e))
