"""深度学习算子 · #C2454D"""
from _base import line, path, rect

ICONS = {
    "conv": {
        "cat": "dl", "names": {"zh": "卷积", "en": "Convolution"}, "kw": ["conv", "convolution", "卷积", "卷积核"],
        # 输入特征图 + 3×3 卷积核（强调）+ 箭头 → 输出单元
        "shapes": [
            rect(2.5, 5, 11, 11),
            rect(4.5, 7, 6, 6, "part"),
            line(6.5, 7, 6.5, 13), line(8.5, 7, 8.5, 13),
            line(4.5, 9, 10.5, 9), line(4.5, 11, 10.5, 11),
            path("M14.5 10.5H17"),
            path("M16 9.5L17 10.5L16 11.5"),
            rect(17.5, 8.5, 4, 4, "part"),
        ],
    },
}
