/* 边际统计气泡图内核（marginal bubble plot）
 *
 * 结构
 * ----
 * 中央是"样本 × 特征"的矩阵气泡：气泡面积 = 数值，颜色 = 该特征所属分组（列名前缀）。
 * 上边一条柱：每列合计；右边一条柱：每行合计。两条边际把"总量"从矩阵里摘出来，
 * 避免读者自己在脑子里加总。
 *
 * 口径
 * ----
 * 1. 边际柱的长度 = 该列/该行的**直接求和**，不做归一化、不做标准化 —— 换口径会让总量失真。
 * 2. 气泡半径 ∝ √值（面积编码），并且受单元格尺寸封顶，避免压到邻居。
 * 3. 空单元格跳过，但行/列照常保留。
 * 4. 分组取自列名的前缀（A_1 → A）；没有分隔符时全部归为一个分组。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const GROUP_COLORS = ['#F0503C', '#F5C518', '#5B8FF9', '#7C4DFF', '#28B7A8', '#E8843C'];
  const ROW_COLOR = '#4CC46B';

  const DEFAULT_STYLE = {
    width: 820, height: 620,
    rMax: 0.40,                 /* 气泡半径上限（占单元格短边的比例） */
    opacity: 1,
    groupColors: {},            /* {'A':'#F0503C'} 由页面写回 */
    rowColor: ROW_COLOR,
    topRatio: 0.24,             /* 顶部柱带占绘图区高度 */
    rightRatio: 0.26,           /* 右侧柱带占绘图区宽度 */
    grid: true, gridColor: '#eceff5', frame: true, frameColor: '#c9d0dc',
    xlab: '', ylab: '', xlabSize: 11, ylabSize: 11,
    tickSize: 9, xTickSize: 9.5, yTickSize: 9.5, tickColor: '#3a4252',
    barTicks: 5, barTickSize: 8, barTickColor: '#8b94a5',
    showBarVal: true, barValSize: 8.5, barValColor: '#ffffff',
    legend: true, legendSize: 10,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
  };

  /* ---------------- 小工具 ---------------- */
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
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v) {
    if (!isFinite(v)) return '';
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : String(Math.round(v * 10) / 10);
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const colIdx = [];
    for (let j = 1; j < head.length; j++) {
      let ok = 0, tot = 0;
      for (let i = 1; i < t.length; i++) {
        const v = t[i][j];
        if (v == null || String(v).trim() === '') continue;
        tot++;
        if (isNum(v)) ok++;
      }
      if (tot && ok / tot >= 0.6) colIdx.push(j);
    }
    if (!colIdx.length) throw new Error('除首列外没找到数值列');

    const cols = colIdx.map((j) => head[j] || ('C' + j));
    const groups = [];
    const colGroup = cols.map((c) => {
      const m = /^([^_\-.\s]+)[_\-.\s]/.exec(c);
      const g = m ? m[1] : cols.length ? 'all' : '';
      if (groups.indexOf(g) < 0) groups.push(g);
      return g;
    });

    const rowNames = [];
    const mat = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const name = String(t[i][0] == null ? '' : t[i][0]).trim();
      const vals = colIdx.map((j) => (isNum(t[i][j]) ? parseFloat(t[i][j]) : NaN));
      if (!name || vals.every((v) => !isFinite(v))) { skipped++; continue; }
      rowNames.push(name || ('R' + i));
      mat.push(vals);
    }
    if (!rowNames.length) throw new Error('没有可用的数据行');

    const colSums = cols.map((_, j) => mat.reduce((s, r) => s + (isFinite(r[j]) ? r[j] : 0), 0));
    const rowSums = mat.map((r) => r.reduce((s, v) => s + (isFinite(v) ? v : 0), 0));
    const flat = [].concat.apply([], mat).filter(isFinite);
    return {
      rows: rowNames, cols: cols, colGroup: colGroup, groups: groups, mat: mat,
      colSums: colSums, rowSums: rowSums,
      n: rowNames.length * cols.length,
      vmax: Math.max.apply(null, flat), vmin: Math.min.apply(null, flat),
      maxCol: Math.max.apply(null, colSums), maxRow: Math.max.apply(null, rowSums),
      rowHeader: head[0] || 'row',
      skipped: skipped,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(460, +st.width || 820), H = Math.max(380, +st.height || 620);
    const font = st.font || 'Arial';
    const colorOf = (g) => {
      const custom = st.groupColors && st.groupColors[g];
      if (custom) return custom;
      const i = Math.max(0, data.groups.indexOf(g));
      return GROUP_COLORS[i % GROUP_COLORS.length];
    };
    const rowCol = st.rowColor || ROW_COLOR;

    const nR = data.rows.length, nC = data.cols.length;
    const ml = 74, mb = 50, mt = st.title ? 46 : 20, mr = 12;
    const topH = Math.round((H - mt - mb) * Math.max(0.1, Math.min(0.4, +st.topRatio || 0.24)));
    const rightW = Math.round((W - ml - mr) * Math.max(0.12, Math.min(0.45, +st.rightRatio || 0.26)));
    const rightAxisH = 22;

    const L = ml, R = W - mr - rightW - 6, Tp = mt + topH + 8, Bt = H - mb;
    const cw = (R - L) / nC, ch = (Bt - Tp) / nR;
    const cx = (j) => L + cw * (j + 0.5);
    const cy = (i) => Tp + ch * (i + 0.5);   /* 行按数据顺序自上而下 */

    /* 顶部柱带：基线在主图顶边，向上长 */
    const topBase = Tp - 8, topTop = mt;
    const topMax = data.maxCol || 1;
    const topScale = (v) => (topBase - topTop) * (v / topMax);
    /* 右侧柱带：从主图右边向右长 */
    const rightBase = R + 6, rightEnd = R + 6 + rightW;
    const rowMax = data.maxRow || 1;
    const rowScale = (v) => (rightEnd - rightBase) * (v / rowMax);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));

    /* 顶部柱：每列合计，按列分组上色 */
    data.cols.forEach((c, j) => {
      const h = Math.max(0, topScale(data.colSums[j]));
      const w = cw * 0.84;
      const x = cx(j) - w / 2, y = topBase - h;
      out.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(w) + '" height="' + r2(h)
        + '" fill="' + esc(colorOf(data.colGroup[j])) + '" fill-opacity="' + op + '">'
        + '<title>' + esc(c + ' 合计 ' + fmt(data.colSums[j])) + '</title></rect>');
      if (st.showBarVal !== false) {
        out.push(T(cx(j), y - 4, fmt(data.colSums[j]), {
          size: +st.barValSize || 8.5, font: font, fill: '#4a5262', anchor: 'middle',
        }));
      }
    });

    /* 右侧柱：每行合计，统一行色 */
    data.rows.forEach((rname, i) => {
      const w = Math.max(0, rowScale(data.rowSums[i]));
      const h = ch * 0.8;
      const y = cy(i) - h / 2;
      out.push('<rect x="' + r2(rightBase) + '" y="' + r2(y) + '" width="' + r2(w) + '" height="' + r2(h)
        + '" fill="' + esc(rowCol) + '" fill-opacity="' + op + '">'
        + '<title>' + esc(rname + ' 合计 ' + fmt(data.rowSums[i])) + '</title></rect>');
      if (st.showBarVal !== false) {
        out.push(T(rightBase + w - 6, cy(i) + (+st.barValSize || 8.5) * 0.35, fmt(data.rowSums[i]), {
          size: +st.barValSize || 8.5, font: font, fill: '#ffffff', anchor: 'end', weight: '600',
        }));
      }
    });

    /* 主图网格 */
    if (st.grid !== false) {
      const gc = st.gridColor || '#eceff5';
      for (let j = 1; j < nC; j++) {
        out.push('<line x1="' + r2(L + cw * j) + '" y1="' + Math.round(Tp) + '" x2="' + r2(L + cw * j)
          + '" y2="' + Math.round(Bt) + '" stroke="' + esc(gc) + '" stroke-width="1"/>');
      }
      for (let i = 1; i < nR; i++) {
        const yy = r2(Tp + ch * i);
        out.push('<line x1="' + Math.round(L) + '" y1="' + yy + '" x2="' + Math.round(R)
          + '" y2="' + yy + '" stroke="' + esc(gc) + '" stroke-width="1"/>');
      }
    }
    if (st.frame !== false) {
      const fc = st.frameColor || '#c9d0dc';
      out.push('<rect x="' + Math.round(L) + '" y="' + Math.round(Tp) + '" width="' + r2(R - L)
        + '" height="' + r2(Bt - Tp) + '" fill="none" stroke="' + esc(fc) + '" stroke-width="1"/>');
    }

    /* 气泡 */
    const vspan = (data.vmax - data.vmin) || 1;
    const rCap = Math.min(cw, ch) * Math.max(0.1, Math.min(0.46, +st.rMax || 0.40));
    data.mat.forEach((row, i) => {
      row.forEach((v, j) => {
        if (!isFinite(v)) return;
        const rr = Math.max(2, rCap * Math.sqrt(Math.max(0, (v - data.vmin) / vspan) * 0.92 + 0.08));
        out.push('<circle cx="' + r2(cx(j)) + '" cy="' + r2(cy(i)) + '" r="' + r2(rr)
          + '" fill="' + esc(colorOf(data.colGroup[j])) + '" fill-opacity="' + op + '">'
          + '<title>' + esc(data.rows[i] + ' · ' + data.cols[j] + ' · ' + fmt(v)) + '</title></circle>');
      });
    });

    /* 标签：行名 / 列名 */
    const ts = +st.tickSize || 9;
    const tc = st.tickColor || '#3a4252';
    const yTs = +st.yTickSize || ts, xTs = +st.xTickSize || ts;
    data.rows.forEach((rname, i) => {
      out.push(T(L - 8, cy(i) + yTs * 0.35, rname, { size: yTs, font: font, fill: tc, anchor: 'end' }));
    });
    data.cols.forEach((c, j) => {
      out.push(T(cx(j), Bt + xTs * 1.8, c, { size: xTs, font: font, fill: tc, anchor: 'middle' }));
    });

    /* 顶部柱带的纵轴刻度（左） */
    const bt = ticksOf(0, topMax, +st.barTicks || 5);
    const bts = +st.barTickSize || 8;
    const btc = st.barTickColor || '#8b94a5';
    bt.ticks.forEach((v) => {
      const y = topBase - topScale(v);
      out.push('<line x1="' + (L - 3) + '" y1="' + r2(y) + '" x2="' + L + '" y2="' + r2(y)
        + '" stroke="' + btc + '" stroke-width="0.8"/>');
      out.push(T(L - 6, r2(y) + bts * 0.33, fmt(v), { size: bts, font: font, fill: btc, anchor: 'end' }));
    });

    /* 右侧柱带的横轴刻度（下） */
    const rt = ticksOf(0, rowMax, +st.barTicks || 5);
    rt.ticks.forEach((v) => {
      const x = rightBase + rowScale(v);
      out.push('<line x1="' + r2(x) + '" y1="' + Bt + '" x2="' + r2(x) + '" y2="' + (Bt + 3)
        + '" stroke="' + btc + '" stroke-width="0.8"/>');
      out.push(T(r2(x), Bt + bts * 2, fmt(v), { size: bts, font: font, fill: btc, anchor: 'middle' }));
    });

    /* 轴标题 */
    if (st.xlab) out.push(T((L + R) / 2, H - 12, st.xlab, { size: +st.xlabSize || 11, font: font, fill: '#3a4252', anchor: 'middle' }));
    if (st.ylab) {
      out.push('<text x="16" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (+st.ylabSize || 11) + '" fill="#3a4252" text-anchor="middle" transform="rotate(-90 16 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 图例：分组 + 行柱 */
    if (st.legend !== false) {
      const lx = rightBase + 4;
      let ly = mt + 16;
      const fs = +st.legendSize || 10;
      data.groups.forEach((g) => {
        out.push('<circle cx="' + (lx + 4) + '" cy="' + r2(ly - 3.3) + '" r="4.5" fill="' + esc(colorOf(g)) + '"/>');
        out.push(T(lx + 13, ly, g, { size: fs, font: font, fill: '#4a5262' }));
        ly += 18;
      });
      out.push('<rect x="' + r2(lx) + '" y="' + r2(ly - 7) + '" width="9" height="9" fill="' + esc(rowCol) + '"/>');
      out.push(T(lx + 13, ly, '行合计', { size: fs, font: font, fill: '#4a5262' }));
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['row'].concat(data.cols).join(',')];
    data.rows.forEach((r, i) => out.push([r].concat(data.mat[i].map((v) => (isFinite(v) ? v : ''))).join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.MRG = {
    DEFAULT_STYLE: DEFAULT_STYLE, GROUP_COLORS: GROUP_COLORS, ROW_COLOR: ROW_COLOR,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
