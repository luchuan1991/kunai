/* 误差折线图内核（均值折线 + 上下误差棒）
 *
 * 输入：3 列 —— value（重复测量值）、Group1（分组/折线）、Group2（X 刻度）
 *   每个 (Group1, Group2) 组合有若干次重复，聚合出均值与误差。
 *   只有 2 列时，Group2 缺省按行序自动生成。
 *
 * 出图：每组一条折线（空心圆数据点），每个点上下画误差棒；
 *   误差口径可选 标准误（SE）/ 标准差（SD）/ 95% 置信区间（t 分布）。
 *
 * 口径
 * ----
 * 1. SE = SD / √n；SD 为样本标准差（n-1 分母）。
 * 2. 95% CI = t(0.975, n-1) × SE，n<2 时取 0。
 * 3. 折线按 X 数值排序后连接（不是按行序）。
 * 4. 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    set1: ['#f28e2b', '#4e79a7', '#59a14f', '#e15759', '#b07aa1', '#76b7b2', '#edc948', '#9c755f'],
    set2: ['#fc8d62', '#8da0cb', '#66c2a5', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b', '#e377c2', '#7f7f7f'],
  };
  const PALETTE_NAMES = { set1: 'Set1（橙/蓝/绿/红）', set2: 'Set2（柔和八色）', dark: 'Dark（深色）' };
  /* t(0.975, df) 用于 95% 置信区间；df>30 取 1.96 */
  const T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042];

  const DEFAULT_STYLE = {
    width: 700, height: 520,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'Group1', ylab: 'Value',
    labelColor: '#555555', labelSize: 11, axisTitleSize: 13,
    palette: 'set1', colors: null,
    lw: 1.8, pt: 4.4, errW: 1.6, capW: 7,
    errType: 'se',
    hollow: true,
    grid: false, gridColor: '#eef0f4',
    legend: true, legendSize: 11,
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

  /* ---------------- 解析 + 聚合 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    const h = body[0] || [];
    if (num(h[0]) == null || (num(h[1]) != null && num(h[2]) != null)) body.shift();

    const hasX = body.length && body[0] && body[0][2] != null && body[0][2] !== '';
    const buckets = {}, order = [], xsSet = {};
    body.forEach((r, i) => {
      if (!r) return;
      const v = num(r[0]);
      if (v == null) return;
      let g = r[1] == null || r[1] === '' ? '组1' : String(r[1]);
      const xv = hasX ? (r[2] == null || r[2] === '' ? null : r[2]) : i + 1;
      if (xv == null) return;
      const xk = String(xv);
      if (!buckets[g]) { buckets[g] = { xs: {}, order: [] }; order.push(g); }
      const b = buckets[g];
      if (!b.xs[xk]) { b.xs[xk] = []; b.order.push(xk); xsSet[xk] = true; }
      b.xs[xk].push(v);
    });
    if (!order.length) throw new Error('没有可用的数值');

    const allX = Object.keys(xsSet);
    const xNum = allX.map((s) => num(s));
    const numericX = xNum.every((v) => v != null);
    const xsSorted = numericX
      ? allX.slice().sort((a, b) => num(a) - num(b))
      : allX.slice();

    const groups = order.map((g) => {
      const b = buckets[g];
      const pts = xsSorted.map((xk) => {
        const arr = b.xs[xk];
        if (!arr || !arr.length) return null;
        const n = arr.length;
        const mean = arr.reduce((s, v) => s + v, 0) / n;
        let sd = 0;
        if (n > 1) {
          const ss = arr.reduce((s, v) => s + (v - mean) * (v - mean), 0);
          sd = Math.sqrt(ss / (n - 1));
        }
        const se = n > 1 ? sd / Math.sqrt(n) : 0;
        const t = n > 1 ? (T975[Math.min(n - 2, T975.length - 1)] || 1.96) : 0;
        return { xk: xk, n: n, mean: mean, sd: sd, se: se, ci: t * se };
      }).filter(Boolean);
      return { name: g, pts: pts };
    });

    /* Y 范围含误差 */
    const errOf = (p) => {
      return 0; /* 占位，实际用 style.errType 在出图时定 */
    };
    const yvals = [];
    groups.forEach((g) => g.pts.forEach((p) => {
      yvals.push(p.mean + Math.max(p.se, p.sd, p.ci));
      yvals.push(p.mean - Math.max(p.se, p.sd, p.ci));
    }));
    const ylo = Math.min.apply(null, yvals), yhi = Math.max.apply(null, yvals);

    return {
      groups: groups, nGroups: groups.length, xs: xsSorted, nX: xsSorted.length,
      xNum: numericX ? xsSorted.map((s) => num(s)) : null,
      ax: padAxis(0, Math.max(1, xsSorted.length - 1), Math.max(1, xsSorted.length - 1)),
      ay: padAxis(ylo, yhi, 5),
      nPoints: groups.reduce((s, g) => s + g.pts.length, 0),
      ymin: +ylo.toFixed(4), ymax: +yhi.toFixed(4),
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = +st.width || 700, H = +st.height || 520;
    const L = 62, R = st.legend ? 158 : 34, Tp = (st.title ? 52 : 30), B = 56;
    const x0 = L, x1 = W - R, y0 = Tp, y1 = H - B, iw = x1 - x0, ih = y1 - y0;
    const font = st.font, lc = st.labelColor;
    const pal = PALETTES[st.palette] || PALETTES.set1;

    const numeric = !!d.xNum;
    const xLo = numeric ? d.xNum[0] : 0;
    const xHi = numeric ? d.xNum[d.xNum.length - 1] : d.xs.length - 1;
    const xPadR = numeric && isFinite(xLo) && isFinite(xHi) ? (xHi - xLo) * 0.06 || 1 : 0;
    const X = numeric
      ? (s) => x0 + ((num(s) - xLo + xPadR) / ((xHi - xLo) + 2 * xPadR || 1)) * iw
      : (s) => x0 + (d.xs.indexOf(s) + 0.5) / d.nX * iw;

    const errOf = (p) => (st.errType === 'sd' ? p.sd : st.errType === 'ci' ? p.ci : p.se);

    /* Y 范围按当前误差口径重算，避免被更大的 SD 撑大 */
    let ylo = Infinity, yhi = -Infinity;
    d.groups.forEach((g) => g.pts.forEach((p) => {
      const e = errOf(p);
      ylo = Math.min(ylo, p.mean - e);
      yhi = Math.max(yhi, p.mean + e);
    }));
    if (!isFinite(ylo) || !isFinite(yhi) || yhi <= ylo) { ylo = 0; yhi = 1; }
    const ay = padAxis(ylo, yhi, 6);
    const Y = (v) => y1 - ((v - ay.lo) / ((ay.hi - ay.lo) || 1)) * ih;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格 */
    const yt = ticksOf(ay.lo, ay.hi, 6);
    if (st.grid) {
      yt.ticks.forEach((v) => out.push('<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1
        + '" y2="' + Y(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
    }

    /* Y 刻度 */
    yt.ticks.forEach((v) => {
      out.push('<line x1="' + (x0 - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + x0 + '" y2="'
        + Y(v).toFixed(1) + '" stroke="#3a4252" stroke-width="1"/>');
      out.push(T(x0 - 8, Y(v) + 3.6, fmt(v, yt.step), { size: +st.labelSize, fill: lc, anchor: 'end', font: font }));
    });

    /* X 刻度 */
    d.xs.forEach((s) => {
      const xx = X(s);
      out.push('<line x1="' + xx.toFixed(1) + '" y1="' + y1 + '" x2="' + xx.toFixed(1) + '" y2="'
        + (y1 + 4) + '" stroke="#3a4252" stroke-width="1"/>');
      out.push(T(xx, y1 + 16, s, {
        size: +st.labelSize, fill: lc, anchor: numeric ? 'middle' : 'middle', font: font,
        rotate: +st.xRotate || 0,
      }));
    });

    /* 轴框 */
    out.push('<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x1 + '" y2="' + y1 + '" stroke="#3a4252" stroke-width="1.2"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#3a4252" stroke-width="1.2"/>');

    /* 每组：折线 → 误差棒 → 数据点 */
    d.groups.forEach((g, gi) => {
      const col = (st.colors && st.colors[gi]) || pal[gi % pal.length];
      const pts = g.pts.map((p) => [X(p.xk), Y(p.mean), p]);

      if (pts.length > 1) {
        out.push('<path d="' + pts.map((p, k) => (k ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')
          + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + (+st.lw || 1.8)
          + '" stroke-linejoin="round" stroke-linecap="round"/>');
      }

      pts.forEach((p) => {
        const e = errOf(p[2]);
        if (!(e > 0)) return;
        const up = Y(Math.min(ay.hi, p[2].mean + e));
        const dn = Y(Math.max(ay.lo, p[2].mean - e));
        out.push('<line x1="' + p[0].toFixed(1) + '" y1="' + up.toFixed(1) + '" x2="' + p[0].toFixed(1)
          + '" y2="' + dn.toFixed(1) + '" stroke="' + esc(col) + '" stroke-width="' + (+st.errW || 1.6) + '"/>');
        out.push('<line x1="' + (p[0] - (+st.capW || 7)).toFixed(1) + '" y1="' + up.toFixed(1) + '" x2="'
          + (p[0] + (+st.capW || 7)).toFixed(1) + '" y2="' + up.toFixed(1) + '" stroke="' + esc(col)
          + '" stroke-width="' + (+st.errW || 1.6) + '"/>');
        out.push('<line x1="' + (p[0] - (+st.capW || 7)).toFixed(1) + '" y1="' + dn.toFixed(1) + '" x2="'
          + (p[0] + (+st.capW || 7)).toFixed(1) + '" y2="' + dn.toFixed(1) + '" stroke="' + esc(col)
          + '" stroke-width="' + (+st.errW || 1.6) + '"/>');
      });

      pts.forEach((p) => {
        const r = +st.pt || 4.4;
        if (st.hollow) {
          out.push('<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="' + r
            + '" fill="#ffffff" stroke="' + esc(col) + '" stroke-width="1.6"/>');
        } else {
          out.push('<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="' + r
            + '" fill="' + esc(col) + '"/>');
        }
      });
    });

    /* 轴标题 */
    if (st.xlab) out.push(T((x0 + x1) / 2, y1 + 40, st.xlab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font }));
    if (st.ylab) out.push(T(x0 - 42, (y0 + y1) / 2, st.ylab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font, rotate: -90 }));

    /* 图例：右侧，空心圆 + 组名 */
    if (st.legend) {
      const tag = st.errType === 'sd' ? 'SD' : st.errType === 'ci' ? '95% CI' : 'SE';
      const lx = x1 + 22;
      let ly = (y0 + y1) / 2 - (d.groups.length - 1) * 9;
      d.groups.forEach((g, gi) => {
        const col = (st.colors && st.colors[gi]) || pal[gi % pal.length];
        out.push('<circle cx="' + (lx + 5) + '" cy="' + (ly - 4) + '" r="4" fill="#ffffff" stroke="'
          + esc(col) + '" stroke-width="1.6"/>');
        out.push('<line x1="' + (lx + 9) + '" y1="' + (ly - 4) + '" x2="' + (lx + 20) + '" y2="' + (ly - 4)
          + '" stroke="' + esc(col) + '" stroke-width="1.8"/>');
        out.push(T(lx + 25, ly, g.name, { size: +st.legendSize, fill: '#3a4252', font: font }));
        ly += 19;
      });
      out.push(T(x1 + 22, (y0 + y1) / 2 + (d.groups.length - 1) * 9 + 22, '误差棒：' + tag, {
        size: +st.legendSize - 1, fill: '#8b94a5', font: font,
      }));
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

  /* 聚合结果转表格（误差折线图按约定同时输出一个表） */
  function table(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const tag = st.errType === 'sd' ? 'SD' : st.errType === 'ci' ? 'CI95' : 'SE';
    const rows = [['group', 'x', 'n', 'mean', 'sd', tag]];
    d.groups.forEach((g) => g.pts.forEach((p) => {
      rows.push([g.name, p.xk, p.n, +p.mean.toFixed(4), +p.sd.toFixed(4),
        +(st.errType === 'sd' ? p.sd : st.errType === 'ci' ? p.ci : p.se).toFixed(4)]);
    }));
    return rows;
  }

  function toCsv(d, st0) {
    return table(d, st0).map((r) => r.join(',')).join('\n') + '\n';
  }

  root.ERRBAR = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, table: table, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : global);
