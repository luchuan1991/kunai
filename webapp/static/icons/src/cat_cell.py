"""细胞与组织 · #2C6FB5"""
from _base import arc, circle

ICONS = {
    "cell": {
        "cat": "cell", "names": {"zh": "细胞", "en": "Cell"}, "kw": ["cell", "细胞"],
        # 半径 8 的胞体 + 偏心核 + 核旁两条同心短弧（内质网）
        # 第一版弧半径 5 / 6.5：线宽 1.5 下和核只隔 0.5，看上去像核长了个尾巴
        "shapes": [
            circle(12, 12, 8),
            circle(13.5, 10.5, 3, "part"),
            arc(13.5, 10.5, 5.5, 115, 165),
            arc(13.5, 10.5, 8, 125, 155),
        ],
    },
}
