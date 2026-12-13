"""实验器材 · #6B7280"""
from _base import line, path, rect

ICONS = {
    "pcr_tube": {
        "cat": "lab", "names": {"zh": "PCR 管", "en": "PCR tube"}, "kw": ["pcr", "tube", "PCR 管", "离心管", "扩增"],
        # 顶部方盖 9×3 + 上宽 8、下宽 3、高 13 的锥管 + 液面线
        "shapes": [
            rect(7.5, 2.5, 9, 3, "part"),
            path("M8 6.5H16L13.5 19.5C13.2 21 10.8 21 10.5 19.5Z"),
            line(9.5, 13, 14.5, 13),
        ],
    },
}
