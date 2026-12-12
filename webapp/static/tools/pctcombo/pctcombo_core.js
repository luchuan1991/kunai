/* 百分比堆积组合图（两个 100% 堆积面板共用一套配色与段序）
 *
 * 三张表，各司其职：
 *   数据一：长表「分组A / 细胞类型 / 数值」→ 左panel 每根柱 = 一个分组A；
 *   数据二：两列「细胞类型 / 合计」→ 只用来定**段顺序**（合计大的贴底）与总量核对；
 *   数据三：长表「分组B / 细胞类型 / 数值」→ 右panel 每根柱 = 一个分组B。
 *
 * 为什么两个面板要共用段顺序：段的位置一致，才能左图第 3 段和右图第 3 段直接对着读
 * （「样本里 T 细胞占 38%，组织里占 27%」），否则每图各自排序，段号对不上。
 *
 * 输出纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '莫兰迪九色', colors: ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3', '#4DB6AC', '#C9707A', '#9FA8DA', '#B08968'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#5AA469', '#E8A33D', '#B5546A', '#7E6BAA', '#2F9E9E', '#C9707A', '#6B8E9F', '#A0834A'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73', '#D9A05B', '#C1744E', '#8E5B3D'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99', '#7FA8C9', '#9BB8C9', '#6A8FA8'] },
    gray: { name: '灰阶', colors: ['#2F343D', '#4B525E', '#6B7280', '#878E99', '#9AA1AC', '#B3B9C2', '#C7CCD3', '#D6DAE0', '#E3E6EA'] },
  };

  const DEFAULT_STYLE = {
    width: 900, height: 520,
    palette: 'original',
    colors: null,
    barWidth: 0.62,        /* 柱宽 / 槽位 */
    whiteEdge: 1,
    panelGap: 46,          /* 两个面板之间的缝（px），留给右侧面板的 Y 轴标签 */
    /* 段内标签 */
    showSegLabel: true,
    segLabelSize: 8,
    thinCut: 14,           /* 段高小于这个就不写字 */
    segLabelMode: 'pct',   /* pct | value | both */
    /* 柱顶合计 */
    showTotal: true,
    totalSize: 9,
    /* 轴 */
    yTicks: 4,
    axisSize: 9,
    axisColor: '#2B2F45',
    yTitle: '',
    /* 面板标题 */
    titleA: 'Samples',
    titleB: 'Tissues',
    panelTitleSize: 10,
    panelTitleColor: '#2B2F45',
    /* 图例 */
    showLegend: true,
    legendPos: 'bottom',   /* bottom | right | none */
    legendSize: 9,
    legendCols: 0,         /* 0 = 自动摊匀 */
    /* 总标题 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    /* X 标签 */
    xLabelRotate: 0,
    xLabelSize: 9,
    /* 可选：右侧总量条（用数据二的合计画一条横向对照） */
    showTotals: false,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  /* 深色底用白字：按 WCAG 对比度取更清楚的那一种 */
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
  /* 长表：分组 / 段 / 数值，三列；列序不限（按「哪列是文字、哪列是数」判定） */
  function parseLong(rows) {
    if (!rows || rows.length < 2) throw new Error('数据不足两行');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    /* 数值列：唯一一列在第 2 行起几乎全是数 */
    let vIdx = -1;
    for (let c = 1; c < head.length; c++) {
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) { vIdx = c; break; }
    }
    if (vIdx < 0) throw new Error('没认出数值列（' + head.join(' / ') + '）：至少要有一列是数字');
    /* 另两列：第 1 列是分组、第 2 列是段；若第 2 列其实是数，就退回按列序 */
    const aIdx = 0;
    let bIdx = -1;
    for (let c = 0; c < head.length; c++) {
      if (c === vIdx || c === aIdx) continue;
      bIdx = c; break;
    }
    if (bIdx < 0) throw new Error('至少要三列：分组 / 段 / 数值');

    const groupOrder = [];
    const segOrder = [];
    const map = {};
    let skipped = 0;
    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const g = String(row[aIdx] == null ? '' : row[aIdx]).trim();
      const s = String(row[bIdx] == null ? '' : row[bIdx]).trim();
      const v = row[vIdx];
      if (!g || !s || v === '' || v == null || !isNum(v) || +v < 0) { skipped++; continue; }
      if (!map[g]) { map[g] = {}; groupOrder.push(g); }
      if (segOrder.indexOf(s) < 0) segOrder.push(s);
      map[g][s] = (map[g][s] || 0) + +v;
    }
    if (!groupOrder.length) throw new Error('没读到有效行：分组 / 段 都要有名字，数值要 ≥ 0');

    return { groups: groupOrder, segs: segOrder, map, skipped };
  }

  /* 汇总表：段 / 合计 */
  function parseTotals(rows) {
    if (!rows || rows.length < 2) return null;
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    let vIdx = -1;
    for (let c = 1; c < head.length; c++) {
      if (rows.slice(1, 4).every((r) => isNum((r || [])[c]))) { vIdx = c; break; }
    }
    if (vIdx < 0) return null;
    const out = {};
    for (let r = 1; r < rows.length; r++) {
      const k = String((rows[r] || [])[0] == null ? '' : rows[r][0]).trim();
      const v = (rows[r] || [])[vIdx];
      if (!k || !isNum(v)) continue;
      out[k] = (out[k] || 0) + +v;
    }
    return Object.keys(out).length ? out : null;
  }

  /* 组合：两表 + 汇总 → 统一段序与配色 */
  function build(tA, tB, tTotals) {
    const A = parseLong(tA);
    const B = parseLong(tB);
    const totals = parseTotals(tTotals) || {};

    /* 段并集；顺序由 totals 降序，totals 里没有的排在后面（按出现顺序） */
    const segs = [];
    A.segs.forEach((s) => { if (segs.indexOf(s) < 0) segs.push(s); });
    B.segs.forEach((s) => { if (segs.indexOf(s) < 0) segs.push(s); });
    segs.sort((x, y) => {
      const tx = totals[x] == null ? -1 : totals[x];
      const ty = totals[y] == null ? -1 : totals[y];
      if (tx !== ty) return ty - tx;
      return segs.indexOf(x) - segs.indexOf(y);
    });

    const sumOf = (P) => {
      const o = {};
      P.groups.forEach((g) => {
        o[g] = segs.reduce((a, s) => a + ((P.map[g] || {})[s] || 0), 0);
      });
      return o;
    };
    const panelOf = (P) => ({
      names: P.groups,
      totals: sumOf(P),
      matrix: P.groups.map((g) => segs.map((s) => (P.map[g] || {})[s] || 0)),
      skipped: P.skipped,
    });

    const A2 = panelOf(A);
    const B2 = panelOf(B);
    const segTotals = segs.map((s) => {
      if (totals[s] != null) return totals[s];
      let acc = 0;
      A.groups.forEach((g) => { acc += (A.map[g] || {})[s] || 0; });
      B.groups.forEach((g) => { acc += (B.map[g] || {})[s] || 0; });
      return acc;
    });

    return {
      segs, segTotals, panels: [A2, B2],
      nSegs: segs.length,
      grandA: A2.names.reduce((a, g) => a + A2.totals[g], 0),
      grandB: B2.names.reduce((a, g) => a + B2.totals[g], 0),
      hasTotals: Object.keys(totals).length > 0,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(520, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!d || !d.nSegs) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.7;
    }

    /* 图例：底部横排 / 右侧竖排 */
    const legendOn = st.showLegend && st.legendPos !== 'none';
    let legendH = 0, legendW = 0;
    let legendRows = 0;
    if (legendOn && st.legendPos === 'bottom') {
      const lsize = +st.legendSize;
      const unit = (s) => String(s).length * lsize * 0.6 + lsize + 16;
      const avail = W - 40;
      const total = d.segs.reduce((a, s) => a + unit(s), 0);
      const wantCols = +st.legendCols > 0 ? +st.legendCols : d.segs.length;
      let cols = wantCols;
      /* 一行放不下就摊成两行（列数取 ceil(n/rows)） */
      while (cols > 1 && (total / cols) * Math.ceil(d.segs.length / cols) > avail) cols--;
      cols = Math.max(1, cols);
      legendRows = Math.ceil(d.segs.length / cols);
      legendH = legendRows * (lsize + 6) + 8;
    }
    if (legendOn && st.legendPos === 'right') {
      const longest = Math.max.apply(null, d.segs.map((s) => String(s).length));
      legendW = Math.max(56, Math.min(170, 24 + longest * (+st.legendSize) * 0.62));
    }

    const B = (+st.axisSize) + 8 + (+st.panelTitleSize) + 8 + (+st.xLabelRotate ? 22 : 0) + legendH;
    /* 左侧要给「100%」留位置，否则刻度标签会被裁成只剩 % */
    const L = 10 + Math.max(18, String(100).length * (+st.axisSize) * 0.62 + (+st.axisSize) * 0.62);
    const R = 12 + legendW;
    const plotTop = top + (+st.panelTitleSize) + 14;   /* 面板标题单独占一行，避免和柱顶合计撞 */
    const plotBot = H - B;
    const ph = Math.max(40, plotBot - plotTop);
    const pwAll = Math.max(80, W - L - R);
    const panelW = (pwAll - (+st.panelGap || 0)) / 2;

    const Y = (v) => plotBot - (v / 100) * ph;

    const panels = [
      { p: d.panels[0], title: st.titleA, x0: L },
      { p: d.panels[1], title: st.titleB, x0: L + panelW + (+st.panelGap || 0) },
    ];

    /* 柱宽全图统一：取两个面板里最窄槽位算，免得一边胖一边瘦 */
    const minSlot = panelW / Math.max(1, Math.max.apply(null, panels.map((pn) => pn.p.names.length)));
    const sharedBarW = Math.max(3, Math.min(92, minSlot * Math.max(0.2, Math.min(0.95, +st.barWidth))));

    /* Y 轴只在左panel 画 */
    const ticks = Math.max(2, Math.min(10, +st.yTicks || 4));
    for (let k = 0; k <= ticks; k++) {
      const v = (100 / ticks) * k;
      const yy = Y(v);
      out.push('<text x="' + n2(L - 6) + '" y="' + n2(yy + (+st.axisSize) * 0.34) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">' + Math.round(v) + '%</text>');
    }
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');

    panels.forEach((pn, pi) => {
      const P = pn.p;
      const n = Math.max(1, P.names.length);
      const slot = panelW / n;
      const barW = sharedBarW;

      /* 面板标题：单独占标题行，和柱顶合计数分开 */
      out.push('<text x="' + n2(pn.x0 + panelW / 2) + '" y="' + n2(plotTop - (+st.totalSize) - 10)
        + '" font-size="' + st.panelTitleSize + '" fill="' + st.panelTitleColor + '" text-anchor="middle" '
        + 'font-weight="600">' + esc(pn.title) + '</text>');
      /* 面板内的横向网格（不跨越中间缝） */
      for (let k = 1; k <= ticks; k++) {
        const yy = Y((100 / ticks) * k);
        out.push('<line x1="' + n2(pn.x0 + 6) + '" y1="' + n2(yy) + '" x2="' + n2(pn.x0 + panelW - 6)
          + '" y2="' + n2(yy) + '" stroke="#EDF0F5" stroke-width="1"/>');
      }

      /* 基线：两个面板各画一段，中间断开，读者不会以为是一个连续的轴 */
      out.push('<line x1="' + n2(pn.x0) + '" y1="' + n2(plotBot) + '" x2="' + n2(pn.x0 + panelW) + '" y2="'
        + n2(plotBot) + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');

      P.names.forEach((gname, gi) => {
        const cx = pn.x0 + slot * (gi + 0.5);
        const total = P.totals[gname] || 0;
        let acc = 0;
        d.segs.forEach((s, si) => {
          const v = P.matrix[gi][si];
          if (v <= 0 || total <= 0) return;
          const pct = (v / total) * 100;
          const y0 = Y(acc);
          acc += pct;
          const y1 = Y(acc);
          const hh = Math.max(0.4, y0 - y1);
          out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="'
            + n2(hh) + '" fill="' + colorOf(si) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
            + '"><title>' + esc(gname) + ' · ' + esc(s) + '：' + v + '（' + pct.toFixed(1) + '%）</title></rect>');
          if (st.showSegLabel && hh >= +st.thinCut) {
            const fill = isDark(colorOf(si)) ? '#FFFFFF' : '#1F2430';
            const txt = st.segLabelMode === 'value' ? String(Math.round(v))
              : (st.segLabelMode === 'both' ? Math.round(v) + ' / ' + pct.toFixed(0) + '%' : pct.toFixed(0) + '%');
            out.push('<text x="' + n2(cx) + '" y="' + n2(y1 + hh / 2 + (+st.segLabelSize) * 0.36) + '" font-size="'
              + st.segLabelSize + '" fill="' + fill + '" text-anchor="middle">' + txt + '</text>');
          }
        });
        /* 柱顶合计（原始计数，不是 100） */
        if (st.showTotal && total > 0) {
          out.push('<text x="' + n2(cx) + '" y="' + n2(plotTop - 2) + '" font-size="' + st.totalSize
            + '" fill="#8B94A5" text-anchor="middle">' + total + '</text>');
        }
        /* X 标签 */
        const ly = plotBot + (+st.axisSize) + 6;
        if (+st.xLabelRotate) {
          out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize
            + '" fill="' + st.axisColor + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate) + ' '
            + n2(cx) + ' ' + n2(ly) + ')">' + esc(gname) + '</text>');
        } else {
          out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize
            + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(gname) + '</text>');
        }
      });
    });

    /* 底部图例 */
    if (legendOn && st.legendPos === 'bottom') {
      const lsize = +st.legendSize;
      const unit = (s) => String(s).length * lsize * 0.6 + lsize + 16;
      const cols = Math.max(1, Math.ceil(d.segs.length / Math.max(1, legendRows)));
      const rowW = (() => {
        let best = 0;
        for (let rI = 0; rI < legendRows; rI++) {
          let w = 0;
          d.segs.slice(rI * cols, (rI + 1) * cols).forEach((s) => { w += unit(s); });
          best = Math.max(best, w);
        }
        return best;
      })();
      const y0 = plotBot + (+st.axisSize) + (+st.panelTitleSize) + 18;
      for (let rI = 0; rI < legendRows; rI++) {
        const items = d.segs.slice(rI * cols, (rI + 1) * cols);
        let lx = (W - rowW) / 2;
        const ly = y0 + rI * (lsize + 6);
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

    /* 右侧竖排图例 */
    if (legendOn && st.legendPos === 'right') {
      const lh = Math.max(11, (+st.legendSize) + 5);
      const x0 = W - legendW + 6;
      d.segs.forEach((s, si) => {
        const ly = plotTop + si * lh;
        out.push('<rect x="' + n2(x0) + '" y="' + n2(ly) + '" width="' + (+st.legendSize) + '" height="'
          + (+st.legendSize) + '" rx="1.5" fill="' + colorOf(si) + '"/>');
        out.push('<text x="' + n2(x0 + (+st.legendSize) + 5) + '" y="' + n2(ly + (+st.legendSize) * 0.86)
          + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(s) + '</text>');
      });
      legendRows = d.segs.length;
    }

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pwAll, panelW, barW: sharedBarW, panelGap: +st.panelGap || 0, legendRows, legendH };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const rows = ['panel,group,celltype,value,pct_in_group,group_total'];
    d.panels.forEach((P, pi) => {
      P.names.forEach((g, gi) => {
        const tot = P.totals[g] || 1;
        d.segs.forEach((s, si) => {
          const v = P.matrix[gi][si];
          rows.push([pi === 0 ? 'A' : 'B', g, s, v, (v / tot * 100).toFixed(2), P.totals[g]].join(','));
        });
      });
    });
    return rows.join('\n');
  }

  root.PCB = { parseLong, parseTotals, build, render, toCsv, DEFAULT_STYLE, PALETTES, isDark };
})(typeof window !== 'undefined' ? window : globalThis);
