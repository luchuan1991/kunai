/* 折线面积图内核（faceted line-area chart）
 *
 * 形态（对齐平台卡片）：
 *   每个系列各占一块横向面板，面板并排、共用一根 y 轴与同一条基线；
 *   面积自基线填到折线，折线上再压一条同色深描边；
 *   每块面板下方各自重复一遍 x 轴类别标签；图例竖排在右侧。
 *
 * 口径（从平台截图实测反推）：
 *   y 轴 0~90、步长 10，基线 y=674、每 10 单位 52.5 px；
 *   三块面板的基线完全相同、共用同一根 y 轴（不是各自归一化）。
 *   填充 = 基色 alpha 0.72 叠白（0.72×#490A5F+0.28×白 = #7B4D8C，实测一致），
 *   折线描边 = 同一个基色、不透明。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    /* 原图配色：基色（描边用的那个），填充会按 fillAlpha 自动变浅 */
    original: {
      name: '原图配色',
      colors: ['#490A5F', '#4DBAC3', '#DFEE38', '#E4744A', '#6B8FD6',
        '#C05CA6', '#7FA84A', '#B03A3A'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    deep: {
      name: '沉稳六色',
      colors: ['#3B4C7A', '#2E7D8F', '#7A8B3B', '#8F5B3B', '#6B4A8F', '#3B7A5A'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    fillAlpha: 0.72,      /* 实测口径：0.72 基色 + 0.28 白 */
    lineWidth: 1.6,
    grid: true,
    gridColor: '#E4E4E4',
    axisColor: '#9A9A9A',
    axisWidth: 1,
    yHeadroom: 1.5,       /* 轴上限 = 数据最大值 × 1.5 再取整（60 → 90，与原图一致） */
    yStart: 0,            /* 纵轴起点；0 为原图口径 */
    tickSize: 10,
    tickColor: '#4A4A4A',
    xLabel: true,
    xLabelSize: 10,
    gapFrac: 0.20,        /* 面板间空隙占单块槽宽的比例（实测 34/165 ≈ 0.21） */
    legend: true,
    legendSize: 11,
    legendPos: 'right',   /* right | none */
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 980,
    height: 440,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);

  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => {
      const n = Math.max(0, Math.min(255, Math.round(v)));
      return ('0' + n.toString(16)).slice(-2);
    }).join('');
  }
  /* 基色按 alpha 叠白 —— 与原图的填充口径一致 */
  function fade(hex, alpha) {
    const c = hex2rgb(hex);
    return rgb2hex(c.map((v) => v * alpha + 255 * (1 - alpha)));
  }
  function fmtTick(v) {
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    return String(Math.round(v * 100) / 100);
  }
  /* 整齐步长 1/2/2.5/5 × 10^k */
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10);
  }

  /* 宽表：第一列 x 类别名，其余每列一个系列 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : r));
    if (!rows.length) return { cats: [], series: [], nSeries: 0, nCat: 0, skipped: 0, empty: true };

    const head = rows[0] || [];
    /* 第一行第二列是文字 → 当表头；是数值 → 无表头，系列自动命名 */
    const hasHead = head.length >= 2 && !isNum(head[1]);
    const body = hasHead ? rows.slice(1) : rows;
    const nCol = Math.max(...rows.map((r) => r.length));

    const cats = [];
    const series = [];
    let skipped = 0;
    for (let j = 1; j < nCol; j++) {
      series.push({ name: hasHead ? String(head[j] == null ? '' : head[j]).trim() || ('S' + j) : 'S' + j, vals: [] });
    }
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; return; }
      cats.push(nm);
      series.forEach((s, k) => {
        const raw = r[k + 1];
        s.vals.push(isNum(raw) ? +raw : NaN);
      });
    });

    let vmax = 0;
    let vmin = 0;
    series.forEach((s) => s.vals.forEach((v) => {
      if (!isFinite(v)) return;
      if (v > vmax) vmax = v;
      if (v < vmin) vmin = v;
    }));

    return {
      cats, series, nSeries: series.length, nCat: cats.length,
      vmax, vmin, skipped, empty: !cats.length || !series.length,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 980);
    const H = Math.max(200, +st.height || 440);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    const n = data.nSeries;
    const m = data.nCat;

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（第一列 x 类别，其余每列一个系列）</text></svg>');
      return out.join('');
    }

    /* ---- 纵轴范围与刻度 ---- */
    let top = data.vmax;
    if (!(top > 0)) top = 1;
    const hr = isFinite(+st.yHeadroom) && +st.yHeadroom > 1 ? +st.yHeadroom : 1;
    const want = top * hr;
    const step = niceStep(want, 9);
    const yMax = Math.max(step, Math.ceil(want / step - 1e-9) * step);
    const yMin = isFinite(+st.yStart) ? +st.yStart : 0;
    const span = Math.max(1e-9, yMax - yMin);
    const ticks = [];
    for (let v = yMin; v <= yMax + 1e-9; v += step) ticks.push(+v.toFixed(10));

    /* ---- 版面 ---- */
    let padT = 16;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (padT + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      padT += st.titleSize * 1.9;
    }
    /* 左侧给 y 刻度留位：按最长标签估宽 */
    const labW = Math.max(...ticks.map((t) => fmtTick(t).length)) * st.tickSize * 0.62;
    const padL = Math.ceil(labW + 14);
    const legendW = st.legend
      ? Math.max(40, Math.max(...data.series.map((s) => s.name.length)) * st.legendSize * 0.62 + 26)
      : 0;
    const padR = legendW + 14;
    const padB = st.xLabel ? st.xLabelSize * 2.1 : 10;

    const plotW = Math.max(60, W - padL - padR);
    const plotH = Math.max(40, H - padT - padB);
    const baseY = padT + plotH;
    const py = (v) => baseY - ((v - yMin) / span) * plotH;

    /* ---- 网格与轴 ---- */
    if (st.grid) {
      ticks.forEach((v) => {
        if (Math.abs(v - yMin) < 1e-9) return;   /* 基线由轴线画，不重复 */
        const y = py(v);
        out.push('<line x1="' + padL + '" y1="' + y.toFixed(2) + '" x2="' + (padL + plotW).toFixed(2)
          + '" y2="' + y.toFixed(2) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      });
    }
    /* 纵轴刻度标签 */
    ticks.forEach((v) => {
      out.push('<text x="' + (padL - 8) + '" y="' + (py(v) + st.tickSize * 0.36).toFixed(2)
        + '" font-size="' + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="end">'
        + fmtTick(v) + '</text>');
    });
    out.push('<line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + baseY
      + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
    out.push('<line x1="' + padL + '" y1="' + baseY + '" x2="' + (padL + plotW).toFixed(2) + '" y2="' + baseY
      + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');

    /* ---- 面板与面积 ---- */
    const gapFrac = Math.max(0, Math.min(0.6, +st.gapFrac || 0));
    const slotW = plotW / n;
    const bandW = slotW * (1 - gapFrac);
    const bands = [];

    data.series.forEach((s, si) => {
      const x0 = padL + slotW * si + slotW * gapFrac / 2;
      const stepX = m > 1 ? bandW / (m - 1) : 0;
      const px = (i) => (m > 1 ? x0 + stepX * i : x0 + bandW / 2);
      const base = pal.colors[si % pal.colors.length];
      const fill = fade(base, Math.max(0, Math.min(1, +st.fillAlpha)));

      /* 折线点：缺值断口（连续段分别成面） */
      let seg = [];
      const segs = [];
      s.vals.forEach((v, i) => {
        if (isFinite(v)) seg.push([px(i), py(v)]);
        else if (seg.length) { segs.push(seg); seg = []; }
      });
      if (seg.length) segs.push(seg);

      segs.forEach((pts) => {
        if (!pts.length) return;
        const d = ['M' + pts[0][0].toFixed(2) + ' ' + baseY.toFixed(2)]
          .concat(pts.map((p) => 'L' + p[0].toFixed(2) + ' ' + p[1].toFixed(2)))
          .concat(['L' + pts[pts.length - 1][0].toFixed(2) + ' ' + baseY.toFixed(2), 'Z']).join(' ');
        out.push('<path d="' + d + '" fill="' + fill + '" stroke="none"/>');
        if (st.lineWidth > 0 && pts.length > 1) {
          const dl = 'M' + pts.map((p) => p[0].toFixed(2) + ' ' + p[1].toFixed(2)).join(' L');
          out.push('<path d="' + dl + '" fill="none" stroke="' + base + '" stroke-width="'
            + st.lineWidth + '" stroke-linejoin="round" stroke-linecap="round"/>');
        }
      });

      /* x 轴类别标签：每块面板各自重复一遍 */
      if (st.xLabel) {
        data.cats.forEach((c, i) => {
          out.push('<text x="' + px(i).toFixed(2) + '" y="' + (baseY + st.xLabelSize * 1.5).toFixed(2)
            + '" font-size="' + st.xLabelSize + '" fill="' + st.tickColor + '" text-anchor="middle">'
            + esc(c) + '</text>');
        });
      }
      bands.push({ x0, w: bandW, name: s.name });
    });

    /* ---- 图例（右侧竖排） ---- */
    if (st.legend) {
      const sw = Math.max(8, st.legendSize * 0.85);
      const itemH = st.legendSize * 1.7;
      const lgH = n * itemH;
      let ly = padT + Math.max(0, (plotH - lgH) / 2) + itemH / 2;
      const lx = W - padR + 8;
      data.series.forEach((s, si) => {
        const base = pal.colors[si % pal.colors.length];
        out.push('<rect x="' + lx.toFixed(2) + '" y="' + (ly - sw / 2).toFixed(2) + '" width="' + sw
          + '" height="' + sw + '" fill="' + fade(base, Math.max(0, Math.min(1, +st.fillAlpha)))
          + '" stroke="' + base + '" stroke-width="0.8"/>');
        out.push('<text x="' + (lx + sw + 6).toFixed(2) + '" y="' + (ly + st.legendSize * 0.36).toFixed(2)
          + '" font-size="' + st.legendSize + '" fill="#333333">' + esc(s.name) + '</text>');
        ly += itemH;
      });
    }

    out.push('</svg>');
    data.yMax = yMax;
    data.yStep = step;
    data.ticks = ticks;
    data.bands = bands;
    return out.join('');
  }

  function toCsv(data) {
    const head = ['Name'].concat(data.series.map((s) => s.name));
    const lines = [head.join(',')];
    data.cats.forEach((c, i) => {
      lines.push([c].concat(data.series.map((s) => (isFinite(s.vals[i]) ? s.vals[i] : ''))).join(','));
    });
    return lines.join('\n');
  }

  root.FLA = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, fade, niceStep };
})(typeof window !== 'undefined' ? window : this);
