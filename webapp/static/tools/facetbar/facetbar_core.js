/* 分组分面条形图（faceted horizontal bar chart）
 *
 * 一张图切成 N 个并排小面板，每个面板是一列数据（facet）；
 * 面板之间共用 y 轴（一行一个观测），但 x 轴各自独立缩放 —— 这是它跟
 * 普通分组柱状图最本质的区别：数值量级差十倍的两个指标也能并排放。
 *
 * 版式（对齐平台原卡片「分组分面条形图 / Nature」）
 * ------------------------------------
 *   实测截图 1752×737（图形区 x 30~1145, y 265~650）。按截图像素 1:1 建设计稿，
 *   画布 1130×400：
 *     首个面板左边框 x=30，面板宽 61.5、间隙 6.2（周期 67.7），15 个面板
 *     标题条高 22（灰底 #cdcdcd + 1px 深框），下面绘图区高 328
 *     22 行 → 行距 14.909；条高 11 → 条高比 0.737
 *     横网格打在**每行中心**（不是行边界），竖网格打在 x 刻度上，
 *     两者都是 #e6eaf3，横线因落在半像素上才显浅
 *     y 轴只有第一个面板左侧有数字 1..22，外加 4px 短刻度（#bfc1c4）
 *     x 轴每个面板各自一排刻度，标签旋转 -90° 竖排
 *   绘图区对齐平均像素差 1.9 左右（文字抗锯齿为主）。
 *
 * 关于 x 轴上限
 * ------------------------------------
 *   原卡 15 个面板的上限是 300/200/90/120/200/120/900/200/400/400/150/400/400/300/90，
 *   逐个核对过：取 step = nice(max/3)（nice ∈ {1,2,3,5}×10^k 取最近），
 *   再 vmax = step·ceil(max/step)，15 个面板无一例外全部命中。
 *   所以默认 axisMode='auto' 就能还原，需要锁死时传 axisMax 数组。
 *
 * 数据形状（与卡片说明一致）
 * ------------------------------------
 *   A 列 y 轴坐标（不重复）、B 列组内分组（文字）、后面每列一个 facet。
 *   一行一个观测，一个观测在多个 facet 里都有值；同行的所有 facet 共用一个组别
 *   （原卡就是这样：第 1 行全是 B cell，第 5 行全是 NK cell）。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL，导出即矢量）。
 */
(function (root) {
  'use strict';

  /* ---------- 设计稿几何 ---------- */
  const DW = 1130, DH = 400;
  const PX0 = 30;                 /* 首个面板左边框 */
  const TITLE_TOP = 10.5;         /* 标题条顶边（落在整像素中心） */
  const TITLE_H = 21.5;           /* 标题条高（布局用） */
  const TITLE_BAR_H = 21.75;      /* 标题条底色框略高 0.25，让底线压在整像素上 */
  const PLOT_PAD = 1;             /* 最后一行下方留 1px（原卡就是这样） */
  const ROW_H = 14.95;            /* 行距（22 行 → 328.9） */
  const PANEL_W = 61;             /* 面板宽（含框，线中心距） */
  const GAP = 6.2;                /* 面板间距 */
  const PERIOD = 67.714;          /* 原卡 (1008-60)/14 */

  const PALETTE = ['#ff876e', '#63d4a5', '#a87cff', '#ff95de',
                   '#c94c4c', '#4ed9e0', '#ffdd7d', '#303030'];

  const DEFAULT_STYLE = {
    width: DW, height: DH, bg: '#ffffff',

    /* ---- 图表设置 ---- */
    rowH: ROW_H,
    barRatio: 0.737,              /* 条高 / 行距，原卡 11/14.909 */
    barAlpha: 1,
    panelStroke: '#1f1f1f',
    panelStrokeW: 1,
    panelFill: '#ffffff',
    gridOn: true,
    gridColor: '#e6eaf3',
    gridW: 1,

    /* ---- 标题设置（面板标题条） ---- */
    facetTitleOn: true,
    facetTitleFill: '#cdcdcd',
    facetTitleColor: '#111111',
    facetTitleSize: 10.5,
    facetTitleSpacing: 0.55,
    facetTitleBold: true,

    /* ---- 图标题 ---- */
    titleOn: false, title: '', titleSize: 17, titleColor: '#1a1a1a', titleBold: true,

    /* ---- X 轴 ---- */
    tickSize: 11.2, tickColor: '#333333',
    tickRot: 90,                  /* 原卡竖排：自上向下读 */
    tickLen: 3, tickW: 1,
    gridXOn: true,
    axisMode: 'auto',             /* auto / fixed / single */
    axisMax: null,                /* fixed 时按面板给数组，single 时给一个数 */
    axisMinZero: true,

    /* ---- Y 轴 ---- */
    yTickSize: 10.5, yTickColor: '#111111',
    yMarkOn: true, yMarkColor: '#bfc1c4', yMarkLen: 4, yMarkW: 1,
    yLabelGap: 4,                 /* 标签右缘到面板左边框 */

    /* ---- 图例 ---- */
    legendOn: true,
    legendSize: 10, legendColor: '#111111', legendBold: true,
    legendSw: 11, legendSwAlpha: 0.85,
    legendGapX: 6, legendGapY: 20,
    legendShowTitle: false, legendTitle: '', legendTitleSize: 11,

    /* ---- 配色 ---- */
    colors: PALETTE.slice(),
    groupColors: null,            /* {组名: '#hex'} 覆盖调色板 */
    font: 'Arial, Helvetica, sans-serif'
  };

  /* ---------- 小工具 ---------- */
  const n1 = (v) => (Math.round(v * 10) / 10).toString();
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  function num(v) {
    if (v === null || v === undefined || v === '') return null;
    const t = String(v).trim().replace(/,/g, '').replace(/\s/g, '');
    if (!t) return null;
    const x = Number(t);
    return isFinite(x) ? x : null;
  }

  /* ---------- 刻度 ---------- */
  function niceStep(x) {
    if (!(x > 0)) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(x)));
    const cands = [1, 2, 3, 5, 10];
    let best = 1, bd = Infinity;
    cands.forEach((c) => {
      const s = c * p;
      const d = Math.abs(s - x) / s;
      if (d < bd) { bd = d; best = s; }
    });
    return best;
  }

  /* 原卡口径：step = nice(max/3)，vmax = step·ceil(max/step) */
  function autoMax(max) {
    if (!(max > 0)) return 1;
    const step = niceStep(max / 3);
    return Math.max(step, Math.ceil(max / step - 1e-9) * step);
  }

  function decOf(step) {
    if (step >= 1) return 0;
    const s = String(step);
    const i = s.indexOf('.');
    return i < 0 ? 0 : s.length - i - 1;
  }

  /* ---------- 解析 ---------- */
  /* 接受二维数组（首行表头可有可无）或对象数组 */
  function parseRows(input) {
    let grid = [];
    if (Array.isArray(input) && input.length && typeof input[0] === 'object' && !Array.isArray(input[0])) {
      const keys = Object.keys(input[0]);
      grid = [keys].concat(input.map((o) => keys.map((k) => o[k])));
    } else if (Array.isArray(input)) {
      grid = input.map((r) => (Array.isArray(r) ? r.slice() : [r]));
    }
    if (!grid.length) return { facets: [], rows: [], groups: [] };

    /* 表头判定：第 3 列起只要有一个非数字就当表头 */
    const first = grid[0];
    const bodyNum = (r) => r.slice(2).filter((v) => num(v) !== null).length;
    const isHeader = bodyNum(first) === 0 && bodyNum(grid[1] || []) > 0;
    const head = isHeader ? first : [];
    const body = isHeader ? grid.slice(1) : grid;

    const nCol = Math.max.apply(null, body.map((r) => r.length).concat([head.length || 0]));
    const facets = [];
    for (let c = 2; c < nCol; c++) {
      facets.push(String(head[c] || ('facet' + (c - 1))).trim() || ('facet' + (c - 1)));
    }

    const rows = [], groups = [];
    body.forEach((r) => {
      if (!r || r.length === 0) return;
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (name === '' && r.slice(2).every((v) => num(v) === null)) return;
      const g = String(r[1] == null ? '' : r[1]).trim();
      if (g && groups.indexOf(g) < 0) groups.push(g);
      rows.push({ name: name, group: g, vals: facets.map((_, i) => num(r[i + 2])) });
    });
    return { facets: facets, rows: rows, groups: groups };
  }

  /* ---------- 组装 ---------- */
  function build(data, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const rows = data.rows || [];
    const facets = data.facets || [];
    const groups = data.groups && data.groups.length
      ? data.groups.slice()
      : rows.map((r) => r.group).filter((g, i, a) => g && a.indexOf(g) === i);

    /* 组 → 颜色 */
    const colorOf = {};
    groups.forEach((g, i) => {
      colorOf[g] = (s.groupColors && s.groupColors[g]) || s.colors[i % s.colors.length];
    });

    const panels = facets.map((name, i) => {
      const vals = rows.map((r) => r.vals[i]);
      const real = vals.filter((v) => v !== null && isFinite(v));
      const max = real.length ? Math.max.apply(null, real) : 0;
      let vmax;
      if (s.axisMode === 'fixed' && s.axisMax && s.axisMax[i] != null) {
        vmax = +s.axisMax[i];
      } else if (s.axisMode === 'single' && s.axisMax != null) {
        vmax = +s.axisMax;
      } else {
        vmax = autoMax(max);
      }
      const step = niceStep(vmax / 3.2);
      const ticks = [];
      for (let v = 0; v <= vmax + 1e-9; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
      return {
        i: i, name: name, vmax: vmax, vmin: s.axisMinZero ? 0 : 0,
        step: step, dec: decOf(step), ticks: ticks,
        max: max,
        bars: rows.map((r, ri) => ({ ri: ri, v: vals[ri] })).filter((b) => b.v !== null && isFinite(b.v))
      };
    });

    return {
      style: s, facets: facets, rows: rows, groups: groups,
      colorOf: colorOf, panels: panels,
      plotH: rows.length * s.rowH + PLOT_PAD
    };
  }

  /* ---------- 几何 ---------- */
  function geom(d, s) {
    const plotTop = TITLE_TOP + (s.facetTitleOn ? TITLE_H : 0);
    const plotBot = plotTop + d.plotH;
    const lastX = PX0 + (d.panels.length - 1) * PERIOD;
    const plotRight = lastX + PANEL_W;
    const legendX = plotRight + 2;
    const legendW = s.legendOn && d.groups.length ? 118 : 0;
    return {
      plotTop: plotTop, plotBot: plotBot,
      x0: PX0, plotRight: plotRight,
      legendX: legendX,
      W: Math.max(s.width, legendX + legendW),
      H: Math.max(s.height, plotBot + 40)
    };
  }

  function panelX0(i) { return Math.round(PX0 + i * PERIOD) + 0.5; }

  /* 面板 i 内 value → x（内区 0..vmax 铺满 61px） */
  function xOf(panel, v) {
    const x0 = panelX0(panel.i);
    return x0 + 0.5 + (v / panel.vmax) * (PANEL_W - 0.5);
  }

  function axisOf(panel) {
    return { min: 0, max: panel.vmax, ticks: panel.ticks, dec: panel.dec };
  }

  function fmt(v, dec) {
    const d = dec == null ? 0 : dec;
    const t = (Math.round(v * Math.pow(10, d)) / Math.pow(10, d)).toFixed(d);
    return t.replace(/\.0+$/, '');
  }

  /* ---------- 渲染 ---------- */
  function render(data, style) {
    const s0 = Object.assign({}, DEFAULT_STYLE, style || {});
    const d = (data && data.panels) ? data : build(data, s0);
    const s = d.style || s0;
    const g = geom(d, s);
    const rowH = s.rowH;
    const out = [];
    const F = ' font-family="' + s.font + '"';

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + n1(g.W) + '" height="' + n1(g.H)
      + '" viewBox="0 0 ' + n1(g.W) + ' ' + n1(g.H) + '" role="img" aria-label="分组分面条形图">');
    out.push('<rect width="' + n1(g.W) + '" height="' + n1(g.H) + '" fill="' + s.bg + '"/>');

    /* 图标题（默认关，原卡没有） */
    if (s.titleOn && s.title) {
      out.push('<text x="' + n1(g.W / 2) + '" y="' + n1(TITLE_TOP - 2) + '" text-anchor="middle"'
        + F + ' font-size="' + s.titleSize + '" fill="' + s.titleColor + '"'
        + (s.titleBold ? ' font-weight="700"' : '') + '>' + esc(s.title) + '</text>');
    }

    /* ---- 每个面板 ---- */
    d.panels.forEach((p) => {
      const x0 = panelX0(p.i);
      const x1 = x0 + PANEL_W;

      /* 竖网格（刻度处，0 与满量程贴边框不画） */
      if (s.gridOn && s.gridXOn) {
        let gx = '<g stroke="' + s.gridColor + '" stroke-width="' + s.gridW + '">';
        p.ticks.forEach((t) => {
          if (t <= 0 || Math.abs(t - p.vmax) < 1e-9) return;
          const x = xOf(p, t);
          gx += '<line x1="' + n2(x) + '" y1="' + n1(g.plotTop) + '" x2="' + n2(x) + '" y2="' + n1(g.plotBot) + '"/>';
        });
        out.push(gx + '</g>');
      }

      /* 标题条 */
      if (s.facetTitleOn) {
        out.push('<rect x="' + n2(x0) + '" y="' + n1(TITLE_TOP) + '" width="' + n1(PANEL_W)
          + '" height="' + TITLE_BAR_H + '" fill="' + s.facetTitleFill + '" stroke="' + s.panelStroke
          + '" stroke-width="' + s.panelStrokeW + '"/>');
        out.push('<text x="' + n2(x0 + (PANEL_W - 0.5) / 2) + '" y="' + n1(TITLE_TOP + TITLE_H / 2 + 3.4)
          + '" text-anchor="middle"' + F + ' font-size="' + s.facetTitleSize + '" fill="' + s.facetTitleColor + '"'
          + (s.facetTitleSpacing ? ' letter-spacing="' + s.facetTitleSpacing + '"' : '')
          + (s.facetTitleBold ? ' font-weight="700"' : '') + '>'
          + esc(p.name) + '</text>');
      }

      /* 绘图区底色（标题条下方） */
      out.push('<rect x="' + n2(x0 + 0.5) + '" y="' + n1(g.plotTop + 0.4) + '" width="' + n1(PANEL_W - 1)
        + '" height="' + n1(g.plotBot - g.plotTop - 0.8) + '" fill="' + s.panelFill + '" stroke="none"/>');

      /* 横网格：打在每行中心 */
      if (s.gridOn) {
        let gy = '<g stroke="' + s.gridColor + '" stroke-width="' + s.gridW + '">';
        for (let i = 0; i < d.rows.length; i++) {
          const y = g.plotTop + rowH * (i + 0.5);
          gy += '<line x1="' + n2(x0) + '" y1="' + n2(y) + '" x2="' + n2(x1 - 0.5) + '" y2="' + n2(y) + '"/>';
        }
        out.push(gy + '</g>');
      }

      /* 条 */
      const bh = rowH * s.barRatio;
      let bars = '<g>';
      p.bars.forEach((b) => {
        const rowIdx = b.ri;
        const cy = g.plotTop + rowH * (rowIdx + 0.5);
        const xa = xOf(p, 0), xb = xOf(p, b.v);
        const w = Math.max(0, xb - xa);
        if (w <= 0.4) return;
        const grp = d.rows[rowIdx].group;
        const col = d.colorOf[grp] || s.colors[0];
        bars += '<rect x="' + n2(xa) + '" y="' + n2(cy - bh / 2) + '" width="' + n2(w)
          + '" height="' + n2(bh) + '" fill="' + col + '"'
          + (s.barAlpha < 1 ? ' fill-opacity="' + s.barAlpha + '"' : '') + ' data-row="' + (rowIdx + 1) + '"/>';
      });
      out.push(bars + '</g>');

      /* 面板边框（最后画，压住网格与条端） */
      out.push('<rect x="' + n2(x0) + '" y="' + n1(TITLE_TOP) + '" width="' + n1(PANEL_W)
        + '" height="' + n1(g.plotBot - TITLE_TOP) + '" fill="none" stroke="' + s.panelStroke
        + '" stroke-width="' + s.panelStrokeW + '"/>');

      /* x 轴刻度线 + 标签 */
      let xa = '<g stroke="' + s.tickColor + '" stroke-width="' + s.tickW + '">';
      p.ticks.forEach((t) => {
        const x = xOf(p, t);
        if (x > x1 + 0.2) return;
        xa += '<line x1="' + n2(x) + '" y1="' + n1(g.plotBot) + '" x2="' + n2(x) + '" y2="' + n1(g.plotBot + s.tickLen) + '"/>';
      });
      out.push(xa + '</g>');

      let xt = '<g' + F + ' font-size="' + s.tickSize + '" fill="' + s.tickColor + '">';
      p.ticks.forEach((t) => {
        const x = xOf(p, t);
        if (x > x1 + 0.2) return;
        const txt = fmt(t, p.dec);
        if (s.tickRot) {
          const anchor = s.tickRot > 0 ? 'start' : 'end';
          const dx = s.tickRot > 0 ? -s.tickSize * 0.34 : s.tickSize * 0.35;
          xt += '<text transform="translate(' + n2(x + dx)
            + ',' + n1(g.plotBot + s.tickLen + 4) + ') rotate(' + s.tickRot + ')" text-anchor="' + anchor + '">'
            + txt + '</text>';
        } else {
          xt += '<text x="' + n2(x) + '" y="' + n1(g.plotBot + s.tickLen + 9)
            + '" text-anchor="middle">' + txt + '</text>';
        }
      });
      out.push(xt + '</g>');
    });

    /* ---- y 轴：只有第一个面板左侧 ---- */
    if (s.yMarkOn || s.yTickSize > 0) {
      let yg = '<g' + F + ' font-size="' + s.yTickSize + '" fill="' + s.yTickColor + '">';
      for (let i = 0; i < d.rows.length; i++) {
        const y = g.plotTop + rowH * (i + 0.5);
        if (s.yMarkOn) {
          yg += '<line x1="' + n2(PX0 - s.yMarkLen) + '" y1="' + n2(y) + '" x2="' + n2(PX0)
            + '" y2="' + n2(y) + '" stroke="' + s.yMarkColor + '" stroke-width="' + s.yMarkW + '"/>';
        }
        yg += '<text x="' + n2(PX0 - s.yMarkLen - s.yLabelGap) + '" y="' + n2(y + s.yTickSize * 0.35)
          + '" text-anchor="end">' + esc(d.rows[i].name) + '</text>';
      }
      out.push(yg + '</g>');
    }

    /* ---- 图例 ---- */
    if (s.legendOn && d.groups.length) {
      const lx = g.legendX;
      let ly = g.plotTop;
      let lg = '<g' + F + '>';
      if (s.legendShowTitle && s.legendTitle) {
        lg += '<text x="' + n1(lx) + '" y="' + n1(ly + s.legendTitleSize) + '" font-size="'
          + s.legendTitleSize + '" font-weight="700" fill="' + s.legendColor + '">'
          + esc(s.legendTitle) + '</text>';
        ly += s.legendTitleSize + 8;
      }
      d.groups.forEach((gp) => {
        const col = d.colorOf[gp] || s.colors[0];
        lg += '<rect x="' + n1(lx) + '" y="' + n1(ly) + '" width="' + s.legendSw + '" height="' + s.legendSw
          + '" fill="' + col + '" fill-opacity="' + s.legendSwAlpha + '"/>';
        lg += '<text x="' + n1(lx + s.legendSw + s.legendGapX) + '" y="' + n1(ly + s.legendSw / 2 + s.legendSize * 0.36)
          + '" font-size="' + s.legendSize + '" fill="' + s.legendColor + '"'
          + (s.legendBold ? ' font-weight="700"' : '') + '>' + esc(gp) + '</text>';
        ly += s.legendGapY;
      });
      out.push(lg + '</g>');
    }

    out.push('</svg>');
    return out.join('');
  }

  /* ---------- 导出 CSV ---------- */
  function toCsv(d) {
    const head = ['sample', 'group'].concat(d.facets);
    const lines = [head.map((h) => '"' + String(h).replace(/"/g, '""') + '"').join(',')];
    d.rows.forEach((r) => {
      const cells = [r.name, r.group].concat(r.vals.map((v) => (v === null ? '' : v)));
      lines.push(cells.map((c) => '"' + String(c).replace(/"/g, '""') + '"').join(','));
    });
    return lines.join('\n');
  }

  root.FACETBAR = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    build: build,
    render: render,
    geom: geom,
    axisOf: axisOf,
    autoMax: autoMax,
    niceStep: niceStep,
    fmt: fmt,
    toCsv: toCsv
  };
})(typeof window !== 'undefined' ? window : globalThis);
