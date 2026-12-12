"""中医药统一支撑能力 API。

四块能力，一个前缀：

| 路径 | 回答什么问题 |
|---|---|
| ``GET /api/tcm/hub`` | 八域里哪些场景能用（能力地图） |
| ``GET /api/tcm/models`` | 每个场景背后是哪个模型、什么类型、可不可调 |
| ``GET /api/tcm/governance`` | 七类数据接了之后怎么才合规可用 |
| ``GET /api/tcm/outputs`` | 成果怎么登记、论文按什么规范写、投哪里 |

设计约束：**不做「假装能跑」的调度**。场景要么指向站内已有页面，要么明确说缺什么。
在这里返回一个假的成功响应，比返回 501 伤害大得多——临床用户第一次被骗，
后面所有功能他都不信了。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from .. import tcm_governance, tcm_hub, tcm_models, tcm_outputs

router = APIRouter(prefix="/api/tcm", tags=["tcm"])


# ---------------------------------------------------------------------------
# 一、能力地图（八域 × 场景）
# ---------------------------------------------------------------------------
@router.get("/hub")
def get_hub() -> dict[str, Any]:
    return tcm_hub.hub()


@router.get("/tools")
def get_tools() -> dict[str, Any]:
    """场景摊平成可启动的科研工具（科研工作台的工具面板与侧栏抽屉消费它）。

    与 ``/hub`` 的分工写在 :func:`app.tcm_hub.tools` 的 docstring 里：
    hub 是地图，tools 是入口。
    """
    return tcm_hub.tools()


@router.get("/scene/{scene_id}")
def get_scene(scene_id: str) -> dict[str, Any]:
    item = tcm_hub.scene(scene_id)
    if item is None:
        raise HTTPException(status_code=404, detail="没有这个场景")
    return {"ok": True, "scene": item}


# ---------------------------------------------------------------------------
# 二、模型调用注册表
# ---------------------------------------------------------------------------
@router.get("/models")
def get_models(
    domain: str | None = Query(None, description="按域过滤，如 drug / diagnosis"),
) -> dict[str, Any]:
    """八域模型槽位。``domain`` 非法时报 404 而不是静默返回空列表。

    静默返回空列表会让前端显示「该域没有模型」，而真实原因是参数拼错——
    这类 bug 排查成本极高。
    """
    if domain is not None:
        valid = {d["key"] for d in tcm_hub.DOMAINS}
        if domain not in valid:
            raise HTTPException(
                status_code=404,
                detail=f"没有这个能力域：{domain}。可用：{', '.join(sorted(valid))}",
            )
    return {
        "ok": True,
        "slots": tcm_models.slots(domain),
        "summary": tcm_models.summary(),
        "domains": [{"key": d["key"], "label": d["label"]} for d in tcm_hub.DOMAINS],
    }


@router.get("/models/{slot_id}")
def get_model_slot(slot_id: str) -> dict[str, Any]:
    item = tcm_models.slot(slot_id)
    if item is None:
        raise HTTPException(status_code=404, detail="没有这个模型槽位")
    return {"ok": True, "slot": item}


# ---------------------------------------------------------------------------
# 三、数据治理
# ---------------------------------------------------------------------------
@router.get("/governance")
def get_governance() -> dict[str, Any]:
    return tcm_governance.governance()


@router.get("/governance/{policy_key}")
def get_governance_policy(policy_key: str) -> dict[str, Any]:
    item = tcm_governance.policy(policy_key)
    if item is None:
        raise HTTPException(status_code=404, detail="没有这类数据的治理策略")
    return {"ok": True, "policy": item}


# ---------------------------------------------------------------------------
# 四、成果与论文
# ---------------------------------------------------------------------------
@router.get("/outputs")
def get_outputs() -> dict[str, Any]:
    return tcm_outputs.outputs()


@router.get("/outputs/track/{track_key}")
def get_paper_track(track_key: str) -> dict[str, Any]:
    item = tcm_outputs.track(track_key)
    if item is None:
        raise HTTPException(status_code=404, detail="没有这条论文产出路线")
    return {"ok": True, "track": item}
