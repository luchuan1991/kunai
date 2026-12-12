/* 凹凸图（Bump chart）内核
 *
 * 输入：三列 x / y / z。x 一般是时间进程，y 是样本/事件的数值，z 是组名。
 *       每个 z 组按 x 排序后连成一条平滑折线，展示排名/数值随时间的相对变化。
 * 出图：平滑样条（Catmull-Rom 转三次贝塞尔）+ 数据点圆圈 + 末端组名标签。
 *       凹凸图的重点是相对位置变化，不受数值绝对大小影响。
 *
 * 口径
 * ----
 * 1. 分组：z 列取值作为组名，组内按 x 升序排；同 x 重复取最后一个值。
 * 2. 平滑：Catmull-Rom 样条转 Bezier，路径过点；数据点少（<3）时退化为直线。
 * 3. 轴：x 按唯一值等距排布（离散时间轴），y 按全局数值范围线性映射。
 * 4. 末端标签：每组最后一个点右侧画组名，颜色同曲线。
 * 5. fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 800, height: 540,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: '', ylab: '',
    axisColor: '#888888', labelColor: '#444444', labelSize: 12, axisTitleSize: 12,
    legend: false, legendSize: 12,        /* 默认末端标名，不需图例 */
    xlabSize: 12, ylabSize: 12,
    smooth: true, tension: 1,
    lw: 2.6, markerR: 5.5, endLabel: true, endLabelSize: 12,
    grid: false, gridColor: '#e6e9f0',
    colors: ['#4c72b0', '#55a868', '#e8b52a', '#c44e52', '#8172b3', '#937860', '#da8bc3', '#8c8c8c'],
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
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 12) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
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

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 4) throw new Error('至少要有表头 + 3 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    let body = t;
    const numericHead = head.filter((h) => h !== '' && isFinite(parseFloat(h))).length;
    if (numericHead < 2) body = t.slice(1);

    const map = new Map();      /* z -> Map(x -> y) */
    const xSet = new Set();
    let ymin = Infinity, ymax = -Infinity;
    for (const r of body) {
      if (!isNum(r[0]) || !isNum(r[1])) continue;
      const x = parseFloat(r[0]), y = parseFloat(r[1]);
      const g = String(r[2] == null || String(r[2]).trim() === '' ? 'G' : r[2]).trim();
      if (!map.has(g)) map.set(g, new Map());
      map.get(g).set(x, y);
      xSet.add(x);
      ymin = Math.min(ymin, y); ymax = Math.max(ymax, y);
    }
    const xs = Array.from(xSet).sort((a, b) => a - b);
    const groups = [];
    map.forEach((m, name) => {
      const pts = Array.from(m.entries()).sort((a, b) => a[0] - b[0]).map(([x, y]) => ({ x: x, y: y }));
      if (pts.length >= 2) groups.push({ name: name, pts: pts });
    });
    if (!groups.length) throw new Error('没有解析到有效的 (x, y, z) 数据');
    if (!(ymax > ymin)) { ymax = ymin + 1; }
    return { groups: groups, xs: xs, nX: xs.length, nGroups: groups.length,
      ymin: ymin, ymax: ymax, xlab: head[0] || 'x', ylab: head[1] || 'y', glab: head[2] || 'z' };
  }

  /* ---------------- 平滑路径（Catmull-Rom → Bezier） ---------------- */
  function smoothPath(pts, tension) {
    if (pts.length < 3) return 'M' + pts.map((p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L');
    let d = 'M' + pts[0][0].toFixed(1) + ' ' + pts[0][1].toFixed(1);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
      const c1x = p1[0] + (p2[0] - p0[0]) * tension / 6;
      const c1y = p1[1] + (p2[1] - p0[1]) * tension / 6;
      const c2x = p2[0] - (p3[0] - p1[0]) * tension / 6;
      const c2y = p2[1] - (p3[1] - p1[1]) * tension / 6;
      d += 'C' + c1x.toFixed(1) + ' ' + c1y.toFixed(1) + ' ' + c2x.toFixed(1) + ' ' + c2y.toFixed(1)
        + ' ' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1);
    }
    return d;
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(400, +st.width || 800), H = Math.max(320, +st.height || 540);
    const font = st.font || 'Arial';
    const smooth = st.smooth !== false;
    const endLabel = st.endLabel !== false;
    const showLegend = st.legend !== false;
    const lw = +st.lw || 2.6, r = +st.markerR || 5.5;

    const ml = 62, mr = (endLabel ? 66 : 30) + (showLegend ? 120 : 0);
    const mt = (st.title ? 52 : 34), mb = 52;
    const L = ml, Rr = W - mr, Tp = mt, Bt = H - mb;
    const xIndex = new Map(data.xs.map((x, i) => [x, i]));
    const px = (x) => data.nX > 1 ? L + (xIndex.get(x) || 0) / (data.nX - 1) * (Rr - L) : (L + Rr) / 2;
    const pad = (data.ymax - data.ymin) * 0.06;
    const ylo = data.ymin - pad, yhi = data.ymax + pad;
    const py = (v) => Bt - (v - ylo) / ((yhi - ylo) || 1) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 网格 */
    if (st.grid) {
      const ty = ticksOf(ylo, yhi, 6);
      ty.ticks.forEach((v) => out.push('<line x1="' + L + '" y1="' + py(v).toFixed(1) + '" x2="' + Rr
        + '" y2="' + py(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>'));
    }

    /* 绘图框 */
    out.push('<rect x="' + L + '" y="' + Tp + '" width="' + (Rr - L) + '" height="' + (Bt - Tp)
      + '" fill="none" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    /* Y 轴刻度 */
    const tSize = +st.labelSize || 12;
    const ty = ticksOf(ylo, yhi, 6);
    ty.ticks.forEach((v) => {
      const Y = py(v);
      out.push('<line x1="' + (L - 5) + '" y1="' + Y.toFixed(1) + '" x2="' + L + '" y2="' + Y.toFixed(1)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      out.push(T(L - 9, Y + tSize * 0.35, fmt(v, ty.step),
        { size: tSize, font: font, fill: st.labelColor, anchor: 'end' }));
    });

    /* X 轴刻度（离散时间） */
    data.xs.forEach((x) => {
      const X = px(x);
      out.push('<line x1="' + X.toFixed(1) + '" y1="' + Bt + '" x2="' + X.toFixed(1) + '" y2="' + (Bt + 5)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      out.push(T(X, Bt + 8 + tSize, fmt(x, 1),
        { size: tSize, font: font, fill: st.labelColor, anchor: 'middle' }));
    });

    /* 轴标题 */
    if (st.xlab) out.push(T((L + Rr) / 2, Bt + 8 + tSize * 2.4, st.xlab,
      { size: +st.axisTitleSize || 12, font: font, fill: st.labelColor, anchor: 'middle' }));
    if (st.ylab) out.push(T(18, (Tp + Bt) / 2, st.ylab,
      { size: +st.axisTitleSize || 12, font: font, fill: st.labelColor, anchor: 'middle', rotate: 90 }));

    /* 折线 + 数据点 + 末端标签 */
    data.groups.forEach((g, i) => {
      const col = (st.colors && st.colors[i]) || DEFAULT_STYLE.colors[i % DEFAULT_STYLE.colors.length];
      const pts = g.pts.map((p) => [px(p.x), py(p.y)]);
      const d = smooth ? smoothPath(pts, +st.tension || 1)
        : 'M' + pts.map((p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L');
      out.push('<path d="' + d + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + lw
        + '" stroke-linejoin="round" stroke-linecap="round"/>');
      pts.forEach((p) => out.push('<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1)
        + '" r="' + r + '" fill="#fff" stroke="' + esc(col) + '" stroke-width="' + Math.max(1.4, lw * 0.7) + '"/>'));
      if (endLabel) {
        const last = pts[pts.length - 1];
        out.push(T(last[0] + r + 5, last[1] + tSize * 0.35, g.name,
          { size: +st.endLabelSize || tSize, font: font, fill: col }));
      }
    });

    /* 图例（可选） */
    if (showLegend) {
      const lx = Rr + (endLabel ? 62 : 20), ly0 = Tp + 12, gap = Math.max(26, tSize + 14);
      data.groups.forEach((g, i) => {
        const col = (st.colors && st.colors[i]) || DEFAULT_STYLE.colors[i % DEFAULT_STYLE.colors.length];
        const cy = ly0 + i * gap;
        out.push('<line x1="' + lx + '" y1="' + cy + '" x2="' + (lx + 22) + '" y2="' + cy
          + '" stroke="' + esc(col) + '" stroke-width="' + lw + '"/>');
        out.push(T(lx + 30, cy + tSize * 0.35, g.name, { size: +st.legendSize || tSize, font: font, fill: st.labelColor }));
      });
    }

    if (st.title) {
      out.push(T(W / 2, 24, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['x', 'y', 'z'].join(',')];
    data.groups.forEach((g) => g.pts.forEach((p) => out.push([p.x, p.y, g.name].join(','))));
    return '\ufeff' + out.join('\n');
  }

  root.BUMP = { DEFAULT_STYLE: DEFAULT_STYLE, parseRows: parseRows, render: render, toCsv: toCsv };
})(typeof window !== 'undefined' ? window : this);
