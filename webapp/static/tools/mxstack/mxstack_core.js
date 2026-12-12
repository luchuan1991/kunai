/* 矩阵堆叠柱状图 / 矩阵百分比柱状图（matrix of stacked mini-columns）
 *
 * 数据：第 1 列 group1（矩阵的**列**）、第 2 列 group2（矩阵的**行**）、其余每列一个段（基因 / 指标）。
 *
 * 版式：一张矩阵，每个格子一根小堆叠柱；列头是 group1、行标是 group2；
 *   所有格子共用一把尺、零线在每格的竖直中心 —— 正值向上堆、负值向下堆（这批数据本来就有负数）。
 *
 * 两种口径：
 *   counts —— 柱高＝原始值累加；
 *   pct    —— 每格按「绝对值之和」归一到 100，正负各自向上/下堆，轴 −100…100。
 *             为什么不用「正值之和」当分母：一旦有负值，分母为 0 或负数时比例会翻号，
 *             用 Σ|v| 才能保证「正段占比 + 负段占比 = 100」。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '莫兰迪八色', colors: ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3', '#4DB6AC', '#C9707A', '#9FA8DA'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#5AA469', '#E8A33D', '#B5546A', '#7E6BAA', '#2F9E9E', '#C9707A', '#8FA8B8'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73', '#D9A05B', '#C1744E'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99', '#7FA8C9', '#9BB8C9'] },
    gray: { name: '灰阶', colors: ['#2F343D', '#4B525E', '#6B7280', '#878E99', '#9AA1AC', '#B3B9C2', '#C7CCD3', '#D6DAE0'] },
  };

  const DEFAULT_STYLE = {
    width: 860, height: 520,
    mode: 'counts',        /* counts | pct */
    palette: 'original',
    colors: null,
    /* 柱子 */
    barWidth: 0.52,        /* 柱宽 / 格宽 */
    whiteEdge: 1,
    cellPad: 6,
    /* 段内标签 */
    showSegLabel: false,
    segLabelSize: 7,
    thinCut: 12,
    /* 格顶合计 */
    showTotal: true,
    totalSize: 8,
    /* 轴 */
    axisColor: '#2B2F45',
    axisSize: 8,
    showZeroLine: true,
    zeroColor: '#C9D2DE',
    /* 文字 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    colTitle: '',          /* 列维度标题（如 group1）*/
    rowTitle: '',
    headerSize: 10,
    labelSize: 9,
    /* 图例 */
    showLegend: true,
    legendSize: 9,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  /* 深色底用白字 */
  function hexRgb(hex) {
    const h = String(hex).replace('#', '');
    const n = h.length === 3 ? h[0] + h[0] + h[1] + h[1] + h[2] + h[2] : h;
    return [parseInt(n.slice(0, 2), 16), parseInt(n.slice(2, 4), 16), parseInt(n.slice(4, 6), 16)];
  }
  function lum(hex) {
    const lin = (c) => {
      const x = c / 255;
      return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
    };
    const [r, g, b] = hexRgb(hex);
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  }
  function isDark(hex) {
    const L = lum(hex);
    return 1.05 / (L + 0.05) > (L + 0.05) / 0.0725;
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头 + 两行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 4) throw new Error('至少要四列：group1 / group2 / 一个段列 以上');

    const segs = [];
    for (let c = 2; c < head.length; c++) {
      if (!head[c]) continue;
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) segs.push({ name: head[c], col: c });
    }
    if (!segs.length) throw new Error('没认出数值列：第 3 列起至少要有一列是数字');

    const colOrder = [];   /* group1 */
    const rowOrder = [];   /* group2 */
    const cells = {};      /* "row||col" → { segs: {name: v} } */
    let skipped = 0;

    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const g1 = String(row[0] == null ? '' : row[0]).trim();
      const g2 = String(row[1] == null ? '' : row[1]).trim();
      if (!g1 || !g2) { skipped++; continue; }
      const vals = segs.map((s) => row[s.col]);
      if (vals.every((v) => v === '' || v == null || !isNum(v))) { skipped++; continue; }
      if (colOrder.indexOf(g1) < 0) colOrder.push(g1);
      if (rowOrder.indexOf(g2) < 0) rowOrder.push(g2);
      const key = g2 + '\u0001' + g1;
      if (!cells[key]) cells[key] = {};
      segs.forEach((s, i) => {
        const v = vals[i];
        if (v === '' || v == null || !isNum(v)) return;
        cells[key][s.name] = (cells[key][s.name] || 0) + +v;
      });
    }
    if (!rowOrder.length || !colOrder.length) throw new Error('没读到有效行：前两列要填 group1 / group2');

    /* 每格算正负两段累计 */
    let maxPos = 0, maxNeg = 0;
    let minVal = Infinity, maxVal = -Infinity;
    const grid = rowOrder.map((g2) => colOrder.map((g1) => {
      const rec = cells[g2 + '\u0001' + g1] || {};
      const items = segs.map((s, i) => ({ i, name: s.name, v: rec[s.name] == null ? 0 : rec[s.name] }));
      const pos = items.filter((it) => it.v > 0).reduce((a, it) => a + it.v, 0);
      const neg = items.filter((it) => it.v < 0).reduce((a, it) => a + it.v, 0);
      maxPos = Math.max(maxPos, pos);
      maxNeg = Math.max(maxNeg, -neg);
      items.forEach((it) => {
        if (it.v < minVal) minVal = it.v;
        if (it.v > maxVal) maxVal = it.v;
      });
      const absSum = items.reduce((a, it) => a + Math.abs(it.v), 0);
      return { items, pos, neg, total: pos + neg, absSum, empty: absSum === 0 };
    }));

    let nCells = 0;
    grid.forEach((r) => r.forEach((c) => { if (!c.empty) nCells++; }));

    return {
      segs: segs.map((s) => s.name), colNames: colOrder, rowNames: rowOrder, grid,
      nRows: rowOrder.length, nCols: colOrder.length, nSegs: segs.length,
      maxPos, maxNeg, minVal: minVal === Infinity ? 0 : minVal,
      maxVal: maxVal === -Infinity ? 0 : maxVal,
      nCells, skipped,
    };
  }

  /* ---------------- 取整 ----------------
   * 这里要的是「刚好盖住数据的整档」，不是按格数均分 —— 格子高度固定，
   * 轴取太大会把柱子压成一小截（0.79 的数据配 2.0 的轴只剩四成高）。
   */
  function niceCeil(v) {
    if (!(v > 0)) return 1;
    const list = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    const mag = Math.pow(10, Math.floor(Math.log(v) / Math.LN10));
    const n = v / mag;
    for (let i = 0; i < list.length; i++) {
      if (n <= list[i] + 1e-9) return list[i] * mag;
    }
    return 10 * mag;
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const pct = st.mode === 'pct';
    const W = Math.max(480, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!d || !d.nRows) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* 上端 */
    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.8;
    }

    /* 图例（底部，摊两行） */
    let legendH = 0;
    let legendRows = 0;
    if (st.showLegend) {
      const lsize = +st.legendSize;
      const unit = (s) => String(s).length * lsize * 0.6 + lsize + 14;
      const avail = W - 30;
      const total = d.segs.reduce((a, s) => a + unit(s), 0);
      let cols = d.segs.length;
      while (cols > 1 && (total / cols) * Math.ceil(d.segs.length / cols) > avail) cols--;
      cols = Math.max(1, cols);
      legendRows = Math.ceil(d.segs.length / cols);
      legendH = legendRows * (lsize + 5) + 8;
    }

    /* 左侧行标 + 顶部列头 */
    const rowLabelW = Math.min(96, Math.max(30, Math.max.apply(null, d.rowNames.map((s) => String(s).length))
      * (+st.labelSize) * 0.62 + 10));
    const colHeadH = (+st.headerSize) + 10;
    const axisW = 34;    /* 左侧刻度数字宽度（只画一次，标在左列之前） */
    const L = 8 + axisW + rowLabelW;
    const R = 14;
    const B = 12 + legendH;
    const gridTop = top + colHeadH + (st.colTitle ? (+st.headerSize) + 4 : 0);
    const gridBot = H - B;
    const gridW = Math.max(60, W - L - R);
    const gridH = Math.max(40, gridBot - gridTop);
    const cellW = gridW / d.nCols;
    const cellH = gridH / d.nRows;

    /* 共享标尺：正负各自最大，取大的那侧做对称轴 */
    let halfMax;
    if (pct) halfMax = 100;
    else halfMax = niceCeil(Math.max(d.maxPos, d.maxNeg) * 1.04);
    const halfH = cellH / 2 - Math.max(2, +st.cellPad || 4);

    /* 每格中间是零线，正值向上、负值向下 */
    const halfOf = (cell, j) => {
      if (pct) {
        const denom = cell.absSum || 1;
        const v = cell.items[j].v;
        return (v / denom) * 100;
      }
      return cell.items[j].v;
    };

    /* 每格零线位置不同，所以不能挂一根全局刻度轴；
     * 改成左上角写一句「单侧满格 = ±X」，读者按格子自己的零线折算。 */
    out.push('<text x="' + n2(L - rowLabelW - 2) + '" y="' + n2(gridTop - 6) + '" font-size="' + (+st.axisSize)
      + '" fill="#6B7280" text-anchor="start">'
      + (pct ? '单侧满格 100%' : '单侧满格 ' + (Math.abs(halfMax - Math.round(halfMax)) < 1e-9
        ? Math.round(halfMax) : n2(halfMax))) + '</text>');

    /* 列头 */
    d.colNames.forEach((c, ci) => {
      if (ci > 0) {
        out.push('<line x1="' + n2(L + cellW * ci) + '" y1="' + n2(gridTop) + '" x2="' + n2(L + cellW * ci)
          + '" y2="' + n2(gridBot) + '" stroke="#EDF0F5" stroke-width="1"/>');
      }
      out.push('<text x="' + n2(L + cellW * (ci + 0.5)) + '" y="' + n2(gridTop - 6) + '" font-size="'
        + st.headerSize + '" fill="#2B2F45" text-anchor="middle" font-weight="600">' + esc(c) + '</text>');
    });
    if (st.colTitle) {
      out.push('<text x="' + n2(L + gridW / 2) + '" y="' + n2(top + (+st.headerSize)) + '" font-size="'
        + st.headerSize + '" fill="#6B7280" text-anchor="middle">' + esc(st.colTitle) + '</text>');
    }

    /* 行标 + 各格 */
    d.rowNames.forEach((rname, ri) => {
      const cy = gridTop + cellH * (ri + 0.5);
      out.push('<text x="' + n2(L - 10) + '" y="' + n2(cy + (+st.labelSize) * 0.35) + '" font-size="' + st.labelSize
        + '" fill="#4A5262" text-anchor="end">' + esc(rname) + '</text>');
      if (ri > 0) {
        out.push('<line x1="' + n2(L) + '" y1="' + n2(gridTop + cellH * ri) + '" x2="' + n2(L + gridW)
          + '" y2="' + n2(gridTop + cellH * ri) + '" stroke="#EDF0F5" stroke-width="1"/>');
      }

      d.colNames.forEach((cname, ci) => {
        const cell = d.grid[ri][ci];
        const cx = L + cellW * (ci + 0.5);
        const zeroY = gridTop + cellH * (ri + 0.5);
        const bw = Math.max(2, Math.min(60, cellW * Math.max(0.15, Math.min(0.9, +st.barWidth || 0.5))));
        if (st.showZeroLine) {
          const zw = Math.min(cellW * 0.72, bw + 34);
          out.push('<line x1="' + n2(cx - zw / 2) + '" y1="' + n2(zeroY) + '" x2="' + n2(cx + zw / 2)
            + '" y2="' + n2(zeroY) + '" stroke="' + st.zeroColor + '" stroke-width="1"/>');
        }
        if (cell.empty) {
          out.push('<text x="' + n2(cx) + '" y="' + n2(zeroY + 3) + '" font-size="' + (+st.axisSize)
            + '" fill="#C9D2DE" text-anchor="middle">–</text>');
          return;
        }
        /* 正段自零线向上 */
        let up = 0, down = 0;
        cell.items.forEach((it, j) => {
          if (it.v === 0) return;
          const val = halfOf(cell, j);
          if (it.v > 0) {
            const y0 = zeroY - (up / halfMax) * halfH;
            up += val;
            const y1 = zeroY - (up / halfMax) * halfH;
            const hh = Math.max(0.6, y0 - y1);
            out.push('<rect x="' + n2(cx - bw / 2) + '" y="' + n2(y1) + '" width="' + n2(bw) + '" height="' + n2(hh)
              + '" fill="' + colorOf(j) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
              + '"><title>' + esc(rname) + ' · ' + esc(cname) + ' · ' + esc(it.name) + '：' + it.v
              + (pct ? '（占 |合计| 的 ' + val.toFixed(1) + '%）' : '') + '</title></rect>');
            if (st.showSegLabel && hh >= +st.thinCut) {
              out.push('<text x="' + n2(cx) + '" y="' + n2(y1 + hh / 2 + (+st.segLabelSize) * 0.36)
                + '" font-size="' + st.segLabelSize + '" fill="' + (isDark(colorOf(j)) ? '#FFFFFF' : '#1F2430')
                + '" text-anchor="middle">' + n2(it.v).toFixed(2) + '</text>');
            }
          } else {
            const y0 = zeroY + (down / halfMax) * halfH;
            down += -val;
            const y1 = zeroY + (down / halfMax) * halfH;
            const hh = Math.max(0.6, y1 - y0);
            out.push('<rect x="' + n2(cx - bw / 2) + '" y="' + n2(y0) + '" width="' + n2(bw) + '" height="' + n2(hh)
              + '" fill="' + colorOf(j) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
              + '"><title>' + esc(rname) + ' · ' + esc(cname) + ' · ' + esc(it.name) + '：' + it.v
              + (pct ? '（占 |合计| 的 ' + Math.abs(val).toFixed(1) + '%）' : '') + '</title></rect>');
            if (st.showSegLabel && hh >= +st.thinCut) {
              out.push('<text x="' + n2(cx) + '" y="' + n2(y0 + hh / 2 + (+st.segLabelSize) * 0.36)
                + '" font-size="' + st.segLabelSize + '" fill="' + (isDark(colorOf(j)) ? '#FFFFFF' : '#1F2430')
                + '" text-anchor="middle">' + n2(it.v).toFixed(2) + '</text>');
            }
          }
        });
        /* 格顶合计（原始值，不随 pct 改变）：贴在正段实际堆高处 */
        if (st.showTotal) {
          /* pct 模式下 pos 要按该格的 Σ|v| 折成百分比，再按 halfMax(100) 折算高度 */
          const posScaled = pct ? (cell.pos / (cell.absSum || 1)) * 100 : cell.pos;
          const upTop = zeroY - (Math.min(posScaled, halfMax) / halfMax) * halfH;
          out.push('<text x="' + n2(cx) + '" y="' + n2(upTop - 3) + '" font-size="' + st.totalSize
            + '" fill="#8B94A5" text-anchor="middle">' + n2(cell.total).toFixed(2) + '</text>');
        }
      });
    });

    /* 底部图例 */
    if (st.showLegend) {
      const lsize = +st.legendSize;
      const unit = (s) => String(s).length * lsize * 0.6 + lsize + 14;
      const cols = Math.max(1, Math.ceil(d.segs.length / Math.max(1, legendRows)));
      let rowW = 0;
      for (let rI = 0; rI < legendRows; rI++) {
        let w = 0;
        d.segs.slice(rI * cols, (rI + 1) * cols).forEach((s) => { w += unit(s); });
        rowW = Math.max(rowW, w);
      }
      const y0 = gridBot + 12;
      for (let rI = 0; rI < legendRows; rI++) {
        const items = d.segs.slice(rI * cols, (rI + 1) * cols);
        let lx = Math.max(6, (W - rowW) / 2);
        const ly = y0 + rI * (lsize + 5);
        items.forEach((s) => {
          const si = d.segs.indexOf(s);
          out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - lsize * 0.82) + '" width="' + lsize + '" height="'
            + lsize + '" rx="1.5" fill="' + colorOf(si) + '"/>');
          out.push('<text x="' + n2(lx + lsize + 4) + '" y="' + n2(ly) + '" font-size="' + lsize
            + '" fill="#2B2F45">' + esc(s) + '</text>');
          lx += unit(s);
        });
      }
    }

    out.push('</svg>');
    d.geo = { L, R, gridTop, gridBot, gridW, gridH, cellW, cellH, halfMax, halfH, legendRows };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d, style) {
    const pct = (style || {}).mode === 'pct';
    const rows = ['group1,group2,' + d.segs.join(',') + ',pos_sum,neg_sum,total,abs_sum,' + d.segs.join('_pct')];
    d.rowNames.forEach((rname, ri) => {
      d.colNames.forEach((cname, ci) => {
        const cell = d.grid[ri][ci];
        const absSum = cell.absSum || 1;
        const line = [cname, rname]
          .concat(cell.items.map((it) => it.v))
          .concat([cell.pos.toFixed(4), cell.neg.toFixed(4), cell.total.toFixed(4), cell.absSum.toFixed(4)])
          .concat(cell.items.map((it) => (it.v / absSum * 100).toFixed(2)));
        rows.push(line.join(','));
      });
    });
    return rows.join('\n');
  }

  root.MXS = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, isDark };
})(typeof window !== 'undefined' ? window : globalThis);
