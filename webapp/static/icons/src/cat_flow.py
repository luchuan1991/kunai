"""研究流程 · #8B6BB1"""
from _base import path, rect

ICONS = {
    "pipeline": {
        "cat": "flow", "names": {"zh": "流程", "en": "Pipeline"}, "kw": ["pipeline", "workflow", "流程", "管线"],
        # 上一步（空框）→ 折线连接 → 下一步（强调框）
        "shapes": [
            rect(3, 3, 7, 7),
            rect(14, 14, 7, 7, "part"),
            path("M6.5 10V14.5C6.5 16 7.5 17.5 9 17.5H13.5"),
            path("M11.5 15.5L13.5 17.5L11.5 19.5"),
        ],
    },
}
