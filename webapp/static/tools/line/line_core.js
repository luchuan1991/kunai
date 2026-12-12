/* 标准折线图内核（A 列 X，B 列起每列一个系列）
 *
 * 输入：第一行表头（A 列可为 name / X，B 列起是系列名）
 *   第一列 = X 刻度或标签（数字或文字）
 *   其后每列 = 一个系列在该 X 上的值
 *
 * 出图：每个系列一条折线（可平滑）、方形数据点、点上方标数值；
 *   右侧竖排图例；X 可为数值轴或等距类别轴。
 *
 * 口径
 * ----
 * 1. X 默认按「等距类别轴」排布（与原卡片一致，刻度间距均匀）；
 *    切到数值轴时按 X 的实际数值线性映射。
 * 2. 平滑用 Catmull-Rom 转三次贝塞尔，曲线严格经过每个数据点。
 * 3. 缺值的点跳过，该段断开。
 * 4. 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    pastel: ['#6ba3e8', '#4caf50', '#f5a04a', '#f28b8b', '#b39ddb', '#26a69a', '#e6b422', '#8d6e63'],
    set1: ['#4e79a7', '#f28e2b', '#59a14f', '#e15759', '#b07aa1', '#76b7b2', '#edc948', '#9c755f'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b', '#e377c2', '#7f7f7f'],
  };
  const PALETTE_NAMES = { pastel: '柔和（蓝/绿/橙/红/紫/青）', set1: 'Set1（明亮八色）', dark: 'Dark（深色）' };

  const DEFAULT_STYLE = {
    width: 780, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'X Lable', ylab: 'value',
    labelColor: '#555555', labelSize: 11, axisTitleSize: 12,
    palette: 'pastel', colors: null, marks: null,
    lw: 1.8, smooth: true, tension: 1,
    marker: 4.2, valueLabel: true, valueSize: 8.5,
    xMode: 'category',
    grid: false, gridColor: '#eef0f4',
    legend: true, legendSize: 11, legendPos: 'right',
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
    const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/,/g, ''));
    return isFinite(n) ? n : null;
  }
  function padAxis(lo, hi, target) {
    if (!(hi > lo)) { hi = lo + 1; }
    const st = niceStep(hi - lo, target || 5);
    return { lo: +((Math.floor(lo / st) * st).toFixed(10)), hi: +((Math.ceil(hi / st) * st).toFixed(10)), step: st };
  }
  /* Catmull-Rom → 三次贝塞尔 */
  function smoothPath(pts, tension) {
    if (pts.length < 3) return 'M' + pts.map((p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' L');
    const t = tension == null ? 1 : tension;
    let d = 'M' + pts[0][0].toFixed(1) + ' ' + pts[0][1].toFixed(1);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i];
      const p1 = pts[i], p2 = pts[i + 1];
      const p3 = pts[i + 2] || p2;
      const c1x = p1[0] + (p2[0] - p0[0]) / 6 * t;
      const c1y = p1[1] + (p2[1] - p0[1]) / 6 * t;
      const c2x = p2[0] - (p3[0] - p1[0]) / 6 * t;
      const c2y = p2[1] - (p3[1] - p1[1]) / 6 * t;
      d += ' C' + c1x.toFixed(1) + ' ' + c1y.toFixed(1) + ',' + c2x.toFixed(1) + ' ' + c2y.toFixed(1)
        + ',' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1);
    }
    return d;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    const h = body[0] || [];
    const numericHead = h.filter((v) => num(v) != null).length;
    let names, head;
    if (numericHead >= Math.max(2, h.length - 2)) {
      /* 没有表头：自动生成系列名 */
      names = Array.from({ length: Math.max(0, h.length - 1) }, (__, i) => String.fromCharCode(65 + (i % 26)));
      head = null;
    } else {
      names = h.slice(1).map((v, i) => (v == null || v === '' ? '系列' + (i + 1) : String(v)));
      head = h;
    }
    if (head) body.shift();

    const xs = [], series = names.map(() => []);
    body.forEach((r) => {
      if (!r) return;
      const xv = r[0];
      if (xv == null || xv === '') return;
      xs.push(String(xv));
      names.forEach((__, si) => { series[si].push(num(r[si + 1])); });
    });
    if (!xs.length) throw new Error('第一列没有 X 刻度');

    const all = [];
    series.forEach((a) => a.forEach((v) => { if (v != null) all.push(v); }));
    if (!all.length) throw new Error('除第一列外没有数值列');
    const xNum = xs.map((s) => num(s));
    return {
      xs: xs, nX: xs.length, names: names, nSeries: names.length, series: series,
      xNum: xNum.every((v) => v != null) ? xNum : null,
      ay: padAxis(Math.min.apply(null, all), Math.max.apply(null, all), 6),
      ymin: +Math.min.apply(null, all).toFixed(4),
      ymax: +Math.max.apply(null, all).toFixed(4),
      nPoints: all.length,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = +st.width || 780, H = +st.height || 560;
    const legendRight = st.legend && st.legendPos === 'right';
    const L = 64, R = legendRight ? 118 : 34, Tp = (st.title ? 52 : 30), B = 56;
    const x0 = L, x1 = W - R, y0 = Tp, y1 = H - B, iw = x1 - x0, ih = y1 - y0;
    const font = st.font, lc = st.labelColor;
    const pal = PALETTES[st.palette] || PALETTES.pastel;

    const numericX = st.xMode === 'numeric' && !!d.xNum;
    const X = (i) => {
      if (numericX) {
        const lo = d.xNum[0], hi = d.xNum[d.xNum.length - 1];
        return x0 + ((d.xNum[i] - lo) / ((hi - lo) || 1)) * iw;
      }
      return d.nX <= 1 ? x0 + iw / 2 : x0 + (i / (d.nX - 1)) * iw;
    };
    const Y = (v) => y1 - ((v - d.ay.lo) / ((d.ay.hi - d.ay.lo) || 1)) * ih;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const yt = ticksOf(d.ay.lo, d.ay.hi, 6);
    if (st.grid) {
      yt.ticks.forEach((v) => out.push('<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1
        + '" y2="' + Y(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
    }
    yt.ticks.forEach((v) => {
      out.push('<line x1="' + (x0 - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + x0 + '" y2="'
        + Y(v).toFixed(1) + '" stroke="#3a4252" stroke-width="1"/>');
      out.push(T(x0 - 8, Y(v) + 3.6, fmt(v, yt.step), { size: +st.labelSize, fill: lc, anchor: 'end', font: font }));
    });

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

    /* 各系列 */
    d.series.forEach((arr, si) => {
      const col = (st.colors && st.colors[si]) || pal[si % pal.length];
      const pts = [];
      arr.forEach((v, i) => { if (v != null) pts.push([X(i), Y(v), v]); });
      if (!pts.length) return;
      const dPath = st.smooth && pts.length > 2
        ? smoothPath(pts.map((p) => [p[0], p[1]]), st.tension)
        : 'M' + pts.map((p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' L');
      out.push('<path d="' + dPath + '" fill="none" stroke="' + esc(col) + '" stroke-width="'
        + (+st.lw || 1.8) + '" stroke-linejoin="round" stroke-linecap="round"/>');

      const m = +st.marker || 0;
      const mk = (st.marks && st.marks[si]) || col;
      if (m > 0) {
        pts.forEach((p) => {
          out.push('<rect x="' + (p[0] - m / 2).toFixed(1) + '" y="' + (p[1] - m / 2).toFixed(1)
            + '" width="' + m + '" height="' + m + '" fill="' + esc(mk) + '"/>');
        });
      }
      if (st.valueLabel) {
        pts.forEach((p) => out.push(T(p[0], p[1] - m / 2 - 4, String(+p[2].toFixed(2)), {
          size: +st.valueSize, fill: esc(mk), anchor: 'middle', font: font,
        })));
      }
    });

    if (st.xlab) out.push(T((x0 + x1) / 2, y1 + 40, st.xlab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font }));
    if (st.ylab) out.push(T(x0 - 44, (y0 + y1) / 2, st.ylab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font, rotate: -90 }));

    /* 图例 */
    if (st.legend) {
      if (legendRight) {
        const lx = x1 + 22;
        let ly = (y0 + y1) / 2 - (d.nSeries - 1) * 9;
        d.nSeries && d.names.forEach((nm, si) => {
          const col = (st.colors && st.colors[si]) || pal[si % pal.length];
          out.push('<line x1="' + lx + '" y1="' + (ly - 4) + '" x2="' + (lx + 14) + '" y2="' + (ly - 4)
            + '" stroke="' + esc(col) + '" stroke-width="1.8"/>');
          out.push('<rect x="' + (lx + 5) + '" y="' + (ly - 6) + '" width="4" height="4" fill="' + esc(col) + '"/>');
          out.push(T(lx + 19, ly, nm, { size: +st.legendSize, fill: '#3a4252', font: font }));
          ly += 18;
        });
      } else {
        let lx = x0;
        const ly = y1 + 38;
        d.names.forEach((nm, si) => {
          const col = (st.colors && st.colors[si]) || pal[si % pal.length];
          out.push('<line x1="' + lx + '" y1="' + (ly - 4) + '" x2="' + (lx + 14) + '" y2="' + (ly - 4)
            + '" stroke="' + esc(col) + '" stroke-width="1.8"/>');
          out.push(T(lx + 18, ly, nm, { size: +st.legendSize, fill: '#3a4252', font: font }));
          lx += 18 + String(nm).length * (+st.legendSize * 0.62) + 14;
        });
      }
    }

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
    let s = 'name,' + d.names.join(',') + '\n';
    d.xs.forEach((x, i) => {
      s += x + ',' + d.series.map((a) => (a[i] == null ? '' : a[i])).join(',') + '\n';
    });
    return s;
  }

  root.LINE = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : global);
