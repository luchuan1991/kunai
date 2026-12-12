/* 九象限图（转录-蛋白/转录-表观）计算内核
 *
 * 两张表各两列：物质名 / logFC。按物质名对齐后，用两个 logFC 阈值把平面切成 3×3，
 * 每块代表一种「上下调组合」，逐点算归属、着色、出图与表。
 *
 * 象限编号：从左到右、从上到下 1–9
 *   1 2 3
 *   4 5 6
 *   7 8 9
 *   1/9 反向（一个上调一个下调）
 *   3/7 同向（都上调 / 都下调）
 *   2/8 仅纵轴（蛋白）差异
 *   4/6 仅横轴（转录）差异
 *   5   都不差异
 */
(function (root) {
  'use strict';

  /* 配色取自平台卡片实测值（点位为 alpha 混合后的呈色），按象限固定，便于两版图对照 */
  const COLORS = ['#47D28E', '#BA51A7', '#D1C939', '#7891EB', '#DC05EE',
    '#3CFC9B', '#A239F9', '#A668A1', '#5CD6C6'];

  const QINFO = [
    { q: 1, key: 'opposite', label: 'Q1 反向 1↓2↑' },
    { q: 2, key: 'yOnly', label: 'Q2 仅数据二↑' },
    { q: 3, key: 'same', label: 'Q3 同向↑' },
    { q: 4, key: 'xOnly', label: 'Q4 仅数据一↓' },
    { q: 5, key: 'none', label: 'Q5 均不差异' },
    { q: 6, key: 'xOnly', label: 'Q6 仅数据一↑' },
    { q: 7, key: 'same', label: 'Q7 同向↓' },
    { q: 8, key: 'yOnly', label: 'Q8 仅数据二↓' },
    { q: 9, key: 'opposite', label: 'Q9 反向 1↑2↓' },
  ];
  const KEY_CN = {
    opposite: '反向', same: '同向', xOnly: '仅数据一', yOnly: '仅数据二', none: '均非差异',
  };

  const DEFAULT_STYLE = {
    width: 760, height: 540,
    font: 'Arial',
    title: '', titleSize: 15, titleColor: '#232a35',
    xTitle: 'logFC_RNA', yTitle: 'logFC_Prot',
    axisSize: 10.5, labelSize: 11.5,
    pointSize: 3.4, pointAlpha: 0.9,
    showLegend: true, legendTitle: '', legendSize: 9.5,
    showZero: false, zeroColor: '#c9d0dd',
    grid: false, gridColor: '#eef1f7',
    border: '#333333',
    colors: COLORS.slice(),
    rowCap: 25,
  };

  function toNum(v) {
    if (v == null || v === '') return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || /^(na|nan|null|none|-|\/)$/i.test(s)) return NaN;
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parseOne(rows, label) {
    if (!rows || rows.length < 3) throw new Error((label || '数据') + '：至少需要一行表头和两个物质');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => v != null && v !== ''));
    const names = [], vals = [];
    let dropped = 0;
    body.forEach((r) => {
      const name = String(r[0] == null ? '' : r[0]).trim();
      const v = toNum(r[1]);
      if (!name || !isFinite(v)) { dropped++; return; }
      names.push(name);
      vals.push(v);
    });
    if (!names.length) throw new Error((label || '数据') + '：第 2 列没有可用的数值');
    return { names, vals, n: names.length, dropped, colName: head[1] || 'logFC' };
  }

  /* 按物质名做内连接；同名重复时保留第一条，并计数。
   * 统计「只在一边出现」必须先按名字去重，否则重复名会被数成两个缺失。 */
  function join(a, b) {
    const mapB = new Map();
    b.names.forEach((nm, i) => { if (!mapB.has(nm)) mapB.set(nm, b.vals[i]); });
    const seenA = new Set();
    const points = [];
    let dupA = 0, onlyA = 0;
    a.names.forEach((nm, i) => {
      if (seenA.has(nm)) { dupA++; return; }
      seenA.add(nm);
      if (!mapB.has(nm)) { onlyA++; return; }
      points.push({ name: nm, x: a.vals[i], y: mapB.get(nm) });
    });
    const used = new Set(points.map((p) => p.name));
    const onlyB = new Set(b.names.filter((nm) => !used.has(nm))).size;
    if (!points.length) throw new Error('两张表没有同名物质，检查第一列的物质名是否一致');
    return { points, n: points.length, onlyA, onlyB, dupA };
  }

  function quadrantOf(x, y, t1, t2) {
    const col = x < -t1 ? 0 : (x > t1 ? 2 : 1);
    const row = y > t2 ? 0 : (y < -t2 ? 2 : 1);
    return row * 3 + col + 1;
  }

  function analyze(joined, opt) {
    const o = opt || {};
    const t1 = Math.abs(o.t1 == null || o.t1 === '' ? 1 : +o.t1) || 0;
    const t2 = Math.abs(o.t2 == null || o.t2 === '' ? 1 : +o.t2) || 0;
    const byQ = new Array(9).fill(0);
    let xlo = -t1, xhi = t1, ylo = -t2, yhi = t2;
    const points = joined.points.map((p) => {
      const q = quadrantOf(p.x, p.y, t1, t2);
      byQ[q - 1]++;
      xlo = Math.min(xlo, p.x); xhi = Math.max(xhi, p.x);
      ylo = Math.min(ylo, p.y); yhi = Math.max(yhi, p.y);
      return { name: p.name, x: p.x, y: p.y, q, key: QINFO[q - 1].key };
    });
    const counts = { opposite: 0, same: 0, xOnly: 0, yOnly: 0, none: 0 };
    points.forEach((p) => { counts[p.key]++; });
    return {
      points, byQ, counts, t1, t2, xlo, xhi, ylo, yhi,
      n: points.length, onlyA: joined.onlyA, onlyB: joined.onlyB, dupA: joined.dupA,
    };
  }

  /* ------------------------------ 绘制辅助 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[\u4e00-\u9fa5]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!]/.test(ch)) w += size * 0.3;
      else if (/[mwMW]/.test(ch)) w += size * 0.85;
      else if (/[A-Z]/.test(ch)) w += size * 0.66;
      else w += size * 0.55;
    }
    return w;
  }

  function ticksIn(lo, hi, count) {
    const span = hi - lo;
    if (!(span > 0)) return [lo];
    const raw = span / Math.max(2, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    /* 档位边界放在 1.5 / 3 / 7，而不是 1 / 2 / 5：
     * 16.8 的范围按 8 段算出来是 2.1，用旧边界会一路跳到 step=5，
     * 图上只剩 -5/0/5 三个刻度，读不出 ±1 阈值在哪。 */
    const step = (n <= 1.5 ? 1 : n <= 3 ? 2 : n <= 7 ? 5 : 10) * mag;
    const start = Math.ceil(lo / step - 1e-9) * step;
    const out = [];
    for (let v = start; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return out.length ? out : [lo];
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
  }

  /* 轴范围取「以 0 为中心、对称于较大一侧」：
   * 九象限图为了看清阈值，两侧范围一致才不会让 ±1 的位置看起来偏。 */
  function symmetricRange(a, b) {
    const m = Math.max(Math.abs(a), Math.abs(b)) * 1.06;
    return [-m, m];
  }

  /* ------------------------------ 散点图 ------------------------------ */
  function render(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const colors = (st.colors && st.colors.length === 9) ? st.colors : COLORS;
    const W = Math.max(420, Math.round(+st.width || 720));
    const H = Math.max(340, Math.round(+st.height || 560));
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');
    const axisSize = +st.axisSize || 10.5;
    const labelSize = +st.labelSize || 11.5;
    const out = [];

    const legendW = st.showLegend === false ? 16 : Math.min(132, W * 0.2);
    const mL = 64, mR = legendW, mT = (st.title ? +st.titleSize + 22 : 18), mB = 56;
    const x0 = mL, y0 = mT;
    const pw = Math.max(80, W - mL - mR);
    const ph = Math.max(80, H - mT - mB);

    const xr = symmetricRange(res.xlo, res.xhi);
    const yr = symmetricRange(res.ylo, res.yhi);
    /* 让 ±t 一定在画面里：数据全在阈值内时上面算的范围会很小 */
    const xlim = [Math.min(xr[0], -res.t1 * 1.4), Math.max(xr[1], res.t1 * 1.4)];
    const ylim = [Math.min(yr[0], -res.t2 * 1.4), Math.max(yr[1], res.t2 * 1.4)];
    const sx = (v) => x0 + ((v - xlim[0]) / (xlim[1] - xlim[0])) * pw;
    const sy = (v) => y0 + ph - ((v - ylim[0]) / (ylim[1] - ylim[0])) * ph;

    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (st.title) {
      out.push('<text x="' + (W / 2) + '" y="' + (+st.titleSize + 6) + '" font-size="' + (+st.titleSize || 15)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="'
        + esc(st.titleColor || '#232a35') + '">' + esc(st.title) + '</text>');
    }
    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + pw + '" height="' + ph
      + '" fill="#ffffff" stroke="' + esc(st.border || '#333333') + '" stroke-width="1"/>');

    if (st.grid) {
      ticksIn(xlim[0], xlim[1], 4).forEach((v) => out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0
        + '" x2="' + sx(v).toFixed(1) + '" y2="' + (y0 + ph) + '" stroke="' + esc(st.gridColor || '#eef1f7') + '"/>'));
      ticksIn(ylim[0], ylim[1], 4).forEach((v) => out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1)
        + '" x2="' + (x0 + pw) + '" y2="' + sy(v).toFixed(1) + '" stroke="' + esc(st.gridColor || '#eef1f7') + '"/>'));
    }

    /* 阈值虚线：四条，画在点下面 */
    [[-res.t1, 'v'], [res.t1, 'v'], [-res.t2, 'h'], [res.t2, 'h']].forEach(([v, dir]) => {
      if (dir === 'v') {
        if (v <= xlim[0] || v >= xlim[1]) return;
        out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1) + '" y2="'
          + (y0 + ph) + '" stroke="#4a4a4a" stroke-width="0.9" stroke-dasharray="4 3"/>');
      } else {
        if (v <= ylim[0] || v >= ylim[1]) return;
        out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1) + '" x2="' + (x0 + pw) + '" y2="'
          + sy(v).toFixed(1) + '" stroke="#4a4a4a" stroke-width="0.9" stroke-dasharray="4 3"/>');
      }
    });
    if (st.showZero) {
      out.push('<line x1="' + sx(0).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(0).toFixed(1) + '" y2="'
        + (y0 + ph) + '" stroke="' + esc(st.zeroColor || '#c9d0dd') + '" stroke-width="0.8"/>');
      out.push('<line x1="' + x0 + '" y1="' + sy(0).toFixed(1) + '" x2="' + (x0 + pw) + '" y2="'
        + sy(0).toFixed(1) + '" stroke="' + esc(st.zeroColor || '#c9d0dd') + '" stroke-width="0.8"/>');
    }

    /* 点：按象限分组画，同色连在一起，SVG 也小一些 */
    const rP = Math.max(1.2, +st.pointSize || 3.4);
    const alpha = Math.max(0.05, Math.min(1, st.pointAlpha == null ? 0.78 : +st.pointAlpha));
    for (let q = 1; q <= 9; q++) {
      const pts = res.points.filter((p) => p.q === q);
      if (!pts.length) continue;
      out.push('<g fill="' + esc(colors[q - 1]) + '" fill-opacity="' + alpha + '">');
      pts.forEach((p) => {
        out.push('<circle cx="' + sx(p.x).toFixed(1) + '" cy="' + sy(p.y).toFixed(1) + '" r="' + rP
          + '"><title>' + esc(p.name + '：' + p.x.toFixed(2) + ' / ' + p.y.toFixed(2) + '，Q' + p.q) + '</title></circle>');
      });
      out.push('</g>');
    }

    /* 刻度 */
    /* 刻度取密一些：±8 的范围按 5 段只会落到 step=5，图上只有 -5/0/5 三个数，
     * 读不出 ±1 阈值线的位置感 */
    const xt = ticksIn(xlim[0], xlim[1], 8), yt = ticksIn(ylim[0], ylim[1], 8);
    const xd = tickDec(xt), yd = tickDec(yt);
    xt.forEach((v) => {
      const px = sx(v);
      out.push('<line x1="' + px.toFixed(1) + '" y1="' + (y0 + ph) + '" x2="' + px.toFixed(1) + '" y2="'
        + (y0 + ph + 4) + '" stroke="' + esc(st.border || '#333333') + '"/>');
      out.push('<text x="' + px.toFixed(1) + '" y="' + (y0 + ph + 16) + '" font-size="' + axisSize
        + '" text-anchor="middle" font-family="' + font + '" fill="#333333">' + v.toFixed(xd) + '</text>');
    });
    yt.forEach((v) => {
      const py = sy(v);
      out.push('<line x1="' + (x0 - 4) + '" y1="' + py.toFixed(1) + '" x2="' + x0 + '" y2="' + py.toFixed(1)
        + '" stroke="' + esc(st.border || '#333333') + '"/>');
      out.push('<text x="' + (x0 - 7) + '" y="' + (py + axisSize * 0.35).toFixed(1) + '" font-size="' + axisSize
        + '" text-anchor="end" font-family="' + font + '" fill="#333333">' + v.toFixed(yd) + '</text>');
    });

    if (st.xTitle) {
      out.push('<text x="' + (x0 + pw / 2) + '" y="' + (y0 + ph + 40) + '" font-size="' + (labelSize + 0.5)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="#232a35">'
        + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      out.push('<text transform="translate(' + (axisSize + 14) + ',' + (y0 + ph / 2).toFixed(1)
        + ') rotate(-90)" font-size="' + (labelSize + 0.5) + '" text-anchor="middle" font-family="' + font
        + '" font-weight="600" fill="#232a35">' + esc(st.yTitle) + '</text>');
    }

    /* 图例：九行，短标签 + 计数 */
    if (st.showLegend !== false) {
      const ls = +st.legendSize || 9.5;
      const lx = x0 + pw + 12;
      let ly = y0 + (st.legendTitle ? ls + 16 : 10);
      if (st.legendTitle) {
        out.push('<text x="' + lx + '" y="' + (y0 + ls + 4) + '" font-size="' + (ls + 0.5)
          + '" font-family="' + font + '" fill="#333333">' + esc(st.legendTitle) + '</text>');
      }
      QINFO.forEach((info, i) => {
        out.push('<circle cx="' + (lx + 4) + '" cy="' + (ly - 2.5).toFixed(1) + '" r="' + Math.max(2.2, rP)
          + '" fill="' + esc(colors[i]) + '"/>');
        out.push('<text x="' + (lx + 12) + '" y="' + ly.toFixed(1) + '" font-size="' + ls
          + '" font-family="' + font + '" fill="#333333">' + esc(info.label.replace('Q', 'Q')
          + ' (' + res.byQ[i] + ')') + '</text>');
        ly += ls + 5.5;
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  /* ------------------------------ 表格图 ------------------------------ */
  function tableFig(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = Math.max(480, Math.round(+st.width || 720));
    const fs = 9.5;
    const rowH = 16;
    const cap = Math.max(5, Math.min(200, +st.rowCap || 40));
    const nShow = Math.min(res.n, cap);
    const top = 26 + 18 + 8;
    const H = Math.round(top + (nShow + 1) * rowH + 46);
    const out = [];
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');

    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    out.push('<text x="' + (W / 2) + '" y="' + 20 + '" font-size="' + (+st.titleSize || 15)
      + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="#232a35">'
      + esc(st.title || '九象限归属表') + '</text>');

    const x0 = 14;
    const totalW = W - 28;
    /* 列位置按画布比例算：固定像素在窄画布上会把「类别」列挤出右边界 */
    const cols = [x0, x0 + totalW * 0.38, x0 + totalW * 0.58, x0 + totalW * 0.78, x0 + totalW * 0.84];
    const heads = ['物质', 'logFC_1', 'logFC_2', '象限', '类别'];
    out.push('<rect x="' + x0 + '" y="' + top + '" width="' + totalW + '" height="' + rowH + '" fill="#f2f5fa"/>');
    heads.forEach((h, i) => {
      /* 表头锚点与数据一致：物质左对齐、两个 logFC 与象限右对齐、类别左对齐 */
      const anchor = i === 0 || i === 4 ? 'start' : 'end';
      out.push('<text x="' + (i === 0 ? cols[i] + 4 : cols[i]) + '" y="' + (top + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" font-weight="600" fill="#3a4252" text-anchor="' + anchor + '">'
        + esc(h) + '</text>');
    });

    const sorted = res.points.slice(0, nShow);
    sorted.forEach((p, r) => {
      const y = top + (r + 1) * rowH;
      if (r % 2 === 1) {
        out.push('<rect x="' + x0 + '" y="' + y + '" width="' + totalW + '" height="' + rowH + '" fill="#fafbfd"/>');
      }
      out.push('<text x="' + (cols[0] + 4) + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#2b3242">' + esc(p.name) + '</text>');
      out.push('<text x="' + cols[1] + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#4b5567" text-anchor="end">' + p.x.toFixed(3) + '</text>');
      out.push('<text x="' + cols[2] + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#4b5567" text-anchor="end">' + p.y.toFixed(3) + '</text>');
      out.push('<circle cx="' + (cols[3] - 30) + '" cy="' + (y + rowH - 7) + '" r="3.2" fill="'
        + esc((st.colors || COLORS)[p.q - 1]) + '"/>');
      out.push('<text x="' + cols[3] + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#2b3242" text-anchor="end">Q' + p.q + '</text>');
      out.push('<text x="' + cols[4] + '" y="' + (y + rowH - 4) + '" font-size="' + (fs - 0.5)
        + '" font-family="' + font + '" fill="#6b7484">' + esc(KEY_CN[p.key]) + '</text>');
    });

    const endY = top + (nShow + 1) * rowH;
    out.push('<line x1="' + x0 + '" y1="' + endY + '" x2="' + (x0 + totalW) + '" y2="' + endY + '" stroke="#c9d0dd"/>');
    out.push('<text x="' + x0 + '" y="' + (endY + 18) + '" font-size="9" font-family="' + font
      + '" fill="#8b94a5">共 ' + res.n + ' 个物质，表中显示前 ' + nShow + ' 个；完整清单用「导出归属表」导出 CSV。'
      + ' 阈值 ' + res.t1 + ' / ' + res.t2 + '</text>');
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  function toCsv(res) {
    const lines = ['name,logFC_1,logFC_2,quadrant'];
    res.points.forEach((p) => {
      lines.push(['"' + String(p.name).replace(/"/g, '""') + '"', p.x.toFixed(6), p.y.toFixed(6), p.q].join(','));
    });
    return lines.join('\n') + '\n';
  }

  root.NQ = {
    COLORS, QINFO, KEY_CN, DEFAULT_STYLE,
    parseOne, join, analyze, quadrantOf, render, tableFig, toCsv, textW, ticksIn,
  };
}(typeof window !== 'undefined' ? window : globalThis));
