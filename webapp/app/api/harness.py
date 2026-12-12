"""研究助手 API：数据画像 → 候选方法 → 一键运行。

规则推荐在 ``kunai_std.llm.harness``，这里只做「读数据画像 + 把候选转成可运行参数」。
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException, Depends
from ..auth_dep import current_user

# harness 的规则表在 kunai_std 里（单一来源），webapp 进程需要能 import 到仓库根
_REPO = Path(__file__).resolve().parents[3]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))
from pydantic import BaseModel, Field

from .. import cap_catalog, gap_service

router = APIRouter(prefix="/api/harness", tags=["harness"])


class PlanBody(BaseModel):
    question: str = ""
    data: str | None = None
    outcome: str | None = None
    features: list[str] = Field(default_factory=list)
    top_k: int = 5
    # ---- 数据类型与对应入口（决定走哪条流水线）----
    kind: str = "table"            # table / imaging / text
    image_dir: str | None = None   # 影像根目录
    text_dir: str | None = None    # 文本目录
    clinical: str | None = None    # 与影像配对的临床/标签表
    has_mask: bool = False


def _read_table(path: str):
    """读表：必须与跑统计时的驱动用同一个读取函数。

    列名探测（本接口）与真正跑分析（``kunai_std.cap_driver``）若各读一遍、
    各用一套编码与清洗规则，就会出现"这里能选到这一列、跑起来说列不存在"。
    统一走 ``kunai_std.core.io.read_table``：编码链、列名去空格、缺失记号归一。
    """
    from kunai_std.core.io import read_table

    return read_table(path)


@router.get("/profile")
def profile(data: str | None = None):
    """不传数据就回演示表；传了就读列名与类型。"""
    import pandas as pd

    from .caps import _resolve_data

    path = _resolve_data(data) or str(
        __import__("pathlib").Path(gap_service.REPO_ROOT) / "_data" / "demo" / "clinic.csv")
    try:
        df = _read_table(path)
    except Exception as exc:
        raise HTTPException(400, f"读取失败：{exc}") from exc
    from kunai_std.llm.harness import Profile

    p = Profile.from_frame(df)
    return {"ok": True, "data": path, "profile": p.__dict__,
            "columns": [str(c) for c in df.columns],
            "numeric": [str(c) for c in df.select_dtypes("number").columns],
            "n": int(len(df))}


@router.post("/plan")
def make_plan(body: PlanBody, user: dict = Depends(current_user)):
    from .caps import _resolve_data
    import pandas as pd

    from kunai_std.llm.harness import Profile, plan, narrate

    kind = (body.kind or "table").lower()
    prof = Profile(kind=kind, image_dir=body.image_dir, text_dir=body.text_dir,
                   clinical=body.clinical, has_mask=bool(body.has_mask),
                   has_image_dir=bool(body.image_dir and kind == "imaging"),
                   has_text=bool(body.text_dir or kind == "text"))
    if kind == "table" and body.data:
        path = _resolve_data(body.data)
        try:
            # 表格：列画像来自真实文件；影像/文本不需要读表
            prof = Profile.from_frame(_read_table(path), outcome=body.outcome)
            prof.kind = kind
        except Exception as exc:
            raise HTTPException(400, f"读取失败：{exc}") from exc
    else:
        prof.outcome = body.outcome
    result = plan(body.question, prof, features=body.features or None, top_k=body.top_k)
    # 过滤掉 registry 里查不到的候选（避免前端点了 404）
    result["candidates"] = [c for c in result["candidates"] if cap_catalog.find(c["entry"])]
    for c in result["candidates"]:
        cap = cap_catalog.find(c["entry"])
        allowed = {p["name"] for p in cap["params"]}
        # 空字符串也要剔除：否则「打开并运行」会把空目录当有效值传下去
        c["params"] = {k: v for k, v in c["params"].items()
                       if k in allowed and v not in (None, "", [])}
        c["online"] = cap.get("error") is None
    result["narrative"] = narrate(result, use_llm=False)
    return {"ok": True, **result}
