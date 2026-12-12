/* 正负误差条形图内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 分面：**一列一个分面**（本图 6 个样本），每个分面里一行一个分组（A1…A10）；
 *   · 分面内以 0 为中线，均值往右画绿条、往左画粉条；条上叠一条黑色误差棒（带竖帽）；
 *   · 每行铺一条浅灰圆角底带，刻度位置画白色竖网格；中线是一条细黑线；
 *   · 分面标题在顶上居中；行名在分面左侧、**斜 45°**；底下刻度写绝对值（2 1 0 1 2）。
 *
 * 口径（从 1678×804 原图量的）：
 *   面板宽 ≈ 86px、行距 ≈ 13px；绿 #7CC70F、粉 #E494E0，底带 #EFEFEF；
 *   每格 10 个重复观测 → 均值 ± sd（或 se）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    updown: {
      name: '原图（上调绿 / 下调粉）',
      colors: ['#7CC70F', '#E494E0'],
    },
    rdbu: {
      name: '红蓝（上调红 / 下调蓝）',
      colors: ['#D62728', '#1F77B4'],
    },
    teal: {
      name: '青橙',
      colors: ['#2A9D8F', '#E76F51'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'updown',
    colors: [],
    errType: 'sd',        /* sd | se */
    rowBand: '#EFEFEF',
    rowBandRatio: 0.74,
    barRatio: 0.5,
    barAlpha: 1,
    errWidth: 1.1,
    errColor: '#111111',
    capPx: 3.5,
    gridColor: '#FFFFFF',
    centerColor: '#333333',
    facetGap: 10,
    titleSize: 12,
    titleBold: true,
    titleColor: '#111111',
    rowLabelSize: 8,
    rowLabelColor: '#333333',
    rowLabelRotate: -45,
    tickSize: 8,
    tickColor: '#333333',
    tickStep: 0,
    axisShow: true,
    titleText: '',
    titleSize2: 15,
    titleColor2: '#2B2F45',
    width: 820,
    height: 380,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    let pick = 10;
    for (let i = 0; i < cand.length; i++) { if (cand[i] >= f - 1e-9) { pick = cand[i]; break; } }
    return mag * pick;
  }
  function fmtNum(v, step) {
    let dec = 0;
    for (let d = 0; d <= 6; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) { dec = d; break; }
    }
    const s = Math.abs(v).toFixed(Math.min(dec, 2));
    return s.replace(/\.0+$/, '');
  }

  /* 宽表：首列分组，其余每列一个分面；同格多行 = 重复观测 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { facets: [], groups: [], cells: [], empty: true, skipped: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const rest = head.slice(1).filter((h) => h !== '');
    const numHead = rest.filter((h) => isNum(h)).length;
    const hasHead = rest.length > 0 && numHead <= rest.length / 2;
    const body = hasHead ? rows.slice(1) : rows;

    const facets = [];
    for (let j = 1; j < nCol; j++) facets.push(hasHead && head[j] ? head[j] : ('V' + j));
    const groups = [];
    const acc = new Map();
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) { skipped++; return; }
      if (groups.indexOf(g) < 0) groups.push(g);
      facets.forEach((f, j) => {
        const v = r[j + 1];
        if (!isNum(v)) return;
        const k = f + '\u0001' + g;
        if (!acc.has(k)) acc.set(k, { facet: f, group: g, n: 0, sum: 0, sq: 0 });
        const a = acc.get(k);
        a.n++; a.sum += +v; a.sq += (+v) * (+v);
      });
    });
    if (!acc.size) return empty;

    const cells = [];
    acc.forEach((a) => {
      const mean = a.sum / a.n;
      const sd = a.n > 1 ? Math.sqrt(Math.max(0, (a.sq - a.n * mean * mean) / (a.n - 1))) : 0;
      cells.push({ facet: a.facet, group: a.group, n: a.n, mean, sd, se: sd / Math.sqrt(Math.max(1, a.n)) });
    });
    return { facets, groups, cells, skipped, empty: false };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || 860);
    const H = Math.max(300, +st.height || 470);
    const pal = PALETTES[st.palette] || PALETTES.updown;
    const colPos = (Array.isArray(st.colors) && st.colors[0]) || pal.colors[0];
    const colNeg = (Array.isArray(st.colors) && st.colors[1]) || pal.colors[1];
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（首列分组，其余每列一个分面）</text></svg>');
      return out.join('');
    }

    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize2) + '" font-size="' + st.titleSize2
        + '" fill="' + st.titleColor2 + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize2 * 1.9;
    }
    const nF = data.facets.length;
    const nG = data.groups.length;
    const padT = top + st.titleSize + 10;
    const padB = st.tickSize + 12;
    const padL = st.rowLabelSize * 3.6;
    const padR = 14;
    const panelW = Math.max(40, (W - padL - padR) / nF);
    const rowH = Math.max(6, (H - padT - padB) / nG);
    const bandH = rowH * Math.max(0.2, Math.min(1, +st.rowBandRatio || 0.84));
    const barH = rowH * Math.max(0.1, Math.min(1, +st.barRatio || 0.62));

    const errOf = (c) => (st.errType === 'se' ? c.se : c.sd);
    const cellOf = (f, g) => data.cells.find((c) => c.facet === f && c.group === g);

    /* 每个分面各自定量程（原图各面板刻度不同） */
    const ranges = data.facets.map((f) => {
      let m = 0;
      data.cells.forEach((c) => {
        if (c.facet !== f) return;
        const v = Math.abs(c.mean) + errOf(c);
        if (v > m) m = v;
      });
      const step = +st.tickStep > 0 ? +st.tickStep : niceStep(Math.max(m, 0.5), 2);
      const lim = Math.max(step, Math.ceil(Math.max(m, step) / step - 1e-9) * step);
      return { step, lim };
    });

    data.facets.forEach((f, fi) => {
      const px0 = padL + fi * panelW + (+st.facetGap || 0) / 2;
      const px1 = padL + (fi + 1) * panelW - (+st.facetGap || 0) / 2;
      const cx = (px0 + px1) / 2;
      const halfW = (px1 - px0) / 2;
      const rg = ranges[fi];
      const xOf = (v) => cx + (v / rg.lim) * halfW;

      /* 分面标题 */
      out.push('<text x="' + n2(cx) + '" y="' + n2(top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle"'
        + (st.titleBold ? ' font-weight="700"' : '') + '>' + esc(f) + '</text>');

      /* 行底带 + 白色竖网格 */
      data.groups.forEach((g, gi) => {
        const cy = padT + rowH * (gi + 0.5);
        out.push('<rect x="' + n2(px0) + '" y="' + n2(cy - bandH / 2) + '" width="' + n2(px1 - px0)
          + '" height="' + n2(bandH) + '" rx="2" ry="2" fill="' + st.rowBand + '"/>');
      });
      for (let k = 1; k * rg.step <= rg.lim + 1e-9; k++) {
        [k * rg.step, -k * rg.step].forEach((v) => {
          out.push('<line x1="' + n2(xOf(v)) + '" y1="' + n2(padT) + '" x2="' + n2(xOf(v)) + '" y2="'
            + n2(padT + rowH * nG) + '" stroke="' + st.gridColor + '" stroke-width="1.2"/>');
        });
      }
      /* 0 中线 */
      out.push('<line x1="' + n2(cx) + '" y1="' + n2(padT - 2) + '" x2="' + n2(cx) + '" y2="'
        + n2(padT + rowH * nG + 2) + '" stroke="' + st.centerColor + '" stroke-width="0.9"/>');

      /* 条 + 误差棒 */
      data.groups.forEach((g, gi) => {
        const c = cellOf(f, g);
        if (!c) return;
        const cy = padT + rowH * (gi + 0.5);
        const x0 = cx;
        const x1 = xOf(c.mean);
        const color = c.mean >= 0 ? colPos : colNeg;
        out.push('<rect x="' + n2(Math.min(x0, x1)) + '" y="' + n2(cy - barH / 2) + '" width="'
          + n2(Math.abs(x1 - x0)) + '" height="' + n2(barH) + '" fill="' + color + '"'
          + (st.barAlpha < 1 ? ' fill-opacity="' + st.barAlpha + '"' : '') + '><title>'
          + esc(f) + ' · ' + esc(g) + '：均值 ' + c.mean.toFixed(3) + '，n=' + c.n
          + '，' + (st.errType === 'se' ? 'se' : 'sd') + '=' + errOf(c).toFixed(3) + '</title></rect>');
        const err = errOf(c);
        if (err > 0 && +st.errWidth > 0) {
          const a = xOf(c.mean - err);
          const b = xOf(c.mean + err);
          const cap = +st.capPx || 0;
          out.push('<line x1="' + n2(a) + '" y1="' + n2(cy) + '" x2="' + n2(b) + '" y2="' + n2(cy)
            + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
          if (cap > 0) {
            out.push('<line x1="' + n2(a) + '" y1="' + n2(cy - cap) + '" x2="' + n2(a) + '" y2="'
              + n2(cy + cap) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
            out.push('<line x1="' + n2(b) + '" y1="' + n2(cy - cap) + '" x2="' + n2(b) + '" y2="'
              + n2(cy + cap) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
          }
        }
      });

      /* 行名（每块左侧，斜着写） */
      data.groups.forEach((g, gi) => {
        const cy = padT + rowH * (gi + 0.5);
        const lx = px0 - 2;
        const rot = +st.rowLabelRotate || 0;
        out.push('<text x="' + n2(lx) + '" y="' + n2(cy + st.rowLabelSize * 0.34) + '" font-size="'
          + st.rowLabelSize + '" fill="' + st.rowLabelColor + '" text-anchor="end"'
          + (rot ? ' transform="rotate(' + rot + ' ' + n2(lx) + ' ' + n2(cy) + ')"' : '')
          + '>' + esc(g) + '</text>');
      });

      /* 刻度：写绝对值（左右对称） */
      const ty = padT + rowH * nG + st.tickSize + 3;
      for (let k = 0; k * rg.step <= rg.lim + 1e-9; k++) {
        const v = k * rg.step;
        out.push('<text x="' + n2(xOf(v)) + '" y="' + n2(ty) + '" font-size="' + st.tickSize
          + '" fill="' + st.tickColor + '" text-anchor="middle">' + fmtNum(v, rg.step) + '</text>');
        if (k > 0) {
          out.push('<text x="' + n2(xOf(-v)) + '" y="' + n2(ty) + '" font-size="' + st.tickSize
            + '" fill="' + st.tickColor + '" text-anchor="middle">' + fmtNum(v, rg.step) + '</text>');
        }
      }
    });

    out.push('</svg>');
    data.ranges = ranges; data.panelW = panelW; data.rowH = rowH;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['facet,group,n,mean,sd,se'];
    data.cells.forEach((c) => lines.push([c.facet, c.group, c.n, c.mean.toFixed(4), c.sd.toFixed(4), c.se.toFixed(4)].join(',')));
    return lines.join('\n');
  }

  root.PNB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
