/* 双向分组柱状图内核（diverging stacked bar by sign）
 *
 * 每行是一个「通路 / 功能」，每个物种对它的贡献有正有负：
 * 正值往右堆、负值往左堆（取绝对值），零线居中，左右共用一个尺。
 *
 * 输入（宽表）：
 *   第 1 列＝贡献者名（物种 / 分组），其余每列＝要比较的对象（通路或指标）。
 *   格子里可正可负；0 不占段。
 *
 * 口径：
 *   ① 左右**同一把尺**（xMax = max(正和, |负和|) 取整），所以两侧长度可直接比；
 *   ② 段顺序默认按「该行在全表的合计绝对值」降序，粗的贴零线，细的在外；
 *   ③ 行的顺序默认按数据顺序，也可按正和 / 负和排。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（14 色）',
      colors: ['#2E86AB', '#5BA3C7', '#8FBFD8', '#7FB069', '#A6C48A', '#C9D6A3',
        '#E8A33D', '#F2C14E', '#E07A5F', '#C94F4F', '#9B5B8E', '#B07AA1',
        '#8D6E63', '#B9A38F'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B',
        '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF', '#AEC7E8', '#FFBB78'],
    },
    muted: {
      name: '柔和',
      colors: ['#7D93C4', '#9DB7CE', '#B9CBD9', '#9DBF8B', '#B7CDA8', '#D2DEC4',
        '#D9A05B', '#E4C08A', '#DCA08C', '#C77C7C', '#B08CA0', '#C0A5BE'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    barHeight: 0.62,
    whiteEdge: 0.8,
    segOrder: 'abs-desc',   /* abs-desc | data | abs-asc */
    rowOrder: 'data',       /* data | pos-desc | neg-desc */
    xMax: null,             /* 手动指定单侧最大值 */
    xTicks: 6,              /* 单侧格数 */
    xTitle: 'Percentage of species contributing',
    showGrid: true,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 10,
    labelSize: 10,
    showValue: false,       /* 段内写数值（段够长才写） */
    valueSize: 8,
    thinCut: 28,
    showLegend: true,
    legendSize: 9,
    titleText: '',
    titleSize: 13,
    titleColor: '#2B2F45',
    width: 840,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const fmt = (v) => String(Math.round(+v * 100) / 100);

  function niceMax(v, ticks) {
    if (!(v > 0)) return 1;
    const raw = v / Math.max(1, ticks);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
    return Math.ceil(v / (step * mag)) * step * mag;
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：第 1 列贡献者名，其余每列一个通路 / 指标');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const barNames = head.slice(1).filter((h) => h !== '');
    if (!barNames.length) throw new Error('没认出列：第 2 列起应当是通路名');
    const body = rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('只有表头没有数据行');

    const segs = [];
    const matrix = [];
    let skipped = 0;
    body.forEach((r) => {
      const name = String(r[0] == null ? '' : r[0]).trim();
      const vals = barNames.map((b, i) => (isNum(r[i + 1]) ? +r[i + 1] : 0));
      if (!name || vals.every((v) => v === 0)) { skipped++; return; }
      segs.push(name);
      matrix.push(vals);
    });
    if (!segs.length) throw new Error('每一行都是空的或全 0，画不出来');

    const bars = barNames.map((name, c) => {
      const pos = [];
      const neg = [];
      matrix.forEach((row) => {
        const v = row[c];
        if (v > 0) pos.push(v);
        else if (v < 0) neg.push(-v);
      });
      const posSum = pos.reduce((a, b) => a + b, 0);
      const negSum = neg.reduce((a, b) => a + b, 0);
      const nz = matrix.filter((row, r) => row[c] !== 0).length;
      return { name, posSum, negSum, nz };
    });
    const segAbs = matrix.map((row) => row.reduce((a, v) => a + Math.abs(v), 0));
    return {
      segs, matrix, bars, segAbs,
      nBars: bars.length, nSegs: segs.length,
      maxPos: Math.max.apply(null, bars.map((b) => b.posSum)),
      maxNeg: Math.max.apply(null, bars.map((b) => b.negSum)),
      skipped,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(460, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!data || !data.bars.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let sIdx = data.segs.map((s, i) => i);
    if (st.segOrder === 'abs-desc') sIdx.sort((a, b) => data.segAbs[b] - data.segAbs[a]);
    else if (st.segOrder === 'abs-asc') sIdx.sort((a, b) => data.segAbs[a] - data.segAbs[b]);

    let bIdx = data.bars.map((b, i) => i);
    if (st.rowOrder === 'pos-desc') bIdx.sort((a, b) => data.bars[b].posSum - data.bars[a].posSum);
    else if (st.rowOrder === 'neg-desc') bIdx.sort((a, b) => data.bars[b].negSum - data.bars[a].negSum);

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.9;
    }

    const longest = Math.max.apply(null, data.bars.map((b) => String(b.name).length));
    const L = Math.min(170, Math.max(50, longest * (+st.labelSize) * 0.58 + 12));
    let legendW = 0;
    if (st.showLegend) {
      const lmax = Math.max.apply(null, data.segs.map((s) => String(s).length));
      legendW = Math.max(90, Math.min(230, 22 + lmax * (+st.legendSize) * 0.6));
    }
    const R = 18;
    const B = 44;
    const plotTop = top + 8;
    const plotBot = H - B;
    const ph = plotBot - plotTop;
    const pw = W - L - R - legendW;
    const half = pw / 2;
    const x0 = L + half;

    let xMax = isNum(st.xMax) && +st.xMax > 0 ? +st.xMax
      : niceMax(Math.max(data.maxPos, data.maxNeg) * 1.05, Math.max(2, +st.xTicks || 6));
    const X = (v) => x0 + (v / xMax) * half;

    /* 竖向网格与镜像刻度 */
    const ticks = Math.max(2, Math.min(10, +st.xTicks || 6));
    for (let k = 0; k <= ticks; k++) {
      const v = (xMax / ticks) * k;
      [-1, 1].forEach((dir) => {
        const xx = x0 + dir * (v / xMax) * half;
        if (st.showGrid && k > 0) {
          out.push('<line x1="' + n2(xx) + '" y1="' + n2(plotTop) + '" x2="' + n2(xx) + '" y2="' + n2(plotBot)
            + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
        }
        /* 0 只写一次，且加白描边 —— 否则会被零线穿过 */
        if (v === 0 && dir > 0) return;
        const halo = v === 0 ? ' stroke="#FFFFFF" stroke-width="3" paint-order="stroke"' : '';
        out.push('<text x="' + n2(xx) + '" y="' + n2(plotBot + +st.axisSize + 6) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="middle"' + halo + '>'
          + (dir < 0 && v > 0 ? '-' : '') + Math.round(v) + '</text>');
      });
    }
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
    out.push('<line x1="' + n2(x0) + '" y1="' + n2(plotTop - 4) + '" x2="' + n2(x0) + '" y2="' + n2(plotBot + 4)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');

    /* 条 */
    const slot = ph / data.bars.length;
    const barH = Math.max(5, slot * Math.max(0.2, Math.min(0.95, +st.barHeight)));
    data.bars.forEach((b, bi) => {
      const pos = bIdx.indexOf(bi);
      const yc = plotTop + slot * (pos + 0.5);
      const y = yc - barH / 2;
      let accR = 0;
      let accL = 0;
      sIdx.forEach((si) => {
        const v = data.matrix[si][bi];
        if (v === 0) return;
        const w = (Math.abs(v) / xMax) * half;
        if (v > 0) {
          const x = x0 + accR;
          accR += w;
          out.push('<rect x="' + n2(x) + '" y="' + n2(y) + '" width="' + n2(w) + '" height="' + n2(barH)
            + '" fill="' + colorOf(si) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
            + '"><title>' + esc(b.name) + ' · ' + esc(data.segs[si]) + '：+' + fmt(v) + '</title></rect>');
          if (st.showValue && w > +st.thinCut) {
            out.push('<text x="' + n2(x + w / 2) + '" y="' + n2(yc + st.valueSize * 0.35) + '" font-size="'
              + st.valueSize + '" fill="#2B2F45" text-anchor="middle">' + fmt(v) + '</text>');
          }
        } else {
          accL += w;
          const x = x0 - accL;
          out.push('<rect x="' + n2(x) + '" y="' + n2(y) + '" width="' + n2(w) + '" height="' + n2(barH)
            + '" fill="' + colorOf(si) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
            + '"><title>' + esc(b.name) + ' · ' + esc(data.segs[si]) + '：' + fmt(v) + '</title></rect>');
          if (st.showValue && w > +st.thinCut) {
            out.push('<text x="' + n2(x + w / 2) + '" y="' + n2(yc + st.valueSize * 0.35) + '" font-size="'
              + st.valueSize + '" fill="#2B2F45" text-anchor="middle">' + fmt(v) + '</text>');
          }
        }
      });
      out.push('<text x="' + n2(L - 8) + '" y="' + n2(yc + st.labelSize * 0.35) + '" font-size="' + st.labelSize
        + '" fill="#4A5262" text-anchor="end">' + esc(b.name) + '</text>');
    });

    if (st.xTitle) {
      out.push('<text x="' + n2(L + pw / 2) + '" y="' + n2(plotBot + +st.axisSize + 24) + '" font-size="'
        + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }

    /* 图例：右侧一列，从零线往外的顺序 */
    let legendRows = 0;
    if (legendW > 0) {
      const itemH = Math.max(10, +st.legendSize + 5);
      const perPage = Math.max(1, Math.floor((ph - 6) / itemH));
      const list = sIdx.slice(0, perPage);
      legendRows = list.length;
      const lx = W - legendW + 6;
      list.forEach((si, k) => {
        const ly = plotTop + k * itemH;
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly) + '" width="' + (+st.legendSize) + '" height="'
          + (+st.legendSize) + '" rx="1.5" fill="' + colorOf(si) + '"/>');
        out.push('<text x="' + n2(lx + (+st.legendSize) + 4) + '" y="' + n2(ly + (+st.legendSize) * 0.86)
          + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(data.segs[si]) + '</text>');
      });
      if (data.segs.length > list.length) {
        out.push('<text x="' + n2(lx) + '" y="' + n2(plotBot - 2) + '" font-size="' + (+st.legendSize - 1)
          + '" fill="#8B94A5">…还有 ' + (data.segs.length - list.length) + ' 个</text>');
      }
    }

    out.push('</svg>');
    data.geo = { L, R, legendW, plotTop, plotBot, ph, pw, half, x0, slot, barH, xMax, sIdx, bIdx, legendRows };
    return out.join('');
  }

  function toCsv(data) {
    const rows = ['item,' + data.segs.join(',') + ',pos_sum,neg_sum'];
    data.bars.forEach((b, c) => {
      rows.push([b.name].concat(data.matrix.map((row) => row[c]), [b.posSum, b.negSum]).join(','));
    });
    return rows.join('\n');
  }

  root.DVG = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceMax };
})(typeof window !== 'undefined' ? window : this);
