/* 渐变三元图内核（三变量归一化 + 点大小 + 点颜色渐变）
 *
 * 输入：5 列 —— id、X、Y、Z、size
 *   每行一个物质，X/Y/Z 三个分量归一化到 100% 后落进等边三角形；
 *   点的大小由 size 列决定，点的颜色按 (X+Y+Z) 总和高低渐变。
 *
 * 顶点与轴分配（与原卡片一致）
 * ----------------------------
 *   顶 点 = Y 100
 *   左下  = X 100
 *   右下  = Z 100
 *   左边缘标 X（左下 100 → 顶 0）
 *   右边缘标 Y（顶 100 → 右下 0）
 *   底 边标 Z（左 0 → 右 100）
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const CMAPS = {
    piyg: ['#c51b7d', '#e9a3c9', '#f7f7f7', '#a1d99b', '#31a354'],
    viridis: ['#440154', '#3b528b', '#21918c', '#5ec962', '#fde725'],
    plasma: ['#0d0887', '#7e03a8', '#cc4778', '#f89441', '#f0f921'],
    coolwarm: ['#3b4cc0', '#8db0fe', '#dddddd', '#f6a582', '#b40426'],
  };
  const CMAP_NAMES = { piyg: '粉→白→绿（原卡片）', viridis: 'Viridis', plasma: 'Plasma', coolwarm: 'Coolwarm' };

  const DEFAULT_STYLE = {
    width: 620, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    side: 400,                 /* 三角形边长；0 = 自动 */
    labelColor: '#555555', labelSize: 10, axisTitleSize: 12,
    axNameX: 'X', axNameY: 'Y', axNameZ: 'Z',
    gridOn: true, gridStep: 10, gridColor: '#e2e5ea',
    cmap: 'piyg', alpha: 0.95,
    ptMin: 2.2, ptMax: 10, ptScale: 1,
    sizeLegend: true, sizeTicks: [4, 5, 6, 7, 8], legendSize: 10,
    cbar: false, cbarTitle: 'sum', cbarLen: 110, cbarSize: 9,
    border: '#333333',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate
      ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    const n = parseFloat(s);
    return isFinite(n) ? n : null;
  }
  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function cmapAt(stops, t) {
    const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    const f = x - i;
    const c1 = hex2rgb(stops[i]), c2 = hex2rgb(stops[i + 1]);
    return 'rgb(' + Math.round(c1[0] + (c2[0] - c1[0]) * f) + ','
      + Math.round(c1[1] + (c2[1] - c1[1]) * f) + ','
      + Math.round(c1[2] + (c2[2] - c1[2]) * f) + ')';
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    const h = body[0] || [];
    const hasHead = num(h[1]) == null && body.length > 1;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const pts = [];
    body.forEach((r) => {
      if (!r) return;
      const x = num(r[1]), y = num(r[2]), z = num(r[3]);
      if (x == null || y == null || z == null) return;
      const sum = x + y + z;
      if (!(sum > 0)) return;
      const sz = num(r[4]);
      pts.push({
        name: r[0] == null ? '' : String(r[0]),
        x: x, y: y, z: z, sum: sum,
        size: sz == null ? null : sz,
        xn: x / sum, yn: y / sum, zn: z / sum,
      });
    });
    if (!pts.length) throw new Error('第 2–4 列里没有可归一化的三元数值');

    const sums = pts.map((p) => p.sum);
    const sizes = pts.map((p) => (p.size == null ? 0 : p.size));
    const hasSize = pts.some((p) => p.size != null);
    return {
      pts: pts, n: pts.length,
      sumMin: Math.min.apply(null, sums), sumMax: Math.max.apply(null, sums),
      sizeMin: hasSize ? Math.min.apply(null, sizes) : 0,
      sizeMax: hasSize ? Math.max.apply(null, sizes) : 1,
      hasSize: hasSize,
      names: head ? [String(head[1] || 'X'), String(head[2] || 'Y'), String(head[3] || 'Z')] : ['XX', 'YY', 'ZZ'],
    };
  }

  function autoTicks(lo, hi) {
    if (!(hi > lo)) return [lo];
    const w = (hi - lo) / 4;
    const dec = w >= 10 ? 0 : w >= 1 ? 0 : 1;
    const out = [];
    for (let i = 0; i < 5; i++) out.push(+(lo + w * i).toFixed(dec));
    return out;
  }

  /* ---------------- 出图 ---------------- */
  function render(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = +st.width || 620, H = +st.height || 560;
    const font = st.font, lc = st.labelColor;
    const side = Math.min(+st.side || 400, Math.min(W - 170, (H - 120) / 0.866));
    const hgt = side * Math.sqrt(3) / 2;

    const left0 = 74;
    const cx = left0 + side / 2;
    const top = (H - hgt) / 2 - 8;
    const Tv = [cx, top];
    const Lv = [cx - side / 2, top + hgt];
    const Rv = [cx + side / 2, top + hgt];

    /* 归一化坐标 → 像素（X 在左下、Y 在顶、Z 在右下） */
    const P = (p) => [
      p.xn * Lv[0] + p.yn * Tv[0] + p.zn * Rv[0],
      p.xn * Lv[1] + p.yn * Tv[1] + p.zn * Rv[1],
    ];
    /* 三元比例 → 像素（供网格用） */
    const at = (xn, yn, zn) => [xn * Lv[0] + yn * Tv[0] + zn * Rv[0], xn * Lv[1] + yn * Tv[1] + zn * Rv[1]];

    const stops = CMAPS[st.cmap] || CMAPS.piyg;
    const span = (d.sumMax - d.sumMin) || 1;
    const rOf = (p) => {
      const base = d.hasSize && p.size != null && d.sizeMax > d.sizeMin
        ? (+st.ptMin || 2.2) + ((p.size - d.sizeMin) / (d.sizeMax - d.sizeMin)) * ((+st.ptMax || 10) - (+st.ptMin || 2.2))
        : (+st.ptMin || 2.2) + 3;
      return base * (+st.ptScale || 1);
    };

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<defs>');
    out.push('<linearGradient id="tg-cbar" x1="0" y1="1" x2="0" y2="0">'
      + stops.map((c, i) => '<stop offset="' + (i / (stops.length - 1)).toFixed(3)
        + '" stop-color="' + c + '"/>').join('') + '</linearGradient>');
    out.push('</defs>');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格（三组等值线） */
    if (st.gridOn) {
      const stepN = Math.max(1, +st.gridStep || 10) / 100;
      for (let v = stepN; v < 1 - 1e-9; v += stepN) {
        const s = +v.toFixed(4);
        const gc = ' stroke="' + esc(st.gridColor) + '" stroke-width="1"';
        /* X = s：连接 (s,0,1-s) 与 (s,1-s,0) */
        const a1 = at(s, 0, 1 - s), b1 = at(s, 1 - s, 0);
        out.push('<line x1="' + a1[0].toFixed(1) + '" y1="' + a1[1].toFixed(1) + '" x2="'
          + b1[0].toFixed(1) + '" y2="' + b1[1].toFixed(1) + '"' + gc + '/>');
        /* Y = s：连接 (0,s,1-s) 与 (1-s,s,0) */
        const a2 = at(0, s, 1 - s), b2 = at(1 - s, s, 0);
        out.push('<line x1="' + a2[0].toFixed(1) + '" y1="' + a2[1].toFixed(1) + '" x2="'
          + b2[0].toFixed(1) + '" y2="' + b2[1].toFixed(1) + '"' + gc + '/>');
        /* Z = s：连接 (0,1-s,s) 与 (1-s,0,s) */
        const a3 = at(0, 1 - s, s), b3 = at(1 - s, 0, s);
        out.push('<line x1="' + a3[0].toFixed(1) + '" y1="' + a3[1].toFixed(1) + '" x2="'
          + b3[0].toFixed(1) + '" y2="' + b3[1].toFixed(1) + '"' + gc + '/>');
      }
    }

    /* 三角形边框 */
    out.push('<path d="M' + Tv[0].toFixed(1) + ' ' + Tv[1].toFixed(1) + ' L' + Lv[0].toFixed(1) + ' '
      + Lv[1].toFixed(1) + ' L' + Rv[0].toFixed(1) + ' ' + Rv[1].toFixed(1) + ' Z" fill="none" stroke="'
      + esc(st.border) + '" stroke-width="1.3"/>');

    /* 三边刻度 + 轴名 */
    const ls = +st.labelSize || 10, asz = +st.axisTitleSize || 12;
    const stepN = Math.max(1, +st.gridStep || 10);
    for (let v = 0; v <= 100; v += stepN) {
      const t = v / 100;
      /* 左边缘：X（左下 = 100，顶 = 0） */
      const lp = at(1 - t, t, 0);
      out.push(T(lp[0] - 12, lp[1] + 3, String(100 - v), {
        size: ls, fill: lc, anchor: 'end', font: font, rotate: -60,
      }));
      /* 右边缘：Y（顶 = 100，右下 = 0） */
      const rp = at(0, 1 - t, t);
      out.push(T(rp[0] + 12, rp[1] + 3, String(100 - v), {
        size: ls, fill: lc, anchor: 'start', font: font, rotate: 60,
      }));
      /* 底边：Z，左 0 → 右 100 */
      const bp = at(1 - t, 0, t);
      out.push(T(bp[0], bp[1] + 16, String(v), {
        size: ls, fill: lc, anchor: 'middle', font: font, rotate: -55,
      }));
    }
    /* 轴名：X 沿左边缘外侧、Y 沿右边缘外侧、Z 在底边下方 */
    const midL = at(0.5, 0.5, 0), midR = at(0, 0.5, 0.5), midB = at(0.5, 0, 0.5);
    out.push(T(midL[0] - 42, midL[1], st.axNameX, { size: asz, fill: lc, anchor: 'middle', font: font, rotate: -60 }));
    out.push(T(midR[0] + 44, midR[1], st.axNameY, { size: asz, fill: lc, anchor: 'middle', font: font, rotate: 60 }));
    out.push(T(midB[0], midB[1] + 42, st.axNameZ, { size: asz, fill: lc, anchor: 'middle', font: font }));

    /* 散点：小点先画，大点在上 */
    const pts = d.pts.slice().sort((a, b) => rOf(a) - rOf(b));
    pts.forEach((p) => {
      const xy = P(p);
      const col = cmapAt(stops, (p.sum - d.sumMin) / span);
      out.push('<circle cx="' + xy[0].toFixed(1) + '" cy="' + xy[1].toFixed(1) + '" r="'
        + rOf(p).toFixed(1) + '" fill="' + col + '" fill-opacity="' + (+st.alpha || 0.95)
        + '" stroke="rgba(0,0,0,0.18)" stroke-width="0.5"/>');
    });

    /* size 图例（中右） */
    let gy = top + 12;
    const gx = Rv[0] + 66;
    if (st.sizeLegend && d.hasSize) {
      out.push(T(gx, gy, 'size', { size: ls + 1, fill: '#22262f', font: font, weight: '600' }));
      gy += 20;
      /* 档位：未指定时按真实 size 范围自动均分 5 档 */
      const ticks = (st.sizeTicks && st.sizeTicks.length) ? st.sizeTicks
        : autoTicks(d.sizeMin, d.sizeMax);
      ticks.forEach((sv) => {
        const rr = (d.sizeMax > d.sizeMin)
          ? (+st.ptMin || 2.2) + ((sv - d.sizeMin) / (d.sizeMax - d.sizeMin)) * ((+st.ptMax || 10) - (+st.ptMin || 2.2))
          : 4;
        out.push('<circle cx="' + (gx + 8) + '" cy="' + (gy - 3) + '" r="' + Math.max(1.4, rr).toFixed(1)
          + '" fill="#22262f"/>');
        out.push(T(gx + 24, gy, String(sv), { size: ls, fill: lc, font: font }));
        gy += Math.max(16, rr * 2 + 8);
      });
    }

    /* 色标条（可选，最右） */
    if (st.cbar) {
      const cbX = W - 34, cbW = 12, cbH = +st.cbarLen || 110;
      const cby = top + 10;
      out.push('<rect x="' + cbX + '" y="' + cby + '" width="' + cbW + '" height="' + cbH
        + '" fill="url(#tg-cbar)" stroke="#d7dce6" stroke-width="0.6"/>');
      out.push(T(cbX + cbW / 2, cby - 6, st.cbarTitle || 'sum', {
        size: ls + 0.5, fill: '#3a4252', anchor: 'middle', font: font,
      }));
      out.push(T(cbX + cbW / 2, cby + cbH + 12, String(+d.sumMax.toFixed(1)), {
        size: +st.cbarSize || 9, fill: lc, anchor: 'middle', font: font,
      }));
      out.push(T(cbX + cbW / 2, cby + 10, String(+d.sumMin.toFixed(1)), {
        size: +st.cbarSize || 9, fill: lc, anchor: 'middle', font: font,
      }));
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 14, fill: st.titleColor || '#1c2230',
        anchor: 'middle', font: font, weight: st.titleBold ? '700' : '400',
      }));
    }

    out.push('</svg>');
    return out.join('\n');
  }

  function toCsv(d) {
    let s = 'name,X,Y,Z,size,xn,yn,zn,sum\n';
    d.pts.forEach((p) => {
      s += [p.name, p.x, p.y, p.z, p.size == null ? '' : p.size,
        +p.xn.toFixed(4), +p.yn.toFixed(4), +p.zn.toFixed(4), +p.sum.toFixed(4)].join(',') + '\n';
    });
    return s;
  }

  root.TERN = {
    DEFAULT_STYLE: DEFAULT_STYLE, CMAPS: CMAPS, CMAP_NAMES: CMAP_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : global);
