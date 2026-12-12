# -*- coding: utf-8 -*-
"""六组星形（asterisk）经典韦恩图 —— 几何与计数探查

目的：确定 6 个三角花瓣的参数（tip/w/d）能否复现卡片版的星形，
      并统计该版式下实际出现的分区（membership 组合）与元素数。
"""
import itertools

import numpy as np
import pandas as pd
from scipy import ndimage

L, W, D = 1.06, 0.255, 0.155   # tip 长度、基部半宽、基部后移


def tri(angle_deg, L=L, W=W, D=D):
    a = np.deg2rad(angle_deg)
    rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    pts = np.array([[0, L], [-W, -D], [W, -D]])
    return pts @ rot.T


def inside(pt, poly):
    """射线法"""
    x, y = pt
    n = len(poly)
    c = False
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1):
            c = not c
    return c


def raster(n=6, g=1200, L=L, W=W, D=D):
    polys = [tri(90 + 60 * k, L, W, D) for k in range(n)]
    xs = np.linspace(-1.35, 1.35, g)
    ys = np.linspace(-1.35, 1.35, g)
    X, Y = np.meshgrid(xs, ys)
    code = np.zeros((g, g), dtype=np.int16)
    for i, p in enumerate(polys):
        m = np.zeros((g, g), bool)
        # 向量化点在多边形内判定
        for k in range(3):
            x1, y1 = p[k]
            x2, y2 = p[(k + 1) % 3]
            cond = ((y1 > Y) != (y2 > Y)) & (X < (x2 - x1) * (Y - y1) / (y2 - y1) + x1)
            m ^= cond
        code |= (m.astype(np.int16) << i)
    return polys, X, Y, code


def cells(code, X, Y):
    out = []
    for c in np.unique(code):
        if c == 0:
            continue
        m = code == c
        lab, n = ndimage.label(m)
        if n == 0:
            continue
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        k = int(np.argmax(sizes)) + 1
        area = sizes[k - 1]
        if area < 40:            # 极小碎片忽略
            continue
        yy, xx = np.where(lab == k)
        out.append((int(c), area, X[yy, xx].mean(), Y[yy, xx].mean(),
                    X[yy, xx].min(), X[yy, xx].max(), Y[yy, xx].min(), Y[yy, xx].max()))
    return out


if __name__ == "__main__":
    for (l, w, d) in [(1.06, 0.255, 0.155), (1.0, 0.30, 0.18), (1.0, 0.22, 0.12)]:
        polys, X, Y, code = raster(L=l, W=w, D=d)
        cs = cells(code, X, Y)
        masks = sorted({c[0] for c in cs})
        print(f"L={l} W={w} D={d}: cells={len(cs)}, distinct masks={len(masks)}, "
              f"masks={[bin(m).count('1') for m in masks]}")
