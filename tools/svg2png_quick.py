# -*- coding: utf-8 -*-
"""极简 SVG -> PNG 光栅化（只覆盖这些工具卡用到的子集 rect/line/path/circle/text），离线目视校验用。"""
import os
import re
import math, sys
from PIL import Image, ImageDraw, ImageFont

FONT = 'C:/Windows/Fonts/arial.ttf'
FONT_CJK = 'C:/Windows/Fonts/msyh.ttc'   # 含中文的标签用微软雅黑，否则 Arial 画出来全是方框
FONT_BOLD = 'C:/Windows/Fonts/arialbd.ttf'
FONT_CJK_BOLD = 'C:/Windows/Fonts/msyhbd.ttc'


def parse_dims(svg):
    W = int(round(float(re.search(r'\bwidth="([\d.]+)"', svg).group(1))))
    H = int(round(float(re.search(r'\bheight="([\d.]+)"', svg).group(1))))
    return W, H


def _arc_points(p0, rx, ry, large, sweep, p1, steps=400):
    """SVG 端点参数化 → 折线点（只支持 rx==ry 的圆弧，够用了）"""
    import math
    x0, y0 = p0
    x1, y1 = p1
    if rx <= 0 or ry <= 0:
        return [p1]
    dx2 = (x0 - x1) / 2.0
    dy2 = (y0 - y1) / 2.0
    # 旋转忽略（本项目 rot=0）
    lam = (dx2 * dx2) / (rx * rx) + (dy2 * dy2) / (ry * ry)
    if lam > 1:
        rx *= math.sqrt(lam); ry *= math.sqrt(lam)
    sign = -1 if large == sweep else 1
    num = rx * rx * ry * ry - rx * rx * dy2 * dy2 - ry * ry * dx2 * dx2
    den = rx * rx * dy2 * dy2 + ry * ry * dx2 * dx2
    co = sign * math.sqrt(max(0.0, num / den)) if den else 0
    cxp = co * rx * dy2 / ry
    cyp = -co * ry * dx2 / rx
    cx = cxp + (x0 + x1) / 2.0
    cy = cyp + (y0 + y1) / 2.0
    a0 = math.atan2((y0 - cy) / ry, (x0 - cx) / rx)
    a1 = math.atan2((y1 - cy) / ry, (x1 - cx) / rx)
    da = a1 - a0
    if sweep and da < 0:
        da += 2 * math.pi
    if not sweep and da > 0:
        da -= 2 * math.pi
    pts = []
    for i in range(1, steps + 1):
        a = a0 + da * i / steps
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def parse_path(d):
    """返回 [[(x,y),...], ...]；支持 M/L/Z/A（A 摊成折线）。"""
    import re as _re
    subs, cur = [], None
    toks = _re.findall(r'[MLAZmlaz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', d)
    i = 0
    last = (0.0, 0.0)
    start = (0.0, 0.0)

    def push(p):
        if cur is not None:
            cur.append(p)

    while i < len(toks):
        t = toks[i]
        if t in 'Mm':
            v = [float(toks[i + 1]), float(toks[i + 2])]
            i += 3
            start = (v[0], v[1])
            last = start
            cur = [start]
            subs.append(cur)
            continue
        if t in 'Ll':
            v = (float(toks[i + 1]), float(toks[i + 2]))
            i += 3
            push(v); last = v
            continue
        if t in 'Zz':
            push(start); last = start
            cur = None
            i += 1
            continue
        if t in 'Aa':
            rx, ry = float(toks[i + 1]), float(toks[i + 2])
            large, sweep = int(float(toks[i + 4])), int(float(toks[i + 5]))
            v = (float(toks[i + 6]), float(toks[i + 7]))
            i += 8
            for q in _arc_points(last, rx, ry, large, sweep, v):
                push(q)
            last = v
            continue
        i += 1
    return [s for s in subs if len(s) > 1]


def color(v, dflt=(0, 0, 0)):
    if not v or v == 'none':
        return None
    if v.startswith('#'):
        v = v[1:]
        if len(v) == 3:
            v = ''.join(c * 2 for c in v)
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    return dflt


def render(svg_path, png_path, scale=2):
    svg = open(svg_path, encoding='utf-8').read()
    W, H = parse_dims(svg)
    im = Image.new('RGB', (W, H), 'white')

    def blend_poly(pts, col, alpha):
        if len(pts) < 3:
            return
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).polygon(pts, fill=col + (int(255 * alpha),))
        im.paste(layer, (0, 0), layer)

    def blend_line(pts, col, alpha, wdt):
        if len(pts) < 2:
            return
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).line(pts, fill=col + (int(255 * alpha),), width=max(1, int(round(wdt))), joint='curve')
        im.paste(layer, (0, 0), layer)

    def thick_poly(pts, w):
        """把一条折线按法线外扩成带宽度的多边形（圆滑、两端平口）"""
        import math as _m
        if len(pts) < 2:
            return None
        half = w / 2.0
        normals = []
        n = len(pts)
        for i in range(n):
            if i == 0:
                dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
            elif i == n - 1:
                dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
            else:
                dx1, dy1 = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
                dx2, dy2 = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
                l1 = _m.hypot(dx1, dy1) or 1.0
                l2 = _m.hypot(dx2, dy2) or 1.0
                dx, dy = dx1 / l1 + dx2 / l2, dy1 / l1 + dy2 / l2
            L = _m.hypot(dx, dy) or 1.0
            normals.append((-dy / L, dx / L))
        outer = [(p[0] + nn[0] * half, p[1] + nn[1] * half) for p, nn in zip(pts, normals)]
        inner = [(p[0] - nn[0] * half, p[1] - nn[1] * half) for p, nn in zip(pts, normals)]
        return outer + inner[::-1]

    grads = {}
    gdir = {}
    for gm in re.finditer(r'<linearGradient\b([^>]*)>(.*?)</linearGradient>', svg, re.S):
        ga = dict(re.findall(r'([\w:-]+)="([^"]*)"', gm.group(1)))
        stops = [(float(sm.group(1)), sm.group(2)) for sm in
                 re.finditer(r'<stop\b[^>]*offset="([\d.]+)"[^>]*stop-color="(#[0-9A-Fa-f]{3,6})"', gm.group(2))]
        if len(stops) >= 2:
            gid = ga.get('id', '')
            grads[gid] = stops
            try:
                dxg = abs(float(ga.get('x2', '1')) - float(ga.get('x1', '0')))
                dyg = abs(float(ga.get('y2', '0')) - float(ga.get('y1', '0')))
                gdir[gid] = 'h' if dxg >= dyg else 'v'
            except ValueError:
                gdir[gid] = 'v'

    def grad_color(stops, t):
        lo, hi = stops[0], stops[-1]
        for k in range(len(stops) - 1):
            if stops[k][0] <= t <= stops[k + 1][0]:
                lo, hi = stops[k], stops[k + 1]
                break
        span = (hi[0] - lo[0]) or 1
        f = (t - lo[0]) / span
        c1, c2 = color(lo[1]), color(hi[1])
        return tuple(int(round(c1[j] + (c2[j] - c1[j]) * f)) for j in range(3))

    def grad_fill_poly(pts, stops, horiz=True):
        """按多边形裁剪的线性渐变（原来只支持 rect，path 一律画成黑色）"""
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1 = int(min(xs)), int(max(xs)) + 1
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        w = max(1, x1 - x0)
        h = max(1, y1 - y0)
        mask = Image.new('L', (W, H), 0)
        ImageDraw.Draw(mask).polygon([(p[0], p[1]) for p in pts], fill=255)
        crop = mask.crop((x0, y0, x1, y1))
        strip = Image.new('RGB', (w, 1), (255, 255, 255))
        for i in range(w):
            strip.putpixel((i, 0), grad_color(stops, i / max(1, w - 1)))
        grad = strip.resize((w, h), Image.NEAREST) if horiz else \
            strip.transpose(Image.ROTATE_90).resize((w, h), Image.NEAREST)
        im.paste(grad, (x0, y0), crop)

    def grad_fill(rect, stops):
        x, y, w, h = rect
        n = max(8, int(h))
        for i in range(n):
            t = i / (n - 1.0)
            lo = stops[0]
            hi = stops[-1]
            for k in range(len(stops) - 1):
                if stops[k][0] <= t <= stops[k + 1][0]:
                    lo, hi = stops[k], stops[k + 1]
                    break
            span = (hi[0] - lo[0]) or 1
            f = (t - lo[0]) / span
            c1, c2 = color(lo[1]), color(hi[1])
            col = tuple(int(round(c1[j] + (c2[j] - c1[j]) * f)) for j in range(3))
            yy = y + h * i / n
            layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(layer).line([x, yy, x + w, yy], fill=col + (255,),
                                       width=max(1, int(h / n) + 1))
            im.paste(layer, (0, 0), layer)

    ev_re = re.compile(r'<(text|rect|line|circle|path)\b([^>]*?)(/?)>', re.S)
    pos = 0
    while True:
        m = ev_re.search(svg, pos)
        if not m:
            break
        tag = m.group(1)
        A = dict(re.findall(r'([\w:-]+)="([^"]*)"', m.group(2)))
        if tag == 'text':
            end = svg.index('</text>', m.end())
            txt = re.sub(r'<[^>]+>', '', svg[m.end():end])
            pos = end + 7
            if not txt.strip():
                continue
            x, y = float(A['x']), float(A['y'])
            fs = float(A.get('font-size', 10))
            col = color(A.get('fill')) or (0, 0, 0)
            anchor = A.get('text-anchor', 'start')
            boldtxt = str(A.get('font-weight', '')).isdigit() and int(A.get('font-weight')) >= 600 \
                or A.get('font-weight') in ('bold', 'bolder')
            cjk = any(ord(ch) > 0x2000 for ch in txt)
            fpath = (FONT_CJK_BOLD if boldtxt else FONT_CJK) if cjk else (FONT_BOLD if boldtxt else FONT)
            if not os.path.exists(fpath):
                fpath = FONT_CJK if cjk else FONT
            try:
                font = ImageFont.truetype(fpath, max(1, int(round(fs))))
            except Exception:
                font = ImageFont.truetype(FONT, max(1, int(round(fs))))
            bb = ImageDraw.Draw(im).textbbox((0, 0), txt, font=font)
            tw = bb[2] - bb[0]
            th = bb[3] - bb[1]
            mm = re.search(r'rotate\(([-\d.]+)\s+([\d.]+)\s+([\d.]+)\)', A.get('transform', ''))
            if mm:
                ang = float(mm.group(1))
            else:
                ang = 0.0
            # 画在一个足够大的方框里，锚点（start/middle/end 各自的点 + 基线）作为旋转中心，
            # 转完再把锚点对到 (x,y)。之前按“中心贴图 + 手算偏移”算错了旋转方向，
            # 值和外圈名会朝相反方向各偏十几像素，叠成一团。
            if ang:
                L = int(math.ceil(max(tw, fs * 1.4) * 2.2)) + 24
            else:
                L = int(math.ceil(tw)) + 24
            Hh = max(int(math.ceil(fs * 1.9)) + 16, L if ang else 0)
            Wd = L if ang else int(math.ceil(tw)) + 24
            tmp = Image.new('RGBA', (Wd, Hh), (0, 0, 0, 0))
            tx = (Wd - tw) / 2 if ang else 10
            ty = Hh / 2 - th / 2 - bb[1]
            _sw = float(A.get('stroke-width', 0) or 0)
            _sc = color(A.get('stroke'))
            if _sw > 0 and _sc:
                ImageDraw.Draw(tmp).text((tx, ty), txt, font=font, fill=col + (255,),
                                         stroke_width=max(1, int(round(_sw / 2.0))),
                                         stroke_fill=_sc + (255,))
            else:
                ImageDraw.Draw(tmp).text((tx, ty), txt, font=font, fill=col + (255,))
            shift = 0 if anchor == 'start' else (tw / 2 if anchor == 'middle' else tw)
            anchor_tmp = (tx + shift, Hh / 2 + fs * 0.32)
            if ang:
                tmp = tmp.rotate(-ang, resample=Image.BICUBIC, center=anchor_tmp, expand=False)
            im.paste(tmp, (int(round(x - anchor_tmp[0])), int(round(y - anchor_tmp[1]))), tmp)
            continue
        pos = m.end()
        if tag == 'rect':
            x, y, w, h = (float(A.get(k, 0)) for k in ('x', 'y', 'width', 'height'))
            uf = A.get('fill', '')
            if uf.startswith('url('):
                gid = uf[5:-1].replace('#', '')
                if gid in grads:
                    grad_fill((x, y, w, h), grads[gid])
                    continue
            fill = color(A.get('fill'))
            if fill:
                blend_poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill, float(A.get('fill-opacity', 1)))
            sc = color(A.get('stroke'))
            if sc:
                blend_line([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], sc, 1,
                           float(A.get('stroke-width', 1)))
        elif tag == 'line':
            sc = color(A.get('stroke'))
            if sc:
                blend_line([(float(A['x1']), float(A['y1'])), (float(A['x2']), float(A['y2']))],
                           sc, float(A.get('stroke-opacity', 1)), float(A.get('stroke-width', 1)))
        elif tag == 'circle':
            cx, cy, r = float(A['cx']), float(A['cy']), float(A['r'])
            fc = color(A.get('fill'))
            if fc:
                layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], fill=fc + (255,))
                im.paste(layer, (0, 0), layer)
            sc2 = color(A.get('stroke'))
            sw2 = float(A.get('stroke-width', 1) or 0)
            if sc2 and sw2 > 0:
                # 先填后描：反过来的话白填充会把描边盖掉（散点的彩色圈全丢）
                ring = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                ImageDraw.Draw(ring).ellipse([cx - r, cy - r, cx + r, cy + r],
                                             outline=sc2 + (255,),
                                             width=max(1, int(round(sw2))))
                im.paste(ring, (0, 0), ring)
            continue
            if fc:
                layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], fill=fc + (255,))
                im.paste(layer, (0, 0), layer)
        else:
            fc = color(A.get('fill'))
            fa = float(A.get('fill-opacity', 1))
            sc = color(A.get('stroke'))
            sa = float(A.get('stroke-opacity', 1))
            sw = float(A.get('stroke-width', 1))
            uf = A.get('fill', '')
            gid = uf[5:-1].replace('#', '') if uf.startswith('url(') else ''
            for pts in parse_path(A.get('d', '')):
                if gid and gid in grads and len(pts) >= 3:
                    grad_fill_poly(pts, grads[gid], gdir.get(gid, 'v') == 'h')
                elif fc:
                    blend_poly(pts, fc, fa)
                if sc and sw > 0:
                    # 粗描边改成“沿法线外扩的填充多边形”，否则 PIL 的折线会在内圈留下锯齿缺口
                    if sw >= 4 and len(pts) >= 2:
                        poly = thick_poly(pts, sw)
                        if poly:
                            blend_poly(poly, sc, sa)
                        # 圆头：两端各补一个半径 = 线宽/2 的实心圆（之前一律平头，弧的端帽看着像被切掉）
                        if A.get('stroke-linecap') == 'round':
                            for q in (pts[0], pts[-1]):
                                layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                                ImageDraw.Draw(layer).ellipse([q[0] - sw / 2, q[1] - sw / 2,
                                                               q[0] + sw / 2, q[1] + sw / 2],
                                                              fill=sc + (int(255 * sa),))
                                im.paste(layer, (0, 0), layer)
                    else:
                        blend_line(pts, sc, sa, sw)
    if scale != 1:
        im = im.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
    im.save(png_path)
    print('saved', png_path, im.size)


if __name__ == '__main__':
    render(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 2)
