/* 李克特图内核（Likert diverging stacked bar，按列做频数交叉表）
 *
 * 输入是**原始答题表**：每行一个受访者，每列一个题目/年份，格子里是选项（A/B/C/D…）。
 * 本卡按列做交叉表，再把选项劈成两半：
 *   · 后一半（如 C/D）放**左侧**（不同意方向），由内向外，
 *   · 前一半（如 A/B）放**右侧**（同意方向），由内向外，最强的排最外。
 * 所以柱子从中间零线向两边长，左右各以 100% 为满格，两端标该侧合计百分比。
 *
 * 口径：
 *   ① 分母是**该列的作答人数**（不是全表），所以每根柱左右合计正好 100%；
 *   ② 空值/未作答不计入该列分母，并在状态栏报数；
 *   ③ 选项顺序默认按字母/首次出现排序，可在参数里把「左侧档数」调成 1/2/3。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    likert4: {
      name: '经典两极（深蓝/浅蓝 | 浅红/红）',
      colors: ['#2F4B8F', '#98A8CE', '#F4A3A3', '#E62A21', '#7B5EA7', '#F2C14E'],
    },
    likert5: {
      name: '五级（蓝→灰→红）',
      colors: ['#2F4B8F', '#7C93C4', '#D9DCE3', '#F0A0A0', '#E62A21', '#F2C14E'],
    },
    muted: {
      name: '柔和两极',
      colors: ['#4A5A72', '#A9B4C8', '#E8B3B3', '#C0533F', '#9B8CB5', '#E4C08A'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'likert4',
    colors: [],
    leftCount: 2,          /* 从末尾取几档放左侧；4 档 → 2 */
    barHeight: 0.62,
    whiteEdge: 1,
    showPctInside: true,   /* 段内写百分比 */
    pctSize: 9,
    thinCut: 16,
    showSideTotal: true,   /* 两端写该侧合计 */
    sideTotalSize: 10,
    showPctSign: false,    /* 合计带 % 号 */
    axisTicks: [0, 25, 50, 75, 100],
    showGrid: false,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 10,
    rowLabelSize: 11,
    xTitle: '',
    showLegend: true,
    legendSize: 10,
    titleText: '',
    titleSize: 13,
    titleColor: '#2B2F45',
    width: 780,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  /* ---------------- 解析：原始作答表 → 交叉表 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：第一行是题目/年份，每行一个受访者，格子里填选项');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const colNames = head.filter((h) => h !== '');
    if (colNames.length < 1) throw new Error('没认出列：第一行应当是题目 / 年份名');

    /* 选项顺序：按出现顺序收集，若全是单字母则按字母排 */
    const seen = [];
    const body = rows.slice(1);
    body.forEach((r) => {
      colNames.forEach((c, i) => {
        const v = String((r || [])[i] == null ? '' : r[i]).trim();
        if (v && seen.indexOf(v) < 0) seen.push(v);
      });
    });
    if (!seen.length) throw new Error('格子里没有选项值');
    const allSingleLetters = seen.every((s) => /^[A-Za-z]$/.test(s));
    const levels = allSingleLetters ? seen.slice().sort() : seen.slice();

    const cols = [];
    let skipped = 0;
    colNames.forEach((name, i) => {
      const bag = {};
      levels.forEach((l) => { bag[l] = 0; });
      let total = 0;
      body.forEach((r) => {
        const v = String((r || [])[i] == null ? '' : r[i]).trim();
        if (!v) { skipped++; return; }
        if (!(v in bag)) bag[v] = 0;
        bag[v]++;
        total++;
      });
      cols.push({ name, total, counts: bag });
    });
    const empty = cols.filter((c) => c.total === 0);
    if (empty.length === cols.length) throw new Error('每一列都没有有效作答');
    return { cols, levels, skipped, emptyCols: empty.map((c) => c.name) };
  }

  /* 按 leftCount 切成左右两组 */
  function split(levels, leftCount) {
    const k = Math.max(1, Math.min(levels.length - 1, Math.round(leftCount)));
    const right = levels.slice(0, levels.length - k);          /* 同意侧，上面的更强 */
    const left = levels.slice(levels.length - k);              /* 不同意侧 */
    /* 两侧都按「由内向外＝由弱到强」画：左侧 C→D，右侧 B→A */
    return { left, right, leftDraw: left, rightDraw: right.slice().reverse() };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.likert4;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const sp = split(data.levels, st.leftCount);
    /* 每个选项的颜色按「左外 → 左内 → 右内 → 右外」的顺序取色，保证两端由深到浅 */
    const orderForColor = sp.left.slice().reverse().concat(sp.rightDraw); /* 左外…左内…右内…右外 */
    const colorFor = (lv) => colorOf(orderForColor.indexOf(lv));

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!data.cols.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.9;
    }

    /* 行标签宽度：按最长列名估 */
    const longest = Math.max.apply(null, data.cols.map((c) => String(c.name).length));
    const cjk = /[\u4e00-\u9fff]/.test(data.cols.map((c) => String(c.name)).join(''));
    const labelW = Math.min(150, Math.max(40, longest * (+st.rowLabelSize) * (cjk ? 1.0 : 0.6) + 10));
    const gutter = st.showSideTotal ? 58 : 8;   /* 行标签与绘图区之间留给左侧合计 */
    const L = labelW + gutter;
    const R = st.showSideTotal ? 62 : 16;
    const B = 46 + (st.showLegend ? +st.legendSize + 18 : 0);
    const plotTop = top + 8;
    const plotBot = H - B;
    const ph = plotBot - plotTop;
    const pw = W - L - R;
    const half = pw / 2;
    const x0 = L + half;                       /* 零线 */

    const plotLeft = L;
    const slot = ph / data.cols.length;
    const barH = Math.max(5, slot * Math.max(0.2, Math.min(0.95, +st.barHeight)));

    /* 竖分隔线 + 底部镜像刻度 */
    const ticks = st.axisTicks || [0, 25, 50, 75, 100];
    ticks.forEach((t) => {
      [x0 - half * (t / 100), x0 + half * (t / 100)].forEach((xx, i) => {
        if (st.showGrid && t > 0) {
          out.push('<line x1="' + n2(xx) + '" y1="' + n2(plotTop) + '" x2="' + n2(xx) + '" y2="' + n2(plotBot)
            + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
        }
        out.push('<text x="' + n2(xx) + '" y="' + n2(plotBot + +st.axisSize + 8) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">' + t + '</text>');
      });
    });
    /* 零线 */
    out.push('<line x1="' + n2(x0) + '" y1="' + n2(plotTop - 4) + '" x2="' + n2(x0) + '" y2="' + n2(plotBot + 4)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');

    /* 行 */
    data.cols.forEach((c, ci) => {
      const yc = plotTop + slot * (ci + 0.5);
      const yb = yc - barH / 2;
      /* 百分比 */
      const pctOf = (lv) => (c.total ? (c.counts[lv] || 0) / c.total * 100 : 0);
      /* 左侧：由内向外 */
      let accL = 0;
      sp.left.forEach((lv) => {
        const p = pctOf(lv);
        if (p <= 0) return;
        const w = (p / 100) * half;
        const x1 = x0 - accL;
        const x = x1 - w;
        accL += w;
        out.push('<rect x="' + n2(x) + '" y="' + n2(yb) + '" width="' + n2(Math.max(0.4, w)) + '" height="'
          + n2(barH) + '" fill="' + colorFor(lv) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
          + '"><title>' + esc(c.name) + ' · ' + esc(lv) + '：' + (c.counts[lv] || 0) + '（' + p.toFixed(1)
          + '%）</title></rect>');
        if (st.showPctInside && w >= +st.thinCut) {
          out.push('<text x="' + n2(x + w / 2) + '" y="' + n2(yc + st.pctSize * 0.35) + '" font-size="' + st.pctSize
            + '" fill="' + textOn(colorFor(lv)) + '" text-anchor="middle">' + p.toFixed(1) + '%</text>');
        }
      });
      /* 右侧：由内向外（right 里前面的更弱，所以按 right 顺序摆） */
      let accR = 0;
      sp.rightDraw.forEach((lv) => {
        const p = pctOf(lv);
        if (p <= 0) return;
        const w = (p / 100) * half;
        const x = x0 + accR;
        accR += w;
        out.push('<rect x="' + n2(x) + '" y="' + n2(yb) + '" width="' + n2(Math.max(0.4, w)) + '" height="'
          + n2(barH) + '" fill="' + colorFor(lv) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
          + '"><title>' + esc(c.name) + ' · ' + esc(lv) + '：' + (c.counts[lv] || 0) + '（' + p.toFixed(1)
          + '%）</title></rect>');
        if (st.showPctInside && w >= +st.thinCut) {
          out.push('<text x="' + n2(x + w / 2) + '" y="' + n2(yc + st.pctSize * 0.35) + '" font-size="' + st.pctSize
            + '" fill="' + textOn(colorFor(lv)) + '" text-anchor="middle">' + p.toFixed(1) + '%</text>');
        }
      });
      /* 两侧合计写在最外侧 */
      if (st.showSideTotal) {
        const lt = accL / half * 100;
        const rt = accR / half * 100;
        const suf = st.showPctSign ? '%' : '%';
        out.push('<text x="' + n2(plotLeft - 8) + '" y="' + n2(yc + st.sideTotalSize * 0.35) + '" font-size="'
          + st.sideTotalSize + '" fill="' + st.axisColor + '" text-anchor="end">' + lt.toFixed(2) + suf + '</text>');
        out.push('<text x="' + n2(plotLeft + pw + 8) + '" y="' + n2(yc + st.sideTotalSize * 0.35) + '" font-size="'
          + st.sideTotalSize + '" fill="' + st.axisColor + '" text-anchor="start">' + rt.toFixed(2) + suf + '</text>');
      }
      /* 行标签 */
      out.push('<text x="' + n2(labelW) + '" y="' + n2(yc + st.rowLabelSize * 0.35) + '" font-size="'
        + st.rowLabelSize + '" fill="#4A5262" text-anchor="end">' + esc(c.name) + '</text>');
    });

    if (st.xTitle) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(plotBot + +st.axisSize + 26) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }

    /* 图例：按左右分两组排（左外→左内，右内→右外） */
    let legendRows = 0;
    if (st.showLegend) {
      const items = orderForColor.map((lv) => ({ lv, c: colorFor(lv) }));  /* D C B A：由强不同意到强同意 */
      const unitOf = (it) => it.lv.length * st.legendSize * 0.62 + st.legendSize + 16;
      const total = items.reduce((a, it) => a + unitOf(it), 0);
      let lx = (W - total) / 2;
      const ly = H - 12;
      items.forEach((it) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.85) + '" width="' + st.legendSize
          + '" height="' + st.legendSize + '" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 4) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
          + '" fill="#2B2F45">' + esc(it.lv) + '</text>');
        lx += unitOf(it);
      });
      legendRows = 1;
    }

    out.push('</svg>');
    data.geo = { L, R, plotLeft, plotTop, plotBot, ph, pw, half, x0, slot, barH,
      leftLevels: sp.left, rightLevels: sp.right, rightDraw: sp.rightDraw, legendRows };
    return out.join('');
  }

  /* 深底用白字 */
  function textOn(hex) {
    const h = String(hex).replace('#', '');
    const n = h.length === 3 ? h[0] + h[0] + h[1] + h[1] + h[2] + h[2] : h;
    const lin = (c) => { const x = c / 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); };
    const L = 0.2126 * lin(parseInt(n.slice(0, 2), 16)) + 0.7152 * lin(parseInt(n.slice(2, 4), 16))
      + 0.0722 * lin(parseInt(n.slice(4, 6), 16));
    return (1.05 / (L + 0.05)) > ((L + 0.05) / 0.0725) ? '#FFFFFF' : '#1F2430';
  }

  function toCsv(data, style) {
    const sp = split(data.levels, (style && style.leftCount) || DEFAULT_STYLE.leftCount);
    const rows = ['item,' + data.levels.join(',') + ',n,left_pct,right_pct'];
    data.cols.forEach((c) => {
      const pctOf = (lv) => (c.total ? (c.counts[lv] || 0) / c.total * 100 : 0);
      const l = sp.left.reduce((a, lv) => a + pctOf(lv), 0);
      const r = sp.right.reduce((a, lv) => a + pctOf(lv), 0);
      rows.push([c.name].concat(data.levels.map((lv) => c.counts[lv] || 0), [c.total,
        l.toFixed(2), r.toFixed(2)]).join(','));
    });
    return rows.join('\n');
  }

  root.LKR = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, split, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
