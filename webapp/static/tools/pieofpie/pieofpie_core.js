/* 子母环饼图内核（pie-of-pie：饼图 + 环状图 + 连接带）
 *
 * 形态（对齐平台卡片截图）：
 *   · 左边一张**饼图**，圆周按「数据一」的数值切分，标签写在扇区里（名称 + 值 + 占比）；
 *   · 右边一段**环状图**，只放「数据一」首行那一组的内部构成（数据二），开口朝东；
 *   · 两者之间一块**连接带**：左边界是首行扇区的外弧，右边界是环的内弧，同一淡色填充，
 *     所以视觉上「从饼里拽出来放大」；
 *   · 环上每一段按「数据二」各自数值在本组内的占比切，占比各自归一到 100%。
 *
 * 口径（重要，与截图有一处刻意的不同）：
 *   · 平台截图里环上五段全写 0%，是因为它把 0.15 这种**分数**直接当百分数格式化（%.0f → 0%）。
 *     这里一律按「该段 / 数据二合计」算比例：0.15/1.00 = 15%、0.30/1.00 = 30%。
 *   · 数据二合计与首行数值不相等时不报错，按各自合计归一，并在状态栏与 CSV 里标注这一差异
 *     （常见情形：数据一是计数 40，数据二是构成比例 0.15–0.30，两套量纲）。
 *
 * 角度约定：θ 从正东（3 点）起、逆时针为正；首行扇区以 0° 为中心，其余按顺时针依次排开。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色',
      colors: ['#D8A566', '#9B109B', '#6C6FC9', '#F7CBD1', '#7CC3B3', '#B98BB4', '#8FB573', '#E2A45E'],
      subs: ['#C8905A', '#8E1590', '#6672C7', '#F3C3CA', '#7CC3B3', '#B0A6D8', '#9FC46E', '#E0A45E'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B', '#E377C2', '#7F7F7F'],
      subs: ['#4C9BD1', '#FF9F4D', '#5CB85C', '#E05C5C', '#AC85CC', '#A87A6B', '#E998CE', '#A0A0A0'],
    },
    muted: {
      name: '柔和六色',
      colors: ['#C7A17A', '#8E6C9E', '#7D8FC4', '#EFC4C8', '#86BFAE', '#B7A9D6'],
      subs: ['#B08F6B', '#7E5F8D', '#6E80B3', '#E7B7BC', '#77B2A1', '#A89AC8'],
    },
    warm: {
      name: '暖调六色',
      colors: ['#E0A458', '#C05746', '#8C4A5B', '#D98E73', '#F2C48D', '#A8763E'],
      subs: ['#D2954C', '#B04E3E', '#7E4252', '#CC7F66', '#E8B87F', '#966A36'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],             /* 主扇区逐块取色，空则用配色方案 */
    subColors: [],          /* 亚组逐块取色 */
    bandColor: '#E3DDF3',   /* 连接带 */
    bandAlpha: 1,
    rotate: 0,              /* 整张饼的旋转角：首行扇区始终以 (0+rotate)° 为中心 */
    span: 106,              /* 环状图单侧张角，整段 = 2 × span */
    ringDist: 2.0,          /* 环心距 / 饼半径 */
    ringInner: 0.42,        /* 环内径 / 饼半径 */
    ringOuter: 0.86,        /* 环外径 / 饼半径 */
    whiteEdge: 1.0,         /* 扇块之间的白色分隔线 */
    labelMode: 'all',       /* all | pie | ring | none */
    pieLabelR: 0.60,        /* 饼标签所在半径（相对饼半径） */
    pieFont: 13,
    ringFont: 11.5,
    ringLabelGap: 0.10,     /* 环标签离外径的距离（相对饼半径） */
    labelColor: '#1F2430',
    haloWidth: 1.4,
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 820,
    height: 430,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  /* 数值显示：整数不带小数点，小数原样（最多四位） */
  const fmtVal = (v) => {
    const x = Math.round(+v * 1e4) / 1e4;
    return String(x);
  };
  const fmtPct = (v, dec) => {
    const d = dec == null ? 1 : dec;
    const s = (+v).toFixed(Math.max(0, Math.min(3, d)));
    return s.indexOf('.') >= 0 ? s.replace(/0+$/, '').replace(/\.$/, '') : s;
  };

  /* ---------------- 解析 ----------------
   * 两张表都按「名称 / 数值」两列认：表头认 pie_name/pie_count、bar_name/bar_count，
   * 也认通用的 name/value/count/名称/数值；没有表头就按 0/1 两列。
   */
  const NAME_RE = /^(pie_name|bar_name|name|item|label|名称|组名|亚组|分组)$/;
  const VAL_RE = /^(pie_count|bar_count|count|value|n|数值|值|数量|比例|占比)$/;

  function cols(rows) {
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim().toLowerCase());
    const looksHead = head.some((h) => NAME_RE.test(h)) || head.some((h) => VAL_RE.test(h));
    let iN = 0;
    let iV = 1;
    if (looksHead) {
      const kN = head.findIndex((h) => NAME_RE.test(h));
      const kV = head.findIndex((h) => VAL_RE.test(h));
      iN = kN >= 0 ? kN : 0;
      iV = kV >= 0 ? kV : (iN === 0 ? 1 : 0);
    }
    return { iN, iV, body: looksHead ? rows.slice(1) : rows };
  }

  function readTable(rows, tag) {
    const out = { items: [], skipped: 0, total: 0 };
    if (!rows || !rows.length) return out;
    const c = cols(rows);
    c.body.forEach((r) => {
      const name = String((r || [])[c.iN] == null ? '' : r[c.iN]).trim();
      const v = (r || [])[c.iV];
      if (!name || !isNum(v) || +v <= 0) { out.skipped++; return; }
      out.items.push({ name, value: +v });
      out.total += +v;
    });
    if (!out.items.length) throw new Error(tag + '没有一行可用：需要「名称 / 数值」两列，数值须 > 0');
    return out;
  }

  function parse(pieRows, barRows) {
    const A = readTable(pieRows, '数据一');
    const B = readTable(barRows, '数据二');
    if (A.items.length < 2) {
      throw new Error('数据一至少要有两组：首行是要再分组的那一组，其余是饼图上别的扇区');
    }
    const main = A.items[0];
    const others = A.items.slice(1);
    const pie = A.items.map((it) => ({ name: it.name, value: it.value, pct: (it.value / A.total) * 100 }));
    const subs = B.items.map((it) => ({ name: it.name, value: it.value, pct: (it.value / B.total) * 100 }));
    main.pct = (main.value / A.total) * 100;

    /* 口径核对：数据二合计与首行数值是否同一个量纲 */
    const ratio = B.total / main.value;
    const consistent = Math.abs(ratio - 1) <= 0.005;
    return {
      pie, subs, main, others,
      pieTotal: A.total, subTotal: B.total,
      nPie: pie.length, nSub: subs.length,
      skippedPie: A.skipped, skippedBar: B.skipped,
      consistent, ratio,
      empty: false,
    };
  }

  /* ---------------- 几何 ----------------
   * 首行扇区恒以 rotate° 为中心：上边界 a0 = rotate + pct·1.8，下边界 a1 = rotate − pct·1.8，
   * 其余扇区从 a1 起顺时针依次铺满剩下的角度。这样换数据也不用改参数。
   */
  function geom(data, st) {
    const R = 1;
    const rot = +st.rotate || 0;
    const half = data.main.pct * 1.8;
    const a0 = rot + half;
    const a1 = rot - half;
    const pieSlices = data.pie.map((it, i) => {
      if (i === 0) return { it, t0: a0, t1: a1 };
      /* 前面几块的累计角度 */
      let acc = 0;
      for (let k = 1; k < i; k++) acc += data.pie[k].pct * 3.6;
      const from = a1 - acc;
      return { it, t0: from, t1: from - it.pct * 3.6 };
    });
    return { R, a0, a1, rot, pieSlices };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(260, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
    const subColorOf = (i) => (Array.isArray(st.subColors) && st.subColors[i])
      || (pal.subs && pal.subs[i % pal.subs.length])
      || pal.colors[(i + 1) % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!data || data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据</text></svg>');
      return out.join('');
    }

    /* ---- 画布：数据坐标（饼心 0,0，半径 1）→ 屏幕 ---- */
    let topY = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (topY + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      topY += +st.titleSize * 1.9;
    }
    /* 内容包围盒（数据坐标）：左边到 −1，右边到环外 + 标签余量 */
    const bx0 = -1.08;
    const bx1 = +st.ringDist + +st.ringOuter + 0.62;
    const by0 = -1.08;
    const by1 = 1.08;
    const pad = 8;
    const s = Math.min((W - pad * 2) / (bx1 - bx0), (H - topY - pad) / (by1 - by0));
    const ox = pad + ((W - pad * 2) - (bx1 - bx0) * s) / 2 - bx0 * s;
    const cy = topY + ((H - topY - pad) - (by1 - by0) * s) / 2 + by1 * s;
    const X = (x) => ox + x * s;
    const Y = (y) => cy - y * s;
    const P = (t, r) => [X(r * Math.cos(t * Math.PI / 180)), Y(r * Math.sin(t * Math.PI / 180))];

    const G = geom(data, st);
    const R = 1;
    const C2 = [+st.ringDist, 0];
    const ri = +st.ringInner;
    const ro = +st.ringOuter;
    const SPAN = Math.max(30, Math.min(170, +st.span));
    const P2 = (t, r) => [X(C2[0] + r * Math.cos(t * Math.PI / 180)), Y(r * Math.sin(t * Math.PI / 180))];

    /* SVG 圆弧：t0 → t1 顺时针（屏幕）取 sweep=1 */
    const arcTo = (p, r, t1, large, sweep) => ' A' + n2(r * s) + ' ' + n2(r * s) + ' 0 '
      + (large ? 1 : 0) + ' ' + sweep + ' ' + n2(p[0]) + ' ' + n2(p[1]);

    /* ---- 1) 连接带：饼的首行外弧 + 环内弧 ---- */
    const bandPts = [];
    const N = 90;
    for (let i = 0; i <= N; i++) {
      const t = G.a0 + (G.a1 - G.a0) * (i / N);
      bandPts.push(P(t, R));
    }
    for (let i = 0; i <= N; i++) {
      const t = -SPAN + 2 * SPAN * (i / N);
      bandPts.push(P2(t, ri));
    }
    out.push('<path d="M' + bandPts.map((q) => n2(q[0]) + ' ' + n2(q[1])).join(' L') + ' Z"'
      + ' fill="' + st.bandColor + '" fill-opacity="' + (+st.bandAlpha || 1) + '" stroke="none"/>');

    /* ---- 2) 饼图 ---- */
    G.pieSlices.forEach((sl, i) => {
      const t0 = Math.max(sl.t0, sl.t1);
      const t1 = Math.min(sl.t0, sl.t1);
      const p0 = P(t0, R);
      const p1 = P(t1, R);
      out.push('<path d="M' + n2(X(0)) + ' ' + n2(Y(0)) + ' L' + n2(p0[0]) + ' ' + n2(p0[1])
        + arcTo(p1, R, t1, (t0 - t1) > 180, 1) + ' Z"'
        + ' fill="' + colorOf(i) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge) + '">'
        + '<title>' + esc(sl.it.name) + '：' + fmtVal(sl.it.value) + '（' + fmtPct(sl.it.pct) + '%）</title></path>');
    });

    /* ---- 3) 环状图：数据二，自上而下按数据顺序 ---- */
    const ringSegs = [];
    let accum = SPAN;
    data.subs.forEach((it, i) => {
      const w = (it.pct / 100) * 2 * SPAN;
      const t0 = accum;
      const t1 = accum - w;
      accum = t1;
      ringSegs.push({ it, t0, t1, i });
      const q0 = P2(t0, ro);
      const q1 = P2(t1, ro);
      const q2 = P2(t1, ri);
      const q3 = P2(t0, ri);
      const large = (t0 - t1) > 180;
      out.push('<path d="M' + n2(q0[0]) + ' ' + n2(q0[1]) + arcTo(q1, ro, t1, large, 1)
        + ' L' + n2(q2[0]) + ' ' + n2(q2[1]) + arcTo(q3, ri, t0, large, 0) + ' Z"'
        + ' fill="' + subColorOf(i) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge) + '">'
        + '<title>' + esc(it.name) + '：' + fmtVal(it.value) + '（占 ' + esc(data.main.name) + ' 的 '
        + fmtPct(it.pct) + '%）</title></path>');
    });

    /* ---- 4) 标签 ---- */
    const showPie = st.labelMode === 'all' || st.labelMode === 'pie';
    const showRing = st.labelMode === 'all' || st.labelMode === 'ring';
    if (showPie) {
      G.pieSlices.forEach((sl) => {
        const t = (Math.max(sl.t0, sl.t1) + Math.min(sl.t0, sl.t1)) / 2;
        const p = P(t, +st.pieLabelR);
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.pieFont
          + '" fill="' + st.labelColor + '" text-anchor="middle" dominant-baseline="middle"'
          + ' stroke="#FFFFFF" stroke-width="' + (+st.haloWidth) + '" stroke-linejoin="round"'
          + ' paint-order="stroke">' + esc(sl.it.name) + ' n=' + fmtVal(sl.it.value) + ', '
          + fmtPct(sl.it.pct) + '%</text>');
      });
    }
    if (showRing) {
      ringSegs.forEach((sg) => {
        const t = (sg.t0 + sg.t1) / 2;
        const p = P2(t, ro + +st.ringLabelGap);
        const c = Math.cos(t * Math.PI / 180);
        const ha = c > 0.18 ? 'start' : (c < -0.18 ? 'end' : 'middle');
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.ringFont
          + '" fill="' + st.labelColor + '" text-anchor="' + ha + '" dominant-baseline="middle">'
          + esc(sg.it.name) + ' n=' + fmtVal(sg.it.value) + ', ' + fmtPct(sg.it.pct) + '%</text>');
      });
    }

    out.push('</svg>');
    /* 把关键几何回填给页面，便于 chips/自检直接引用 */
    data.geo = { s, ox, cy, ri, ro, ringDist: C2[0], span: SPAN, a0: G.a0, a1: G.a1 };
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['label,raw_value,percent,layer'];
    data.pie.forEach((it) => lines.push([it.name, it.value, it.pct.toFixed(2), 'pie'].join(',')));
    data.subs.forEach((it) => lines.push([it.name, it.value, it.pct.toFixed(2),
      'sub_of_' + data.main.name].join(',')));
    return lines.join('\n');
  }

  root.POF = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, geom };
})(typeof window !== 'undefined' ? window : this);
