/* 矩阵折线图内核（多分组 × 多变量，每个分组一个小坐标系）
 *
 * 输入（宽表）：
 *   A 列 = 变量名（同一变量在多个分组里重复出现）
 *   B 列 = X 刻度（各变量共用同一组 X，字符或数值）
 *   C 列起 = 每一个分组一列，格子里是该变量在该 X 上的值
 *
 * 出图：每个分组单独一个小直角坐标系（分组数 = 小图数），
 *   同一个坐标系里画所有变量的折线；小图按行排布，自动换行；
 *   每图有独立 Y 轴，底部共享一条图例（变量 → 颜色）。
 *
 * 口径
 * ----
 * 1. X 为字符时按「首次出现顺序」等距排布；为数字时按数值线性映射。
 * 2. 每个小图的 Y 范围独立计算（组间量纲不同时不互相压迫）。
 * 3. 小图按 C/D/E… 列顺序排，perRow 控制每行几个。
 * 4. 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    set1: ['#e07b39', '#59a14f', '#4e79a7', '#e15759', '#b07aa1', '#76b7b2', '#edc948', '#9c755f'],
    set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b', '#e377c2', '#7f7f7f'],
  };
  const PALETTE_NAMES = { set1: 'Set1（橙/绿/蓝/红）', set2: 'Set2（柔和八色）', dark: 'Dark（深色）' };

  const DEFAULT_STYLE = {
    width: 0, height: 0,          /* 0 = 按小图数自动算 */
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    panelW: 168, panelH: 152, gapX: 26, gapY: 40,
    perRow: 4,
    labelColor: '#555555', labelSize: 8.5, axisTitleSize: 12,
    lineWidth: 1.6, pt: 0,
    grid: false, gridColor: '#eef0f4',
    legend: true, legendSize: 11,
    palette: 'set1', colors: null,
    yLabel: '',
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
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 4);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6)
      - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  function num(v) {
    if (v == null || v === '') return null;
    const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/,/g, ''));
    return isFinite(n) ? n : null;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    const h = body[0] || [];
    const hasHead = num(h[2]) == null && body.length > 1;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const varNames = [], panels = [], xs = [], xSet = {};
    /* 先扫一遍 X 与变量 */
    body.forEach((r) => {
      if (!r) return;
      const v = r[0] == null ? '' : String(r[0]);
      if (v && varNames.indexOf(v) < 0) varNames.push(v);
      const xv = r[1];
      if (xv == null || xv === '') return;
      const key = String(xv);
      if (!(key in xSet)) { xSet[key] = true; xs.push(key); }
    });
    if (!varNames.length) throw new Error('A 列没有变量名');
    if (!xs.length) throw new Error('B 列没有 X 刻度');

    const nCol = Math.max.apply(null, body.filter(Boolean).map((r) => r.length));
    for (let j = 2; j < nCol; j++) {
      const nm = (head && head[j] != null && head[j] !== '') ? String(head[j]) : '分组' + (j - 1);
      const data = varNames.map(() => xs.map(() => null));
      let any = false;
      body.forEach((r) => {
        if (!r) return;
        const vi = varNames.indexOf(r[0] == null ? '' : String(r[0]));
        if (vi < 0) return;
        const xi = xs.indexOf(String(r[1]));
        if (xi < 0) return;
        const y = num(r[j]);
        if (y == null) return;
        data[vi][xi] = y; any = true;
      });
      if (any) {
        /* 该小图 Y 范围 */
        const vals = [];
        data.forEach((a) => a.forEach((v) => { if (v != null) vals.push(v); }));
        const lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
        /* 向外扩到整齐刻度，保证所有点都落在框内 */
        const span = (hi > lo ? hi - lo : Math.abs(hi) * 0.2 || 0.2);
        const step0 = niceStep(span, 4);
        const lo2 = +(Math.floor(lo / step0 + 1e-9) * step0).toFixed(10);
        const hi2 = +(Math.ceil(hi / step0 - 1e-9) * step0).toFixed(10);
        const ticks = [];
        for (let v = lo2; v <= hi2 + step0 * 1e-9; v += step0) ticks.push(+v.toFixed(10));
        panels.push({ name: nm, data: data, lo: lo2, hi: hi2, ticks: ticks, step: step0, vals: vals });
      }
    }
    if (!panels.length) throw new Error('第 3 列起没有可分组的数值');

    const xNum = xs.map((s) => num(s));
    const numericX = xNum.every((v) => v != null);
    return {
      vars: varNames, xs: xs, nX: xs.length, panels: panels, nPanels: panels.length,
      xNum: numericX ? xNum : null,
      nVars: varNames.length,
    };
  }

  /* ---------------- 长数据：A=变量 B=X C=分组名 D=值 ---------------- */
  function parseLong(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    const h = body[0] || [];
    if (num(h[3]) == null && body.length > 1) body.shift();

    const varNames = [], xs = [], xSet = {}, gNames = [], gIdx = {};
    const cell = {};   /* cell[分组][变量][x] = 值 */
    body.forEach((r) => {
      if (!r) return;
      const vn = r[0] == null ? '' : String(r[0]);
      const xv = r[1] == null ? '' : String(r[1]);
      const gn = r[2] == null ? '' : String(r[2]);
      const val = num(r[3]);
      if (!vn || !xv || !gn || val == null) return;
      if (varNames.indexOf(vn) < 0) varNames.push(vn);
      if (!(xv in xSet)) { xSet[xv] = true; xs.push(xv); }
      if (!(gn in gIdx)) { gIdx[gn] = gNames.length; gNames.push(gn); }
      const gi = gIdx[gn];
      cell[gi] = cell[gi] || {};
      cell[gi][vn] = cell[gi][vn] || {};
      cell[gi][vn][xv] = val;
    });
    if (!gNames.length) throw new Error('长数据里没有可用的（变量, X, 分组, 值）组合');

    const panels = [];
    gNames.forEach((gn, gi) => {
      const data = varNames.map((vn) => xs.map((x) => (
        cell[gi] && cell[gi][vn] && cell[gi][vn][x] != null ? cell[gi][vn][x] : null
      )));
      const vals = [];
      data.forEach((a) => a.forEach((v) => { if (v != null) vals.push(v); }));
      if (!vals.length) return;
      const lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
      const span = (hi > lo ? hi - lo : Math.abs(hi) * 0.2 || 0.2);
      const step0 = niceStep(span, 4);
      const lo2 = +(Math.floor(lo / step0 + 1e-9) * step0).toFixed(10);
      const hi2 = +(Math.ceil(hi / step0 - 1e-9) * step0).toFixed(10);
      const ticks = [];
      for (let v = lo2; v <= hi2 + step0 * 1e-9; v += step0) ticks.push(+v.toFixed(10));
      panels.push({ name: gn, data: data, lo: lo2, hi: hi2, ticks: ticks, step: step0, vals: vals });
    });
    const xNum = xs.map((s) => num(s));
    return {
      vars: varNames, xs: xs, nX: xs.length, panels: panels, nPanels: panels.length,
      xNum: xNum.every((v) => v != null) ? xNum : null, nVars: varNames.length,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const perRow = Math.max(1, Math.min(12, +st.perRow || 4));
    const nRow = Math.ceil(d.nPanels / perRow);
    const pw = +st.panelW || 168, ph = +st.panelH || 152;
    const gx = +st.gapX || 26, gy = +st.gapY || 40;
    /* 每个小图内边距：左留 Y 刻度，下留 X 标签 */
    const pl = 34, pr = 10, ptp = 20, pb = 24;

    const legendH = st.legend ? 34 : 6;
    const titleH = st.title ? 34 : 8;
    const W = +st.width || Math.round(46 + perRow * pw + (perRow - 1) * gx + 10);
    const H = +st.height || Math.round(titleH + nRow * (ph + gy) - gy + legendH + 16);

    const font = st.font, lc = st.labelColor;
    const pal = PALETTES[st.palette] || PALETTES.set1;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    if (st.title) {
      out.push(T(W / 2, 24, st.title, {
        size: +st.titleSize || 14, fill: st.titleColor || '#1c2230',
        anchor: 'middle', font: font, weight: st.titleBold ? '700' : '400',
      }));
    }

    /* X 像素：数值线性 / 类别等距 */
    const xAt = (i, x0, iw) => {
      if (d.nX <= 1) return x0 + iw / 2;
      return x0 + (i / (d.nX - 1)) * iw;
    };

    const left0 = 46;
    d.panels.forEach((pn, k) => {
      const r = Math.floor(k / perRow), c = k % perRow;
      const bx = left0 + c * (pw + gx);
      const by = titleH + r * (ph + gy);
      const x0 = bx + pl, x1 = bx + pw - pr, y0 = by + ptp, y1 = by + ph - pb;
      const iw = x1 - x0, ih = y1 - y0;
      const Y = (v) => y1 - ((v - pn.lo) / ((pn.hi - pn.lo) || 1)) * ih;

      /* 小图标题（分组名） */
      out.push(T(bx + pl, by + 12, pn.name, {
        size: +st.labelSize + 2, fill: '#22262f', font: font, weight: '600',
      }));

      /* 网格 */
      if (st.grid) {
        pn.ticks.forEach((v) => out.push('<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1
          + '" y2="' + Y(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
      }

      /* Y 刻度 */
      pn.ticks.forEach((v) => {
        out.push('<line x1="' + (x0 - 3.5) + '" y1="' + Y(v).toFixed(1) + '" x2="' + x0 + '" y2="'
          + Y(v).toFixed(1) + '" stroke="#6b7280" stroke-width="1"/>');
        out.push(T(x0 - 5, Y(v) + 3, fmt(v, pn.step), {
          size: +st.labelSize, fill: lc, anchor: 'end', font: font,
        }));
      });

      /* X 刻度 */
      d.xs.forEach((s, i) => {
        const xx = xAt(i, x0, iw);
        out.push('<line x1="' + xx.toFixed(1) + '" y1="' + y1 + '" x2="' + xx.toFixed(1) + '" y2="'
          + (y1 + 3.5) + '" stroke="#6b7280" stroke-width="1"/>');
        out.push(T(xx, y1 + 14, s, { size: +st.labelSize, fill: lc, anchor: 'middle', font: font }));
      });

      /* 轴框 */
      out.push('<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x1 + '" y2="' + y1
        + '" stroke="#3a4252" stroke-width="1.2"/>');
      out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1
        + '" stroke="#3a4252" stroke-width="1.2"/>');

      /* 各变量的线 */
      d.vars.forEach((vn, vi) => {
        const col = (st.colors && st.colors[vi]) || pal[vi % pal.length];
        const pts = [];
        pn.data[vi].forEach((v, i) => { if (v != null) pts.push([xAt(i, x0, iw), Y(v)]); });
        if (pts.length > 1) {
          out.push('<path d="' + pts.map((p, q) => (q ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')
            + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + (+st.lineWidth || 1.6)
            + '" stroke-linejoin="round" stroke-linecap="round"/>');
        }
        if (+st.pt > 0) {
          pts.forEach((p) => out.push('<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1)
            + '" r="' + (+st.pt) + '" fill="' + esc(col) + '"/>'));
        }
      });
    });

    /* 共享图例（底部居中） */
    if (st.legend) {
      const itemW = 74;
      const totalW = d.vars.length * itemW;
      let lx = Math.max(left0, (W - totalW) / 2);
      const ly = H - 16;
      d.vars.forEach((vn, vi) => {
        const col = (st.colors && st.colors[vi]) || pal[vi % pal.length];
        out.push('<line x1="' + lx.toFixed(1) + '" y1="' + (ly - 4) + '" x2="' + (lx + 16).toFixed(1)
          + '" y2="' + (ly - 4) + '" stroke="' + esc(col) + '" stroke-width="2.4" stroke-linecap="round"/>');
        out.push(T(lx + 22, ly, vn, { size: +st.legendSize, fill: '#3a4252', font: font }));
        lx += itemW;
      });
    }

    out.push('</svg>');
    return out.join('\n');
  }

  function toCsv(d) {
    let s = 'variable,x';
    d.panels.forEach((p) => { s += ',' + p.name; });
    s += '\n';
    d.vars.forEach((vn, vi) => {
      d.xs.forEach((x, xi) => {
        s += vn + ',' + x;
        d.panels.forEach((p) => { s += ',' + (p.data[vi][xi] == null ? '' : p.data[vi][xi]); });
        s += '\n';
      });
    });
    return s;
  }

  root.MATRIX = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, parseLong: parseLong, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : global);
