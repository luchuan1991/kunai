/* 双 X 轴折线图内核（两组数据、两条独立 X 轴）
 *
 * 输入：4 列 —— x1, y1, x2, y2
 *   前两列（x1,y1）画在「底部 X 轴」上；后两列（x2,y2）画在「顶部 X 轴」上。
 *   两组行数可以不同，短的一组后面的行留空即可。
 *
 * 出图：同一绘图区，共用一条左侧 Y 轴；
 *   上系列（x2/y2）灰线 + 红点，绿色填充从曲线到绘图区顶部；
 *   下系列（x1/y1）橙线 + 蓝点，橙色填充从曲线到零线。
 *   底轴刻度在下方、顶轴刻度在上方，两条 X 轴各自独立量程。
 *
 * 口径
 * ----
 * 1. 解析按列位取，不看列名；空单元格表示该组在该行已结束。
 * 2. X 轴量程按数据的 min/max 向两侧扩展到整齐刻度（0,5,10…）。
 * 3. Y 轴量程取两组合并的 [0, max]，向上取整到整齐刻度。
 * 4. 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 880, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    /* 轴标题 */
    xlab: 'x', x2lab: '', ylab: 'y',
    axisColor: '#cfd4dd', labelColor: '#555555', labelSize: 11, axisTitleSize: 12,
    /* 线条 */
    lw: 1.6, pt: 3.6,
    /* 颜色 */
    c1: '#f28e2b', f1: '#f5a04a', p1: '#5aa9e6',
    c2: '#6b7280', f2: '#3ec98e', p2: '#e03131',
    fill1: true, fill2: true, fillOpacity: 0.78,
    legend: false, legendSize: 11,
    grid: true, gridColor: '#eef0f4',
  };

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
    const ang = o.rotate
      ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6)
      - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  function num(v) {
    if (v == null || v === '') return null;
    const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/,/g, ''));
    return isFinite(n) ? n : null;
  }
  /* 把 [lo,hi] 向外扩到整齐刻度 */
  function padAxis(lo, hi) {
    if (!(hi > lo)) { hi = lo + 1; }
    const st = niceStep(hi - lo, 6);
    return { lo: +((Math.floor(lo / st) * st).toFixed(10)), hi: +((Math.ceil(hi / st) * st).toFixed(10)), step: st };
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    /* 有表头就丢掉：首行前几列不是数字 */
    const h = body[0] || [];
    const numeric = h.filter((v) => num(v) != null).length;
    if (numeric < 2) body.shift();

    const a = { x: [], y: [] }, b = { x: [], y: [] };
    body.forEach((r) => {
      if (!r) return;
      const x1 = num(r[0]), y1 = num(r[1]);
      if (x1 != null && y1 != null) { a.x.push(x1); a.y.push(y1); }
      const x2 = num(r[2]), y2 = num(r[3]);
      if (x2 != null && y2 != null) { b.x.push(x2); b.y.push(y2); }
    });
    if (!a.x.length && !b.x.length) throw new Error('前 4 列里没有可用的 x1/y1、x2/y2 数值对');

    const all = a.y.concat(b.y);
    const ax = padAxis(Math.min.apply(null, (a.x.length ? a.x : b.x)), Math.max.apply(null, (a.x.length ? a.x : b.x)));
    const bx = padAxis(Math.min.apply(null, (b.x.length ? b.x : a.x)), Math.max.apply(null, (b.x.length ? b.x : a.x)));
    const ylo = Math.min(0, Math.min.apply(null, all));
    const yhi = Math.max.apply(null, all);
    const yax = padAxis(ylo, yhi);

    return {
      a: a, b: b,
      n1: a.x.length, n2: b.x.length,
      ax: ax, bx: bx, y: yax,
      ymin: +Math.min.apply(null, all).toFixed(4),
      ymax: +Math.max.apply(null, all).toFixed(4),
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = +st.width || 880, H = +st.height || 560;
    const L = 66, R = 34;
    const Tp = (st.title ? 54 : 34) + 14;      /* 上：标题 + 顶轴刻度 */
    const B = 54;                              /* 下：底轴刻度 + 轴标题 */
    const x0 = L, x1 = W - R, y0 = Tp, y1 = H - B;
    const iw = x1 - x0, ih = y1 - y0;

    const X = (v, ax) => x0 + ((v - ax.lo) / ((ax.hi - ax.lo) || 1)) * iw;
    const Y = (v) => y1 - ((v - d.y.lo) / ((d.y.hi - d.y.lo) || 1)) * ih;

    const font = st.font, lc = st.labelColor, ac = st.axisColor;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 水平网格 + 左 Y 轴刻度 */
    const yt = ticksOf(d.y.lo, d.y.hi, 6);
    yt.ticks.forEach((v) => {
      const yy = Y(v);
      if (st.grid) {
        out.push('<line x1="' + x0 + '" y1="' + yy.toFixed(1) + '" x2="' + x1 + '" y2="'
          + yy.toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>');
      }
      out.push(T(x0 - 8, yy + 3.6, fmt(v, yt.step), { size: +st.labelSize, fill: lc, anchor: 'end', font: font }));
    });

    /* 两条 X 轴刻度（底：x1 在 y1 下方；顶：x2 在 y0 上方） */
    const at = ticksOf(d.ax.lo, d.ax.hi, 6);
    at.ticks.forEach((v) => {
      const xx = X(v, d.ax);
      out.push('<line x1="' + xx.toFixed(1) + '" y1="' + y1 + '" x2="' + xx.toFixed(1) + '" y2="'
        + (y1 + 4) + '" stroke="' + esc(ac) + '" stroke-width="1"/>');
      out.push(T(xx, y1 + 16, fmt(v, at.step), { size: +st.labelSize, fill: lc, anchor: 'middle', font: font }));
    });
    const bt = ticksOf(d.bx.lo, d.bx.hi, 6);
    bt.ticks.forEach((v) => {
      const xx = X(v, d.bx);
      out.push('<line x1="' + xx.toFixed(1) + '" y1="' + y0 + '" x2="' + xx.toFixed(1) + '" y2="'
        + (y0 - 4) + '" stroke="' + esc(ac) + '" stroke-width="1"/>');
      out.push(T(xx, y0 - 8, fmt(v, bt.step), { size: +st.labelSize, fill: lc, anchor: 'middle', font: font }));
    });

    /* 轴框：底轴 + 左轴 + 顶轴 */
    out.push('<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x1 + '" y2="' + y1
      + '" stroke="' + esc(ac) + '" stroke-width="1.2"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0
      + '" stroke="' + esc(ac) + '" stroke-width="1.2"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1
      + '" stroke="' + esc(ac) + '" stroke-width="1.2"/>');

    /* --- 上系列（x2/y2）：填充到顶部 --- */
    if (d.b.x.length) {
      const pts = d.b.x.map((v, i) => [X(v, d.bx), Y(d.b.y[i])]);
      if (st.fill2 && pts.length > 1) {
        const poly = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')
          + ' L' + pts[pts.length - 1][0].toFixed(1) + ' ' + y0
          + ' L' + pts[0][0].toFixed(1) + ' ' + y0 + ' Z';
        out.push('<path d="' + poly + '" fill="' + esc(st.f2) + '" fill-opacity="'
          + (+st.fillOpacity || 0.78) + '" stroke="none"/>');
      }
      out.push('<path d="' + pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')
        + '" fill="none" stroke="' + esc(st.c2) + '" stroke-width="' + (+st.lw || 1.6)
        + '" stroke-linejoin="round"/>');
      pts.forEach((p) => out.push('<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1)
        + '" r="' + (+st.pt || 3.6) + '" fill="' + esc(st.p2) + '" stroke="#fff" stroke-width="0.8"/>'));
    }

    /* --- 下系列（x1/y1）：填充到零线 --- */
    if (d.a.x.length) {
      const pts = d.a.x.map((v, i) => [X(v, d.ax), Y(d.a.y[i])]);
      const base = Y(Math.max(d.y.lo, 0));
      if (st.fill1 && pts.length > 1) {
        const poly = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')
          + ' L' + pts[pts.length - 1][0].toFixed(1) + ' ' + base.toFixed(1)
          + ' L' + pts[0][0].toFixed(1) + ' ' + base.toFixed(1) + ' Z';
        out.push('<path d="' + poly + '" fill="' + esc(st.f1) + '" fill-opacity="'
          + (+st.fillOpacity || 0.78) + '" stroke="none"/>');
      }
      out.push('<path d="' + pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')
        + '" fill="none" stroke="' + esc(st.c1) + '" stroke-width="' + (+st.lw || 1.6)
        + '" stroke-linejoin="round"/>');
      pts.forEach((p) => out.push('<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1)
        + '" r="' + (+st.pt || 3.6) + '" fill="' + esc(st.p1) + '" stroke="#fff" stroke-width="0.8"/>'));
    }

    /* 轴标题 */
    if (st.xlab) out.push(T((x0 + x1) / 2, y1 + 36, st.xlab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font }));
    if (st.x2lab) out.push(T((x0 + x1) / 2, y0 - 24, st.x2lab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font }));
    if (st.ylab) out.push(T(x0 - 44, (y0 + y1) / 2, st.ylab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font, rotate: -90 }));

    /* 标题 */
    if (st.title) {
      out.push(T(W / 2, 30, st.title, {
        size: +st.titleSize || 14, fill: st.titleColor || '#1c2230',
        anchor: 'middle', font: font, weight: st.titleBold ? '700' : '400',
      }));
    }

    /* 图例（可选，右上） */
    if (st.legend) {
      const items = [
        { c: st.c2, n: '顶部 X 轴（x2 / y2）' },
        { c: st.c1, n: '底部 X 轴（x1 / y1）' },
      ];
      let ly = y0 + 18;
      items.forEach((it) => {
        out.push('<rect x="' + (x1 - 168) + '" y="' + (ly - 8) + '" width="16" height="3.2" fill="' + esc(it.c) + '"/>');
        out.push(T(x1 - 148, ly, it.n, { size: +st.legendSize, fill: lc, font: font }));
        ly += 18;
      });
    }

    out.push('</svg>');
    return out.join('\n');
  }

  function toCsv(d) {
    const n = Math.max(d.n1, d.n2);
    let s = 'x1,y1,x2,y2\n';
    for (let i = 0; i < n; i++) {
      s += [i < d.n1 ? d.a.x[i] : '', i < d.n1 ? d.a.y[i] : '',
        i < d.n2 ? d.b.x[i] : '', i < d.n2 ? d.b.y[i] : ''].join(',') + '\n';
    }
    return s;
  }

  root.DUALX = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    parseRows: parseRows,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
  };
})(typeof window !== 'undefined' ? window : global);
