/* 堆积条形图内核（horizontal 100% stacked bar，长表三列）
 *
 * 输入：3 列 N 行——两列文字 + 一列数值（AB 两列谁是「变量」由参数 axis 决定）。
 *   axis='b'（默认）：B 列作 Y 轴（每行一条），A 列作分段——示例数据的朝向；
 *   axis='a'：A 列作 Y 轴，B 列分段——AB 换位后的朝向。
 * 每一条各自归一到 100%，x 轴 0–100%，只比组内构成。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（p1–p5 紫→绿）',
      colors: ['#B39DDB', '#9FA8DA', '#EF9A9A', '#FFB74D', '#66BB6A', '#4DB6AC', '#4FC3F7', '#BA68C8'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B', '#E377C2', '#7F7F7F'],
    },
    muted: {
      name: '柔和',
      colors: ['#B3A9D0', '#A8B6CE', '#E0A8A8', '#EFC583', '#9DBF8B', '#8CC3BC', '#9CCBD6', '#C9A6C4'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    axis: 'b',              /* b＝B 列作 Y 轴（默认）| a＝A 列作 Y 轴 */
    barHeight: 0.62,
    whiteEdge: 1,
    showPct: false,         /* 段内写百分比 */
    pctSize: 8,
    thinCut: 26,
    xMax: 100,
    xTicks: 5,              /* 0/25/50/75/100 */
    xTitle: 'Percentage of cells(%)',
    showGrid: true,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 10,
    labelSize: 11,
    rowOrder: 'data',       /* data | asc | desc（按合计，几乎都一样，主要给个排序口子） */
    segOrder: 'data',       /* data（按 A 列顺序，与原图一致）| share-desc | share-asc */
    showLegend: true,
    legendSize: 10,
    legendPos: 'right',     /* right | bottom */
    titleText: '',
    titleSize: 13,
    titleColor: '#2B2F45',
    width: 780,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const fmt = (v) => String(Math.round(+v * 1000) / 1000);

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：需要 3 列（两列文字 + 一列数值）');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const body = rows.slice(1).filter((r) => r && (String(r[0] == null ? '' : r[0]).trim() !== ''
      || String(r[1] == null ? '' : r[1]).trim() !== ''));
    if (!body.length) throw new Error('只有表头没有数据行');

    const recs = [];
    let skipped = 0;
    body.forEach((r) => {
      const a = String(r[0] == null ? '' : r[0]).trim();
      const b = String(r[1] == null ? '' : r[1]).trim();
      const v = r[2];
      if (!a || !b || !isNum(v) || +v < 0) { skipped++; return; }
      recs.push({ a, b, v: +v });
    });
    if (!recs.length) throw new Error('没读到有效行：前两列要有名字，第三列要 ≥ 0');

    const uniq = (key) => {
      const out = [];
      recs.forEach((r) => { if (out.indexOf(r[key]) < 0) out.push(r[key]); });
      return out;
    };
    return { recs, aNames: uniq('a'), bNames: uniq('b'), skipped, cols: head };
  }

  /* 按 axis 折成「条 / 段」 */
  function orient(d, axis) {
    const barsAreB = (axis || 'b') === 'b';
    const barNames = barsAreB ? d.bNames : d.aNames;
    const segNames = barsAreB ? d.aNames : d.bNames;
    const cells = new Map();
    d.recs.forEach((r) => {
      const bar = barsAreB ? r.b : r.a;
      const seg = barsAreB ? r.a : r.b;
      const k = bar + '\u0001' + seg;
      cells.set(k, (cells.get(k) || 0) + r.v);
    });
    const bars = barNames.map((name) => {
      const vals = segNames.map((s) => cells.get(name + '\u0001' + s) || 0);
      const total = vals.reduce((a, b) => a + b, 0);
      return { name, vals, total, pct: vals.map((v) => (total ? v / total * 100 : 0)) };
    });
    const segTotals = segNames.map((s, i) => bars.reduce((a, b) => a + b.vals[i], 0));
    return {
      bars, segNames, segTotals,
      nBars: bars.length, nSegs: segNames.length,
      grand: segTotals.reduce((a, b) => a + b, 0),
      axis: barsAreB ? 'b' : 'a',
    };
  }

  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(300, +st.height || DEFAULT_STYLE.height);
    const o = d.bars ? d : orient(d, st.axis);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!o.bars.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let segIdx = o.segNames.map((s, i) => i);
    if (st.segOrder === 'share-desc') segIdx.sort((a, b) => o.segTotals[b] - o.segTotals[a]);
    else if (st.segOrder === 'share-asc') segIdx.sort((a, b) => o.segTotals[a] - o.segTotals[b]);

    let barIdx = o.bars.map((b, i) => i);
    if (st.rowOrder === 'asc') barIdx.sort((a, b) => o.bars[a].total - o.bars[b].total);
    else if (st.rowOrder === 'desc') barIdx.sort((a, b) => o.bars[b].total - o.bars[a].total);

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.9;
    }

    /* 左侧留出条名，右侧留图例（竖排） */
    const longest = Math.max.apply(null, o.bars.map((b) => String(b.name).length));
    const cjk = /[\u4e00-\u9fff]/.test(o.bars.map((b) => String(b.name)).join(''));
    const L = Math.min(150, Math.max(40, longest * (+st.labelSize) * (cjk ? 1.0 : 0.58) + 12));
    let legendW = 0;
    if (st.showLegend && st.legendPos === 'right') {
      const lmax = Math.max.apply(null, o.segNames.map((s) => String(s).length));
      legendW = Math.max(46, Math.min(180, 20 + lmax * (+st.legendSize) * 0.62));
    }
    const R = 16;
    const B = 34 + (st.showLegend && st.legendPos === 'bottom' ? +st.legendSize + 16 : 0);
    const plotTop = top + 8;
    const plotBot = H - B;
    const ph = plotBot - plotTop;
    const pw = W - L - R - legendW;
    const xMax = isNum(st.xMax) && +st.xMax > 0 ? +st.xMax : 100;
    const X = (v) => L + (v / xMax) * pw;

    /* 网格与刻度 */
    const ticks = Math.max(2, Math.min(10, +st.xTicks || 5));
    for (let k = 0; k <= ticks; k++) {
      const v = (xMax / ticks) * k;
      const xx = X(v);
      if (st.showGrid) {
        out.push('<line x1="' + n2(xx) + '" y1="' + n2(plotTop) + '" x2="' + n2(xx) + '" y2="' + n2(plotBot)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<text x="' + n2(xx) + '" y="' + n2(plotBot + +st.axisSize + 6) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="middle">' + Math.round(v) + '</text>');
    }
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
    if (st.xTitle) {
      out.push('<text x="' + n2(L + pw / 2) + '" y="' + n2(plotBot + +st.axisSize + 24) + '" font-size="'
        + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }

    /* 条：第一条在最上 */
    const slot = ph / o.bars.length;
    const barH = Math.max(5, slot * Math.max(0.2, Math.min(0.95, +st.barHeight)));
    o.bars.forEach((b, bi) => {
      const pos = barIdx.indexOf(bi);
      const yc = plotTop + slot * (pos + 0.5);
      const y = yc - barH / 2;
      let acc = 0;
      segIdx.forEach((si) => {
        const p = b.pct[si];
        if (p <= 0) return;
        const x0 = X(acc);
        acc += p;
        const x1 = X(acc);
        out.push('<rect x="' + n2(x0) + '" y="' + n2(y) + '" width="' + n2(Math.max(0.4, x1 - x0))
          + '" height="' + n2(barH) + '" fill="' + colorOf(si) + '" stroke="#FFFFFF" stroke-width="'
          + (+st.whiteEdge) + '"><title>' + esc(b.name) + ' · ' + esc(o.segNames[si]) + '：' + fmt(b.vals[si])
          + '（' + p.toFixed(1) + '%）</title></rect>');
        if (st.showPct && (x1 - x0) >= +st.thinCut) {
          out.push('<text x="' + n2((x0 + x1) / 2) + '" y="' + n2(yc + st.pctSize * 0.35) + '" font-size="'
            + st.pctSize + '" fill="#2B2F45" text-anchor="middle">' + p.toFixed(1) + '%</text>');
        }
      });
      out.push('<text x="' + n2(L - 8) + '" y="' + n2(yc + st.labelSize * 0.35) + '" font-size="' + st.labelSize
        + '" fill="#4A5262" text-anchor="end">' + esc(b.name) + '</text>');
    });

    /* 图例 */
    if (st.showLegend) {
      const items = segIdx.map((si) => ({ name: o.segNames[si], c: colorOf(si) }));
      if (st.legendPos === 'right') {
        const x0 = W - legendW + 6;
        const perCol = items.length;
        const lh = Math.max(11, +st.legendSize + 5);
        const startY = plotTop + (ph - perCol * lh) / 2;
        items.forEach((it, k) => {
          const ly = startY + k * lh;
          out.push('<rect x="' + n2(x0) + '" y="' + n2(ly) + '" width="' + st.legendSize + '" height="'
            + st.legendSize + '" rx="1.5" fill="' + it.c + '"/>');
          out.push('<text x="' + n2(x0 + st.legendSize + 4) + '" y="' + n2(ly + st.legendSize * 0.86)
            + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(it.name) + '</text>');
        });
      } else {
        const unitOf = (it) => it.name.length * st.legendSize * 0.62 + st.legendSize + 16;
        const total = items.reduce((a, it) => a + unitOf(it), 0);
        let lx = (W - total) / 2;
        const ly = H - 10;
        items.forEach((it) => {
          out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.85) + '" width="' + st.legendSize
            + '" height="' + st.legendSize + '" fill="' + it.c + '"/>');
          out.push('<text x="' + n2(lx + st.legendSize + 4) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
            + '" fill="#2B2F45">' + esc(it.name) + '</text>');
          lx += unitOf(it);
        });
      }
    }

    out.push('</svg>');
    o.geo = { L, R, legendW, plotTop, plotBot, ph, pw, slot, barH, xMax, segIdx, barIdx };
    if (d !== o) d.geo = o.geo;   /* 传的是原始解析结果时，把几何挂回去，调用方拿得到 */
    return out.join('');
  }

  function toCsv(o) {
    const rows = ['bar,' + o.segNames.join(',') + ',total'];
    o.bars.forEach((b) => {
      rows.push([b.name].concat(b.vals, [b.total]).join(','));
    });
    return rows.join('\n');
  }

  root.HBP = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, orient, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
