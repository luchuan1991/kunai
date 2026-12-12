/* 分组堆积柱状图内核（grouped stacked bar + 二次分组色带）
 *
 * 在普通堆积柱上加了「二次再分组」：X 轴还是数据一的每个分组（列），
 * 但顶部多一条色带，把这些分组按数据二归成几个大组（C / T1 / T2），
 * 于是同一大组内的几根柱可以连着看，组间的差异也不会被柱序打乱。
 *
 * 两张表：
 *   数据一：行＝研究对象（变量），列＝分组（列名即 X 轴标签），值＝丰度/计数；
 *   数据二：A 列＝数据一的分组名，B 列＝二次分组名（大组）。
 *   数据二里没提到的分组会单独成组（组名用它自己），并在状态栏报数。
 *
 * 口径：
 *   ① 柱高＝各变量在该分组的原始值累加（不做百分比归一，要看构成比请用百分比堆积柱）；
 *   ② 变量默认按「跨组合计」降序、**最大的贴底**，同一套颜色在每根柱里的顺序一致，
 *      所以横向能追同一个变量的走势；
 *   ③ 色带按大组连续切段：同一大组若被别的组隔断，会出现两段同色（数据顺序如此，不重排）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（20 色循环）',
      colors: ['#3B6BB5', '#E8863B', '#2E9E97', '#4CAF50', '#8E44AD', '#8D6E63',
        '#F48FB1', '#F2D14B', '#9E9D24', '#C79A2E', '#E04F4F', '#5C6BC0',
        '#26A69A', '#7CB342', '#AB47BC', '#A1887F', '#EC407A', '#D4E157',
        '#FFB74D', '#78909C'],
    },
    tab20: {
      name: '分类 20 色',
      colors: ['#1F77B4', '#AEC7E8', '#FF7F0E', '#FFBB78', '#2CA02C', '#98DF8A',
        '#D62728', '#FF9896', '#9467BD', '#C5B0D5', '#8C564B', '#C49C94',
        '#E377C2', '#F7B6D2', '#7F7F7F', '#C7C7C7', '#BCBD22', '#DBDB8D',
        '#17BECF', '#9EDAE5'],
    },
    muted: {
      name: '柔和 20 色',
      colors: ['#7D93C4', '#D9A05B', '#7FA79C', '#96B98D', '#A894BE', '#A38D80',
        '#DFAFC4', '#E3D08B', '#B9B56A', '#C7AE72', '#C98E8E', '#8C9BC4',
        '#84B5AE', '#A8C48F', '#BCA3C9', '#B5A79E', '#D4A3B4', '#DCD98F',
        '#E4C79B', '#A3AFB8'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],            /* 变量逐块取色（按数据一的行序） */
    bandColors: [],        /* 大组逐块取色（按大组首次出现顺序） */
    bandPalette: ['#4DD0E1', '#E040C0', '#F4511E', '#7CB342', '#5C6BC0', '#FFB300', '#8D6E63', '#26A69A'],
    varOrder: 'share-desc',/* share-desc | share-asc | data */
    barWidth: 0.62,
    whiteEdge: 0.8,
    bandHeight: 16,
    bandGap: 3,
    bandPos: 'top',        /* top（原图）| bottom（物种丰度图：色带在轴下方） */
    methodLabel: '',       /* 轴下方再挂一条灰底说明（如 Relative），空则不画 */
    methodHeight: 18,
    showXLabel: true,      /* 样本上千条时关掉 */
    showBand: true,
    bandLabel: true,
    bandLabelSize: 10,
    bandLabelColor: '#FFFFFF',
    showGrid: true,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 10,
    yTitle: 'Y轴',
    yMax: null,
    xLabelSize: 9,
    xLabelRotate: 45,
    percent: false,        /* true＝每根柱归一 100%（分组百分比堆积图） */
    showLegend: false,     /* 旧的「右侧多栏图例」开关，stack_group 用 */
    legendMode: 'cols',    /* cols（多栏，跟着 showLegend）| paged（单栏分页 + 上下翻）| off */
    legendCols: 4,
    legendSize: 7,
    legendSort: 'stack',   /* paged 图例的排序：stack（与柱内顺序一致）| desc | asc | data */
    legendPage: 1,
    pagerSize: 9,
    titleText: '',
    titleSize: 13,
    titleColor: '#2B2F45',
    width: 760,
    height: 600,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const fmt = (v) => {
    const x = +v;
    if (Math.abs(x) >= 100) return String(Math.round(x));
    if (Math.abs(x) >= 10) return String(Math.round(x * 10) / 10);
    return String(Math.round(x * 1000) / 1000);
  };

  function niceMax(v, ticks) {
    if (!(v > 0)) return 1;
    const raw = v / Math.max(1, ticks);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
    return Math.ceil(v / (step * mag)) * step * mag;
  }

  /* ---------------- 解析 ---------------- */
  function parse(t1Rows, t2Rows) {
    if (!t1Rows || t1Rows.length < 2) throw new Error('数据一没有内容：第 1 列变量名，其余每列一个分组');
    const head = (t1Rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const body = t1Rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('数据一只有表头没有数据行');

    const groups = head.slice(1).filter((h) => h !== '');
    if (!groups.length) throw new Error('数据一没认出分组列：第 2 列起应当是分组名（如 C1、T11）');

    const vars = [];
    const matrix = [];
    let skipped = 0;
    body.forEach((r) => {
      const name = String(r[0] == null ? '' : r[0]).trim();
      const vals = groups.map((g, i) => (isNum(r[i + 1]) && +r[i + 1] > 0 ? +r[i + 1] : 0));
      if (!name || vals.reduce((a, b) => a + b, 0) <= 0) { skipped++; return; }
      vars.push(name);
      matrix.push(vals);
    });
    if (!vars.length) throw new Error('数据一每行都是空的或全 0，画不出来');

    /* 数据二：分组 → 大组 */
    const map = new Map();
    let skippedMap = 0;
    if (t2Rows && t2Rows.length) {
      const h2 = (t2Rows[0] || []).map((x) => String(x == null ? '' : x).trim().toLowerCase());
      const looksHead = /^(#?sample_?id|sample|group|分组|组别|name|名称)$/.test(h2[0] || '')
        || /^(category|supergroup|大组|二次分组|group2)$/.test(h2[1] || '');
      (looksHead ? t2Rows.slice(1) : t2Rows).forEach((r) => {
        const g = String((r || [])[0] == null ? '' : r[0]).trim();
        const s = String((r || [])[1] == null ? '' : r[1]).trim();
        if (!g || !s) { skippedMap++; return; }
        map.set(g, s);
      });
    }

    const superOf = groups.map((g) => map.get(g) || g);
    const unMapped = groups.filter((g) => !map.has(g));
    /* 大组按首次出现排序 */
    const supers = [];
    superOf.forEach((s) => { if (supers.indexOf(s) < 0) supers.push(s); });

    /* 色带段：连续同大组才合成一段 */
    const band = [];
    groups.forEach((g, i) => {
      const s = superOf[i];
      const last = band[band.length - 1];
      if (last && last.name === s) last.to = i;
      else band.push({ name: s, from: i, to: i });
    });

    const colTotals = groups.map((g, i) => vars.reduce((a, v, r) => a + matrix[r][i], 0));
    const varTotals = vars.map((v, r) => matrix[r].reduce((a, b) => a + b, 0));
    return {
      vars, groups, matrix, superOf, supers, band,
      varTotals, colTotals,
      nVars: vars.length, nGroups: groups.length, nSupers: supers.length,
      unMapped, skippedMap, skipped,
      maxCol: Math.max.apply(null, colTotals),
      grand: colTotals.reduce((a, b) => a + b, 0),
    };
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(340, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
    const bandColorOf = (si) => (Array.isArray(st.bandColors) && st.bandColors[si])
      || st.bandPalette[si % st.bandPalette.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!data || !data.groups.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* 变量顺序 */
    let vIdx = data.vars.map((v, i) => i);
    if (st.varOrder === 'share-desc') vIdx.sort((a, b) => data.varTotals[b] - data.varTotals[a]);
    else if (st.varOrder === 'share-asc') vIdx.sort((a, b) => data.varTotals[a] - data.varTotals[b]);

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.9;
    }

    const L = 62;
    const R = 18;
    /* 图例带宽：分页图例按最长变量名定，多栏图例按栏数定 */
    const legendOn = data.nVars > 0 && (st.legendMode === 'paged' || (st.legendMode !== 'off' && st.showLegend));
    let legendW = 0;
    if (legendOn) {
      if (st.legendMode === 'paged') {
        const longest = Math.max.apply(null, data.vars.map((v) => String(v).length));
        legendW = Math.max(92, Math.min(240, 24 + longest * (+st.legendSize) * 0.62));
      } else {
        legendW = Math.min(260, 60 + (+st.legendCols || 4) * 62);
      }
    }
    const B = Math.max(48, (+st.xLabelSize) * 3.6);
    const bandH = st.showBand ? +st.bandHeight : 0;
    const bandGap = st.showBand ? +st.bandGap + 6 : 0;
    const bandBottom = st.bandPos === 'bottom';
    const methodH = st.methodLabel ? (+st.methodHeight + 2) : 0;
    const plotTop = top + (bandBottom ? 0 : bandH + bandGap);
    const plotBot = H - B - (bandBottom ? bandH + bandGap + methodH : 0);
    const ph = plotBot - plotTop;
    const pw = W - L - R - legendW;

    const pctMode = !!st.percent;
    let yMax = pctMode ? 100
      : (isNum(st.yMax) && +st.yMax > 0 ? +st.yMax : niceMax(data.maxCol * 1.02, 5));
    if (!pctMode && isNum(st.yMax) && +st.yMax > 0) yMax = +st.yMax;
    const step = yMax / 5;
    const Y = (v) => plotBot - (v / yMax) * ph;

    /* 网格与刻度 */
    for (let k = 0; k <= 5; k++) {
      const v = step * k;
      const yy = Y(v);
      if (st.showGrid) {
        out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<line x1="' + n2(L - 4) + '" y1="' + n2(yy) + '" x2="' + n2(L) + '" y2="' + n2(yy)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(L - 8) + '" y="' + n2(yy + 3.4) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">' + (pctMode ? Math.round(v) + '%' : fmt(v)) + '</text>');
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

    const slot = pw / data.nGroups;
    const barW = Math.max(3, slot * Math.max(0.15, Math.min(0.98, +st.barWidth)));

    /* 二次分组色带 */
    if (st.showBand && bandH > 0) {
      const by = bandBottom ? (plotBot + +st.bandGap) : (top + 2);
      data.band.forEach((b) => {
        /* 色带压在柱子上：从首柱左沿到末柱右沿，两端夹在绘图区内 */
        const x0 = Math.max(L, L + slot * b.from + slot * 0.5 - barW / 2);
        const x1 = Math.min(L + pw, L + slot * b.to + slot * 0.5 + barW / 2);
        const si = data.supers.indexOf(b.name);
        out.push('<rect x="' + n2(x0) + '" y="' + n2(by) + '" width="' + n2(Math.max(2, x1 - x0))
          + '" height="' + bandH + '" fill="' + bandColorOf(si) + '"><title>' + esc(b.name) + '：'
          + esc(data.groups.slice(b.from, b.to + 1).join('、')) + '</title></rect>');
        if (st.bandLabel && (x1 - x0) > 18) {
          out.push('<text x="' + n2((x0 + x1) / 2) + '" y="' + n2(by + bandH * 0.72) + '" font-size="'
            + st.bandLabelSize + '" fill="' + st.bandLabelColor + '" text-anchor="middle" font-weight="600">'
            + esc(b.name) + '</text>');
        }
      });
    }

    /* 轴下方的方法条（如 Relative） */
    if (st.methodLabel && bandBottom) {
      const my = plotBot + bandGap + bandH + 2;
      out.push('<rect x="' + n2(L) + '" y="' + n2(my) + '" width="' + n2(pw) + '" height="'
        + (+st.methodHeight) + '" fill="#E6E6E6" stroke="#B0B0B0" stroke-width="1"/>');
      out.push('<text x="' + n2(L + pw / 2) + '" y="' + n2(my + (+st.methodHeight) * 0.72)
        + '" font-size="' + (+st.bandLabelSize) + '" fill="#333333" text-anchor="middle">'
        + esc(st.methodLabel) + '</text>');
    }

    /* 柱 */
    data.groups.forEach((g, gi) => {
      const cx = L + slot * (gi + 0.5);
      const x = cx - barW / 2;
      let acc = 0;
      const colSum = data.colTotals[gi] || 1;
      vIdx.forEach((vi) => {
        const raw = data.matrix[vi][gi];
        if (raw <= 0) return;
        const v = pctMode ? (raw / colSum) * 100 : raw;
        const y0 = Y(acc);
        acc += v;
        const y1 = Y(acc);
        out.push('<rect x="' + n2(x) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="'
          + n2(Math.max(0.3, y0 - y1)) + '" fill="' + colorOf(vi) + '" stroke="#FFFFFF" stroke-width="'
          + (+st.whiteEdge) + '"><title>' + esc(g) + ' · ' + esc(data.vars[vi]) + '：' + fmt(raw)
          + (pctMode ? '（' + (v).toFixed(1) + '%）' : '') + '</title></rect>');
      });
      /* x 标签 */
      if (!st.showXLabel) return;
      if (+st.xLabelRotate) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(plotBot + 6) + '" font-size="' + st.xLabelSize
          + '" fill="' + st.axisColor + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate)
          + ' ' + n2(cx) + ' ' + n2(plotBot + 6) + ')">' + esc(g) + '</text>');
      } else {
        out.push('<text x="' + n2(cx) + '" y="' + n2(plotBot + st.xLabelSize + 5) + '" font-size="' + st.xLabelSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(g) + '</text>');
      }
    });

    /* ---- 图例 ---- */
    let legendRows = 0;
    let legendPages = 1;
    if (legendW > 0 && st.legendMode === 'paged') {
      /* 单栏分页：一列到底，放不下就翻页；底下给 ▲ 页码 ▼ */
      const itemH = Math.max(10, +st.legendSize + 5);
      const usable = ph - 16;
      const perPage = Math.max(1, Math.floor(usable / itemH));
      let ord = vIdx.slice();
      if (st.legendSort === 'desc') ord = data.vars.map((v, i) => i).sort((a, b) => data.varTotals[b] - data.varTotals[a]);
      else if (st.legendSort === 'asc') ord = data.vars.map((v, i) => i).sort((a, b) => data.varTotals[a] - data.varTotals[b]);
      else if (st.legendSort === 'data') ord = data.vars.map((v, i) => i);
      legendPages = Math.max(1, Math.ceil(ord.length / perPage));
      const page = Math.min(Math.max(1, Math.round(+st.legendPage || 1)), legendPages);
      const slice = ord.slice((page - 1) * perPage, page * perPage);
      legendRows = slice.length;
      const x0 = W - legendW + 8;
      slice.forEach((vi, k) => {
        const ly = plotTop + k * itemH;
        out.push('<rect x="' + n2(x0) + '" y="' + n2(ly) + '" width="' + (+st.legendSize) + '" height="'
          + (+st.legendSize) + '" rx="1.5" fill="' + colorOf(vi) + '"/>');
        out.push('<text x="' + n2(x0 + (+st.legendSize) + 5) + '" y="' + n2(ly + (+st.legendSize) * 0.86)
          + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(data.vars[vi]) + '</text>');
      });
      if (legendPages > 1) {
        const px0 = x0 + 2;
        const py = plotBot - 3;
        out.push('<path d="M' + n2(px0) + ' ' + n2(py - 12) + ' l4.5 -5 l4.5 5 Z" fill="' + st.axisColor + '"/>');
        out.push('<path d="M' + n2(px0) + ' ' + n2(py - 1) + ' l4.5 5 l4.5 -5 Z" fill="' + st.axisColor + '"/>');
        out.push('<text x="' + n2(px0 + 13) + '" y="' + n2(py - 1) + '" font-size="' + (+st.pagerSize)
          + '" fill="' + st.axisColor + '">' + page + ' / ' + legendPages + '</text>');
      }
    } else if (legendW > 0) {
      const n = data.nVars;
      const cols = Math.max(1, Math.min(8, +st.legendCols || 4));
      const perCol = Math.ceil(n / cols);
      legendRows = perCol;
      const x0 = W - legendW + 6;
      const y0 = plotTop;
      const lh = Math.max(9, +st.legendSize + 4);
      vIdx.forEach((vi, k) => {
        const c = Math.floor(k / perCol);
        const r = k % perCol;
        const lx = x0 + c * 62;
        const ly = y0 + r * lh;
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly) + '" width="' + (+st.legendSize) + '" height="'
          + (+st.legendSize) + '" fill="' + colorOf(vi) + '"/>');
        out.push('<text x="' + n2(lx + +st.legendSize + 3) + '" y="' + n2(ly + (+st.legendSize) * 0.85)
          + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(data.vars[vi]) + '</text>');
      });
    }

    out.push('</svg>');
    data.geo = { L, R, plotTop, plotBot, ph, pw, slot, barW, yMax, step, bandTop: top + 2, bandH, vIdx, legendRows, legendPages, legendW, pctMode };
    return out.join('');
  }

  function toCsv(data) {
    /* 逐格明细 + 每根柱的合计，方便核对柱高 */
    const rows = ['variable,group,supergroup,value,group_total,pct_in_group'];
    data.vars.forEach((v, r) => {
      data.groups.forEach((g, c) => {
        const tot = data.colTotals[c] || 1;
        rows.push([v, g, data.superOf[c], data.matrix[r][c], data.colTotals[c],
          (data.matrix[r][c] / tot * 100).toFixed(2)].join(','));
      });
    });
    return rows.join('\n');
  }

  root.SBG = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceMax };
})(typeof window !== 'undefined' ? window : this);
