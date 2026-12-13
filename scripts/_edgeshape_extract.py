# -*- coding: utf-8 -*-
"""从平台截图反解 Edwards 5 组韦恩图的 5 个形状轮廓（一次性工具）

输出 shapes_edwards.json：每个形状一个多边形（归一化：圆心为原点，中心圆半径=1）
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mc
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path
from PIL import Image
from scipy import ndimage

SRC = r"C:\Users\rd14-stu122\.workbuddy\clipboard-images\clipboard-2026-11-26T09-38-02-168Z-95ace624.png"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "data", "venn", "shapes_edwards.json")

im = Image.open(SRC).convert("RGB")
a = np.array(im).astype(float) / 255.0
hsv = mc.rgb_to_hsv(a)
H, S, V = hsv[..., 0] * 360, hsv[..., 1], hsv[..., 2]
sat = (S > 0.10) & (V > 0.70)
win = np.zeros_like(sat)
win[150:730, 280:1000] = True
sat &= win

BANDS = {
    "Group1": (100, 150),
    "Group2": (195, 228),
    "Group3": (335, 360),
    "Group4": (56, 84),
    "Group5": (20, 50),
}

polys = {}
for name, (h0, h1) in BANDS.items():
    m = sat & (H >= h0) & (H < h1)
    m = ndimage.binary_dilation(m, np.ones((3, 3)), iterations=2)
    m = ndimage.binary_fill_holes(m)
    lab, n = ndimage.label(m)
    if n > 1:                                   # 取最大连通块（排除文字标签）
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        m = lab == (int(np.argmax(sizes)) + 1)
    cs = plt.contour(m.astype(float), levels=[0.5])
    paths = cs.allsegs[0]
    seg = max(paths, key=len)
    polys[name] = np.array(seg)
    plt.close("all")
    ys, xs = np.where(m)
    print(f"{name}: pts={len(seg)} bbox x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]")

# 归一化：以 Group1（中心圆）的形心为原点，半径=1
g1 = polys["Group1"]
cx, cy = g1[:, 0].mean(), g1[:, 1].mean()
r = np.hypot(g1[:, 0] - cx, g1[:, 1] - cy).mean()
print("center", round(cx, 1), round(cy, 1), "r", round(r, 1))

out = {}
for k, p in polys.items():
    q = np.column_stack([(p[:, 0] - cx) / r, (cy - p[:, 1]) / r])   # y 轴翻转成数学坐标
    # 抽稀
    keep = np.linspace(0, len(q) - 1, min(len(q), 400)).astype(int)
    out[k] = q[keep].round(4).tolist()

with open(OUT, "w") as f:
    json.dump({"center": [cx, cy], "r_units": r, "shapes": out}, f)
print("saved", OUT)
