/* 多组华夫图内核（multi-group waffle）
 *
 * 形态（对齐平台卡片）：
 *   每个分组一块点阵，点阵宽 = 每行点数，自下而上逐行填充；
 *   点的颜色按「党派/条目」的累计顺序切换，因此一块点阵里颜色的分段长度
 *   就是各党派在该分组里的占比。
 *
 * 约定：
 *   - 单位（每点代表几个单位）按最高块自动取「整齐数」，也可手动指定；
 *   - 各组点数用「最大余数法」取整，保证组内总数与 round(组合计/unit) 一致；
 *   - 原图没有坐标轴线，默认不画轴（可在参数里打开）。
 */
(function (root) {
  'use strict';

  /* 原图配色：从平台卡片图例色块逐格采样（11 个党派） */
  /* 注意：原图里 NI 与 RENAISSANCE 是同一个金色（图例第 1 项与第 11 项同色），
   * 这里照原样保留，不自行换色 */
  const PARTY_COLORS = [
    '#F6B923', '#ED9627', '#7D9BCB', '#1C4EA6', '#2B304F', '#E8182C',
    '#EE718A', '#42B38E', '#8F1F1B', '#D2B59D', '#F6B923',
  ];
  const PALETTES = {
    vote: { name: '原图配色（议会分组）', colors: PARTY_COLORS },
    tab10: {
      name: '分类十色',
      colors: ['#4E79A7', '#F28E2B', '#E15759', '#76B7B2', '#59A14F',
        '#EDC948', '#B07AA1', '#FF9DA7', '#9C755F', '#BAB0AC', '#7F7F7F'],
    },
    blue: {
      name: '蓝绿渐变',
      colors: ['#08306B', '#08519C', '#2171B5', '#4292C6', '#6BAED6',
        '#9ECAE1', '#C6DBEF', '#41AB5D', '#74C476', '#A1D99B', '#C7E9C0'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => {
    o[k] = PALETTES[k].name; return o;
  }, {});

  const DEFAULT_STYLE = {
    cols: 10,          /* 每行点数 */
    dotR: 5.0,         /* 点半径 px */
    colGap: 1.06,      /* 列间距 = 2r × colGap */
    rowGap: 1.9,       /* 行间距 = 2r × rowGap */
    blockGap: 1.0,     /* 块间距 = 点间距 × blockGap */
    unit: 0,           /* 每点代表数量，0 = 自动 */
    maxRows: 26,       /* 自动单位时，最高块的行数上限 */
    showAxis: false,   /* 原图无坐标轴 */
    axisColor: '#333333',
    labelSize: 11,     /* 类别标签字号 */
    legend: true,
    legendSize: 11,
    palette: 'vote',
    width: 900,
    height: 560,
  };

  const NICE = [0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10, 20, 25, 50,
    100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 50000];

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  const num = (v) => {
    const n = typeof v === 'number' ? v : parseFloat(String(v == null ? '' : v).replace(/,/g, '').trim());
    return isFinite(n) ? n : 0;
  };

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || rows.length < 2) throw new Error('至少需要一行表头 + 一行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    const gIdx = [];
    for (let j = 1; j < head.length; j++) if (head[j]) gIdx.push(j);
    if (!gIdx.length) throw new Error('表头除第一列外至少要有 1 个分组列');

    const order = [];            /* 党派首次出现顺序 */
    const acc = new Map();       /* 党派 → 各组累计值 */
    let skipped = 0;
    let negIgnored = 0;

    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      if (!r) { skipped++; continue; }
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) { skipped++; continue; }
      const vals = gIdx.map((j) => {
        const v = num(r[j]);
        if (v < 0) { negIgnored++; return 0; }
        return v;
      });
      if (!vals.some((v) => v > 0)) { skipped++; continue; }
      if (!acc.has(name)) { acc.set(name, Array(gIdx.length).fill(0)); order.push(name); }
      const a = acc.get(name);
      vals.forEach((v, k) => { a[k] += v; });
    }
    if (!order.length) throw new Error('没有可用的数据行（第一列为空或数值全为 0）');

    const groups = gIdx.map((j, k) => {
      const parts = [];
      let total = 0;
      order.forEach((p) => {
        const v = acc.get(p)[k];
        if (v > 0) { parts.push({ party: p, value: v }); total += v; }
      });
      return { name: head[j], total, parts };
    });
    const gTot = groups.reduce((s, g) => s + g.total, 0);

    const pal = PALETTES[DEFAULT_STYLE.palette].colors;
    const parties = order.map((p, i) => ({
      name: p,
      color: pal[i % pal.length],
      total: groups.reduce((s, g) => s + (g.parts.find((x) => x.party === p) || { value: 0 }).value, 0),
    }));

    return {
      groups, parties,
      nParty: parties.length,
      grand: gTot,
      maxTotal: Math.max(...groups.map((g) => g.total)),
      skipped, negIgnored,
      unit: 0, cells: 0, rowsMax: 0,
    };
  }

  /* ---------------- 单位与点数分配 ---------------- */
  function autoUnit(maxTotal, cols, maxRows) {
    const cap = Math.max(1, cols * maxRows);
    for (let i = 0; i < NICE.length; i++) if (maxTotal / NICE[i] <= cap + 1e-9) return NICE[i];
    let u = NICE[NICE.length - 1];
    while (maxTotal / u > cap) u *= 2;
    return u;
  }

  /* 最大余数法：把各党派的值换成整数点数，组内总数 = round(总/unit) */
  function splitCells(parts, unit) {
    const quota = parts.map((p) => p.value / unit);
    const totalQuota = quota.reduce((s, q) => s + q, 0);
    const target = Math.max(1, Math.round(totalQuota));
    const base = quota.map((q) => Math.floor(q));
    let left = target - base.reduce((s, v) => s + v, 0);
    const frac = quota.map((q, i) => ({ i, f: q - Math.floor(q) }))
      .filter((o) => o.f > 1e-9)
      .sort((a, b) => b.f - a.f || a.i - b.i);
    let k = 0;
    while (left > 0 && frac.length) { base[frac[k % frac.length].i] += 1; left--; k++; }
    while (left > 0) { base[base.length - 1] += 1; left--; }       /* 兜底 */
    while (left < 0) {                                              /* 超配则回撤 */
      const idx = base.map((v, i) => ({ v, i })).filter((o) => o.v > 0)
        .sort((a, b) => a.v - b.v)[0];
      if (!idx) break;
      base[idx.i] -= 1; left++;
    }
    return base;
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, Math.round(st.width));
    const H = Math.max(280, Math.round(st.height));
    const cols = Math.max(3, Math.min(40, Math.round(st.cols)));
    const unit = st.unit > 0 ? st.unit : autoUnit(data.maxTotal, cols, Math.max(4, st.maxRows));

    /* 每组的点数（按党派拆分） */
    const plan = data.groups.map((g) => {
      const cells = splitCells(g.parts, unit);
      const n = cells.reduce((s, v) => s + v, 0);
      return { g, cells, n, rows: Math.ceil(n / cols) };
    });
    const rowsMax = Math.max(1, ...plan.map((p) => p.rows));
    const cellTotal = plan.reduce((s, p) => s + p.n, 0);

    /* 点阵几何：先按参数算，超出版面再等比缩 */
    let r = Math.max(1.2, st.dotR);
    let px = 2 * r * st.colGap;
    let py = 2 * r * st.rowGap;

    const colNames = data.parties.map((p) => p.name);
    const legendW = st.legend
      ? Math.min(210, 22 + Math.max(...colNames.map((s) => s.length)) * st.legendSize * 0.62)
      : 0;
    const padL = 22;
    const padR = 16;
    const padT = 22;
    const padB = 20 + st.labelSize;
    const plotW = Math.max(120, W - padL - padR - legendW);
    const plotH = Math.max(100, H - padT - padB);

    const nG = data.groups.length;
    const gridW0 = (n) => n * cols * px + (n - 1) * px * st.blockGap;
    const sW = Math.min(1, plotW / Math.max(1, gridW0(nG)));
    const sH = Math.min(1, plotH / Math.max(1, rowsMax * py));
    const s = Math.min(sW, sH);
    r *= s; px *= s; py *= s;

    const blockW = cols * px;
    const gap = px * st.blockGap;
    const gridW = nG * blockW + (nG - 1) * gap;
    /* 点阵与图例当成一个整体居中（原图图例就紧贴最后一块，不跑到画布最右） */
    const legendGap = st.legend ? 26 : 0;
    const totalW = gridW + legendGap + legendW;
    const x0 = padL + Math.max(0, (W - padL - padR - totalW) / 2);
    /* 竖直方向也居中：块底到标签之间留固定距离，上方空白与下方对称 */
    const slackY = Math.max(0, plotH - rowsMax * py);
    const yBase = padT + slackY / 2 + rowsMax * py;

    const colorOf = {};
    const pal = (PALETTES[st.palette] || PALETTES.vote).colors;
    data.parties.forEach((p, i) => { colorOf[p.name] = pal[i % pal.length]; });

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 坐标轴（默认关）：L 形轴 + 左侧刻度＝累计数量 */
    if (st.showAxis) {
      const ax = x0 - px * 0.8;
      out.push('<line x1="' + (ax).toFixed(2) + '" y1="' + (yBase).toFixed(2) + '" x2="' + (x0 + gridW).toFixed(2)
        + '" y2="' + (yBase).toFixed(2) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<line x1="' + (ax).toFixed(2) + '" y1="' + (yBase).toFixed(2) + '" x2="' + (ax).toFixed(2)
        + '" y2="' + (yBase - rowsMax * py).toFixed(2) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      const tickN = 4;
      for (let t = 0; t <= tickN; t++) {
        const yy = yBase - (rowsMax * py) * (t / tickN);
        const val = Math.round((rowsMax * cols * unit) * (t / tickN));
        out.push('<line x1="' + (ax - 4).toFixed(2) + '" y1="' + yy.toFixed(2) + '" x2="' + ax.toFixed(2)
          + '" y2="' + yy.toFixed(2) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
        out.push('<text x="' + (ax - 6).toFixed(2) + '" y="' + (yy + st.labelSize * 0.35).toFixed(2)
          + '" font-size="' + (st.labelSize - 2) + '" fill="#6b7280" text-anchor="end">' + val + '</text>');
      }
    }

    /* 点阵 */
    plan.forEach((blk, gi) => {
      const bx = x0 + gi * (blockW + gap);
      const seq = [];
      blk.g.parts.forEach((part, pi) => {
        for (let c = 0; c < blk.cells[pi]; c++) seq.push(part.party);
      });
      seq.forEach((party, i) => {
        const row = Math.floor(i / cols);
        const col = i % cols;
        const cx = bx + col * px + px / 2;
        const cy = yBase - (row + 0.5) * py;
        out.push('<circle cx="' + cx.toFixed(2) + '" cy="' + cy.toFixed(2) + '" r="' + r.toFixed(2)
          + '" fill="' + colorOf[party] + '"/>');
      });
      /* 类别标签 */
      out.push('<text x="' + (bx + blockW / 2).toFixed(2) + '" y="' + (yBase + st.labelSize + 8).toFixed(2)
        + '" font-size="' + st.labelSize + '" fill="#333333" text-anchor="middle">'
        + esc(blk.g.name) + '</text>');
    });

    /* 图例 */
    if (st.legend) {
      const lx = x0 + gridW + legendGap;
      const itemH = st.legendSize * 1.62;
      /* 图例顶端与最高块的顶端齐平（原图就是这样）；图例比块还高时向上居中 */
      const top = yBase - rowsMax * py;
      const legendH = data.parties.length * itemH;
      const blockH = rowsMax * py;
      const over = legendH > blockH ? (legendH - blockH) / 2 : 0;
      let ly = top - over + itemH * 0.5;
      const sq = Math.max(7, Math.round(st.legendSize * 0.82));
      data.parties.forEach((p) => {
        out.push('<rect x="' + lx.toFixed(2) + '" y="' + (ly - sq / 2).toFixed(2) + '" width="' + sq
          + '" height="' + sq + '" fill="' + colorOf[p.name] + '" stroke="#d5d9e0" stroke-width="0.6"/>');
        out.push('<text x="' + (lx + sq + 6).toFixed(2) + '" y="' + (ly + st.legendSize * 0.34).toFixed(2)
          + '" font-size="' + st.legendSize + '" fill="#2b3040">' + esc(p.name) + '</text>');
        ly += itemH;
      });
    }

    out.push('</svg>');
    data.unit = unit;
    data.cells = cellTotal;
    data.rowsMax = rowsMax;
    return out.join('');
  }

  /* ---------------- 导出 ---------------- */
  function toCsv(data) {
    const head = ['Parti'].concat(data.groups.map((g) => g.name));
    const lines = [head.join(',')];
    data.parties.forEach((p) => {
      const row = [p.name];
      data.groups.forEach((g) => {
        const hit = g.parts.find((x) => x.party === p.name);
        row.push(hit ? hit.value : 0);
      });
      lines.push(row.join(','));
    });
    lines.push(['合计'].concat(data.groups.map((g) => g.total)).join(','));
    return lines.join('\n');
  }

  root.WFM = {
    DEFAULT_STYLE, PALETTES, PALETTE_NAMES,
    parseRows, render, toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
