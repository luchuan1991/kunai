/* 样本分布甜甜圈（表型特征分布矩阵）
 *
 * 一张表：第一列分组（Cluster），其余列是表型特征，单元格填类别标签。
 * 输出：行=分组、列=特征的甜甜圈矩阵
 *   外环 = 该组内的类别构成；内环 = 全体样本的总体构成（半透明）
 *   最下一行 = 「该特征 × 分组」列联表的卡方检验 P 值
 *   期望频数 <5 的格子超过 20% 时标 †，提示卡方近似不可靠
 */
(function (root) {
  'use strict';

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function r1(v) { return Math.round(v * 10) / 10; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNA(v) {
    return v === null || v === undefined || v === ''
      || (typeof v === 'string' && /^(na|nan|null|none|-)$/i.test(v.trim()));
  }
  function textW(s, size) {
    const str = String(s == null ? '' : s);
    let w = 0;
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += size;
      else if (/[iIl1.,;:'|!\[\]()]/.test(ch)) w += size * 0.30;
      else if (/[A-Z0-9mwMW]/.test(ch)) w += size * 0.66;
      else w += size * 0.53;
    }
    return w;
  }

  /* ------------------------------ 卡方 ------------------------------ */
  function lgamma(x) {
    const c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028,
      771.32342877765313, -176.61502916214059, 12.507343278686905,
      -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
    if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x);
    x -= 1;
    let a = c[0];
    const t = x + 7.5;
    for (let i = 1; i < 9; i++) a += c[i] / (x + i);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
  }
  function gser(a, x) {
    let ap = a, del = 1 / a, sum = del;
    for (let n = 1; n < 300; n++) {
      ap += 1; del *= x / ap; sum += del;
      if (Math.abs(del) < Math.abs(sum) * 1e-13) break;
    }
    return sum * Math.exp(-x + a * Math.log(x) - lgamma(a));
  }
  function gcf(a, x) {
    let b = x + 1 - a, c = 1e300, d = 1 / b, h = d;
    for (let i = 1; i < 300; i++) {
      const an = -i * (i - a);
      b += 2;
      d = an * d + b;
      if (Math.abs(d) < 1e-300) d = 1e-300;
      c = b + an / c;
      if (Math.abs(c) < 1e-300) c = 1e-300;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < 1e-13) break;
    }
    return Math.exp(-x + a * Math.log(x) - lgamma(a)) * h;
  }
  /* 卡方上尾概率 P(χ² > x | df) */
  function chi2sf(x, df) {
    if (!(x > 0) || df <= 0) return 1;
    const a = df / 2, xx = x / 2;
    return xx < a + 1 ? 1 - gser(a, xx) : gcf(a, xx);
  }

  function chisqTest(table) {
    const R = table.length, C = table[0].length;
    const rs = table.map((r) => r.reduce((a, b) => a + b, 0));
    const cs = [];
    for (let j = 0; j < C; j++) {
      let s = 0;
      for (let i = 0; i < R; i++) s += table[i][j];
      cs.push(s);
    }
    const N = rs.reduce((a, b) => a + b, 0);
    let chi = 0, small = 0, cells = 0, minExp = Infinity;
    for (let i = 0; i < R; i++) {
      for (let j = 0; j < C; j++) {
        const e = rs[i] * cs[j] / N;
        cells += 1;
        if (e < 5) small += 1;
        if (e < minExp) minExp = e;
        if (e > 0) chi += (table[i][j] - e) * (table[i][j] - e) / e;
      }
    }
    const df = (R - 1) * (C - 1);
    return { chi, df, p: chi2sf(chi, df), smallRatio: cells ? small / cells : 0, minExp };
  }

  /* P 值格式：与 R 侧 format.pval / 原卡片一致，保留 2 位有效数字。
   * 0.164 → 0.16、0.699 → 0.7、0.0248 → 0.025、0.00011 → 0.00011，
   * 小于 1e-4 改用科学计数法：4.209e-05 → 4.2e-05、2.959e-06 → 3e-06。
   * 写成「p < 0.001」会丢掉组间差异的量级，审稿时无法据此判断证据强度。 */
  function fmtP(p) {
    if (!isFinite(p)) return 'NA';
    if (p <= 0) return '<1e-15';
    const e = Math.floor(Math.log10(p));
    let mant = Math.round((p / Math.pow(10, e)) * 10) / 10;
    let ex = e;
    if (mant >= 10) { mant = 1; ex = e + 1; }
    if (ex < -4) return String(mant) + 'e' + (ex < 0 ? '-' : '') + String(Math.abs(ex)).padStart(2, '0');
    const dec = Math.max(0, 1 - ex);
    return p.toFixed(dec).replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  /* ------------------------------ 建模 ------------------------------ */
  const cmp = (a, b) => String(a).localeCompare(String(b), 'zh', { numeric: true });

  function parse(raw) {
    if (!raw || raw.length < 3) throw new Error('数据太少：至少 3 行（含表头）');
    const head = raw[0].map((h) => String(h == null ? '' : h).trim());
    const rows = raw.slice(1).filter((r) => r && r.some((v) => !isNA(v)));
    if (!rows.length) throw new Error('表里没有有效数据行');
    const rowKey = 0;
    const groups = Array.from(new Set(rows.map((r) => String(r[rowKey]).trim()))).sort(cmp);
    const feats = [];
    for (let j = 1; j < head.length; j++) feats.push(j);
    if (!feats.length) throw new Error('除首列外至少还要有一列表型特征');

    const catOrder = {};
    feats.forEach((j) => {
      const set = new Set();
      rows.forEach((r) => { if (!isNA(r[j])) set.add(String(r[j]).trim()); });
      catOrder[j] = Array.from(set).sort(cmp);
    });
    /* 全局类别顺序：按列顺序 + 列内顺序，同名合并 → 同一类别在各列同色 */
    const global = [];
    const seen = new Set();
    feats.forEach((j) => catOrder[j].forEach((c) => {
      if (!seen.has(c)) { seen.add(c); global.push(c); }
    }));

    const cells = groups.map((g) => {
      const sub = rows.filter((r) => String(r[rowKey]).trim() === g);
      return feats.map((j) => {
        const counts = {};
        catOrder[j].forEach((c) => { counts[c] = 0; });
        let tot = 0;
        sub.forEach((r) => {
          if (!isNA(r[j])) { const k = String(r[j]).trim(); counts[k] = (counts[k] || 0) + 1; tot += 1; }
        });
        return { counts, total: tot };
      });
    });

    const overall = feats.map((j) => {
      const counts = {};
      catOrder[j].forEach((c) => { counts[c] = 0; });
      let tot = 0;
      rows.forEach((r) => {
        if (!isNA(r[j])) { const k = String(r[j]).trim(); counts[k] = (counts[k] || 0) + 1; tot += 1; }
      });
      return { counts, total: tot };
    });

    const tests = feats.map((j) => {
      const cats = catOrder[j];
      const table = groups.map((g) => cats.map((c) => rows.filter((r) =>
        String(r[rowKey]).trim() === g && !isNA(r[j]) && String(r[j]).trim() === c).length));
      /* 全零列（该类别在某组里从没出现）不参与检验，否则 df 会被虚增 */
      const keep = [];
      for (let k = 0; k < cats.length; k++) if (table.some((row) => row[k] > 0)) keep.push(k);
      const t2 = table.map((row) => keep.map((k) => row[k]));
      const cats2 = keep.map((k) => cats[k]);
      if (cats2.length < 2) return { p: 1, chi: 0, df: 0, smallRatio: 0, minExp: 0, cats: cats2 };
      return Object.assign(chisqTest(t2), { cats: cats2 });
    });

    const groupSizes = {};
    groups.forEach((g) => { groupSizes[g] = rows.filter((r) => String(r[rowKey]).trim() === g).length; });
    feats.forEach((j) => {
      if (!catOrder[j].length) throw new Error('列「' + head[j] + '」全是缺失值');
    });

    return {
      head, rows, groups, feats, catOrder, global, cells, overall, tests, groupSizes,
      n: rows.length, groupName: head[0] || '分组',
    };
  }

  /* ------------------------------ 配色 ------------------------------ */
  const PALETTE = ['#a0522d', '#8e44ad', '#2e6db4', '#f2b3b3', '#7fbfbf', '#d94f3d', '#ded1a8',
    '#d63ad6', '#2b2b2b', '#1f6f9c', '#6b6b3a', '#1a3fa0', '#3fb54a', '#1fbf5e', '#7a7a1f',
    '#7e57c2', '#b39ddb', '#f2e06b', '#c62828', '#00897b', '#ef8f3a', '#5c6bc0', '#b56576',
    '#6d597a', '#355070', '#eaac8b', '#4d908e', '#43aa8b'];

  function colorOf(cat, model, style) {
    if (style.catColors && style.catColors[cat]) return style.catColors[cat];
    const k = model.global.indexOf(cat);
    const pal = (style.palette && style.palette.length) ? style.palette : PALETTE;
    return pal[(k >= 0 ? k : 0) % pal.length];
  }

  /* ------------------------------ 样式 ------------------------------ */
  const DEFAULT_STYLE = {
    width: 0,          // 0 = 由调用方（页面）给容器宽
    padX: 14, padY: 12,
    labelW: 78, headerH: 30, pRowH: 26,
    colW: 0,           // 0 = 自动
    rowH: 92,
    ring: 7,
    inner: true,       // 内环画总体分布
    showP: true,
    title: '',
    titleSize: 14,
    fontSize: 11.5,
    legend: true,
    legendSize: 10,
    bg: '#FFFFFF',
    lineColor: '#D9D8E4',
    headBg: '#F4F3F8',
    rowBg: ['#FBFBFF', '#FDFDFF'],
    textColor: '#2F2B3D',
    subColor: '#9A95A8',
    catColors: {},
    palette: null,
  };

  function render(model, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const m = model;
    const nRow = m.groups.length, nCol = m.feats.length;
    const labelW = st.labelW, headerH = st.headerH;
    const pRowH = st.showP ? st.pRowH : 0;
    const padX = st.padX, padY = st.padY;
    const titleH = st.title ? st.titleSize + 12 : 0;

    const W = Math.max(320, Math.round(Number(st.width) > 0 ? Number(st.width) : 640));
    let colW = Number(st.colW) > 0 ? Number(st.colW) : Math.floor((W - padX * 2 - labelW) / Math.max(1, nCol));
    colW = Math.max(56, Math.min(170, colW));
    const rowH = Math.max(40, Number(st.rowH) || 92);
    const gridW = labelW + nCol * colW;

    /* 图例高度：按宽度换行 */
    const legendItems = m.global;
    const lh = st.legendSize + 8;
    let legendRows = 0;
    if (st.legend && legendItems.length) {
      let x = 0;
      legendRows = 1;
      legendItems.forEach((c) => {
        const w = 12 + textW(c, st.legendSize) + 12;
        if (x + w > gridW && x > 0) { legendRows += 1; x = 0; }
        x += w;
      });
    }
    const legendH = legendRows ? legendRows * lh + 10 : 0;

    const H = Math.ceil(padY * 2 + titleH + headerH + nRow * rowH + pRowH + legendH);
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, \'Microsoft YaHei\', sans-serif">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');

    let y = padY;
    if (st.title) {
      p.push('<text x="' + r1(W / 2) + '" y="' + r1(y + st.titleSize) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="#2F3444" text-anchor="middle">' + esc(st.title) + '</text>');
      y += titleH;
    }
    const x0 = padX, y0 = y;
    const gridH = headerH + nRow * rowH + pRowH;

    /* 表头 */
    p.push('<rect x="' + x0 + '" y="' + r1(y0) + '" width="' + r1(gridW) + '" height="' + headerH
      + '" fill="' + esc(st.headBg) + '"/>');
    p.push('<text x="' + r1(x0 + 9) + '" y="' + r1(y0 + 19) + '" font-size="11.5" font-weight="600" fill="#3B3648">'
      + esc(m.groupName) + '</text>');
    m.feats.forEach((j, k) => {
      const cx = x0 + labelW + k * colW;
      let label = String(m.head[j]);
      /* 列名放不下就截断加省略号，不要压到隔壁列 */
      const maxW = colW - 10;
      if (textW(label, 11.5) > maxW) {
        while (label.length > 2 && textW(label + '…', 11.5) > maxW) label = label.slice(0, -1);
        label += '…';
      }
      p.push('<text x="' + r1(cx + 8) + '" y="' + r1(y0 + 19) + '" font-size="11.5" font-weight="600" fill="#3B3648">'
        + esc(label) + '</text>');
    });

    /* 行 + 甜甜圈 */
    m.groups.forEach((gr, i) => {
      const ry = y0 + headerH + i * rowH;
      p.push('<rect x="' + x0 + '" y="' + r1(ry) + '" width="' + r1(gridW) + '" height="' + r1(rowH)
        + '" fill="' + (i % 2 ? st.rowBg[1] : st.rowBg[0]) + '"/>');
      p.push('<text x="' + r1(x0 + 8) + '" y="' + r1(ry + rowH / 2 - 1) + '" font-size="12" font-weight="600" fill="'
        + esc(st.textColor) + '">' + esc(gr) + '</text>');
      p.push('<text x="' + r1(x0 + 8) + '" y="' + r1(ry + rowH / 2 + 12) + '" font-size="9.5" fill="'
        + esc(st.subColor) + '">(n=' + m.groupSizes[gr] + ')</text>');
      m.feats.forEach((j, k) => {
        const cx = x0 + labelW + k * colW + colW / 2;
        const cy = ry + rowH / 2;
        const cell = m.cells[i][k];
        const ov = m.overall[k];
        const R = Math.min(colW, rowH) * 0.34;
        const w = Math.min(st.ring, R * 0.30);
        const cats = m.catOrder[j];
        if (!cell.total) {
          p.push('<circle cx="' + r1(cx) + '" cy="' + r1(cy) + '" r="' + r1(R) + '" fill="none" stroke="#E8E6EF" stroke-width="1"/>');
          return;
        }
        /* 外环：本组构成；内环：总体构成（半透明） */
        ringSectors(p, cx, cy, R, w, cell, cats, m, st, 1);
        if (st.inner) ringSectors(p, cx, cy, R - w - 2.6, w * 0.9, ov, cats, m, st, 0.5);
      });
    });

    /* 卡方行 */
    if (st.showP) {
      const py = y0 + headerH + nRow * rowH;
      p.push('<rect x="' + x0 + '" y="' + r1(py) + '" width="' + r1(gridW) + '" height="' + pRowH
        + '" fill="#F7F6FB"/>');
      p.push('<text x="' + r1(x0 + 6) + '" y="' + r1(py + 17) + '" font-size="10" fill="#4A4558">chisq.test</text>');
      m.feats.forEach((j, k) => {
        const t = m.tests[k];
        const cx = x0 + labelW + k * colW + colW / 2;
        /* P 值给具体数值而非「<0.001」：审稿时靠它判断证据强度 */
        const txt = 'p = ' + fmtP(t.p);
        p.push('<text x="' + r1(cx) + '" y="' + r1(py + 17) + '" font-size="10.5" fill="#3B3648" text-anchor="middle">'
          + esc(txt) + '</text>');
        if (t.smallRatio > 0.2) {
          p.push('<text x="' + r1(cx + textW(txt, 10.5) / 2 + 2) + '" y="' + r1(py + 17)
            + '" font-size="10.5" fill="#B26A3A">†</text>');
        }
      });
    }

    /* 网格线 */
    const gp = [];
    for (let k = 0; k <= nCol; k++) {
      const xx = r1(x0 + labelW + k * colW) - 0.5;
      gp.push('M' + xx + ' ' + r1(y0) + 'V' + r1(y0 + gridH));
    }
    for (let i = 0; i <= nRow; i++) {
      const yy = r1(y0 + headerH + i * rowH) - 0.5;
      gp.push('M' + x0 + ' ' + yy + 'H' + r1(x0 + gridW));
    }
    p.push('<path d="' + gp.join('') + '" stroke="' + esc(st.lineColor) + '" stroke-width="1" fill="none"/>');
    p.push('<rect x="' + (x0 + 0.5) + '" y="' + (y0 + 0.5) + '" width="' + (gridW - 1) + '" height="'
      + (gridH - 1) + '" fill="none" stroke="' + esc(st.lineColor) + '" stroke-width="1"/>');

    /* 图例 */
    if (st.legend && legendItems.length) {
      let lx = x0, ly = y0 + gridH + 10 + st.legendSize;
      legendItems.forEach((c) => {
        const w = 12 + textW(c, st.legendSize) + 12;
        if (lx + w > x0 + gridW && lx > x0) { lx = x0; ly += lh; }
        p.push('<rect x="' + r1(lx) + '" y="' + r1(ly - st.legendSize + 1) + '" width="9" height="9" rx="1.5" fill="'
          + esc(colorOf(c, m, st)) + '"/>');
        p.push('<text x="' + r1(lx + 12) + '" y="' + r1(ly) + '" font-size="' + st.legendSize
          + '" fill="#3B3648">' + esc(c) + '</text>');
        lx += w;
      });
    }

    p.push('</svg>');
    return { svg: p.join(''), width: W, height: H, colW };
  }

  /* 一个环：把 cell.counts 按 cats 顺序画成扇环 */
  function ringSectors(p, cx, cy, R, w, cell, cats, m, st, alpha) {
    let total = 0;
    cats.forEach((c) => { total += cell.counts[c] || 0; });
    if (!total || R <= w) return;
    const rIn = Math.max(1, R - w);
    let a = -Math.PI / 2;
    cats.forEach((c) => {
      const v = cell.counts[c] || 0;
      if (!v) return;
      const a1 = a + (v / total) * Math.PI * 2;
      p.push(annulus(cx, cy, R, rIn, a, a1, colorOf(c, m, st), alpha));
      a = a1;
    });
  }

  function annulus(cx, cy, R, rIn, a0, a1, color, alpha) {
    const op = alpha === undefined || alpha >= 1 ? '' : ' fill-opacity="' + alpha + '"';
    const sweep = a1 - a0;
    if (sweep >= Math.PI * 2 - 1e-6) {
      /* 整圈：用圆环（描边）画，避免 arc 起止点重合导致 path 退化 */
      const rm = (R + rIn) / 2;
      return '<circle cx="' + r1(cx) + '" cy="' + r1(cy) + '" r="' + r1(rm) + '" fill="none" stroke="'
        + color + '" stroke-width="' + r1(R - rIn) + '"' + op + '/>';
    }
    const p0 = [cx + R * Math.cos(a0), cy + R * Math.sin(a0)];
    const p1 = [cx + R * Math.cos(a1), cy + R * Math.sin(a1)];
    const p2 = [cx + rIn * Math.cos(a1), cy + rIn * Math.sin(a1)];
    const p3 = [cx + rIn * Math.cos(a0), cy + rIn * Math.sin(a0)];
    const large = sweep > Math.PI ? 1 : 0;
    const d = 'M' + r2(p0[0]) + ' ' + r2(p0[1])
      + 'A' + r1(R) + ' ' + r1(R) + ' 0 ' + large + ' 1 ' + r2(p1[0]) + ' ' + r2(p1[1])
      + 'L' + r2(p2[0]) + ' ' + r2(p2[1])
      + 'A' + r1(rIn) + ' ' + r1(rIn) + ' 0 ' + large + ' 0 ' + r2(p3[0]) + ' ' + r2(p3[1])
      + 'Z';
    return '<path d="' + d + '" fill="' + color + '" stroke="#FFFFFF" stroke-width="0.7"' + op + '/>';
  }

  /* ------------------------------ 统计表 ------------------------------ */
  function toCsv(m) {
    const lines = [];
    const head = ['Group', 'N'];
    m.feats.forEach((j) => m.catOrder[j].forEach((c) => head.push(m.head[j] + '=' + c)));
    m.feats.forEach((j) => head.push(m.head[j] + '_chisq_p'));
    lines.push(head.join(','));
    m.groups.forEach((g, i) => {
      const row = [g, m.groupSizes[g]];
      m.feats.forEach((j, k) => m.catOrder[j].forEach((c) => row.push(m.cells[i][k].counts[c] || 0)));
      m.feats.forEach((j, k) => row.push(Number(m.tests[k].p).toFixed(6)));
      lines.push(row.join(','));
    });
    return lines.join('\n');
  }

  root.SD = { parse, render, toCsv, chisqTest, chi2sf, fmtP, PALETTE, DEFAULT_STYLE, colorOf, textW };
}(typeof window !== 'undefined' ? window : globalThis));
