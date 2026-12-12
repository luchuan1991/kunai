/* 堆叠柱泡图（stacked bubble column）
 *
 * 每个 X 类目立一「柱」，柱由一串圆泡堆成：面积 ∝ 数值，颜色＝段（Group），
 * 柱的总高度是各泡直径之和 —— 所以它读的是「构成 + 每一块的大小」，不是严格的比例长度。
 *
 * 输入：第 1 列 type（决定一根柱由几串泡组成：一种 type 一串，并排）、
 *      第 2 列 Group（决定颜色，也是堆叠顺序）、其余每列一个 X 类目（如 2017…2024）。
 *
 * 为什么用 √v 定半径：面积编码才符合视觉直觉（半径直接 ∝ 数值会把相差 2 倍的泡画成 4 倍面积）。
 * 半径的绝对尺度由最高那一串自动定：让最高的柱子刚好填满绘图区，换数据不用调参数。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '原图四色', colors: ['#2E5E8C', '#5B9BD5', '#A8C5DA', '#D6E4F0', '#7FB069', '#E8A33D'] },
    warm: { name: '暖色系', colors: ['#B5546A', '#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58'] },
    cool: { name: '冷色系', colors: ['#22577A', '#38A3A5', '#57CC99', '#80ED99', '#6FB3B8', '#A8C5DA'] },
    morandi: { name: '莫兰迪', colors: ['#7B8FA1', '#A3B5C4', '#C9D6DF', '#8E9AAF', '#B0A8B9', '#D5C9C0'] },
    gray: { name: '灰阶', colors: ['#2F343D', '#5A616B', '#8A9199', '#B7BCC2', '#D2D6DA', '#E6E9EC'] },
  };

  const DEFAULT_STYLE = {
    width: 820, height: 560,
    palette: 'original',
    colors: null,
    /* 编码 */
    stackMode: 'bar',      /* bar（柱高线性 + 段内泡）| bubble（纯泡堆叠，柱高=Σ直径） */
    /* 泡 */
    sizeScale: 1,          /* 半径整体缩放，1＝按最高柱自动铺满 */
    bubbleGap: 1.2,        /* 相邻泡之间的留白（px） */
    bubbleAlpha: 0.92,
    strokeOn: true,
    strokeColor: '#FFFFFF',
    strokeW: 1,
    /* 柱 */
    colGap: 0.26,          /* 同一 X 类目内两串泡之间的缝（相对柱宽） */
    typeGap: 0.34,         /* 类目之间的缝 */
    showTotal: true,       /* 柱顶写合计 */
    totalSize: 9,
    /* 轴 */
    axisColor: '#2B2F45',
    axisSize: 10,
    showGrid: false,
    /* 文字 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    yTitle: '',
    xTitle: '',
    xLabelSize: 10,
    xLabelRotate: 0,
    /* 图例 */
    showLegend: true,
    legendPos: 'right',    /* right | bottom | none */
    legendSize: 9,
    /* 尺寸图例（气泡参照） */
    showSizeLegend: true,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头 + 两行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 4) throw new Error('至少要四列：type / Group / 一个类目列 以上');

    const cats = head.slice(2).map((h, i) => ({ name: h || ('列' + (i + 3)), col: i + 2 }));
    const types = [];       /* type 出现顺序 */
    const groups = [];      /* Group 出现顺序 */
    const map = {};         /* type → catName → group → value */
    let skipped = 0;

    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const ty = String(row[0] == null ? '' : row[0]).trim();
      const gp = String(row[1] == null ? '' : row[1]).trim();
      if (!ty || !gp) { skipped++; continue; }
      const vals = cats.map((c) => row[c.col]);
      /* 整行没有正数（空、0、负数）就当无效行，不让它凭空造出一个 type / Group */
      if (vals.every((v) => v === '' || v == null || !isNum(v) || +v <= 0)) { skipped++; continue; }
      if (types.indexOf(ty) < 0) { types.push(ty); map[ty] = {}; }
      if (groups.indexOf(gp) < 0) groups.push(gp);
      cats.forEach((c, i) => {
        const v = vals[i];
        if (v === '' || v == null || !isNum(v) || +v <= 0) return;
        if (!map[ty][c.name]) map[ty][c.name] = {};
        map[ty][c.name][gp] = (map[ty][c.name][gp] || 0) + +v;
      });
    }
    if (!types.length) throw new Error('没读到有效行：前两列要填 type 与 Group，后面填数值');

    /* 结构：每个 (type, cat) 一组泡，泡按 groups 顺序堆 */
    const cols = [];
    types.forEach((ty) => {
      cats.forEach((c) => {
        const rec = map[ty][c.name] || {};
        const items = groups.filter((g) => rec[g] > 0).map((g) => ({ group: g, value: rec[g] }));
        if (!items.length) return;
        cols.push({
          type: ty, cat: c.name, items,
          total: items.reduce((a, it) => a + it.value, 0),
          rSum: items.reduce((a, it) => a + Math.sqrt(it.value), 0),
        });
      });
    });
    if (!cols.length) throw new Error('每一格都是空的或 0，没有可画的泡');

    return {
      cats: cats.map((c) => c.name), types, groups, cols,
      nCats: cats.length, nTypes: types.length, nGroups: groups.length, skipped,
      maxTotal: Math.max.apply(null, cols.map((c) => c.total)),
      rMaxSum: Math.max.apply(null, cols.map((c) => c.rSum)),
      nBubbles: cols.reduce((a, c) => a + c.items.length, 0),
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!d || !d.cols.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.8;
    }

    /* 图例宽 / 高 */
    const legendOn = st.showLegend && st.legendPos !== 'none';
    let legendW = 0, legendH = 0;
    if (legendOn && st.legendPos === 'right') {
      const longest = Math.max.apply(null, d.groups.map((g) => String(g).length));
      /* 尺寸图例要放得下「1000」这种四位数（泡直径 + 文字），否则数字会被右边缘切掉 */
      const sizeLegendW = st.showSizeLegend ? 48 + 4 * (+st.legendSize) * 0.62 : 0;
      legendW = Math.max(66, Math.min(210, 26 + longest * (+st.legendSize) * 0.62 + sizeLegendW));
    }
    if (legendOn && st.legendPos === 'bottom') {
      legendH = (+st.legendSize) + 14;
    }
    /* 尺寸图例占右侧图例下方的一块 */
    const sizeLegendH = st.showSizeLegend ? 74 : 0;

    /* 左侧要放得下 yMax 这种四位数，否则刻度被裁成只剩后两位 */
    const yMaxDigits = 4;
    const L = 14 + (st.yTitle ? (+st.axisSize + 10) : 0) + yMaxDigits * (+st.axisSize) * 0.62;
    const R = 14 + legendW;
    const B = (+st.axisSize) + (st.xTitle ? 22 : 8) + (+st.xLabelRotate ? 24 : 6) + legendH;
    const plotTop = top + 4;
    const plotBot = H - B;
    const ph = Math.max(40, plotBot - plotTop);
    const pw = Math.max(80, W - L - R);

    /* 槽位：每个 X 类目占一格，格内并排 nTypes 串泡 */
    const slot = pw / Math.max(1, d.nCats);
    const usable = slot * (1 - Math.max(0, Math.min(0.8, +st.typeGap || 0)));
    const colGapR = Math.max(0, Math.min(0.8, +st.colGap || 0));
    const colW = d.nTypes > 1 ? usable / (d.nTypes + (d.nTypes - 1) * colGapR) : usable;
    const gap = Math.max(0, +st.bubbleGap || 0);

    /* 两种编码：
     *   bar    —— 柱高按数值线性堆叠（和普通堆叠柱一样可比），每段内嵌一个面积∝数值的泡；
     *   bubble —— 纯泡堆叠，柱高 = Σ直径，radius = k·√v，k 同时受高度与宽度约束。
     */
    const mode = st.stackMode === 'bubble' ? 'bubble' : 'bar';
    const maxN = Math.max.apply(null, d.cols.map((c) => c.items.length));
    const maxVal = Math.max.apply(null, d.cols.reduce((a, c) => a.concat(c.items.map((it) => it.value)), [0]));
    /* 纯泡模式：先按宽度定半径上限，再看高度够不够 */
    const kWidth = (colW * 0.98 / 2) / Math.sqrt(Math.max(1, maxVal));
    const kHeight = (ph - maxN * gap) / (2 * (d.rMaxSum || 1));
    const k = Math.min(kWidth, kHeight) * Math.max(0.1, +st.sizeScale || 1);

    /* 线性模式的柱宽与 Y 轴 */
    const barW = Math.max(3, colW * 0.92);
    const yMax = (function () {
      const v = Math.max.apply(null, d.cols.map((c) => c.total)) * 1.06;
      if (!(v > 0)) return 1;
      const raw = v / 4;
      const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
      const norm = raw / mag;
      const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
      return step * mag * 4;
    })();
    const Y = (v) => plotBot - (v / yMax) * ph;

    /* 基线 + 左轴 */
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop - 6) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="12" y="' + n2(ty) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
        + '" text-anchor="middle" transform="rotate(-90 12 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 线性模式才画 Y 刻度；纯泡模式柱高不代表数值，画刻度会误导 */
    if (mode === 'bar') {
      const ticks = 4;
      for (let t = 0; t <= ticks; t++) {
        const v = (yMax / ticks) * t;
        const yy = Y(v);
        if (t > 0) {
          out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
            + '" stroke="' + (st.showGrid ? '#EDF0F5' : '#F5F7FA') + '" stroke-width="1"/>');
        }
        out.push('<text x="' + n2(L - 5) + '" y="' + n2(yy + (+st.axisSize) * 0.34) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="end">'
          + (Math.abs(v - Math.round(v)) < 1e-9 ? Math.round(v) : n2(v)) + '</text>');
      }
    } else if (st.showGrid) {
      [0.25, 0.5, 0.75, 1].forEach((f) => {
        const yy = plotBot - ph * f;
        out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
          + '" stroke="#F5F7FA" stroke-width="1"/>');
      });
    }

    d.cats.forEach((cat, ci) => {
      const gx0 = L + slot * ci + (slot - usable) / 2;
      for (let ti = 0; ti < d.nTypes; ti++) {
        const ty = d.types[ti];
        const col = d.cols.find((c) => c.cat === cat && c.type === ty);
        if (!col) continue;
        const cx = gx0 + colW * (ti + 0.5) + colW * colGapR * ti;

        if (mode === 'bar') {
          /* 线性堆叠：段高 ∝ 段值，段内嵌一个泡（半径 ∝ √段值，且不超过段高与柱宽的一半） */
          let acc = 0;
          col.items.forEach((it) => {
            const gi = d.groups.indexOf(it.group);
            const y0 = Y(acc);
            acc += it.value;
            const y1 = Y(acc);
            const hh = Math.max(1, y0 - y1);
            out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="'
              + n2(hh) + '" fill="' + colorOf(gi) + '" fill-opacity="' + (+st.bubbleAlpha + 0.06)
              + '"><title>' + esc(cat) + ' · ' + esc(ty) + ' · ' + esc(it.group) + '：' + it.value
              + '（占该柱 ' + (it.value / col.total * 100).toFixed(1) + '%）</title></rect>');
            const r = Math.min(hh / 2, barW / 2) * 0.82;
            if (r >= 2.2) {
              out.push('<circle cx="' + n2(cx) + '" cy="' + n2((y0 + y1) / 2) + '" r="' + n2(r)
                + '" fill="#FFFFFF" fill-opacity="0.55" stroke="#FFFFFF" stroke-width="0.8"/>');
            }
          });
          if (st.showTotal) {
            out.push('<text x="' + n2(cx) + '" y="' + n2(Y(col.total) - 4) + '" font-size="' + st.totalSize
              + '" fill="#8B94A5" text-anchor="middle">' + col.total + '</text>');
          }
        } else {
          /* 纯泡堆叠：柱高 = Σ直径 */
          let y = plotBot;
          col.items.forEach((it) => {
            const gi = d.groups.indexOf(it.group);
            const r = Math.max(1.2, k * Math.sqrt(it.value));
            y -= r;
            out.push('<circle cx="' + n2(cx) + '" cy="' + n2(y) + '" r="' + n2(r) + '" fill="' + colorOf(gi)
              + '" fill-opacity="' + (+st.bubbleAlpha)
              + (st.strokeOn ? '" stroke="' + st.strokeColor + '" stroke-width="' + (+st.strokeW) : '')
              + '"><title>' + esc(cat) + ' · ' + esc(ty) + ' · ' + esc(it.group) + '：' + it.value
              + '（占该柱 ' + (it.value / col.total * 100).toFixed(1) + '%）</title></circle>');
            y -= r + gap;
          });
          if (st.showTotal) {
            out.push('<text x="' + n2(cx) + '" y="' + n2(y - gap + 2) + '" font-size="' + st.totalSize
              + '" fill="#8B94A5" text-anchor="middle">' + col.total + '</text>');
          }
        }
      }

      /* X 标签（一个类目标一次，居中在整格） */
      const lx = L + slot * (ci + 0.5);
      const ly = plotBot + (+st.axisSize) + 5;
      if (+st.xLabelRotate) {
        out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize + '" fill="' + st.axisColor
          + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate) + ' ' + n2(lx) + ' ' + n2(ly) + ')">'
          + esc(cat) + '</text>');
      } else {
        out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize + '" fill="' + st.axisColor
          + '" text-anchor="middle">' + esc(cat) + '</text>');
      }
    });

    if (st.xTitle) {
      out.push('<text x="' + n2(L + pw / 2) + '" y="' + n2(H - 4) + '" font-size="' + st.axisSize + '" fill="'
        + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }

    /* 右侧图例：颜色（Group） */
    if (legendOn && st.legendPos === 'right') {
      const lh = Math.max(12, (+st.legendSize) + 6);
      const x0 = W - legendW + 8;
      out.push('<text x="' + n2(x0) + '" y="' + n2(plotTop - 4) + '" font-size="' + (+st.legendSize) + '" fill="#6B7280">'
        + 'Group</text>');
      d.groups.forEach((g, i) => {
        const ly = plotTop + 10 + i * lh;
        out.push('<circle cx="' + n2(x0 + (+st.legendSize) * 0.55) + '" cy="' + n2(ly - (+st.legendSize) * 0.3)
          + '" r="' + n2((+st.legendSize) * 0.45) + '" fill="' + colorOf(i) + '"/>');
        out.push('<text x="' + n2(x0 + (+st.legendSize) + 6) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
          + '" fill="#2B2F45">' + esc(g) + '</text>');
      });

      /* 尺寸图例：三个参照泡 */
      if (st.showSizeLegend) {
        const refs = niceRefs(d.maxTotal);
        let ly = plotTop + 10 + d.groups.length * lh + 18;
        out.push('<text x="' + n2(x0) + '" y="' + n2(ly) + '" font-size="' + (+st.legendSize) + '" fill="#6B7280">'
          + '面积 = 数值</text>');
        ly += 6;
        refs.forEach((v) => {
          const r = Math.max(1.2, k * Math.sqrt(v));
          ly += r * 2 + 4;
          out.push('<circle cx="' + n2(x0 + 24) + '" cy="' + n2(ly - r) + '" r="' + n2(r) + '" fill="#C9D2DE"'
            + ' stroke="#FFFFFF" stroke-width="1"/>');
          out.push('<text x="' + n2(x0 + 44) + '" y="' + n2(ly - r + 3) + '" font-size="' + st.legendSize
            + '" fill="#4A5262">' + v + '</text>');
        });
        d.geo = d.geo || {};
        d.geo.sizeLegendTop = plotTop + 10 + d.groups.length * lh + 18;
      }
    } else if (legendOn && st.legendPos === 'bottom') {
      const lsize = +st.legendSize;
      const unit = (g) => String(g).length * lsize * 0.6 + lsize + 16;
      const total = d.groups.reduce((a, g) => a + unit(g), 0);
      let lx = Math.max(6, (W - total) / 2);
      const ly = H - 4;
      d.groups.forEach((g, i) => {
        out.push('<circle cx="' + n2(lx + lsize * 0.5) + '" cy="' + n2(ly - lsize * 0.32) + '" r="'
          + n2(lsize * 0.45) + '" fill="' + colorOf(i) + '"/>');
        out.push('<text x="' + n2(lx + lsize + 4) + '" y="' + n2(ly) + '" font-size="' + lsize
          + '" fill="#2B2F45">' + esc(g) + '</text>');
        lx += unit(g);
      });
    }

    out.push('</svg>');
    d.geo = Object.assign(d.geo || {}, {
      L, R, plotTop, plotBot, ph, pw, slot, colW, barW, k, gap, mode, yMax,
      legendW, legendH, sizeLegendH,
    });
    return out.join('');
  }

  /* 尺寸图例的参照值：取最大合计的 1/1、1/2、1/4，再取整 */
  function niceRefs(v) {
    const base = Math.max(1, v);
    const raw = [base, base / 2, base / 4];
    return raw.map((x) => {
      const mag = Math.pow(10, Math.floor(Math.log(x) / Math.LN10));
      return Math.max(1, Math.round(x / mag) * mag);
    }).filter((x, i, a) => a.indexOf(x) === i);
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const rows = ['type,category,group,value,pct_in_column,column_total'];
    d.cols.forEach((c) => {
      c.items.forEach((it) => {
        rows.push([c.type, c.cat, it.group, it.value, (it.value / c.total * 100).toFixed(2), c.total].join(','));
      });
    });
    return rows.join('\n');
  }

  root.BSK = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, niceRefs };
})(typeof window !== 'undefined' ? window : globalThis);
