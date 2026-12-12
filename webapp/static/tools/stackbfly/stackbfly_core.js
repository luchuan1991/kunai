/* 堆叠蝴蝶图内核（stacked butterfly / mirrored stacked bar）
 *
 * 版式（对齐平台卡片）：
 *   · 中间一列是行标签（年份），左右两侧各一根**堆叠横条**，从零线往两边长；
 *   · 左侧 + 右侧＝两种 type（表第 1 列），每段＝一个 Group（表第 2 列），列＝行类别；
 *   · 刻度轴放在顶部，左右两侧镜像（左 1500→0，右 0→1500），刻度带千分位；
 *   · 段从零线往外按 Group **倒序**铺（紧贴零线的是最后一个 Group），左右同序，所以天然左右镜像。
 *
 * 数据形状（宽表）：
 *   第 1 列 type（定左右）｜第 2 列 Group（定段）｜其余每列一个行类别（如 2017…2024）。
 *   只有一种 type 时，两侧画同一份数据（纯镜像），并在状态栏说明。
 *
 * 口径：
 *   ① 两侧共用**同一把尺**（同一个 xMax），左右等长就是等值，这一点比"蝶形并列柱"干净；
 *   ② 段长＝该 Group 的原始值，不做百分化；要看构成比例请用 100% 堆叠；
 *   ③ 行顺序默认按列顺序**倒序**（最后一列在最上面），与平台示例一致，可切正序。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（深蓝 / 粉 / 橙 / 青）',
      colors: ['#1F3A5F', '#F0656B', '#F5A73B', '#4FC3E8', '#7B5EA7', '#57B894', '#D9534F', '#8C8C8C'],
    },
    jewel: {
      name: '宝石色',
      colors: ['#253B6E', '#E15F6B', '#F2A33C', '#59C3D9', '#6A4C93', '#3E8E7E', '#C1553B', '#9AA0A6'],
    },
    muted: {
      name: '柔和',
      colors: ['#4A5A72', '#E39B9B', '#EFC583', '#9CCBD6', '#9B8CB5', '#93C2B0', '#C99483', '#B9BEC4'],
    },
    cool: {
      name: '冷色',
      colors: ['#16324F', '#5B8FB9', '#7FB7BE', '#A8D5E2', '#3D5A80', '#6A8CAF', '#9BB7D4', '#CBDDE9'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    barHeight: 0.62,        /* 条高 / 行间距 */
    centerGap: 62,          /* 中间留给行标签的宽度（px） */
    stackFromCenter: 'reverse',  /* reverse：紧贴零线的是最后一个 Group | data：按表内顺序 */
    rowOrder: 'reverse',    /* reverse：最后一列在最上 | data：按列顺序 */
    tickCount: 5,           /* 每侧几格（不含 0） */
    xMax: null,             /* 手动指定单侧最大值 */
    showAxis: true,
    showRowLabel: true,
    rowLabelSize: 11,
    showValue: false,       /* 段内写数值 */
    valueSize: 9,
    thinCut: 26,            /* 段短于这个像素就不写字 */
    axisSize: 10,
    axisColor: '#2B2F45',
    thousandSep: true,
    showLegend: true,
    legendPos: 'bottom',
    legendSize: 11,
    whiteEdge: 1.2,
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    width: 900,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const sep = (v, on) => {
    const s = String(Math.round(+v * 1000) / 1000);
    if (!on) return s;
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return p.join('.');
  };

  /* ---------------- 解析 ----------------
   * 宽表：A=type（左右）｜B=Group（段）｜C..=行类别（列名可以有小数尾巴，统一转成整数字符串）
   */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：第 1 列 type、第 2 列 Group、其余每列一个行类别（如年份）');
    const head = (rows[0] || []).map((x) => {
      const v = x == null ? '' : x;
      return (typeof v === 'number' && Math.abs(v - Math.round(v)) < 1e-9) ? String(Math.round(v)) : String(v).trim();
    });
    const body = rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== ''
      && String(r[1] == null ? '' : r[1]).trim() !== '');
    if (!body.length) throw new Error('只有表头没有数据行');

    const rowNames = head.slice(2).filter((h) => h !== '');
    if (!rowNames.length) throw new Error('没认出列：第 3 列起应当是行类别（如 2017、2018…）');

    const sides = [];
    const groups = [];
    const cells = new Map();     /* side|group -> {rowName: value} */
    let skipped = 0;
    body.forEach((r) => {
      const side = String(r[0] == null ? '' : r[0]).trim();
      const grp = String(r[1] == null ? '' : r[1]).trim();
      if (!side || !grp) { skipped++; return; }
      if (sides.indexOf(side) < 0) sides.push(side);
      if (groups.indexOf(grp) < 0) groups.push(grp);
      const k = side + '\u0001' + grp;
      if (!cells.has(k)) cells.set(k, {});
      const bag = cells.get(k);
      rowNames.forEach((rn, i) => {
        const v = r[i + 2];
        if (isNum(v) && +v !== 0) bag[rn] = (bag[rn] || 0) + +v;
      });
    });
    if (!sides.length) throw new Error('没认出 type：第 1 列不能为空');
    if (sides.length > 2) throw new Error('第 1 列最多两种 type（左右各一种），现在有 ' + sides.length + ' 种');

    const mirror = sides.length === 1;
    const leftSide = sides[0];
    const rightSide = mirror ? sides[0] : sides[1];

    const rowsData = rowNames.map((rn) => {
      const seg = (side) => groups.map((g) => {
        const bag = cells.get(side + '\u0001' + g) || {};
        return { group: g, value: bag[rn] || 0 };
      });
      const L = seg(leftSide);
      const R = seg(rightSide);
      const sum = (a) => a.reduce((s, x) => s + x.value, 0);
      return { name: rn, left: L, right: R, leftSum: sum(L), rightSum: sum(R) };
    });

    if (isNum(DEFAULT_STYLE.xMax)) { /* 占位，样式在 render 里处理 */ }
    const maxV = Math.max.apply(null, rowsData.map((r) => Math.max(r.leftSum, r.rightSum)));
    return {
      sides: [leftSide, rightSide], mirror, groups, rows: rowsData,
      rowNames, nRows: rowsData.length, nGroups: groups.length,
      maxValue: maxV, skipped,
    };
  }

  /* ---------------- 刻度 ---------------- */
  function niceMax(v, ticks) {
    if (!(v > 0)) return 1;
    const raw = v / Math.max(1, ticks);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
    return Math.ceil(v / (step * mag)) * step * mag;
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(300, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (gi) => (Array.isArray(st.colors) && st.colors[gi]) || pal.colors[gi % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!data || !data.rows || !data.rows.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) top += +st.titleSize * 1.9;
    const axisH = st.showAxis ? (+st.axisSize + 14) : 0;
    const legendH = (st.showLegend && st.legendPos === 'bottom') ? (+st.legendSize + 20) : 0;
    const M = 18;
    const gap = Math.max(30, +st.centerGap);
    const halfW = (W - M * 2 - gap) / 2;
    const plotTop = top + axisH;
    const plotH = H - plotTop - legendH - 10;
    const nRows = data.rows.length;
    const slot = plotH / nRows;
    const barH = Math.max(6, slot * Math.max(0.2, Math.min(0.95, +st.barHeight)));

    let xMax = data.maxValue;
    const ticks = Math.max(2, Math.min(8, +st.tickCount || 5));
    if (isNum(st.xMax) && +st.xMax > 0) xMax = +st.xMax;
    else xMax = niceMax(xMax * 1.02, ticks);
    const unit = halfW / xMax;

    const cxL = M + halfW;          /* 左侧零线 */
    const cxR = cxL + gap;          /* 右侧零线 */

    /* 行顺序 */
    const order = data.rows.map((r, i) => i);
    if (st.rowOrder !== 'data') order.reverse();

    /* 组顺序：从零线往外 */
    const gOrder = data.groups.map((g, i) => i);
    if (st.stackFromCenter !== 'data') gOrder.reverse();

    /* ---- 顶部镜像刻度 ---- */
    if (st.showAxis) {
      const yA = plotTop - 7;
      const step = xMax / ticks;
      for (let k = 0; k <= ticks; k++) {
        const v = step * k;
        const xl = cxL - v * unit;
        const xr = cxR + v * unit;
        out.push('<line x1="' + n2(xl) + '" y1="' + n2(yA - 4) + '" x2="' + n2(xl) + '" y2="' + n2(yA)
          + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
        out.push('<line x1="' + n2(xr) + '" y1="' + n2(yA - 4) + '" x2="' + n2(xr) + '" y2="' + n2(yA)
          + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
        const lab = sep(v, st.thousandSep);
        out.push('<text x="' + n2(xl) + '" y="' + n2(yA - 8) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">' + lab + '</text>');
        out.push('<text x="' + n2(xr) + '" y="' + n2(yA - 8) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">' + lab + '</text>');
      }
      /* 轴线：两段水平线 + 中间留给行标签 */
      out.push('<line x1="' + n2(M) + '" y1="' + n2(yA) + '" x2="' + n2(cxL) + '" y2="' + n2(yA)
        + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
      out.push('<line x1="' + n2(cxR) + '" y1="' + n2(yA) + '" x2="' + n2(W - M) + '" y2="' + n2(yA)
        + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    }

    /* ---- 行 ---- */
    data.rows.forEach((r, ri) => {
      const pos = order.indexOf(ri);
      const yc = plotTop + slot * (pos + 0.5);
      const yb = yc - barH / 2;
      const segs = (list, dir) => {
        let acc = 0;
        gOrder.forEach((gi) => {
          const s = list[gi];
          if (!s || s.value <= 0) return;
          const w = s.value * unit;
          const x = dir < 0 ? (cxL - acc - w) : (cxR + acc);
          out.push('<rect x="' + n2(x) + '" y="' + n2(yb) + '" width="' + n2(Math.max(0.4, w))
            + '" height="' + n2(barH) + '" fill="' + colorOf(gi) + '" stroke="#FFFFFF" stroke-width="'
            + (+st.whiteEdge) + '"><title>' + esc(r.name) + ' · ' + esc(data.sides[dir < 0 ? 0 : 1])
            + ' · ' + esc(s.group) + '：' + sep(s.value, true) + '</title></rect>');
          if (st.showValue && w > +st.thinCut) {
            out.push('<text x="' + n2(x + w / 2) + '" y="' + n2(yc + st.valueSize * 0.35) + '" font-size="'
              + st.valueSize + '" fill="#FFFFFF" text-anchor="middle">' + sep(s.value, st.thousandSep) + '</text>');
          }
          acc += w;
        });
      };
      segs(r.left, -1);
      segs(r.right, 1);
      /* 中间行标签 */
      if (st.showRowLabel) {
        out.push('<text x="' + n2(cxL + gap / 2) + '" y="' + n2(yc + st.rowLabelSize * 0.36) + '" font-size="'
          + st.rowLabelSize + '" fill="#2B2F45" text-anchor="middle" font-weight="600">' + esc(r.name) + '</text>');
      }
    });

    /* ---- 图例 ---- */
    if (st.showLegend && st.legendPos !== 'none') {
      const items = data.groups.map((g, i) => ({ name: g, c: colorOf(i) }));
      const bw = items.map((it) => it.name.length * st.legendSize * 0.62 + 20);
      const total = bw.reduce((a, b) => a + b, 0) + (items.length - 1) * 16;
      let lx = (W - total) / 2;
      const ly = (st.legendPos === 'bottom') ? (H - 12) : (top + +st.legendSize);
      items.forEach((it, i) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.8) + '" width="' + st.legendSize
          + '" height="' + st.legendSize + '" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 5) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
          + '" fill="#2B2F45">' + esc(it.name) + '</text>');
        lx += bw[i] + 16;
      });
    }

    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(+st.titleSize + 6) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
    }

    out.push('</svg>');
    data.geo = { cxL, cxR, plotTop, plotH, slot, barH, unit, xMax, step: xMax / ticks, ticks, halfW, gap, order, gOrder };
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['row,side,group,value'];
    data.rows.forEach((r) => {
      data.groups.forEach((g, gi) => {
        lines.push([r.name, data.sides[0], g, r.left[gi].value].join(','));
        if (!data.mirror) lines.push([r.name, data.sides[1], g, r.right[gi].value].join(','));
      });
    });
    return lines.join('\n');
  }

  root.SBF = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceMax };
})(typeof window !== 'undefined' ? window : this);
