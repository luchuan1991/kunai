/* 多组渐变散点图内核（分组形状 + 连续配色 + 多 X 类别）
 *
 * 输入（宽表）：
 *   A 列 = 形状分组（分类，如 position: Both / Female / Male）
 *   B 列 = 颜色变量（连续，如 group 年份）
 *   C 列起 = 每一个 X 类别一列（如各年龄段），格子里是该类别上的值
 *
 * 出图：X 为等距类别轴，Y 为数值；每行在每个 X 上画一个散点，
 *   点形状随 A 列分组变化、点颜色按 B 列连续变量映射（右侧色标条），
 *   右侧另附形状图例。
 *
 * 口径
 * ----
 * 1. 颜色按 B 列的 min–max 线性映射到调色板（红→黄绿→青）。
 * 2. 形状按 A 列首次出现顺序分配：圆 → 倒三角 → 正三角 → 方形 → 菱形。
 * 3. 缺值格跳过。
 * 4. 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const CMAPS = {
    rdylgn: ['#e34a33', '#fdb366', '#f7f7b7', '#7fcdbb', '#1f9e89'],
    viridis: ['#440154', '#3b528b', '#21918c', '#5ec962', '#fde725'],
    plasma: ['#0d0887', '#7e03a8', '#cc4778', '#f89441', '#f0f921'],
    coolwarm: ['#3b4cc0', '#8db0fe', '#dddddd', '#f6a582', '#b40426'],
  };
  const CMAP_NAMES = { rdylgn: '红→黄绿→青（原卡片）', viridis: 'Viridis', plasma: 'Plasma', coolwarm: 'Coolwarm' };

  const DEFAULT_STYLE = {
    width: 780, height: 520,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'Age', ylab: '',
    labelColor: '#555555', labelSize: 10.5, axisTitleSize: 12,
    cmap: 'rdylgn', pt: 5.2, alpha: 0.9,
    cbar: true, cbarTitle: '', cbarLen: 120, cbarSize: 9,
    shapeLegend: true, shapeLegendSize: 10,
    grid: false, gridColor: '#eef0f4',
    xRotate: 0,
  };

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
    if (typeof v === 'number') return isFinite(v) ? v : null;
    /* 严格判断：'1_4'、'3 mo.' 这类带单位的列名不能被当成数字 */
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    const n = parseFloat(s);
    return isFinite(n) ? n : null;
  }
  function padAxis(lo, hi, target) {
    if (!(hi > lo)) { hi = lo + 1; }
    const st = niceStep(hi - lo, target || 5);
    return { lo: +((Math.floor(lo / st) * st).toFixed(10)), hi: +((Math.ceil(hi / st) * st).toFixed(10)), step: st };
  }
  /* 调色板线性插值：t∈[0,1] */
  function cmapAt(stops, t) {
    const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    const f = x - i;
    const c1 = hex2rgb(stops[i]), c2 = hex2rgb(stops[i + 1]);
    return 'rgb(' + Math.round(c1[0] + (c2[0] - c1[0]) * f) + ','
      + Math.round(c1[1] + (c2[1] - c1[1]) * f) + ','
      + Math.round(c1[2] + (c2[2] - c1[2]) * f) + ')';
  }
  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  const SHAPES = ['circle', 'triangleDown', 'triangleUp', 'square', 'diamond'];
  function markerPath(shape, x, y, r) {
    const d = (v) => v.toFixed(1);
    if (shape === 'square') {
      return '<rect x="' + d(x - r * 0.88) + '" y="' + d(y - r * 0.88) + '" width="' + d(r * 1.76)
        + '" height="' + d(r * 1.76) + '"';
    }
    if (shape === 'diamond') {
      return '<path d="M' + d(x) + ' ' + d(y - r) + ' L' + d(x + r) + ' ' + d(y) + ' L' + d(x) + ' '
        + d(y + r) + ' L' + d(x - r) + ' ' + d(y) + ' Z"';
    }
    if (shape === 'triangleUp') {
      return '<path d="M' + d(x) + ' ' + d(y - r) + ' L' + d(x + r) + ' ' + d(y + r * 0.8) + ' L'
        + d(x - r) + ' ' + d(y + r * 0.8) + ' Z"';
    }
    if (shape === 'triangleDown') {
      return '<path d="M' + d(x) + ' ' + d(y + r) + ' L' + d(x + r) + ' ' + d(y - r * 0.8) + ' L'
        + d(x - r) + ' ' + d(y - r * 0.8) + ' Z"';
    }
    return '<circle cx="' + d(x) + '" cy="' + d(y) + '" r="' + d(r) + '"';
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    const h = body[0] || [];
    const hasHead = num(h[2]) == null && body.length > 1;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const xs = [];
    const nCol = Math.max.apply(null, body.filter(Boolean).map((r) => r.length));
    for (let j = 2; j < nCol; j++) {
      const nm = (head && head[j] != null && head[j] !== '') ? String(head[j]) : String(j - 1);
      xs.push(nm);
    }
    if (!xs.length) throw new Error('第 3 列起没有 X 类别');

    const points = [];
    const shapes = [];
    const cvals = [];
    let ylo = Infinity, yhi = -Infinity;
    body.forEach((r) => {
      if (!r) return;
      const sv = r[0] == null ? '' : String(r[0]);
      const cv = num(r[1]);
      if (cv == null) return;
      if (shapes.indexOf(sv) < 0) shapes.push(sv);
      xs.forEach((xn, xi) => {
        const y = num(r[xi + 2]);
        if (y == null) return;
        points.push({ shape: sv, c: cv, xi: xi, y: y });
        cvals.push(cv);
        if (y < ylo) ylo = y;
        if (y > yhi) yhi = y;
      });
    });
    if (!points.length) throw new Error('没有可用的散点数值');

    return {
      xs: xs, nX: xs.length, shapes: shapes, nShapes: shapes.length,
      points: points, n: points.length,
      cmin: Math.min.apply(null, cvals), cmax: Math.max.apply(null, cvals),
      ay: padAxis(ylo, yhi, 5),
      ymin: +ylo.toFixed(4), ymax: +yhi.toFixed(4),
      cName: head && head[1] ? String(head[1]) : 'color',
      sName: head && head[0] ? String(head[0]) : 'group',
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = +st.width || 780, H = +st.height || 520;
    const L = 70, R = (st.cbar || st.shapeLegend) ? 150 : 36;
    const Tp = (st.title ? 52 : 30), B = 56;
    const x0 = L, x1 = W - R, y0 = Tp, y1 = H - B, iw = x1 - x0, ih = y1 - y0;
    const font = st.font, lc = st.labelColor;
    const stops = CMAPS[st.cmap] || CMAPS.rdylgn;

    /* 类别留边：首末点不贴框 */
    const X = (xi) => x0 + (iw * (xi + 0.5)) / d.nX;
    const Y = (v) => y1 - ((v - d.ay.lo) / ((d.ay.hi - d.ay.lo) || 1)) * ih;
    const span = (d.cmax - d.cmin) || 1;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<defs>');
    out.push('<linearGradient id="sg-cbar" x1="0" y1="1" x2="0" y2="0">'
      + stops.map((c, i) => '<stop offset="' + (i / (stops.length - 1)).toFixed(3)
        + '" stop-color="' + c + '"/>').join('') + '</linearGradient>');
    out.push('</defs>');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格 + Y 刻度 */
    const yt = ticksOf(d.ay.lo, d.ay.hi, 5);
    if (st.grid) {
      yt.ticks.forEach((v) => out.push('<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1
        + '" y2="' + Y(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
    }
    yt.ticks.forEach((v) => {
      out.push('<line x1="' + (x0 - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + x0 + '" y2="'
        + Y(v).toFixed(1) + '" stroke="#3a4252" stroke-width="1"/>');
      out.push(T(x0 - 8, Y(v) + 3.6, fmt(v, yt.step), { size: +st.labelSize, fill: lc, anchor: 'end', font: font }));
    });

    /* X 类别刻度 */
    d.xs.forEach((s, i) => {
      const xx = X(i);
      out.push('<line x1="' + xx.toFixed(1) + '" y1="' + y1 + '" x2="' + xx.toFixed(1) + '" y2="'
        + (y1 + 4) + '" stroke="#3a4252" stroke-width="1"/>');
      out.push(T(xx, y1 + 16, s, {
        size: +st.labelSize, fill: lc, anchor: 'middle', font: font, rotate: +st.xRotate || 0,
      }));
    });

    out.push('<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x1 + '" y2="' + y1 + '" stroke="#3a4252" stroke-width="1.2"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#3a4252" stroke-width="1.2"/>');

    /* 散点：按颜色升序绘制，深色压在上面 */
    const shapeOf = (sv) => SHAPES[d.shapes.indexOf(sv) % SHAPES.length];
    const pts = d.points.slice().sort((a, b) => a.c - b.c);
    pts.forEach((p) => {
      const col = cmapAt(stops, (p.c - d.cmin) / span);
      const mk = markerPath(shapeOf(p.shape), X(p.xi), Y(p.y), +st.pt || 5.2);
      out.push(mk + ' fill="' + col + '" fill-opacity="' + (+st.alpha || 0.9)
        + '" stroke="none"/>');
    });

    /* 轴标题 */
    if (st.xlab) out.push(T((x0 + x1) / 2, y1 + 40, st.xlab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font }));
    if (st.ylab) out.push(T(x0 - 46, (y0 + y1) / 2, st.ylab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font, rotate: -90 }));

    /* 色标条（右侧） */
    let ry = y0 + 6;
    if (st.cbar) {
      const cbX = x1 + 26, cbW = 12, cbH = +st.cbarLen || 120;
      out.push('<rect x="' + cbX + '" y="' + ry + '" width="' + cbW + '" height="' + cbH
        + '" fill="url(#sg-cbar)" stroke="#d7dce6" stroke-width="0.6"/>');
      const ct = ticksOf(d.cmin, d.cmax, 4);
      ct.ticks.forEach((v) => {
        const yy = ry + cbH - ((v - d.cmin) / span) * cbH;
        if (yy < ry - 1 || yy > ry + cbH + 1) return;
        out.push('<line x1="' + (cbX + cbW) + '" y1="' + yy.toFixed(1) + '" x2="' + (cbX + cbW + 3)
          + '" y2="' + yy.toFixed(1) + '" stroke="#9aa2b1" stroke-width="1"/>');
        out.push(T(cbX + cbW + 6, yy + 3, fmt(v, ct.step), { size: +st.cbarSize, fill: lc, font: font }));
      });
      out.push(T(cbX + cbW / 2, ry - 6, st.cbarTitle || d.cName, {
        size: +st.cbarSize + 0.5, fill: '#3a4252', anchor: 'middle', font: font,
      }));
      ry += cbH + 30;
    }

    /* 形状图例 */
    if (st.shapeLegend) {
      out.push(T(x1 + 22, ry - 4, d.sName, { size: +st.cbarSize + 0.5, fill: '#3a4252', font: font }));
      ry += 12;
      d.shapes.forEach((sv) => {
        out.push(markerPath(SHAPES[d.shapes.indexOf(sv) % SHAPES.length], x1 + 27, ry - 3.5, 4)
          + ' fill="#8b94a5" stroke="none"/>');
        out.push(T(x1 + 36, ry, sv, { size: +st.shapeLegendSize, fill: lc, font: font }));
        ry += 16;
      });
    }

    /* 标题 */
    if (st.title) {
      out.push(T(W / 2, 30, st.title, {
        size: +st.titleSize || 14, fill: st.titleColor || '#1c2230',
        anchor: 'middle', font: font, weight: st.titleBold ? '700' : '400',
      }));
    }

    out.push('</svg>');
    return out.join('\n');
  }

  function toCsv(d) {
    let s = d.sName + ',' + d.cName + ',' + d.xs.join(',') + '\n';
    const byRow = {};
    d.points.forEach((p) => {
      const k = p.shape + '|' + p.c;
      byRow[k] = byRow[k] || { shape: p.shape, c: p.c, vals: d.xs.map(() => '') };
      byRow[k].vals[p.xi] = p.y;
    });
    Object.keys(byRow).forEach((k) => {
      const r = byRow[k];
      s += r.shape + ',' + r.c + ',' + r.vals.join(',') + '\n';
    });
    return s;
  }

  root.SCATG = {
    DEFAULT_STYLE: DEFAULT_STYLE, CMAPS: CMAPS, CMAP_NAMES: CMAP_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : global);
