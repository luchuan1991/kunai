/* 分组折线图内核（多组独立 X/Y 点对）
 *
 * 输入：双行表头。第 1 行组名（T1, T1, T2, T2, ...），第 2 行坐标名（X, Y, X, Y, ...），
 *       之后每行是各组的 (X, Y) 点对。组名相同且相邻的两列归为一组。
 *       也兼容「首行组名 + 单行 X/Y」以及「首行 X/Y + 后续每组两列」等常见变形。
 * 出图：二维分组折线。X 轴画在顶部（温度剖面习惯），Y 轴在左侧且数值向下递增（深度习惯）。
 *       各组独立颜色、线型（实线/虚线/点线）、全局透明度，右侧图例。
 *
 * 口径
 * ----
 * 1. 每条折线按各自数据行的先后顺序连线，不插值、不按 X 排序——剖面的采样顺序有意义。
 * 2. 坐标轴范围取所有组的并集；X 顶部、Y 左侧，刻度朝内。
 * 3. fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'Temperature/C', ylab: 'Depth/m',
    axisColor: '#333333', labelColor: '#222222', labelSize: 13, axisTitleSize: 14,
    legend: true, legendSize: 13,
    xTop: true,           /* X 轴在顶部 */
    yDesc: true,          /* Y 数值向下递增（深度） */
    opacity: 1,           /* 全局线条透明度 0~1 */
    grid: false, gridColor: '#e6e9f0',
    colors: ['#e03131', '#e03131', '#e03131'],   /* 默认同色（截图三条红） */
    linetypes: ['solid', 'dash', 'dot'],         /* 实线 / 虚线 / 点线 */
    lw: 2.2,
  };
  const LINE_LABEL = { solid: '实线', dash: '虚线', dot: '点线', dashdot: '点划线' };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 12) + '"'
      + ' fill="' + (o.fill || '#222') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) { hi = lo + 1; }
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function dashOf(t) {
    if (t === 'dash') return '7,5';
    if (t === 'dot') return '1.5,4';
    if (t === 'dashdot') return '7,4,1.5,4';
    return '';
  }

  /* ---------------- 解析双行表头 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少需要表头两行 + 1 行数据');
    const r0 = t[0].map((c) => String(c == null ? '' : c).trim());
    const r1 = t[1].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(2);
    /* 判定是否双行表头：第 2 行至少两处是 X / Y */
    const coordLike = r1.filter((h) => /^x$|^y$/i.test(h)).length;
    let groups = [];
    if (coordLike >= 2) {
      /* 双行表头：相邻同名组名 + X/Y 交替 */
      let i = 0;
      while (i < r0.length) {
        const name = r0[i] || ('G' + (groups.length + 1));
        let j = i + 1;
        while (j < r0.length && r0[j] === name) j++;
        const cols = [];
        for (let k = i; k < j; k++) cols.push(k);
        /* 组内找 X 列和 Y 列 */
        let cx = -1, cy = -1;
        cols.forEach((k) => {
          const h = r1[k].toLowerCase();
          if (h === 'x' && cx < 0) cx = k;
          else if (h === 'y' && cy < 0) cy = k;
        });
        if (cx < 0 || cy < 0) { cx = cols[0]; cy = cols[1]; }
        if (cx != null && cy != null && cy < r0.length) {
          const pts = [];
          body.forEach((r) => {
            if (isNum(r[cx]) && isNum(r[cy])) pts.push([parseFloat(r[cx]), parseFloat(r[cy])]);
          });
          if (pts.length) groups.push({ name: name, x: pts.map((p) => p[0]), y: pts.map((p) => p[1]), n: pts.length });
        }
        i = j;
      }
    } else {
      /* 单行表头：首列作为共享 X，其余列各为一组 Y */
      const name = r0[0] || 'X';
      let k = 1;
      while (k < r0.length) {
        const nm = r0[k] || ('G' + (groups.length + 1));
        const pts = [];
        body.forEach((r) => { if (isNum(r[0]) && isNum(r[k])) pts.push([parseFloat(r[0]), parseFloat(r[k])]); });
        if (pts.length) groups.push({ name: nm, x: pts.map((p) => p[0]), y: pts.map((p) => p[1]), n: pts.length });
        k++;
      }
      if (groups.length === 0 && name) {
        /* 两列 (X,Y) 单组 */
        const pts = [];
        body.forEach((r) => { if (isNum(r[0]) && isNum(r[1])) pts.push([parseFloat(r[0]), parseFloat(r[1])]); });
        if (pts.length) groups.push({ name: name, x: pts.map((p) => p[0]), y: pts.map((p) => p[1]), n: pts.length });
      }
    }
    if (!groups.length) throw new Error('没有解析到有效的 (X, Y) 点对');
    return { groups: groups, nGroups: groups.length, nPoints: groups.reduce((s, g) => s + g.n, 0) };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const gs = data.groups;
    const W = Math.max(360, +st.width || 760), H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const xTop = st.xTop !== false, yDesc = st.yDesc !== false;
    const showLegend = st.legend !== false;
    const op = Math.max(0, Math.min(1, st.opacity == null ? 1 : +st.opacity));

    let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity;
    gs.forEach((g) => {
      g.x.forEach((v) => { xmin = Math.min(xmin, v); xmax = Math.max(xmax, v); });
      g.y.forEach((v) => { ymin = Math.min(ymin, v); ymax = Math.max(ymax, v); });
    });
    if (!(xmax > xmin)) { xmax = xmin + 1; }
    if (!(ymax > ymin)) { ymax = ymin + 1; }
    const padX = (xmax - xmin) * 0.04, padY = (ymax - ymin) * 0.04;
    xmin -= padX; xmax += padX; ymin -= padY; ymax += padY;

    const ml = 76, mr = showLegend ? 132 : 36;
    const mt = (xTop ? 52 : 30) + (st.title ? 34 : 8), mb = (xTop ? 34 : 58);
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const px = (v) => L + (v - xmin) / ((xmax - xmin) || 1) * (R - L);
    const py = (v) => yDesc ? (Tp + (v - ymax) / ((ymin - ymax) || 1) * (Bt - Tp))
                            : (Bt - (v - ymin) / ((ymax - ymin) || 1) * (Bt - Tp));

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 网格 */
    if (st.grid) {
      const tx = ticksOf(xmin, xmax, 6), ty = ticksOf(ymin, ymax, 6);
      tx.ticks.forEach((v) => out.push('<line x1="' + px(v).toFixed(1) + '" y1="' + Tp + '" x2="' + px(v).toFixed(1)
        + '" y2="' + Bt + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>'));
      ty.ticks.forEach((v) => out.push('<line x1="' + L + '" y1="' + py(v).toFixed(1) + '" x2="' + R
        + '" y2="' + py(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>'));
    }

    /* 绘图框 */
    out.push('<rect x="' + L + '" y="' + Tp + '" width="' + (R - L) + '" height="' + (Bt - Tp)
      + '" fill="none" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    /* 刻度与轴标题 */
    const tSize = +st.labelSize || 13;
    const tx = ticksOf(xmin, xmax, 6), ty = ticksOf(ymin, ymax, 6);
    tx.ticks.forEach((v) => {
      const X = px(v);
      if (xTop) {
        out.push('<line x1="' + X.toFixed(1) + '" y1="' + Tp + '" x2="' + X.toFixed(1) + '" y2="' + (Tp + 6)
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
        out.push(T(X, Tp - 8, fmt(v, tx.step), { size: tSize, font: font, fill: st.labelColor, anchor: 'middle' }));
      } else {
        out.push('<line x1="' + X.toFixed(1) + '" y1="' + Bt + '" x2="' + X.toFixed(1) + '" y2="' + (Bt + 6)
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
        out.push(T(X, Bt + 8 + tSize, fmt(v, tx.step), { size: tSize, font: font, fill: st.labelColor, anchor: 'middle' }));
      }
    });
    ty.ticks.forEach((v) => {
      const Y = py(v);
      out.push('<line x1="' + L + '" y1="' + Y.toFixed(1) + '" x2="' + (L - 6) + '" y2="' + Y.toFixed(1)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      out.push(T(L - 10, Y + tSize * 0.35, fmt(v, ty.step), { size: tSize, font: font, fill: st.labelColor, anchor: 'end' }));
    });
    /* 轴标题 */
    const axSize = +st.axisTitleSize || 14;
    if (st.xlab) {
      out.push(T((L + R) / 2, xTop ? Tp - 34 : Bt + 34 + tSize, st.xlab,
        { size: axSize, font: font, fill: st.labelColor, anchor: 'middle', weight: '400' }));
    }
    if (st.ylab) {
      out.push(T(22, (Tp + Bt) / 2, st.ylab,
        { size: axSize, font: font, fill: st.labelColor, anchor: 'middle', rotate: 90 }));
    }

    /* 折线 */
    const lw = +st.lw || 2.2;
    gs.forEach((g, i) => {
      const color = (st.colors && st.colors[i]) || DEFAULT_STYLE.colors[i % DEFAULT_STYLE.colors.length] || '#e03131';
      const lt = (st.linetypes && st.linetypes[i]) || DEFAULT_STYLE.linetypes[i % DEFAULT_STYLE.linetypes.length] || 'solid';
      const dash = dashOf(lt);
      const pts = g.x.map((xv, k) => px(xv).toFixed(1) + ' ' + py(g.y[k]).toFixed(1)).join(' L');
      out.push('<path d="M' + pts + '" fill="none" stroke="' + esc(color) + '" stroke-width="' + lw
        + '" stroke-opacity="' + op + '"' + (dash ? ' stroke-dasharray="' + dash + '"' : '')
        + ' stroke-linejoin="round" stroke-linecap="round"/>');
    });

    /* 图例 */
    if (showLegend) {
      const lx = R + 26, ly0 = Tp + 14, gap = Math.max(30, tSize + 20);
      gs.forEach((g, i) => {
        const color = (st.colors && st.colors[i]) || '#e03131';
        const lt = (st.linetypes && st.linetypes[i]) || 'solid';
        const dash = dashOf(lt);
        const cy = ly0 + i * gap;
        out.push('<line x1="' + lx + '" y1="' + cy + '" x2="' + (lx + 34) + '" y2="' + cy
          + '" stroke="' + esc(color) + '" stroke-width="' + lw + '" stroke-opacity="' + op + '"'
          + (dash ? ' stroke-dasharray="' + dash + '"' : '') + '/>');
        out.push(T(lx + 42, cy + tSize * 0.35, g.name, { size: tSize, font: font, fill: st.labelColor }));
      });
    }

    if (st.title) {
      out.push(T(W / 2, (st.title ? 24 : 16), st.title,
        { size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
          anchor: 'middle', weight: st.titleBold ? '700' : '' }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [];
    const maxN = Math.max.apply(null, data.groups.map((g) => g.n));
    const head = [];
    data.groups.forEach((g) => { head.push(g.name + '_X', g.name + '_Y'); });
    out.push(head.join(','));
    for (let i = 0; i < maxN; i++) {
      const row = [];
      data.groups.forEach((g) => {
        row.push(i < g.n ? g.x[i] : '', i < g.n ? g.y[i] : '');
      });
      out.push(row.join(','));
    }
    return '\ufeff' + out.join('\n');
  }

  root.GL = {
    DEFAULT_STYLE: DEFAULT_STYLE, LINE_LABEL: LINE_LABEL,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
