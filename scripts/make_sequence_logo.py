# -*- coding: utf-8 -*-
"""
序列标识图（sequence logo）· 出版级出图
数据：由 PWM 采样的 14 nt motif（G6/T7 主导），可复现
输出：PNG / PDF / SVG / TIFF + 一份内联 SVG 片段
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties
from matplotlib.patches import PathPatch
from matplotlib.transforms import Affine2D

OUT = r"D:/kunai"
FP = FontProperties(family="Arial", weight="bold")
COLOR = {"A": "#109648", "C": "#255C99", "G": "#F7B32B", "T": "#D62828", "U": "#D62828"}

PWM = [
    dict(A=.45, C=.20, G=.20, T=.15), dict(A=.30, C=.30, G=.25, T=.15),
    dict(A=.55, C=.10, G=.30, T=.05), dict(A=.35, C=.20, G=.15, T=.30),
    dict(A=.25, C=.15, G=.50, T=.10), dict(A=.05, C=.03, G=.87, T=.05),
    dict(A=.03, C=.04, G=.03, T=.90), dict(A=.70, C=.05, G=.20, T=.05),
    dict(A=.55, C=.05, G=.35, T=.05), dict(A=.25, C=.10, G=.60, T=.05),
    dict(A=.05, C=.10, G=.30, T=.55), dict(A=.15, C=.40, G=.30, T=.15),
    dict(A=.30, C=.20, G=.30, T=.20), dict(A=.30, C=.20, G=.30, T=.20),
]
L = len(PWM)
N = 60
rng = np.random.default_rng(20261124)


def sample(pwm, n, rng):
    seqs = []
    for _ in range(n):
        s = ""
        for col in pwm:
            letters = list(col.keys())
            p = np.array([col[k] for k in letters], float)
            p = p / p.sum()
            s += letters[int(rng.choice(len(letters), p=p))]
        seqs.append(s)
    return seqs


def info_content(seqs, alphabet="ACGT", correct=True):
    """每个位置的信息量（bits），含 Schneider 小样本校正"""
    K = len(alphabet)
    rows = []
    for i in range(len(seqs[0])):
        cnt = {a: 0 for a in alphabet}
        n = 0
        for s in seqs:
            ch = s[i]
            if ch in cnt:
                cnt[ch] += 1
                n += 1
        if n == 0:
            rows.append((0.0, {}))
            continue
        freq = {a: cnt[a] / n for a in alphabet if cnt[a] > 0}
        H = -sum(p * np.log2(p) for p in freq.values())
        corr = (K - 1) / (2 * np.log(2) * n) if correct else 0.0
        rows.append((max(0.0, np.log2(K) - H - corr), freq))
    return rows


seqs = sample(PWM, N, rng)
rows = info_content(seqs)
max_bits = max(r[0] for r in rows)
print("n=%d  L=%d  max_bits=%.3f" % (len(seqs), L, max_bits))
print("bits: " + ", ".join("%.2f" % r[0] for r in rows))

# ---------------- matplotlib 出版图 ----------------
y_top = max(0.5, np.ceil(max_bits * 1.03 * 2) / 2)
fig, ax = plt.subplots(figsize=(7.0, 4.0))
SLOT_W = 0.92

for i, (bits, freq) in enumerate(rows):
    if bits <= 0:
        continue
    letters = sorted(freq.items(), key=lambda kv: kv[1], reverse=True)
    top = bits
    for ch, p in letters:
        h = p * bits
        if h < 1e-4:
            continue
        tp = TextPath((0, 0), ch, size=1.0, prop=FP)
        ext = tp.get_extents()
        sx = SLOT_W / ext.width
        sy = h / ext.height
        x0 = i + 0.5 - SLOT_W / 2
        tr = (Affine2D().translate(-ext.x0, -ext.y0).scale(sx, sy).translate(x0, top - h))
        ax.add_patch(PathPatch(tr.transform_path(tp), facecolor=COLOR.get(ch, "#888888"),
                               edgecolor="none", linewidth=0, antialiased=True))
        top -= h

ax.set_xlim(-0.5, L - 0.5)
ax.set_ylim(0, y_top)
ax.set_xticks(range(L))
ax.set_xticklabels([str(i + 1) for i in range(L)], fontsize=6.5, color="#4a4a4a")
ax.set_yticks(np.arange(0, y_top + 1e-9, 0.5 if y_top <= 2.5 else 1.0))
ax.set_yticklabels(["%.1f" % v for v in np.arange(0, y_top + 1e-9, 0.5 if y_top <= 2.5 else 1.0)],
                   fontsize=8, color="#4a4a4a")
ax.set_ylabel("Bits", fontsize=9.5, color="#2f2f2f", labelpad=6)
ax.set_xlabel("")
for side in ("top", "right"):
    ax.spines[side].set_visible(False)
for side in ("left", "bottom"):
    ax.spines[side].set_linewidth(0.8)
    ax.spines[side].set_color("#333333")
ax.tick_params(length=2.4, width=0.8, colors="#333333", pad=3)
fig.tight_layout(pad=0.6)

base = os.path.join(OUT, "序列标识图_demo_motif")
fig.savefig(base + ".png", dpi=300, facecolor="white")
fig.savefig(base + ".pdf", facecolor="white")
fig.savefig(base + ".svg", facecolor="white")
fig.savefig(base + ".tif", dpi=300, facecolor="white",
            pil_kwargs={"compression": "tiff_lzw"})
plt.close(fig)
# 去掉 alpha 通道，交稿更通用（部分期刊拒收带透明通道的图）
from PIL import Image
for ext in (".png", ".tif"):
    im = Image.open(base + ext).convert("RGB")
    if ext == ".png":
        im.save(base + ext, dpi=(300, 300))
    else:
        im.save(base + ext, dpi=(300, 300), compression="tiff_lzw")
print("saved:", base + ".png/.pdf/.svg/.tif")

# ---------------- 内联 SVG（对话内直接渲染） ----------------
W, Hpx = 680, 400
ML, MR, MT, MB = 58, 16, 14, 34
pw, ph = W - ML - MR, Hpx - MT - MB
slot = pw / L
CAP = 0.716

def Y(b):
    return MT + ph - (b / y_top) * ph

svg = ['<svg viewBox="0 0 %d %d" width="100%%" xmlns="http://www.w3.org/2000/svg" '
       'font-family="Arial, Helvetica, sans-serif">' % (W, Hpx),
       '<rect x="0" y="0" width="%d" height="%d" fill="#ffffff"/>' % (W, Hpx)]
# 坐标轴
svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333" stroke-width="1"/>'
           % (ML, MT, ML, MT + ph))
svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333" stroke-width="1"/>'
           % (ML, MT + ph, ML + pw, MT + ph))
# y 刻度
step = 0.5 if y_top <= 2.5 else 1.0
v = 0.0
while v <= y_top + 1e-9:
    y = Y(v)
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333" stroke-width="1"/>'
               % (ML - 3.5, y, ML, y))
    svg.append('<text x="%.1f" y="%.1f" text-anchor="end" font-size="9" fill="#4a4a4a">%.1f</text>'
               % (ML - 6, y + 3.2, v))
    v += step
svg.append('<text transform="translate(16,%.1f) rotate(-90)" text-anchor="middle" font-size="10" '
           'fill="#2f2f2f">Bits</text>' % (MT + ph / 2))
# 字母
for i, (bits, freq) in enumerate(rows):
    if bits <= 0:
        continue
    letters = sorted(freq.items(), key=lambda kv: kv[1], reverse=True)
    top = bits
    for ch, p in letters:
        h = p * bits
        if h < 1e-4:
            continue
        y_top_px, y_bot_px = Y(top), Y(top - h)
        h_px = y_bot_px - y_top_px
        cx = ML + slot * (i + 0.5)
        w_px = slot * 0.92
        fs = h_px / CAP
        cid = "cp%d%s" % (i, ch)
        svg.append('<clipPath id="%s"><rect x="%.2f" y="%.2f" width="%.2f" height="%.2f"/></clipPath>'
                   % (cid, cx - w_px / 2, y_top_px, w_px, h_px))
        svg.append('<text x="%.2f" y="%.2f" text-anchor="middle" font-size="%.2f" font-weight="700" '
                   'fill="%s" clip-path="url(#%s)" textLength="%.2f" lengthAdjust="spacingAndGlyphs">%s</text>'
                   % (cx, y_bot_px, fs, COLOR.get(ch, "#888"), cid, w_px, ch))
        top -= h
# x 位点编号
for i in range(L):
    svg.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="8" fill="#5a5f66">%d</text>'
               % (ML + slot * (i + 0.5), MT + ph + 15, i + 1))
svg.append('<text x="%.1f" y="%.1f" text-anchor="end" font-size="9" fill="#9aa3ad">n = %d</text>'
           % (ML + pw, Hpx - 6, len(seqs)))
svg.append('</svg>')

with open(os.path.join(OUT, "_inline_logo.svg"), "w", encoding="utf-8") as f:
    f.write("".join(svg))
print("inline svg bytes:", len("".join(svg)))
