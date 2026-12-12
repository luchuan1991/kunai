/* 跨度图（极坐标）内核 —— KDG
 *
 * 每行一片「扇叶」：从值 A 的半径长到值 B 的半径，颜色由第三个值 C 决定（viridis）。
 * 角度按分组等分：Jan 占上半圈、Feb 下半圈，组内每行再等分。
 *
 * 口径（截图量的，外径归一到 1.0）：
 *   - 60 片叶、每片约 6° 槽位、叶宽约 5°（留 1° 缝）；
 *   - 径向 r = 8.07 × 值 + 0.85（用 Jan 04/05/06 三片反解，误差 <1%）；
 *   - 底色 viridis：低 #482878 → 高 #FDE725（色标条逐档取样与 viridis 对得上）；
 *   - 网格是浅灰细线：同心圆 + 每行的角向辐条。
 */
(function (root) {
  'use strict';

  /* viridis 11 档（matplotlib 原表取样） */
  const VIRIDIS = ['#440154', '#482878', '#3E4A89', '#31688E', '#26828E', '#1F9E89',
    '#35B779', '#6DCD59', '#B4DE2C', '#DCE319', '#FDE725'];

  const DEFAULT_STYLE = {
    width: 820,
    height: 720,
    /* 角向（X 轴） */
    startDeg: 0,
    clockwise: true,
    slotRatio: 0.82,      /* 叶宽 / 槽位宽（实测约 5°/6°） */
    groupGapDeg: 0,       /* 组与组之间的额外留白 */
    showGroupLabel: true,
    groupSize: 13,
    groupColor: '#2A2F3A',
    groupR: 1.07,
    /* 径向（Y 轴） */
    holeR: 0.04,          /* 内圈半径 / 外径（截图中心有一圈空） */
    expand: 0.1,          /* 径向两端各留多少余量（相对数据跨度）：截图实测约 10% */
    axisMin: null,        /* 空 = 自动（最小起点 − expand×跨度） */
    axisMax: null,        /* 空 = 自动（最大终点 + expand×跨度，向上取整齐值） */
    axisStep: null,
    showTick: true,
    tickSize: 10,
    tickColor: '#6E7480',
    tickRotate: false,
    grid: true,
    gridColor: '#DDE1E8',
    gridWidth: 0.8,
    spoke: true,
    frame: true,
    /* 颜色 */
    scale: 'viridis',
    cMin: null,           /* 空 = 按着色值的最小值 */
    cMax: null,
    /* 图例（色标条） */
    legend: true,
    legendW: 14,
    legendH: 0.56,        /* 占画布高的比例 */
    legendSize: 11,
    legendTicks: 3,
    /* 标题 */
    titleText: '',
    titleSize: 15,
    titleColor: '#2A2F3A',
    subText: '',
    subSize: 11,
    /* 其它 */
    plotScale: 1,
  };

  const isNum = (v) => {
    if (v == null || v === '') return false;
    if (typeof v === 'number') return isFinite(v);
    const s = String(v).trim().replace(/,/g, '');
    return s !== '' && isFinite(+s);
  };
  const num = (v) => (typeof v === 'number' ? v : +String(v).trim().replace(/,/g, ''));
  const n2 = (v) => { const r = Math.round(v * 100) / 100; return Object.is(r, -0) ? 0 : r; };
  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  function hex2rgb(h) {
    const c = h.replace('#', '');
    return [parseInt(c.substr(0, 2), 16), parseInt(c.substr(2, 2), 16), parseInt(c.substr(4, 2), 16)];
  }
  /* viridis 取样：t∈[0,1] → #RRGGBB */
  function viridis(t) {
    const x = Math.max(0, Math.min(1, t)) * (VIRIDIS.length - 1);
    const i = Math.min(VIRIDIS.length - 2, Math.floor(x));
    const f = x - i;
    const a = hex2rgb(VIRIDIS[i]), b = hex2rgb(VIRIDIS[i + 1]);
    return '#' + [0, 1, 2].map((k) => {
      const v = Math.round(a[k] + (b[k] - a[k]) * f);
      return ('0' + v.toString(16)).slice(-2);
    }).join('').toUpperCase();
  }

  function fmtNum(v, step) {
    let d = 0;
    if (step && step < 1) {
      const s0 = String(Math.round(step * 1e6) / 1e6);
      d = s0.indexOf('.') >= 0 ? s0.split('.')[1].length : 0;
    }
    let s = (+v).toFixed(d);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    const neg = s.charAt(0) === '-';
    if (neg) s = s.slice(1);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + p.join('.');
  }

  function niceStep(max, cap) {
    const mx = Math.max(+max || 1, 1e-9);
    const rat = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (const c of [cap || 6, 4]) {
      const mag = Math.pow(10, Math.floor(Math.log10(mx / c)));
      for (let i = 0; i < rat.length; i++) {
        const stp = rat[i] * mag;
        if (Math.ceil(mx / stp - 1e-9) + 1 <= c) return Math.round(stp * 1e6) / 1e6;
      }
    }
    return Math.round((mx / 4) * 1e6) / 1e6;
  }

  /* ---------------- 解析 ----------------
   * 5 列：分组 / 标签 / 起点 / 终点 / 着色值
   * 4 列：分组 / 标签 / 起点 / 终点（用终点着色）
   * 3 列：分组 / 标签 / 值（从 0 长到该值，并用它着色）
   */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const head = rows[0] || [];
    const nCol = head.length;
    if (nCol < 3) throw new Error('至少要 3 列：分组 / 标签 / 数值');

    const hasHead = !isNum(head[2]);
    const body = hasHead ? rows.slice(1) : rows.slice();
    const groups = [];
    const gIdx = Object.create(null);
    const items = [];
    let skipped = 0, vmaxTo = 0, cMin = Infinity, cMax = -Infinity;

    body.forEach((r) => {
      if (!r || !r.length) { skipped++; return; }
      const g = String(r[0] == null ? '' : r[0]).trim();
      const lb = String(r[1] == null ? '' : r[1]).trim();
      if (!g || !lb) { skipped++; return; }
      let v0, v1, cv;
      if (nCol >= 5) {
        if (!isNum(r[2]) || !isNum(r[3])) { skipped++; return; }
        v0 = num(r[2]); v1 = num(r[3]);
        cv = isNum(r[4]) ? num(r[4]) : v1;
      } else if (nCol === 4) {
        if (!isNum(r[2]) || !isNum(r[3])) { skipped++; return; }
        v0 = num(r[2]); v1 = num(r[3]); cv = v1;
      } else {
        if (!isNum(r[2])) { skipped++; return; }
        v0 = 0; v1 = num(r[2]); cv = v1;
      }
      const lo = Math.min(v0, v1), hi = Math.max(v0, v1);
      if (gIdx[g] == null) { gIdx[g] = groups.length; groups.push({ name: g, items: [] }); }
      const it = { group: g, label: lb, from: lo, to: hi, v: cv };
      groups[gIdx[g]].items.push(it);
      items.push(it);
      if (hi > vmaxTo) vmaxTo = hi;
      if (cv < cMin) cMin = cv;
      if (cv > cMax) cMax = cv;
    });

    if (!items.length) throw new Error('没有可用的行：分组、标签、数值都要有');
    if (!isFinite(cMin)) { cMin = 0; cMax = 1; }
    return { groups, items, n: items.length, nGroup: groups.length, vmaxTo, cMin, cMax, skipped, hasHead, nCol };
  }

  /* 径向轴：两端都留余量，petals 才会落在中段、中心留出一圈空（截图如此）。
   * 实测 Jan 04/05/06 三片反解出 r = 9.87×值 − 26.4，也就是轴不是从 0 起，
   * 而是从「最小起点往下约 10% 跨度」起。 */
  function axisOf(data, st) {
    const vmin = data.items.reduce((a, b) => Math.min(a, b.from), Infinity);
    const vmax = data.items.reduce((a, b) => Math.max(a, b.to), -Infinity);
    const range = Math.max(vmax - vmin, 1e-6);
    const pad = Math.max(0, Math.min(0.5, st.expand == null ? 0.1 : +st.expand)) * range;
    const lo0 = vmin - pad, hi0 = vmax + pad;
    const step = +st.axisStep > 0 ? +st.axisStep : niceStep(hi0 - lo0, 6);
    const axisMin = +st.axisMin > 0 || st.axisMin === 0 ? +st.axisMin : lo0;
    const axisMax = +st.axisMax > 0 ? +st.axisMax : hi0;   /* 不往上凑整：凑整会在外圈多留一大截白 */
    const ticks = [];
    const k0 = Math.ceil(axisMin / step - 1e-9);
    for (let k = k0; k * step <= axisMax + 1e-9; k++) ticks.push(Math.round(k * step * 1e6) / 1e6);
    return { axisMin, axisMax, step, ticks };
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style, opt) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const o = opt || {};
    const W = Math.max(320, +st.width || 820);
    const H = Math.max(320, +st.height || 720);
    const s = Math.max(0.3, +st.plotScale || 1);
    const ax = axisOf(data, st);
    const c0 = st.cMin == null || st.cMin === '' ? data.cMin : +st.cMin;
    const c1 = st.cMax == null || st.cMax === '' ? data.cMax : +st.cMax;
    const cSpan = (c1 - c0) || 1;
    const colorOf = (v) => viridis((v - c0) / cSpan);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + n2(W) + '" height="' + n2(H)
      + '" viewBox="0 0 ' + n2(W) + ' ' + n2(H) + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect width="' + n2(W) + '" height="' + n2(H) + '" fill="#FFFFFF"/>');

    let top = 12;
    const titleText = st.titleText || o.title || '';
    if (titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.titleSize || 15) * 0.95) + '" font-size="'
        + (+st.titleSize || 15) + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="700">'
        + esc(titleText) + '</text>');
      top += (+st.titleSize || 15) * 1.6;
    }
    if (st.subText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.subSize || 11) * 0.9) + '" font-size="'
        + (+st.subSize || 11) + '" fill="#8B94A5" text-anchor="middle">' + esc(st.subText) + '</text>');
      top += (+st.subSize || 11) * 1.7;
    }

    const legW = st.legend ? (+st.legendW || 14) + (+st.legendSize || 11) * 4.4 : 0;
    const cx = (W - legW) / 2;
    const cy = top + (H - top - 8) / 2;
    const gs = (+st.groupSize || 13);
    const R = Math.max(60, Math.min((W - legW) / 2 - gs * 2.4,
      (H - top - 8) / 2 - gs * 3.0)) * s;
    const rHole = R * Math.max(0, Math.min(0.6, +st.holeR || 0));
    const rOf = (v) => rHole + ((v - ax.axisMin) / (ax.axisMax - ax.axisMin)) * (R - rHole);

    const A0 = +st.startDeg || 0;
    const dir = st.clockwise === false ? -1 : 1;
    const gSpan = 360 / data.nGroup;
    const gap = Math.max(0, +st.groupGapDeg || 0);

    const ptOf = (a, r) => {
      const th = (a * Math.PI) / 180;
      return [cx + r * Math.sin(th), cy - r * Math.cos(th)];
    };
    const wedge = (rr0, rr1, a0, a1) => {
      const A = ptOf(a0, rr1), B = ptOf(a1, rr1), C = ptOf(a1, rr0), D = ptOf(a0, rr0);
      const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
      const sweep = a1 > a0 ? 1 : 0;
      return 'M' + n2(A[0]) + ' ' + n2(A[1])
        + 'A' + n2(rr1) + ' ' + n2(rr1) + ' 0 ' + large + ' ' + sweep + ' ' + n2(B[0]) + ' ' + n2(B[1])
        + 'L' + n2(C[0]) + ' ' + n2(C[1])
        + 'A' + n2(rr0) + ' ' + n2(rr0) + ' 0 ' + large + ' ' + (1 - sweep) + ' ' + n2(D[0]) + ' ' + n2(D[1]) + 'Z';
    };

    /* 网格：同心圆 + 角向辐条 */
    if (st.grid) {
      ax.ticks.forEach((v) => {
        if (!(v > ax.axisMin)) return;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rOf(v)) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="' + (+st.gridWidth || 0.8) + '"/>');
      });
    }
    if (st.frame) {
      out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(R) + '" fill="none" stroke="'
        + st.gridColor + '" stroke-width="' + Math.max(0.8, (+st.gridWidth || 0.8)) + '"/>');
    }

    /* 每行的角向区间 */
    let cursor = A0;
    const cells = [];
    data.groups.forEach((g) => {
      const span = (gSpan - gap);
      const step = span / g.items.length;
      g.items.forEach((it, k) => {
        cells.push({ it, a: cursor + dir * (k + 0.5) * step, step, gstart: cursor });
      });
      cursor += dir * gSpan;
    });

    if (st.spoke) {
      cells.forEach((c) => {
        const a = c.a - dir * c.step / 2;
        const p0 = ptOf(a, rHole), p1 = ptOf(a, R);
        out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="' + n2(p1[1])
          + '" stroke="' + st.gridColor + '" stroke-width="' + (+st.gridWidth || 0.8) + '"/>');
      });
    }

    /* 扇叶 */
    cells.forEach((c) => {
      const w = c.step * Math.max(0.05, Math.min(1, +st.slotRatio || 0.82));
      const a0 = c.a - dir * w / 2;
      const a1 = c.a + dir * w / 2;
      const r0 = rOf(c.it.from);
      const r1 = rOf(Math.min(c.it.to, ax.axisMax));
      if (!(r1 - r0 > 0.4)) return;
      out.push('<path d="' + wedge(r0, r1, a0, a1) + '" fill="' + colorOf(c.it.v)
        + '"><title>' + esc(c.it.group) + ' · ' + esc(c.it.label) + '：' + c.it.from + '→' + c.it.to
        + '（着色 ' + c.it.v + '）</title></path>');
    });

    /* 径向刻度：沿 12 点方向、贴轴左侧，水平小字 */
    if (st.showTick) {
      ax.ticks.forEach((v) => {
        const p = ptOf(A0, rOf(v));
        const off = (+st.tickSize || 10) * 0.7;
        out.push('<text x="' + n2(p[0] - off) + '" y="' + n2(p[1] + (+st.tickSize || 10) * 0.34)
          + '" font-size="' + (+st.tickSize || 10) + '" fill="' + st.tickColor
          + '" text-anchor="end" stroke="#FFFFFF" stroke-width="2.4" paint-order="stroke">'
          + fmtNum(v, ax.step) + '</text>');
      });
    }

    /* 组名：每组起点外侧 */
    if (st.showGroupLabel) {
      data.groups.forEach((g, gi) => {
        const a = A0 + dir * gi * gSpan + dir * 2;
        const p = ptOf(a, R * (+st.groupR || 1.07));
        let rot = a;
        if (rot > 90 && rot < 270) rot -= 180;
        const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + (+st.groupSize || 13) * 0.34)
          + '" font-size="' + (+st.groupSize || 13) + '" fill="' + st.groupColor
          + '" text-anchor="middle" font-weight="600"' + tf + '>' + esc(g.name) + '</text>');
      });
    }

    /* 色标条图例（右侧竖排） */
    if (st.legend) {
      const lw = Math.max(8, +st.legendW || 14);
      const lh = (H - top - 8) * Math.max(0.15, Math.min(0.95, +st.legendH || 0.56));
      const lx = W - legW + 8;
      const ly = cy - lh / 2;
      const N = 60;
      for (let i = 0; i < N; i++) {
        const t = 1 - i / (N - 1);       /* 上高下低 */
        const yy = ly + (i * lh) / N;
        out.push('<rect x="' + n2(lx) + '" y="' + n2(yy) + '" width="' + n2(lw)
          + '" height="' + n2(lh / N + 0.6) + '" fill="' + viridis(t) + '"/>');
      }
      out.push('<rect x="' + n2(lx) + '" y="' + n2(ly) + '" width="' + n2(lw) + '" height="' + n2(lh)
        + '" fill="none" stroke="#E4E7EE" stroke-width="0.8"/>');
      const nt = Math.max(2, Math.min(6, Math.round(+st.legendTicks || 3)));
      const fs = Math.max(7, +st.legendSize || 11);
      for (let i = 0; i < nt; i++) {
        const t = i / (nt - 1);
        const val = c1 - t * (c1 - c0);
        const yy = ly + t * lh;
        out.push('<line x1="' + n2(lx + lw) + '" y1="' + n2(yy) + '" x2="' + n2(lx + lw + 4)
          + '" y2="' + n2(yy) + '" stroke="#8A9099" stroke-width="1"/>');
        out.push('<text x="' + n2(lx + lw + 7) + '" y="' + n2(yy + fs * 0.34) + '" font-size="' + fs
          + '" fill="' + st.tickColor + '">' + fmtNum(val, (c1 - c0) / 10) + '</text>');
      }
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,label,from,to,value'];
    data.items.forEach((it) => lines.push([it.group, it.label, it.from, it.to, it.v].join(',')));
    return '\ufeff' + lines.join('\n');
  }

  root.KDG = {
    DEFAULT_STYLE, VIRIDIS,
    parse, axisOf, render, toCsv, viridis, fmtNum, niceStep,
  };
})(typeof window !== 'undefined' ? window : this);
