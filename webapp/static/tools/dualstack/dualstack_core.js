/* 双形态堆积柱状图内核（counts + 100% stacked，上下两联同 x）
 *
 * 一张图两块：
 *   · 上联＝常规计数堆积，柱高是该类别的**合计**，段＝各成分原始值 —— 看总量与绝对大小；
 *   · 下联＝100% 堆积，每根柱都顶到 100%，段＝该成分在本类别内的**占比** —— 看构成与组间差异。
 *   两联共用同一个 x（类别顺序）与同一套颜色，所以上下能逐柱对应着读。
 *
 * 输入（宽表）：
 *   第 1 列类别（样本 / 组，表头可写 ID / sample / 类别），其余每列一个成分（如 group1…group15）。
 *   值须 ≥ 0；空格当 0；整行全 0 的行跳过。
 *   行列互换（格式二：行＝分组、列＝研究对象）直接转置后传进来即可，画法不变。
 *
 * 排序：
 *   · 段顺序默认按「各成分在全部类别里的占比之和」降序，**最大的贴底**（与平台原图一致）；
 *   · 柱顺序默认不动（可按合计升/降序重排）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（16 色）',
      colors: ['#6A8CC7', '#7FB069', '#4FB3A9', '#5FA8D3', '#9B8EC4', '#B7A6D9',
        '#F2C14E', '#E8A33D', '#E07A5F', '#C94F4F', '#9C5B8E', '#7A9E5E',
        '#3E5C76', '#84A98C', '#B56576', '#8D6E63'],
    },
    tab20: {
      name: '分类 20 色',
      colors: ['#1F77B4', '#AEC7E8', '#FF7F0E', '#FFBB78', '#2CA02C', '#98DF8A',
        '#D62728', '#FF9896', '#9467BD', '#C5B0D5', '#8C564B', '#C49C94',
        '#E377C2', '#F7B6D2', '#7F7F7F', '#C7C7C7'],
    },
    muted: {
      name: '柔和 16 色',
      colors: ['#8FA9CE', '#9DBF8B', '#8CC3BC', '#8FB9D3', '#B3A9D0', '#C6BBDD',
        '#EBD08A', '#E0B573', '#DCA08C', '#C77C7C', '#B08CA0', '#9DB58B',
        '#6E8199', '#A3B7A8', '#C08E96', '#A69286'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    rowOrder: 'none',        /* none | total-asc | total-desc */
    segOrder: 'share-desc',  /* share-desc（最大的贴底）| share-asc | data */
    barWidth: 0.72,
    whiteEdge: 1.1,
    showGrid: true,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 10,
    xLabelRotate: 90,
    xLabelSize: 10,
    yTitleTop: '',
    yTitleBot: '',
    topTickStep: null,
    showPctOnTop: false,     /* 上联柱顶写合计 */
    pctLabelSize: 8,
    showLegend: true,
    legendSize: 10,
    legendCols: 0,           /* 0 = 按宽度自动折行 */
    showTitle: false,
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    panelGap: 34,
    width: 900,
    height: 760,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const fmtInt = (v) => String(Math.round(+v * 100) / 100);
  const sep = (v) => {
    const s = String(Math.round(+v * 100) / 100);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return p.join('.');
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
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：第 1 列类别（样本 / 组），其余每列一个成分');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const body = rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('只有表头没有数据行');

    const segs = head.slice(1).filter((h) => h !== '');
    if (!segs.length) throw new Error('没认出成分列：第 2 列起应当是成分名（如 group1…）');

    const cats = [];
    const matrix = [];
    let skipped = 0;
    body.forEach((r) => {
      const name = String(r[0] == null ? '' : r[0]).trim();
      const vals = segs.map((s, i) => (isNum(r[i + 1]) && +r[i + 1] > 0 ? +r[i + 1] : 0));
      const total = vals.reduce((a, b) => a + b, 0);
      if (!name || total <= 0) { skipped++; return; }
      cats.push({ name, values: vals, total, pct: vals.map((v) => (v / total) * 100) });
    });
    if (!cats.length) throw new Error('每一行都是空的或全 0，画不出来');

    const segTotals = segs.map((s, i) => cats.reduce((a, c) => a + c.values[i], 0));
    const grand = segTotals.reduce((a, b) => a + b, 0);
    return {
      segs, cats, segTotals, grand,
      nCats: cats.length, nSegs: segs.length,
      maxTotal: Math.max.apply(null, cats.map((c) => c.total)),
      skipped,
    };
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(360, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!data || !data.cats || !data.cats.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* 段顺序 */
    let sIdx = data.segs.map((s, i) => i);
    if (st.segOrder === 'share-desc') sIdx.sort((a, b) => data.segTotals[b] - data.segTotals[a]);
    else if (st.segOrder === 'share-asc') sIdx.sort((a, b) => data.segTotals[a] - data.segTotals[b]);

    /* 柱顺序 */
    let cIdx = data.cats.map((c, i) => i);
    if (st.rowOrder === 'total-asc') cIdx.sort((a, b) => data.cats[a].total - data.cats[b].total);
    if (st.rowOrder === 'total-desc') cIdx.sort((a, b) => data.cats[b].total - data.cats[a].total);

    /* 标题 */
    let y = 12;
    if (st.showTitle && st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(y + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      y += +st.titleSize * 1.8;
    }

    /* 图例：先排版再定高度 */
    let legendRows = 0;
    let legendRowItems = [];
    if (st.showLegend) {
      const items = sIdx.map((i) => ({ i, name: data.segs[i], c: colorOf(i) }));
      const boxW = W - 40;
      const unitOf = (it) => it.name.length * st.legendSize * 0.58 + st.legendSize + 18;
      const perRow = (() => {
        if (+st.legendCols > 0) return +st.legendCols;
        let acc = 0;
        let n = 0;
        const max = Math.max(1, items.length);
        for (let k = 0; k < max; k++) {
          if (acc + unitOf(items[k]) > boxW) break;
          acc += unitOf(items[k]);
          n++;
        }
        n = Math.max(1, n);
        /* 折行后若尾行只剩一两个，宁可每行少放几个也要把行数摊匀 */
        const rows = Math.ceil(items.length / n);
        return Math.ceil(items.length / rows);
      })();
      legendRowItems = [];
      for (let k = 0; k < items.length; k += perRow) legendRowItems.push(items.slice(k, k + perRow));
      legendRows = legendRowItems.length;
      const lh = st.legendSize + 5;
      legendRowItems.forEach((rowItems, ri) => {
        const totalW = rowItems.reduce((a, it) => a + unitOf(it), 0);
        let lx = 20 + Math.max(0, ((W - 40) - totalW) / 2);
        const ly = y + 2 + ri * lh;
        rowItems.forEach((it) => {
          out.push('<rect x="' + n2(lx) + '" y="' + n2(ly) + '" width="' + st.legendSize + '" height="'
            + st.legendSize + '" fill="' + it.c + '"/>');
          out.push('<text x="' + n2(lx + st.legendSize + 4) + '" y="' + n2(ly + st.legendSize * 0.86) + '" font-size="'
            + st.legendSize + '" fill="#2B2F45">' + esc(it.name) + '</text>');
          lx += unitOf(it);
        });
      });
      y += legendRows * (st.legendSize + 5) + 8;
    }

    /* 绘图区 */
    const L = 58;
    const R = 18;
    const B = Math.max(40, (+st.xLabelSize) * 5.6);
    const gap = Math.max(10, +st.panelGap);
    const pw = W - L - R;
    const bodyH = H - y - B - 18;
    const h1 = (bodyH - gap) / 2;
    const h2 = h1;
    const p1Top = y + 6;
    const p1Bot = p1Top + h1;
    const p2Top = p1Bot + gap;
    const p2Bot = p2Top + h2;

    const slot = pw / data.cats.length;
    const barW = Math.max(2, slot * Math.max(0.15, Math.min(0.98, +st.barWidth)));

    const yTopMax = isNum(st.topTickStep) && +st.topTickStep > 0
      ? Math.ceil(data.maxTotal / +st.topTickStep) * +st.topTickStep
      : niceMax(data.maxTotal * 1.03, 5);
    const topStep = isNum(st.topTickStep) && +st.topTickStep > 0 ? +st.topTickStep : yTopMax / 5;

    const drawPanel = (top, bot, maxV, ticks, isPct, titleText) => {
      const hh = bot - top;
      const Y = (v) => bot - (v / maxV) * hh;
      /* 网格 + 刻度 */
      for (let k = 0; k <= ticks; k++) {
        const v = (maxV / ticks) * k;
        const yy = Y(v);
        if (st.showGrid) {
          out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
            + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
        }
        out.push('<line x1="' + n2(L - 4) + '" y1="' + n2(yy) + '" x2="' + n2(L) + '" y2="' + n2(yy)
          + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
        const lab = isPct ? fmtInt(v) + '%' : sep(v);
        out.push('<text x="' + n2(L - 8) + '" y="' + n2(yy + 3.4) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="end">' + lab + '</text>');
      }
      /* 轴 */
      out.push('<line x1="' + n2(L) + '" y1="' + n2(top) + '" x2="' + n2(L) + '" y2="' + n2(bot)
        + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
      out.push('<line x1="' + n2(L) + '" y1="' + n2(bot) + '" x2="' + n2(L + pw) + '" y2="' + n2(bot)
        + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
      if (titleText) {
        out.push('<text x="' + n2(L - 8) + '" y="' + n2(top + 8) + '" font-size="' + st.axisSize
          + '" fill="#8B94A5" text-anchor="end">' + esc(titleText) + '</text>');
      }
      return Y;
    };

    const Y1 = drawPanel(p1Top, p1Bot, yTopMax, 5, false, st.yTitleTop);
    const Y2 = drawPanel(p2Top, p2Bot, 100, 5, true, st.yTitleBot);

    /* 柱 */
    data.cats.forEach((c, ci) => {
      const pos = cIdx.indexOf(ci);
      const cx = L + slot * (pos + 0.5);
      const x = cx - barW / 2;
      /* 上联：计数 */
      let acc = 0;
      sIdx.forEach((si) => {
        const v = c.values[si];
        if (v <= 0) return;
        const y0 = Y1(acc);
        acc += v;
        const y1 = Y1(acc);
        out.push('<rect x="' + n2(x) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="'
          + n2(Math.max(0.4, y0 - y1)) + '" fill="' + colorOf(si) + '" stroke="#FFFFFF" stroke-width="'
          + (+st.whiteEdge) + '"><title>' + esc(c.name) + ' · ' + esc(data.segs[si]) + '：' + fmtInt(v)
          + '</title></rect>');
      });
      if (st.showPctOnTop) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(Y1(c.total) - 4) + '" font-size="' + st.pctLabelSize
          + '" fill="#2B2F45" text-anchor="middle">' + sep(c.total) + '</text>');
      }
      /* 下联：100% */
      let acc2 = 0;
      sIdx.forEach((si) => {
        const p = c.pct[si];
        if (p <= 0) return;
        const y0 = Y2(acc2);
        acc2 += p;
        const y1 = Y2(acc2);
        out.push('<rect x="' + n2(x) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="'
          + n2(Math.max(0.4, y0 - y1)) + '" fill="' + colorOf(si) + '" stroke="#FFFFFF" stroke-width="'
          + (+st.whiteEdge) + '"><title>' + esc(c.name) + ' · ' + esc(data.segs[si]) + '：'
          + p.toFixed(1) + '%</title></rect>');
      });
      /* x 标签（只在下联画一次） */
      const lx = cx;
      const ly = p2Bot + 6;
      if (+st.xLabelRotate) {
        out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize
          + '" fill="' + st.axisColor + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate)
          + ' ' + n2(lx) + ' ' + n2(ly) + ')">' + esc(c.name) + '</text>');
      } else {
        out.push('<text x="' + n2(lx) + '" y="' + n2(ly + st.xLabelSize) + '" font-size="' + st.xLabelSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(c.name) + '</text>');
      }
    });

    out.push('</svg>');
    data.geo = {
      L, R, pw, slot, barW, p1Top, p1Bot, p2Top, p2Bot,
      yTopMax, topStep, gap, legendRows, sIdx, cIdx,
    };
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['category,total,' + data.segs.join(',')];
    data.cats.forEach((c) => {
      lines.push([c.name, c.total.toFixed(4)].concat(c.values.map((v) => v)).join(','));
    });
    return lines.join('\n');
  }

  root.DST = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceMax };
})(typeof window !== 'undefined' ? window : this);
