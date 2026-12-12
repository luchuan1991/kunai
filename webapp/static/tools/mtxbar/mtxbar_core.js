/* 批量矩阵条形图内核（faceted 100% stacked bars，每格一根）
 *
 * 输入长表 5 列：Group（分面列）| Cluster（面内行）| 若干条件列（如 Adjacent/Normal/Tumor）。
 * 每个 (Group, Cluster) 画一根 100% 堆叠横条，按条件归一到 100%。
 *
 * 布局：一列一个 Group，面内按 Cluster 从上到下一行一根，底部共用一条 0–100% 轴；
 *       行名只写在最左边一列，其余列留白，避免重复。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（青 / 蓝 / 粉 / 黄 / 紫）',
      colors: ['#4DB6AC', '#4C78A8', '#F5858A', '#F2C14E', '#9B7EDE', '#7FB069', '#E07A5F', '#B56576'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B', '#E377C2', '#7F7F7F'],
    },
    muted: {
      name: '柔和',
      colors: ['#8CC3BC', '#8FB9D3', '#E3A5A8', '#EBD08A', '#B3A9D0', '#9DBF8B', '#DCA08C', '#C08E96'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    barWidth: 0.62,       /* 条宽 / 列宽 */
    barHeight: 0.55,      /* 条高 / 行高 */
    whiteEdge: 0.8,
    showGrid: true,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 9,
    labelSize: 9,
    headerSize: 10,
    xTitle: 'Percentage',
    showValue: false,
    valueSize: 7,
    thinCut: 26,
    legendSize: 9,
    showLegend: true,
    titleText: '',
    titleSize: 13,
    titleColor: '#2B2F45',
    width: 820,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：需要 Group / Cluster / 若干条件列');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const conds = head.slice(2).filter((h) => h !== '');
    if (!conds.length) throw new Error('没认出条件列：第 3 列起应当是 Adjacent / Normal / Tumor 这类条件名');
    const body = rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('只有表头没有数据行');

    const groups = [];
    const clusters = [];
    const cells = new Map();
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      const c = String(r[1] == null ? '' : r[1]).trim();
      if (!g || !c) { skipped++; return; }
      const vals = conds.map((x, i) => (isNum(r[i + 2]) && +r[i + 2] > 0 ? +r[i + 2] : 0));
      const total = vals.reduce((a, b) => a + b, 0);
      if (total <= 0) { skipped++; return; }
      if (groups.indexOf(g) < 0) groups.push(g);
      if (clusters.indexOf(c) < 0) clusters.push(c);
      cells.set(g + '\u0001' + c, { vals, total });
    });
    if (!cells.size) throw new Error('没有一行可用（值全为 0 或名字为空）');
    return { groups, clusters, conds, cells, nGroups: groups.length, nRows: clusters.length, skipped };
  }

  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(300, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!d || !d.groups.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* 每列自己的行（各组的 cluster 名互不相同，不能强行对齐成一张网格） */
    d.byGroup = d.byGroup || d.groups.map((g) => d.clusters.filter((c) => d.cells.has(g + '\u0001' + c)));
    const maxRows = Math.max.apply(null, d.byGroup.map((a) => a.length));

    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.9;
    }
    if (st.showLegend) {
      const items = d.conds.map((c, i) => ({ name: c, c: colorOf(i) }));
      const unitOf = (it) => it.name.length * st.legendSize * 0.62 + st.legendSize + 16;
      const total = items.reduce((a, it) => a + unitOf(it), 0);
      let lx = (W - total) / 2;
      const ly = top + +st.legendSize + 2;
      items.forEach((it) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.85) + '" width="' + st.legendSize
          + '" height="' + st.legendSize + '" rx="1.5" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 4) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
          + '" fill="#2B2F45">' + esc(it.name) + '</text>');
        lx += unitOf(it);
      });
      top += st.legendSize + 12;
    }

    const L = 12;
    const R = 12;
    const B = 34;
    const headH = +st.headerSize + 12;
    const plotTop = top + headH;
    const plotBot = H - B;
    const ph = plotBot - plotTop;
    const pw = W - L - R;
    const colW = pw / d.groups.length;
    const rowH = ph / maxRows;
    const barH = Math.max(4, rowH * Math.max(0.15, Math.min(0.95, +st.barHeight)));
    const pad = 8;
    const labelW = Math.min(34, colW * 0.3);

    d.groups.forEach((g, gi) => {
      const cx0 = L + colW * gi;
      const barX0 = cx0 + pad + labelW;
      const barW = Math.max(6, (colW - pad * 2 - labelW) * Math.max(0.3, Math.min(1, +st.barWidth)));
      out.push('<text x="' + n2(cx0 + colW / 2) + '" y="' + n2(plotTop - 6) + '" font-size="' + st.headerSize
        + '" fill="#2B2F45" text-anchor="middle" font-weight="600">' + esc(g) + '</text>');
      if (gi > 0) {
        out.push('<line x1="' + n2(cx0) + '" y1="' + n2(plotTop - headH + 6) + '" x2="' + n2(cx0) + '" y2="'
          + n2(plotBot) + '" stroke="#DDE2EA" stroke-width="1"/>');
      }
      const list = d.byGroup[gi];
      list.forEach((c, ri) => {
        const cell = d.cells.get(g + '\u0001' + c);
        const yc = plotTop + rowH * (ri + 0.5);
        out.push('<text x="' + n2(cx0 + pad + labelW - 4) + '" y="' + n2(yc + st.labelSize * 0.35)
          + '" font-size="' + st.labelSize + '" fill="#4A5262" text-anchor="end">' + esc(c) + '</text>');
        let acc = 0;
        d.conds.forEach((cond, ci) => {
          const v = cell.vals[ci];
          if (v <= 0) return;
          const p = (v / cell.total) * 100;
          const w = (p / 100) * barW;
          const x = barX0 + acc;
          acc += w;
          out.push('<rect x="' + n2(x) + '" y="' + n2(yc - barH / 2) + '" width="' + n2(Math.max(0.4, w))
            + '" height="' + n2(barH) + '" fill="' + colorOf(ci) + '" stroke="#FFFFFF" stroke-width="'
            + (+st.whiteEdge) + '"><title>' + esc(g) + ' · ' + esc(c) + ' · ' + esc(cond) + '：'
            + v.toFixed(3) + '（' + p.toFixed(1) + '%）</title></rect>');
          if (st.showValue && w >= +st.thinCut) {
            out.push('<text x="' + n2(x + w / 2) + '" y="' + n2(yc + st.valueSize * 0.35) + '" font-size="'
              + st.valueSize + '" fill="#FFFFFF" text-anchor="middle">' + Math.round(p) + '%</text>');
          }
        });
      });
      /* 每列自己的一条 0–100 轴，只在第一列标 0/50/100 当刻度参考 */
      out.push('<line x1="' + n2(barX0) + '" y1="' + n2(plotBot) + '" x2="' + n2(barX0 + barW) + '" y2="'
        + n2(plotBot) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      /* 每列都画 0/50/100 的短刻度，数字只写第一列（每列都标会糊） */
      [0, 50, 100].forEach((v) => {
        const xx = barX0 + (v / 100) * barW;
        out.push('<line x1="' + n2(xx) + '" y1="' + n2(plotBot) + '" x2="' + n2(xx) + '" y2="' + n2(plotBot + 3)
          + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
        if (gi === 0) {
          out.push('<text x="' + n2(xx) + '" y="' + n2(plotBot + +st.axisSize + 6) + '" font-size="' + st.axisSize
            + '" fill="' + st.axisColor + '" text-anchor="middle">' + v + '</text>');
        }
      });
    });

    if (st.xTitle) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(plotBot + +st.axisSize + 22) + '" font-size="'
        + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, colW, rowH, barH, maxRows };
    return out.join('');
  }

  function toCsv(d) {
    const rows = ['group,cluster,' + d.conds.join(',') + ',total'];
    d.groups.forEach((g) => {
      d.clusters.forEach((c) => {
        const cell = d.cells.get(g + '\u0001' + c);
        if (!cell) return;
        rows.push([g, c].concat(cell.vals, [cell.total]).join(','));
      });
    });
    return rows.join('\n');
  }

  root.MTXB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
