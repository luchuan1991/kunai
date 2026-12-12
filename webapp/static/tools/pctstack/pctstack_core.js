/* 百分比堆积柱状图内核（100% stacked bar）
 *
 * 每根柱各自归一到 100%，柱高只表示**组内构成**：看细胞类型 / 菌属的占比
 * 怎么随分组变化，不受各组合计大小干扰。
 *
 * 输入（宽表）：第 1 列是变量名，其余每列一个分组；数值填**原始计数**，
 * 百分比由本卡按行（或列，见 transpose）换算。
 *
 * 朝向：
 *   · 默认 bars＝第 1 列的每一行（与平台截图一致），段＝各列；
 *   · 打开「行列互换」则反过来：bars＝列名，段＝行名 —— 等价于平台里先用
 *     「表格置换」再画，省一步。
 *
 * 口径：
 *   ① 分母是**该柱的合计**，不是全表总量；
 *   ② 段顺序默认按「各变量在全部柱上的占比之和」降序，最大的贴底；
 *   ③ 柱顶写合计（n），段内写「值 / 占比%」，格子太矮就不写字，避免糊成一团。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（蓝 / 绿 / 黄 / 红）',
      colors: ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E6BB5', '#4FB3A9',
        '#E07A5F', '#B56576', '#8D6E63', '#6A8CC7', '#C0CA33', '#F06292'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B',
        '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF', '#AEC7E8', '#FFBB78'],
    },
    muted: {
      name: '柔和',
      colors: ['#7D93C4', '#9DBF8B', '#EFC583', '#D98F8F', '#B3A9D0', '#8CC3BC',
        '#DCA08C', '#C08E96', '#A69286', '#8FA9CE', '#CBD38A', '#E0A8C0'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    transpose: false,       /* false＝行作柱（原图）| true＝列作柱（等价表格置换后） */
    rowOrder: 'none',       /* none | total-asc | total-desc */
    segOrder: 'share-desc', /* share-desc（最大贴底）| share-asc | data */
    barWidth: 0.55,
    whiteEdge: 1.2,
    showGrid: true,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 10,
    yTitle: 'Percentage',
    yTicks: 4,              /* 0-100 分几格（4 → 25% 一格） */
    cutFrom: null,          /* 截断轴：从这里（%）开始压缩，null = 不截断 */
    cutTo: null,            /* 压缩到（%）结束；区间 [cutFrom, cutTo] 被压成一条窄带 */
    cutGap: 14,             /* 压缩带的高度（px） */
    cutMark: true,          /* 在 y 轴上画断口斜线 */
    showTopTotal: true,     /* 柱顶写合计 */
    topTotalSize: 9,
    showSegLabel: true,     /* 段内写「值 / 占比」 */
    segLabelSize: 8,
    thinCut: 26,            /* 段高小于这个就不写字 */
    xLabelSize: 9,
    xLabelRotate: 0,
    showLegend: true,
    legendSize: 10,
    titleText: '',
    titleSize: 13,
    titleColor: '#2B2F45',
    width: 760,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const fmtVal = (v) => {
    const x = Math.round(+v * 1000) / 1000;
    return String(x);
  };

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：第 1 列变量名，其余每列一个分组');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const body = rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('只有表头没有数据行');

    const colNames = head.slice(1).filter((h) => h !== '');
    if (!colNames.length) throw new Error('没认出分组列：第 2 列起应当是分组名（如 X1、X2）');

    const rowNames = [];
    const matrix = [];
    let skipped = 0;
    body.forEach((r) => {
      const name = String(r[0] == null ? '' : r[0]).trim();
      const vals = colNames.map((c, i) => (isNum(r[i + 1]) && +r[i + 1] > 0 ? +r[i + 1] : 0));
      if (!name || vals.reduce((a, b) => a + b, 0) <= 0) { skipped++; return; }
      rowNames.push(name);
      matrix.push(vals);
    });
    if (!rowNames.length) throw new Error('每行都是空的或全 0，画不出来');

    return { rowNames, colNames, matrix, nRows: rowNames.length, nCols: colNames.length, skipped };
  }

  /* 按朝向折成「柱 / 段」 */
  function orient(d, transpose) {
    const cats = [];
    let segs = [];
    if (!transpose) {
      segs = d.colNames;
      d.rowNames.forEach((name, r) => {
        const vals = d.matrix[r].slice();
        const total = vals.reduce((a, b) => a + b, 0);
        cats.push({ name, vals, total, pct: vals.map((v) => (v / total) * 100) });
      });
    } else {
      segs = d.rowNames;
      d.colNames.forEach((name, c) => {
        const vals = d.matrix.map((row) => row[c]);
        const total = vals.reduce((a, b) => a + b, 0);
        cats.push({ name, vals, total, pct: vals.map((v) => (v / total) * 100) });
      });
    }
    const segTotals = segs.map((s, i) => cats.reduce((a, c) => a + c.vals[i], 0));
    return {
      segs, cats, segTotals,
      nCats: cats.length, nSegs: segs.length,
      grand: segTotals.reduce((a, b) => a + b, 0),
      maxTotal: Math.max.apply(null, cats.map((c) => c.total)),
    };
  }

  /* ---------------- 渲染 ---------------- */
  function render(parsed, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(380, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const d = parsed.cats ? parsed : orient(parsed, st.transpose);
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!d.cats.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* 段顺序 / 柱顺序 */
    let sIdx = d.segs.map((s, i) => i);
    if (st.segOrder === 'share-desc') sIdx.sort((a, b) => d.segTotals[b] - d.segTotals[a]);
    else if (st.segOrder === 'share-asc') sIdx.sort((a, b) => d.segTotals[a] - d.segTotals[b]);
    let cIdx = d.cats.map((c, i) => i);
    if (st.rowOrder === 'total-asc') cIdx.sort((a, b) => d.cats[a].total - d.cats[b].total);
    if (st.rowOrder === 'total-desc') cIdx.sort((a, b) => d.cats[b].total - d.cats[a].total);

    let y = 10;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(y + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      y += +st.titleSize * 1.9;
    }

    const L = 62;
    const R = 16;
    const B = Math.max(48, (+st.xLabelSize) * (st.xLabelRotate ? 5.2 : 2.2)) + (st.showLegend ? +st.legendSize + 22 : 0);
    const topPad = st.showTopTotal ? +st.topTotalSize + 10 : 10;
    const plotTop = y + topPad;
    const plotBot = H - B;
    const ph = plotBot - plotTop;
    const pw = W - L - R;
    /* 截断轴：把 [cutFrom, cutTo] 压成 cutGap 高的一条窄带，其余两段按比例分剩下的高度 */
    const cutOn = isNum(st.cutFrom) && isNum(st.cutTo) && +st.cutTo > +st.cutFrom
      && +st.cutFrom >= 0 && +st.cutTo <= 100;
    const cF = cutOn ? +st.cutFrom : 0;
    const cT = cutOn ? +st.cutTo : 100;
    const gapH = cutOn ? Math.max(6, +st.cutGap || 14) : 0;
    const lowH = cutOn ? (ph - gapH) * (cF / (100 - (cT - cF))) : ph;
    const highH = cutOn ? (ph - gapH) - lowH : 0;
    const Y = (v) => {
      if (!cutOn) return plotBot - (v / 100) * ph;
      if (v <= cF) return plotBot - (v / cF) * lowH;
      if (v >= cT) return plotBot - lowH - gapH - ((v - cT) / (100 - cT)) * highH;
      /* 落在压缩带里：贴着带的下沿（段会被切开，不会真的把中点画在这里） */
      return plotBot - lowH - gapH;
    };

    /* 网格与刻度 */
    const ticks = Math.max(2, Math.min(10, +st.yTicks || 4));
    const tickVals = cutOn
      ? [0, cF].concat((function () {
        const arr = [cT];
        const step = (100 - cT) / Math.max(1, +st.yTicks || 4);
        for (let k = 1; k <= (+st.yTicks || 4); k++) arr.push(cT + step * k);
        return arr;
      })())
      : Array.from({ length: ticks + 1 }, (__, k) => (100 / ticks) * k);
    tickVals.forEach((v) => {
      const yy = Y(v);
      if (st.showGrid) {
        out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<line x1="' + n2(L - 4) + '" y1="' + n2(yy) + '" x2="' + n2(L) + '" y2="' + n2(yy)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(L - 8) + '" y="' + n2(yy + 3.4) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">' + (v % 1 === 0 ? v : v.toFixed(0)) + '%</text>');
    });
    /* 轴断口：两条斜线压在 [cutFrom, cutTo] 那一段上 */
    if (cutOn && st.cutMark) {
      const gy = plotBot - lowH;
      /* 斜线只画在轴右侧，避免压到轴左的「25%」标签 */
      [-2, 4].forEach((dx) => {
        out.push('<line x1="' + n2(L - 1 + dx) + '" y1="' + n2(gy + 1) + '" x2="' + n2(L + 6 + dx) + '" y2="'
          + n2(gy + gapH - 1) + '" stroke="#FFFFFF" stroke-width="4"/>');
        out.push('<line x1="' + n2(L - 1 + dx) + '" y1="' + n2(gy + 1) + '" x2="' + n2(L + 6 + dx) + '" y2="'
          + n2(gy + gapH - 1) + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
      });
    }
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="' + n2(L - 44) + '" y="' + n2(ty) + '" font-size="' + (st.axisSize + 1)
        + '" fill="' + st.axisColor + '" text-anchor="middle" transform="rotate(-90 ' + n2(L - 44) + ' '
        + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 柱 */
    const slot = pw / d.cats.length;
    const barW = Math.max(4, slot * Math.max(0.15, Math.min(0.98, +st.barWidth)));
    d.cats.forEach((c, ci) => {
      const pos = cIdx.indexOf(ci);
      const cx = L + slot * (pos + 0.5);
      const x = cx - barW / 2;
      let acc = 0;
      sIdx.forEach((si) => {
        const p = c.pct[si];
        if (p <= 0) return;
        /* 段的上下边；跨过截断带时拆成「下段 + 上段」两块，中间留出断口 */
        const v0 = acc;
        const v1 = acc + p;
        acc = v1;
        const parts = [];
        if (!cutOn) {
          parts.push([v0, v1]);
        } else if (v1 <= cF) {
          parts.push([v0, v1]);
        } else if (v0 >= cT) {
          parts.push([v0, v1]);
        } else {
          if (v0 < cF) parts.push([v0, cF]);
          if (v1 > cT) parts.push([cT, v1]);
        }
        const col = colorOf(si);
        parts.forEach((pp, pi) => {
          const y0 = Y(pp[0]);
          const y1 = Y(pp[1]);
          const hh = Math.max(0.4, y0 - y1);
          out.push('<rect x="' + n2(x) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="' + n2(hh)
            + '" fill="' + col + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
            + '"><title>' + esc(c.name) + ' · ' + esc(d.segs[si]) + '：' + fmtVal(c.vals[si])
            + '（' + p.toFixed(1) + '%）</title></rect>');
          if (st.showSegLabel && hh >= +st.thinCut && pi === 0) {
            const midY = (y0 + y1) / 2;
            const fill = isDark(col) ? '#FFFFFF' : '#1F2430';
            if (hh >= +st.thinCut + 12) {
              out.push('<text x="' + n2(cx) + '" y="' + n2(midY - 1) + '" font-size="' + st.segLabelSize
                + '" fill="' + fill + '" text-anchor="middle">' + fmtVal(c.vals[si]) + '</text>');
              out.push('<text x="' + n2(cx) + '" y="' + n2(midY + +st.segLabelSize + 1) + '" font-size="'
                + st.segLabelSize + '" fill="' + fill + '" text-anchor="middle">' + p.toFixed(1) + '%</text>');
            } else {
              out.push('<text x="' + n2(cx) + '" y="' + n2(midY + st.segLabelSize * 0.36) + '" font-size="'
                + st.segLabelSize + '" fill="' + fill + '" text-anchor="middle">' + p.toFixed(1) + '%</text>');
            }
          }
        });
      });
      /* 柱顶合计 */
      if (st.showTopTotal) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(plotTop - 6) + '" font-size="' + st.topTotalSize
          + '" fill="#2B2F45" text-anchor="middle">' + fmtVal(c.total) + '</text>');
      }
      /* x 标签 */
      if (+st.xLabelRotate) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(plotBot + 6) + '" font-size="' + st.xLabelSize
          + '" fill="' + st.axisColor + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate)
          + ' ' + n2(cx) + ' ' + n2(plotBot + 6) + ')">' + esc(c.name) + '</text>');
      } else {
        out.push('<text x="' + n2(cx) + '" y="' + n2(plotBot + st.xLabelSize + 5) + '" font-size="' + st.xLabelSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(c.name) + '</text>');
      }
    });

    /* 图例（底部居中，按宽度折行） */
    let legendRows = 0;
    if (st.showLegend) {
      const items = sIdx.map((i) => ({ name: d.segs[i], c: colorOf(i) }));
      const unitOf = (it) => it.name.length * st.legendSize * 0.6 + st.legendSize + 16;
      const boxW = W - 30;
      let per = 1;
      let acc = 0;
      for (let k = 0; k < items.length; k++) {
        if (acc + unitOf(items[k]) > boxW) break;
        acc += unitOf(items[k]);
        per++;
      }
      per = Math.max(1, per - 1);
      const rows = Math.ceil(items.length / per);
      per = Math.ceil(items.length / rows);
      legendRows = rows;
      for (let r = 0; r < rows; r++) {
        const rowItems = items.slice(r * per, (r + 1) * per);
        const totalW = rowItems.reduce((a, it) => a + unitOf(it), 0);
        let lx = (W - totalW) / 2;
        const ly = plotBot + (+st.xLabelSize) * (st.xLabelRotate ? 5.2 : 2.2) + 4 + r * (st.legendSize + 6);
        rowItems.forEach((it) => {
          out.push('<rect x="' + n2(lx) + '" y="' + n2(ly) + '" width="' + st.legendSize + '" height="'
            + st.legendSize + '" fill="' + it.c + '"/>');
          out.push('<text x="' + n2(lx + st.legendSize + 4) + '" y="' + n2(ly + st.legendSize * 0.86)
            + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(it.name) + '</text>');
          lx += unitOf(it);
        });
      }
    }

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, slot, barW, sIdx, cIdx, legendRows,
      transpose: !!st.transpose, cutOn, cF, cT, gapH, lowH, highH, yTicksLabel: tickVals };
    /* 传进来的是原始解析结果时，把几何也挂回它身上，调用方（页面/自检）才拿得到 */
    if (parsed !== d) parsed.geo = d.geo;
    return out.join('');
  }

  /* 段内文字取白还是取深色：按 WCAG 相对亮度算两种配色的对比度，取大的那个 */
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
  /* 返回 true 表示这块底色太深、应该用白字 */
  function isDark(hex) {
    const L = lum(hex);
    const cWhite = 1.05 / (L + 0.05);          /* 与白字 #FFFFFF 的对比度 */
    const cDark = (L + 0.05) / 0.0725;         /* 与深字 #1F2430（L≈0.0225）的对比度 */
    return cWhite > cDark;
  }

  function toCsv(d) {
    const lines = ['category,total,' + d.segs.join(',') + ',' + d.segs.map((s) => s + '_pct').join(',')];
    d.cats.forEach((c) => {
      lines.push([c.name, c.total].concat(c.vals, c.pct.map((p) => p.toFixed(2))).join(','));
    });
    return lines.join('\n');
  }

  root.PCS = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, orient, render, toCsv, isDark };
})(typeof window !== 'undefined' ? window : this);
