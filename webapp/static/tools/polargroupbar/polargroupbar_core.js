/* 极坐标分组柱状图（径向柱形图）内核 —— PCG
 *
 * 长表 group / name / value：每个 (group,name) 一格，柱从中心孔往外长到 r(value)。
 * 结构（截图逐项量的，外径归一到 1.0）：
 *   - 孔 0.417（柱从孔边起长）、轴区外沿 0.898（值 12 落的圈）、色带 0.917→1.0；
 *   - 24 格 × 15°，四组各占 90°，从**正下方 180°** 起**顺时针**；
 *   - 柱宽 7.2°/15° = 0.48，方头方尾，无描边；
 *   - 每组一块浅底（组色 20% 压白）+ 虚线同心圈 + 虚线径向分隔线；
 *   - 色带里写组名（沿弧切向），组名在带外写类别名（水平）；
 *   - 径向刻度在 180° 那条缝上，数字水平、居中、带白描边；中心孔里写轴标题（默认 value）。
 *
 * 配色实测：A #3A4892 / B #ED0000 / C #008B45 / D #631879；底纹 = 组色 20% 压白
 * （(58,72,146) → (215,218,233) 与截图逐通道吻合）。
 * 柱长模型实测：r = 9.581·value + 100.1（24 根柱相关系数 0.9999）。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 820,
    height: 720,
    /* 图形 */
    startDeg: 180,        /* 起点：180 = 正下方（原图如此） */
    clockwise: true,
    holeR: 0.417,         /* 孔半径 / 外径 */
    axisR: 0.898,         /* 轴顶那一圈 / 外径 */
    bandInner: 0.917,
    groupGap: 0,          /* 组与组之间的额外留白（度） */
    barWidth: 0.48,       /* 柱宽占格子比例（实测 7.2°/15°） */
    barEdge: 0,           /* 柱描边宽，0 = 不描 */
    /* 坐标轴 */
    axisMax: null,        /* 空 = 自动（向上取到步长整数倍） */
    axisStep: null,       /* 空 = 自动 */
    grid: true,
    gridColor: '#5E5E5E',
    gridOpacity: 0.3,          /* 实测：深灰 0.3 压到 A 组底纹上得 (179,182,197) */
    gridDash: '4 3',
    spoke: true,          /* 每格之间的径向虚线 */
    tickSize: 12,
    tickColor: '#333333',
    tickHalo: true,
    /* 类别名 */
    catSize: 11,
    catColor: '#6E7480',
    catR: 1.055,
    catRotate: false,
    /* 组名（色带里那个字母） */
    showGroup: true,
    groupSize: 15,
    groupColor: '#23263A',
    groupRotate: true,
    /* 中心标签 */
    centerText: 'value',
    centerSize: 38,
    centerColor: '#111111',
    centerWeight: 700,
    /* 图例 */
    legend: true,
    legendSize: 12,
    legendPos: 'br',      /* br / bl / tr / tl / right */
    /* 标题 */
    titleText: '',
    titleSize: 15,
    titleColor: '#2A2F3A',
    subText: '',
    subSize: 11,
    /* 颜色 */
    palette: 'original',
    groupColors: [],
    tintMix: 0.2,         /* 底纹里“组色”的占比：0.2 = 组色 20% 压白 80%（截图实测值） */
    /* 其它 */
    plotScale: 1,
  };

  const PALETTES = {
    original: ['#3A4892', '#ED0000', '#008B45', '#631879', '#B8860B', '#2E8B8B', '#8B4513', '#4B4B4B'],
    nrc: ['#E64B35', '#4DBBD5', '#00A087', '#3C5488', '#F39B7F', '#8491B4', '#91D1C2', '#DC0000'],
    vivid: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B', '#E377C2', '#7F7F7F'],
    soft: ['#8DA0CB', '#FC8D62', '#66C2A5', '#E78AC3', '#A6D854', '#FFD92F'],
  };
  const PALETTE_NAMES = {
    original: '原图取色（靛蓝/红/绿/紫）',
    nrc: 'NRC 常用八色',
    vivid: '标准色板 tab10',
    soft: '柔和粉彩',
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

  function fmtNum(v) {
    let s = String(Math.round(v * 1e6) / 1e6);
    const neg = s.charAt(0) === '-';
    if (neg) s = s.slice(1);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + p.join('.');
  }

  /* 刻度步长：轴顶要“向上取到步长的整数倍”，所以按取整后的圈数判 ≤7。
   * 10.05 → 步长 2（轴顶 12，七道 0…12）；用 floor 判会错选 1.5（轴顶 10.5，八道）。 */
  function niceStep(max) {
    const mx = Math.max(+max || 1, 1e-9);
    const mag = Math.pow(10, Math.floor(Math.log10(mx / 7)));
    const rat = [0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (let i = 0; i < rat.length; i++) {
      const stp = rat[i] * mag;
      if (Math.ceil(mx / stp - 1e-9) + 1 <= 7) return Math.round(stp * 1e6) / 1e6;
    }
    return Math.round((mx / 4) * 1e6) / 1e6;
  }

  /* 混白：t=0 原色，t=1 全白 */
  function mixWhite(hex, t) {
    const c = hex.replace('#', '');
    const v = [0, 2, 4].map((i) => parseInt(c.substr(i, 2), 16));
    return '#' + v.map((x) => {
      const y = Math.round(x * (1 - t) + 255 * t);
      return ('0' + Math.min(255, Math.max(0, y)).toString(16)).slice(-2);
    }).join('').toUpperCase();
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const nCol = (rows[0] || []).length;
    if (nCol < 3) throw new Error('至少要 3 列：分组 / 名称 / 数值');

    let hasHead = false;
    for (let j = 0; j < 3; j++) {
      const v = (rows[0] || [])[j];
      if (j === 2) { if (!isNum(v)) hasHead = true; }
      else if (String(v == null ? '' : v).trim() !== '' && isNum(v)) { /* 分组列出现数字 → 可能无表头 */ }
    }
    if (!hasHead && isNum((rows[0] || [])[2])) hasHead = false;
    /* 更稳的判据：第 3 格非数字 → 有表头 */
    hasHead = !isNum((rows[0] || [])[2]);

    const body = hasHead ? rows.slice(1) : rows.slice();
    const groups = [];
    const gIndex = Object.create(null);
    let skipped = 0, vmax = 0, nItem = 0;

    body.forEach((r) => {
      if (!r || !r.length) { skipped++; return; }
      const g = String(r[0] == null ? '' : r[0]).trim();
      const nm = String(r[1] == null ? '' : r[1]).trim();
      if (!isNum(r[2]) || !g || !nm) { skipped++; return; }
      const v = Math.max(0, num(r[2]));
      if (gIndex[g] == null) { gIndex[g] = groups.length; groups.push({ name: g, items: [] }); }
      groups[gIndex[g]].items.push({ name: nm, v });
      nItem++;
      if (v > vmax) vmax = v;
    });

    if (!nItem) throw new Error('没有可用的行：分组、名称、数值都要有');

    return { groups, nGroup: groups.length, nItem, vmax, skipped, hasHead, cols: ['group', 'name', 'value'] };
  }

  function axisOf(data, st) {
    const step = +st.axisStep > 0 ? +st.axisStep : niceStep(data.vmax);
    const axisMax = +st.axisMax > 0 ? +st.axisMax : Math.max(step, Math.ceil(data.vmax / step - 1e-9) * step);
    const ticks = [];
    for (let v = 0; v <= axisMax + 1e-9; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
    return { axisMax, step, ticks };
  }

  function colorsOf(st, n) {
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    for (let i = 0; i < n; i++) {
      const c = Array.isArray(st.groupColors) ? st.groupColors[i] : null;
      out.push(c || pal[i % pal.length]);
    }
    return out;
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style, opt) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const o = opt || {};
    const W = Math.max(320, +st.width || 820);
    const H = Math.max(320, +st.height || 720);
    const s = Math.max(0.3, +st.plotScale || 1);
    const ax = axisOf(data, st);
    const colors = colorsOf(st, data.nGroup);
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

    /* 半径：外圈类别名 + 底部图例都要留位置 */
    const maxLen = data.groups.reduce((a, g) => Math.max(a, g.items.reduce((b, it) => Math.max(b, String(it.name).length), 0)), 0);
    const labelPad = maxLen * (+st.catSize || 11) * 0.6 + (+st.catSize || 11) * 1.2 + 6;
    const legendH = st.legend ? (+st.legendSize || 12) * 2.6 : 0;
    const cy = top + (H - top - 8 - legendH) / 2;
    const cx = W / 2;
    const R = Math.max(60, Math.min(W / 2 - labelPad, (H - top - 8 - legendH) / 2 - (+st.catSize || 11) * 1.2)) * s;

    const r0 = R * Math.max(0.05, Math.min(0.75, +st.holeR || 0.417));
    const rAxis = R * Math.max(r0 / R + 0.01, Math.min(0.99, +st.axisR || 0.898));
    const rBandIn = R * Math.max(rAxis / R + 0.005, Math.min(1.0, +st.bandInner || 0.917));
    const rBandOut = R;
    const rOf = (v) => r0 + (v / ax.axisMax) * (rAxis - r0);

    const A0 = +st.startDeg || 0;
    const dir = st.clockwise === false ? -1 : 1;
    const nItem = data.nItem;
    const sector = 360 / nItem;
    const gap = Math.max(0, +st.groupGap || 0);

    const ptOf = (a, r) => {
      const th = (a * Math.PI) / 180;
      return [cx + r * Math.sin(th), cy - r * Math.cos(th)];
    };
    const wedge = (rr0, rr1, a0, a1) => {
      const hi = Math.max(a0, a1), lo = Math.min(a0, a1);
      const large = (hi - lo) > 180 ? 1 : 0;
      const sweep = a1 > a0 ? 1 : 0;
      const A = ptOf(a0, rr1), B = ptOf(a1, rr1), C = ptOf(a1, rr0), D = ptOf(a0, rr0);
      if (!(rr0 > 0.001)) {   /* 从圆心起：扇形 */
        return 'M' + n2(cx) + ' ' + n2(cy) + 'L' + n2(A[0]) + ' ' + n2(A[1])
          + 'A' + n2(rr1) + ' ' + n2(rr1) + ' 0 ' + large + ' ' + sweep + ' ' + n2(B[0]) + ' ' + n2(B[1]) + 'Z';
      }
      return 'M' + n2(A[0]) + ' ' + n2(A[1])
        + 'A' + n2(rr1) + ' ' + n2(rr1) + ' 0 ' + large + ' ' + sweep + ' ' + n2(B[0]) + ' ' + n2(B[1])
        + 'L' + n2(C[0]) + ' ' + n2(C[1])
        + 'A' + n2(rr0) + ' ' + n2(rr0) + ' 0 ' + large + ' ' + (1 - sweep) + ' ' + n2(D[0]) + ' ' + n2(D[1]) + 'Z';
    };
    const arcLine = (rr, a0, a1) => {
      const A = ptOf(a0, rr), B = ptOf(a1, rr);
      const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
      const sweep = a1 > a0 ? 1 : 0;
      return 'M' + n2(A[0]) + ' ' + n2(A[1]) + 'A' + n2(rr) + ' ' + n2(rr) + ' 0 ' + large + ' ' + sweep
        + ' ' + n2(B[0]) + ' ' + n2(B[1]);
    };

    /* 每组的角区间 */
    let cursor = A0;
    const spans = data.groups.map((g) => {
      const a0 = cursor;
      const a1 = cursor + dir * (g.items.length * sector);
      cursor = a1 + dir * gap;
      return { g, a0, a1 };
    });

    /* ---- 1. 组底纹 + 虚线网格 ---- */
    spans.forEach((sp, gi) => {
      const a0 = Math.min(sp.a0, sp.a1), a1 = Math.max(sp.a0, sp.a1);
      if (st.grid || true) {
        /* 底纹 = 组色 × tintMix + 白 ×(1−tintMix)；tintMix 的语义是“组色占比”，
         * 所以传给 mixWhite 的是混白比例 1−tintMix。截图实测 (58,72,146) → (215,218,233) 正是 0.2。 */
        out.push('<path d="' + wedge(r0, rAxis, a0, a1) + '" fill="'
          + mixWhite(colors[gi], 1 - Math.max(0, Math.min(1, +st.tintMix || 0.2))) + '" stroke="none"/>');
      }
    });
    if (st.grid) {
      const dash = ' stroke-dasharray="' + (st.gridDash || '3 3') + '"';
      ax.ticks.forEach((v) => {
        if (v <= 0) return;
        const rr = rOf(v);
        spans.forEach((sp) => {
          const a0 = Math.min(sp.a0, sp.a1), a1 = Math.max(sp.a0, sp.a1);
          out.push('<path d="' + arcLine(rr, a0, a1) + '" fill="none" stroke="' + st.gridColor
            + '" stroke-opacity="' + (+st.gridOpacity || 0.45) + '" stroke-width="0.9"' + dash + '/>');
        });
      });
    }
    if (st.spoke) {
      const dash = ' stroke-dasharray="' + (st.gridDash || '3 3') + '"';
      spans.forEach((sp) => {
        const a0 = Math.min(sp.a0, sp.a1), a1 = Math.max(sp.a0, sp.a1);
        const n = sp.g.items.length;
        for (let i = 0; i <= n; i++) {
          const a = a0 + (i * sector) * (a1 >= a0 ? 1 : -1);
          const p0 = ptOf(a, r0), p1 = ptOf(a, rAxis);
          out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="' + n2(p1[1])
            + '" stroke="' + st.gridColor + '" stroke-opacity="' + (+st.gridOpacity || 0.45)
            + '" stroke-width="0.9"' + dash + '/>');
        }
      });
    }

    /* ---- 2. 柱 ---- */
    let idx = 0;
    spans.forEach((sp, gi) => {
      sp.g.items.forEach((it) => {
        const i = idx++;
        const mid = A0 + dir * (i + 0.5) * sector;
        const half = (sector * Math.max(0.1, Math.min(1, +st.barWidth || 0.48))) / 2;
        const rr1 = rOf(Math.min(it.v, ax.axisMax));
        if (it.v > 0) {
          out.push('<path d="' + wedge(r0, rr1, mid - dir * half, mid + dir * half) + '" fill="' + colors[gi]
            + '" stroke="' + (st.barEdge > 0 ? '#FFFFFF' : 'none') + '" stroke-width="' + (+st.barEdge || 0)
            + '"><title>' + esc(sp.g.name) + ' · ' + esc(it.name) + '：' + it.v + '</title></path>');
        }
      });
    });

    /* ---- 3. 外圈色带（组色）+ 带里的组名 ---- */
    spans.forEach((sp, gi) => {
      const a0 = Math.min(sp.a0, sp.a1), a1 = Math.max(sp.a0, sp.a1);
      out.push('<path d="' + wedge(rBandIn, rBandOut, a0, a1) + '" fill="' + colors[gi] + '" stroke="none"/>');
      if (st.showGroup) {
        const mid = (a0 + a1) / 2;
        const p = ptOf(mid, (rBandIn + rBandOut) / 2);
        let rot = mid;
        if (st.groupRotate === false) rot = 0;
        else { if (rot > 90 && rot < 270) rot -= 180; }
        const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + (+st.groupSize || 13) * 0.34) + '" font-size="'
          + (+st.groupSize || 13) + '" fill="' + st.groupColor + '" text-anchor="middle" font-weight="700"'
          + tf + '>' + esc(sp.g.name) + '</text>');
      }
    });

    /* ---- 4. 类别名（带外，水平） ---- */
    idx = 0;
    spans.forEach((sp) => {
      sp.g.items.forEach((it) => {
        const i = idx++;
        const mid = A0 + dir * (i + 0.5) * sector;
        const p = ptOf(mid, R * (+st.catR || 1.055));
        let rot = st.catRotate ? mid : 0;
        if (rot > 90 && rot < 270) rot -= 180;
        const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + (+st.catSize || 11) * 0.34) + '" font-size="'
          + (+st.catSize || 11) + '" fill="' + st.catColor + '" text-anchor="middle"' + tf + '>'
          + esc(it.name) + '</text>');
      });
    });

    /* ---- 5. 径向刻度（落在起点那条缝上，水平居中） ---- */
    const halo = st.tickHalo
      ? ' stroke="#FFFFFF" stroke-width="2.6" stroke-linejoin="round" paint-order="stroke"' : '';
    const aRad = (A0 * Math.PI) / 180;
    const tOff = (+st.tickSize || 12) * 0.3;   /* 沿切向挪一点，别正压在分隔线上 */
    ax.ticks.forEach((v) => {
      const p = ptOf(A0, rOf(v));
      const tx = p[0] + Math.cos(aRad) * tOff * dir;
      const ty = p[1] + Math.sin(aRad) * tOff * dir;
      out.push('<text x="' + n2(tx) + '" y="' + n2(ty + (+st.tickSize || 12) * 0.34) + '" font-size="'
        + (+st.tickSize || 12) + '" fill="' + st.tickColor + '" text-anchor="middle"' + halo + '>'
        + fmtNum(v) + '</text>');
    });

    /* ---- 6. 中心标签（轴标题） ---- */
    if (st.centerText) {
      out.push('<text x="' + n2(cx) + '" y="' + n2(cy + (+st.centerSize || 30) * 0.35) + '" font-size="'
        + (+st.centerSize || 30) + '" fill="' + st.centerColor + '" text-anchor="middle" font-weight="'
        + (+st.centerWeight || 700) + '">' + esc(st.centerText) + '</text>');
    }

    /* ---- 7. 图例（横向圆点） ---- */
    if (st.legend) {
      const fs = Math.max(7, +st.legendSize || 12);
      const dotR = fs * 0.46;
      const items = data.groups.map((g, i) => ({ name: g.name, color: colors[i % colors.length] }));
      const itemW = items.map((it) => dotR * 2 + 5 + String(it.name).length * fs * 0.62 + fs * 0.9);
      const totalW = itemW.reduce((a, b) => a + b, 0);
      const pos = st.legendPos || 'br';
      let x = pos === 'bl' || pos === 'tl' ? 16 : (pos === 'right' ? W / 2 : W - 16 - totalW);
      const y = pos === 'bl' || pos === 'br' ? (H - legendH / 2 - 2) : (top + fs);
      items.forEach((it, i) => {
        const cxx = x + dotR;
        out.push('<circle cx="' + n2(cxx) + '" cy="' + n2(y) + '" r="' + n2(dotR) + '" fill="' + it.color + '"/>');
        out.push('<text x="' + n2(cxx + dotR + 5) + '" y="' + n2(y + fs * 0.35) + '" font-size="' + fs
          + '" fill="#2A2F3A">' + esc(it.name) + '</text>');
        x += itemW[i];
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,name,value'];
    data.groups.forEach((g) => g.items.forEach((it) => lines.push([g.name, it.name, it.v].join(','))));
    return '\ufeff' + lines.join('\n');
  }

  root.PCG = {
    DEFAULT_STYLE, PALETTES, PALETTE_NAMES,
    parse, axisOf, render, toCsv, fmtNum, niceStep, mixWhite, colorsOf,
  };
})(typeof window !== 'undefined' ? window : this);
