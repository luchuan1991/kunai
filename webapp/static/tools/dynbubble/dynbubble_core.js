/* 动态气泡图内核（animated / Gapminder-style bubble chart）
 *
 * 结构
 * ----
 * 五列：Time / Name / X / Y / Value。Time 是帧，Name 是对象，X、Y 是气泡位置，
 * Value 决定气泡面积；同一 Name 在不同帧之间连线式移动，中间用缓动插值，不是跳帧。
 *
 * 口径
 * ----
 * 1. 坐标轴范围取**全程**的 X / Y 极值，不随帧变化 —— 轴一缩放，"谁在变大"就读不出来了。
 * 2. 气泡面积 ∝ Value（按面积而非半径线性映射），跨对象、跨帧才可比。
 * 3. 某帧缺某个 Name 时，气泡淡出到 0.35 透明度并停在原位，不做假插值。
 * 4. 导出的 SVG 是**当前帧**的静态画面：动画不能进 PDF/TIFF，要动态请自己录屏或用 GIF 卡。
 * 5. 对数轴（logx）按 log10 换算，X ≤ 0 的点跳过并计入 skipped。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    gap: ['#5D6FA8', '#7FAE8C', '#E8C15A', '#8B6FA8', '#D98C86', '#7FA8B8',
      '#C79A6B', '#9BB06A', '#B0748C', '#6E8C7A'],
    vivid: ['#3B6FD4', '#2FA36B', '#E8A33D', '#9B51E0', '#E0533D', '#2AA5B8',
      '#C46A1E', '#6BA83E', '#C13B7A', '#4A5A6A'],
    soft: ['#8FA7D4', '#A8CBB0', '#EBD08A', '#B8A5CC', '#E8B3AE', '#A8C7CF',
      '#D6BC9C', '#C2CFA0', '#CCA7B4', '#A9BBB0'],
  };
  const PALETTE_NAMES = { gap: '复刻原图（低饱和十色）', vivid: '鲜明十色', soft: '柔和十色' };

  const DEFAULT_STYLE = {
    width: 860, height: 600,
    palette: 'gap', opacity: 0.85,
    maxR: 24,                     /* 最大气泡半径 px */
    font: 'Arial',
    labelSize: 10.5, labelColor: '#6b7280',
    yearSize: 62, yearColor: '#c9ccd2', yearBold: true, showYear: true,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    xlab: '', ylab: '',
    logx: false, ticks: 6, grid: true,
    legend: true, legendSize: 9.5,
    speed: 2.2,                   /* 帧/秒 */
    loop: true,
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.op ? ' opacity="' + o.op + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function num(v) { return parseFloat(v); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 6);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    if (Math.abs(v) >= 10000) return (v / 1000).toFixed(0) + ',000';
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));
    let iT = find(/^(time|year|date|时间|年份|年)$/i);
    let iN = find(/^(name|id|country|对象|名称|地区)$/i);
    let iX = find(/^(x|x值|横坐标)$/i);
    let iY = find(/^(y|y值|纵坐标)$/i);
    let iV = find(/^(value|size|值|数值)$/i);
    if (iT < 0) iT = 0;
    if (iN < 0) iN = 1;
    if (iX < 0) iX = 2;
    if (iY < 0) iY = 3;
    if (iV < 0) iV = 4;

    const recs = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iT]) || !isNum(r[iX]) || !isNum(r[iY])) { skipped++; continue; }
      recs.push({
        time: num(r[iT]), name: String(r[iN] == null ? '' : r[iN]).trim() || '未命名',
        x: num(r[iX]), y: num(r[iY]), v: isNum(r[iV]) ? num(r[iV]) : 1,
      });
    }
    if (!recs.length) throw new Error('没有可用行（Time / X / Y 必须是数值）');

    const times = [];
    recs.forEach((r) => { if (times.indexOf(r.time) < 0) times.push(r.time); });
    times.sort((a, b) => a - b);
    const names = [];
    recs.forEach((r) => { if (names.indexOf(r.name) < 0) names.push(r.name); });

    /* byName[name][frameIdx] = {x,y,v} */
    const byName = {};
    names.forEach((n) => { byName[n] = new Array(times.length).fill(null); });
    recs.forEach((r) => { byName[r.name][times.indexOf(r.time)] = { x: r.x, y: r.y, v: r.v }; });

    const xs = recs.map((r) => r.x), ys = recs.map((r) => r.y), vs = recs.map((r) => r.v);
    return {
      times: times, names: names, byName: byName, n: recs.length, skipped: skipped,
      frames: times.length,
      xmin: Math.min.apply(null, xs), xmax: Math.max.apply(null, xs),
      ymin: Math.min.apply(null, ys), ymax: Math.max.apply(null, ys),
      vmax: Math.max.apply(null, vs), vmin: Math.min.apply(null, vs),
      cols: head,
    };
  }

  /* ---------------- 坐标与尺寸 ---------------- */
  function scene(data, style) {
    const W = Math.max(460, +style.width || 860), H = Math.max(360, +style.height || 600);
    const showLegend = style.legend !== false;
    const legendW = showLegend ? 112 : 18;
    const ml = 60, mb = 54, mt = style.title ? 40 : 20;
    const L = ml, R = W - legendW, Tp = mt, Bt = H - mb;

    const logx = !!style.logx;
    let x0 = data.xmin, x1 = data.xmax;
    const useLog = logx && data.xmin > 0;
    const xpad = (x1 - x0) * 0.06 || 1;
    const dx0 = useLog ? Math.log10(Math.max(x0, 1e-12)) : x0 - xpad;
    const dx1 = useLog ? Math.log10(x1) : x1 + xpad;
    const ypad = (data.ymax - data.ymin) * 0.08 || 1;
    const y0 = Math.max(0, data.ymin - ypad), y1 = data.ymax + ypad;

    const X = (v) => {
      const t = useLog ? Math.log10(Math.max(v, 1e-12)) : v;
      return L + (t - dx0) / ((dx1 - dx0) || 1) * (R - L);
    };
    const Y = (v) => Bt - (v - y0) / ((y1 - y0) || 1) * (Bt - Tp);
    const rOf = (v) => {
      const vm = data.vmax > 0 ? data.vmax : 1;
      const f = Math.max(0, Math.min(1, v / vm));
      return 3 + Math.sqrt(f) * (+style.maxR || 24);
    };
    return { W: W, H: H, L: L, R: R, Tp: Tp, Bt: Bt, X: X, Y: Y, rOf: rOf, useLog: useLog, dx0: dx0, dx1: dx1, y0: y0, y1: y1 };
  }

  /* 取第 f 帧（可为小数）某个对象的插值位置 */
  function sample(data, name, f) {
    const arr = data.byName[name];
    const i = Math.max(0, Math.min(data.frames - 1, Math.floor(f)));
    const j = Math.min(data.frames - 1, i + 1);
    const a = arr[i], b = arr[j];
    if (!a && !b) return null;
    if (!a) return { x: b.x, y: b.y, v: b.v, op: 0.35 };
    if (!b) return { x: a.x, y: a.y, v: a.v, op: 0.35 };
    if (i === j) return { x: a.x, y: a.y, v: a.v, op: 1 };
    const k = f - i;
    const ease = k * k * (3 - 2 * k);   /* smoothstep，起停不突兀 */
    return {
      x: a.x + (b.x - a.x) * ease,
      y: a.y + (b.y - a.y) * ease,
      v: a.v + (b.v - a.v) * ease,
      op: 1,
    };
  }

  function yearAt(data, f) {
    const i = Math.max(0, Math.min(data.frames - 1, Math.round(f)));
    const v = data.times[i];
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : String(v);
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn, framePos) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const f = Math.max(0, Math.min((data.frames - 1) || 0, framePos == null ? 0 : +framePos));
    const s = scene(data, st);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.gap;
    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 0.85 : +st.opacity));
    const out = [];

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + s.W + '" height="' + s.H
      + '" viewBox="0 0 ' + s.W + ' ' + s.H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + s.W + '" height="' + s.H + '" fill="#fff"/>');

    /* 网格 */
    const yt = ticksOf(s.y0, s.y1, +st.ticks || 6);
    const xt = st.logx && s.useLog
      ? { ticks: logTicks(data.xmin, data.xmax, +st.ticks || 6) }
      : ticksOf(s.useLog ? Math.pow(10, s.dx0) : s.dx0, s.useLog ? Math.pow(10, s.dx1) : s.dx1, +st.ticks || 6);
    if (st.grid) {
      yt.ticks.forEach((v) => {
        out.push('<line x1="' + s.L + '" y1="' + r2(s.Y(v)) + '" x2="' + s.R + '" y2="' + r2(s.Y(v))
          + '" stroke="#f0f2f6" stroke-width="1"/>');
      });
    }

    /* 轴 */
    out.push('<line x1="' + s.L + '" y1="' + s.Bt + '" x2="' + s.R + '" y2="' + s.Bt + '" stroke="#c9ccd2" stroke-width="1"/>');
    out.push('<line x1="' + s.L + '" y1="' + s.Tp + '" x2="' + s.L + '" y2="' + s.Bt + '" stroke="#c9ccd2" stroke-width="1"/>');

    const ls = +st.labelSize || 10.5;
    yt.ticks.forEach((v) => {
      out.push(T(s.L - 8, s.Y(v) + ls * 0.35, fmt(v, yt.step || 1), {
        size: ls, font: font, fill: st.labelColor || '#6b7280', anchor: 'end',
      }));
    });
    xt.ticks.forEach((v) => {
      out.push(T(s.X(v), s.Bt + ls * 1.7, fmtX(v), {
        size: ls, font: font, fill: st.labelColor || '#6b7280', anchor: 'middle',
      }));
    });

    if (st.xlab) out.push(T((s.L + s.R) / 2, s.H - 12, st.xlab, { size: ls + 1, font: font, fill: '#4a5262', anchor: 'middle' }));
    if (st.ylab) {
      out.push('<text x="16" y="' + r2((s.Tp + s.Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (ls + 1) + '" fill="#4a5262" text-anchor="middle" transform="rotate(-90 16 '
        + r2((s.Tp + s.Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 年份水印（画在气泡下层） */
    if (st.showYear) {
      out.push('<text id="db-year" x="' + r2(s.L + (s.R - s.L) * 0.60) + '" y="' + r2(s.Bt - 6)
        + '" font-family="' + esc(fam(font)) + '" font-size="' + (+st.yearSize || 62)
        + '" fill="' + esc(st.yearColor || '#c9ccd2') + '" text-anchor="middle"'
        + (st.yearBold ? ' font-weight="700"' : '') + '>' + esc(yearAt(data, f)) + '</text>');
    }

    /* 气泡 */
    data.names.forEach((n) => {
      const p = sample(data, n, f);
      if (!p) return;
      const col = pal[data.names.indexOf(n) % pal.length];
      out.push('<g class="db-b" data-k="' + esc(n) + '" opacity="' + r2(p.op * op) + '">'
        + '<circle cx="' + r2(s.X(p.x)) + '" cy="' + r2(s.Y(p.y)) + '" r="' + r2(s.rOf(p.v))
        + '" fill="' + esc(col) + '"><title>' + esc(n + ' · ' + yearAt(data, f) + ' · X=' + Math.round(p.x * 100) / 100
        + ' · Y=' + Math.round(p.y * 100) / 100 + ' · Value=' + Math.round(p.v * 100) / 100) + '</title></circle>'
        + '</g>');
    });

    /* 图例 */
    if (st.legend !== false) {
      const lgx = s.R + 16;
      let ly = s.Tp + 8;
      const fs = +st.legendSize || 9.5;
      data.names.forEach((n, i) => {
        out.push('<circle cx="' + r2(lgx + 4) + '" cy="' + r2(ly - 3.2) + '" r="4" fill="'
          + esc(pal[i % pal.length]) + '" opacity="' + op + '"/>');
        out.push(T(lgx + 13, ly, n, { size: fs, font: font, fill: '#4a5262' }));
        ly += fs * 1.65;
      });
    }

    if (st.title) {
      out.push(T(s.W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  /* 对数轴的刻度：只取 10 的整数次幂与 2/5 倍 */
  function logTicks(lo, hi, target) {
    const a = Math.floor(Math.log10(Math.max(lo, 1e-12)));
    const b = Math.ceil(Math.log10(Math.max(hi, 1e-12)));
    const all = [];
    for (let e = a; e <= b; e++) {
      [1, 2, 5].forEach((m) => {
        const v = m * Math.pow(10, e);
        if (v >= lo * 0.999 && v <= hi * 1.001) all.push(v);
      });
    }
    if (all.length <= (target || 6) || all.length <= 4) return all.length ? all : [lo, hi];
    /* 太多就按跨度抽样，保留首尾 */
    const step = Math.ceil(all.length / (target || 6));
    const keep = all.filter((_, i) => i % step === 0);
    if (keep[keep.length - 1] !== all[all.length - 1]) keep.push(all[all.length - 1]);
    return keep;
  }
  function fmtX(v) {
    if (v >= 1000) return (v / 1000).toFixed(v % 1000 === 0 ? 0 : 1) + ',000';
    if (v >= 1) return String(Math.round(v * 100) / 100);
    return v.toPrecision(2);
  }

  /* ---------------- 动画：只改属性，不重建 DOM ---------------- */
  function applyFrame(svg, data, stIn, framePos) {
    if (!svg) return;
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const f = Math.max(0, Math.min((data.frames - 1) || 0, +framePos || 0));
    const s = scene(data, st);
    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 0.85 : +st.opacity));
    const groups = svg.querySelectorAll('g.db-b');
    const idx = {};
    data.names.forEach((n, i) => { idx[n] = i; });
    Array.prototype.forEach.call(groups, (g) => {
      const n = g.getAttribute('data-k');
      const p = sample(data, n, f);
      const c = g.querySelector('circle');
      if (!p || !c) { g.setAttribute('opacity', '0'); return; }
      c.setAttribute('cx', r2(s.X(p.x)));
      c.setAttribute('cy', r2(s.Y(p.y)));
      c.setAttribute('r', r2(s.rOf(p.v)));
      g.setAttribute('opacity', r2(p.op * op));
      const ttl = c.querySelector('title');
      if (ttl) {
        ttl.textContent = n + ' · ' + yearAt(data, f) + ' · X=' + Math.round(p.x * 100) / 100
          + ' · Y=' + Math.round(p.y * 100) / 100 + ' · Value=' + Math.round(p.v * 100) / 100;
      }
    });
    const yEl = svg.querySelector('#db-year');
    if (yEl) yEl.textContent = yearAt(data, f);
  }

  function toCsv(data) {
    const out = [['Time', 'Name', 'X', 'Y', 'Value'].join(',')];
    data.times.forEach((t, fi) => {
      data.names.forEach((n) => {
        const p = data.byName[n][fi];
        if (p) out.push([t, n, p.x, p.y, p.v].join(','));
      });
    });
    return '\ufeff' + out.join('\n');
  }

  root.DBC = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, applyFrame: applyFrame, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
