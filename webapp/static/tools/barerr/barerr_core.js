/* 误差柱状图（bar + error bar，均值 ± 误差）
 *
 * 输入两种排布：
 *   宽表（原卡片）：首行是组名（A1..F1 = meta1..meta6），下面每行是一次重复；
 *   长表：A 列组名、B 列数值，同组多行即重复。
 *   每组先聚合成均值，柱高 = 均值，误差棒 = 均值 ± 误差（SD / SEM / 95%CI / 全距）。
 *
 * 版式（对齐平台原卡片「误差柱状图 (Nature)」）
 * ------------------------------------------
 *   只画左、下两条浅灰轴线（#b9bac0），刻度短线 5px 深灰；横向淡蓝网格（#e3e8f2），
 *   没有竖向网格、没有外框、没有图例；柱体是单色浅蓝（#add8fa）无描边；
 *   误差棒比柱体深一档（#7cc0f6），细线 + 两端短横帽，线宽约 1.2px。
 *   原卡片实测：绘图区 568×611（高宽比 1.076）、柱宽/类目间距 0.687、
 *   端帽宽 20px、Y 轴 0~5 步长 1（= 最高上端 4.114 × 1.15 后取整档）。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL，导出即矢量）。
 */
(function (root) {
  'use strict';

  const DW = 780, DH = 820;          /* 设计稿尺寸 */
  const PL = 96, PT = 34;            /* 绘图区左上角 */
  const PW = 650, PH = 700;          /* 绘图区宽高（比值 1.077，与原卡片一致） */

  /* 原卡片实测像素：柱体 / 误差棒 */
  const PALETTE = ['#add8fa', '#7cc0f6'];

  const DEFAULT_STYLE = {
    width: DW, height: DH,
    bg: '#ffffff',
    /* 误差口径 */
    err: 'sd',            /* sd 标准差 | se 标准误 | ci 95%置信区间 | range 全距 | none 不画 */
    errMul: 1,            /* 误差倍率：1 是原样，0.5/2 可做 1SD/2SD 或放大观察 */
    /* 柱 */
    barRatio: 0.687,      /* 柱宽 / 类目间距，原卡片实测 65/94.7 ≈ 0.687 */
    barColor: PALETTE[0], barAlpha: 1,
    barStrokeOn: false, barStroke: '#ffffff', barStrokeW: 1,
    /* 误差棒 */
    errColor: PALETTE[1], errW: 1.2,
    capOn: true, capW: 23, capT: 1.2,
    /* 字 */
    font: 'Arial', baseSize: 11, tickColor: '#141414', tickWeight: '',
    titleOn: false, title: '', titleSize: 16, titleColor: '#1c2230', titleBold: true,
    /* 轴 */
    xTitle: '组', yTitle: '值', axisTitleSize: 15, axisTitleColor: '#1a1a1a',
    yMin: '', yMax: '', yStep: '', headroom: 0.15,
    axisOn: true, axisColor: '#b9bac0', axisW: 1,
    tickLen: 5, tickMarkColor: '#6e7079',
    gridOn: true, gridColor: '#e3e8f2', gridW: 1,
    /* 数值标签 */
    valOn: false, valSize: 10, valColor: '#3a4252', valDec: 2,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Helvetica Neue", "Microsoft YaHei", sans-serif'; }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    return parseFloat(s);
  }
  function fmt(v) {
    if (v == null || !isFinite(v)) return '';
    const a = Math.abs(v);
    if (a >= 1e5) return String(Math.round(v));
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    const s = (a >= 1 ? v.toFixed(2) : v.toFixed(3)).replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }
  function fmtNR(v, dec) {
    if (v == null || !isFinite(v)) return '';
    const d = dec == null ? 2 : dec;
    return d <= 0 ? String(Math.round(v)) : v.toFixed(d);
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[iIlj.,;:'!|]/.test(ch)) w += 0.28;
      else if (/[ \t]/.test(ch)) w += 0.28;
      else if (/[mwMW]/.test(ch)) w += 0.86;
      else if (/[A-Z]/.test(ch)) w += 0.68;
      else if (/[0-9]/.test(ch)) w += 0.56;
      else if (/[\u4e00-\u9fa5]/.test(ch)) w += 1;
      else w += 0.53;
    }
    return w * size;
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#000') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }

  /* ---------------- 轴 ---------------- */
  function niceAxis(min, max, want) {
    want = want || 5;
    if (!isFinite(min)) min = 0;
    if (!isFinite(max)) max = min + 1;
    if (!(max > min)) max = min + 1;
    const raw = (max - min) / want;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 5, 10];
    let step = mag * 10;
    for (let i = 0; i < cands.length; i++) {
      if (cands[i] * mag >= raw - 1e-9) { step = cands[i] * mag; break; }
    }
    let lo = Math.floor(min / step + 1e-9) * step;
    let hi = Math.ceil(max / step - 1e-9) * step;
    if (lo > 0 && lo <= (hi - lo) * 0.35) lo = 0;
    if (hi < 0 && -hi <= (hi - lo) * 0.35) hi = 0;
    return { min: lo, max: hi, step: step };
  }

  /* ---------------- 统计 ---------------- */
  function mean(a) { let s = 0; for (const v of a) s += v; return a.length ? s / a.length : 0; }
  function sdOf(a) {
    const n = a.length;
    if (n < 2) return 0;
    const m = mean(a);
    let ss = 0;
    for (const v of a) ss += (v - m) * (v - m);
    return Math.sqrt(ss / (n - 1));            /* 样本标准差，ddof=1 */
  }
  /* 双侧 95% t 分位（df=1..30 精确表，之后逐步并到 1.96） */
  const TTAB = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042];
  const TTAIL = [[40, 2.021], [50, 2.009], [60, 2.000], [80, 1.990], [100, 1.984], [120, 1.980]];
  function tCrit(df) {
    if (df < 1) return NaN;
    if (df <= 30) return TTAB[df - 1];
    for (let i = 0; i < TTAIL.length; i++) if (df <= TTAIL[i][0]) return TTAIL[i][1];
    return 1.960;
  }

  function groupStat(name, vals) {
    const n = vals.length;
    const m = mean(vals);
    const sd = sdOf(vals);
    const se = n > 0 ? sd / Math.sqrt(n) : 0;
    const tc = n > 1 ? tCrit(n - 1) : NaN;
    const ci = isFinite(tc) ? tc * se : 0;
    let mn = Infinity, mx = -Infinity;
    vals.forEach((v) => { if (v < mn) mn = v; if (v > mx) mx = v; });
    if (!vals.length) { mn = 0; mx = 0; }
    return { name: name, vals: vals, n: n, mean: m, sd: sd, se: se, ci: ci, min: mn, max: mx };
  }

  /* 某一组的误差上下界（已乘误差倍率） */
  function errOf(g, kind, mul) {
    const k = mul > 0 ? mul : 1;
    const m = g.mean;
    if (kind === 'none') return { lo: m, hi: m, half: 0 };
    if (kind === 'range') return { lo: m - (m - g.min) * k, hi: m + (g.max - m) * k, half: 0 };
    let e = g.sd;
    if (kind === 'se') e = g.se;
    else if (kind === 'ci') e = g.ci;
    e *= k;
    return { lo: m - e, hi: m + e, half: e };
  }

  /* 宽表：首行组名（含 A 列），下面每行一次重复
   * 长表：A 组名 / B 数值 */
  function detectLayout(g) {
    const ncol = Math.max.apply(null, g.map((r) => r.length));
    if (ncol !== 2) return 'wide';
    const body = g.slice(1);
    if (!body.length) return 'wide';
    let txt = 0, nm = 0;
    body.forEach((r) => {
      if (num(r[0]) == null && String(r[0] == null ? '' : r[0]).trim() !== '') txt++;
      if (num(r[1]) != null) nm++;
    });
    const headTxt = num(g[0][1]) == null;
    return (txt >= body.length * 0.6 && nm >= body.length * 0.6 && headTxt) ? 'long' : 'wide';
  }

  function parseRows(rows, layout) {
    if (!rows || !rows.length) throw new Error('表是空的');
    const g = [];
    rows.forEach((r) => {
      if (!r) return;
      if (r.some((v) => String(v == null ? '' : v).trim() !== '')) g.push(r.map((v) => v));
    });
    if (!g.length) throw new Error('表是空的');

    const mode = (layout && layout !== 'auto') ? layout : detectLayout(g);
    const out = { mode: mode, groups: [], n: 0, skipped: 0 };
    let skipped = 0;

    if (mode === 'long') {
      const order = [], map = {};
      for (let i = 1; i < g.length; i++) {
        const r = g[i] || [];
        const key = String(r[0] == null ? '' : r[0]).trim();
        const v = num(r[1]);
        if (!key || v == null) { skipped++; continue; }
        if (!map[key]) { map[key] = []; order.push(key); }
        map[key].push(v);
      }
      order.forEach((k) => out.groups.push(groupStat(k, map[k])));
    } else {
      /* 首行是否是组名：至少两个格子不是数字才当表头 */
      const head = g[0];
      const headTxt = head.filter((v) => String(v == null ? '' : v).trim() !== '' && num(v) == null).length;
      const hasHead = headTxt >= 2;
      const ncol = Math.max.apply(null, g.map((r) => r.length));
      const names = [];
      for (let j = 0; j < ncol; j++) {
        const raw = hasHead ? head[j] : null;
        const t = (raw == null ? '' : String(raw)).trim();
        names.push(t || ('组' + (j + 1)));
      }
      const cols = names.map(() => []);
      for (let i = hasHead ? 1 : 0; i < g.length; i++) {
        const r = g[i] || [];
        let used = 0;
        for (let j = 0; j < ncol; j++) {
          const v = num(r[j]);
          if (v == null) continue;
          cols[j].push(v);
          used++;
        }
        if (!used) skipped++;
      }
      names.forEach((nm2, j) => {
        if (cols[j].length) out.groups.push(groupStat(nm2, cols[j]));
      });
    }

    out.n = out.groups.length;
    out.skipped = skipped;
    if (!out.n) throw new Error('没读到数值：宽表要「首行组名 + 每列一组」，长表要 A 组名 / B 数值');

    /* 各组重复次数可能不等（长表常见），取最大作提示 */
    let nmax = 0, nmin = Infinity;
    out.groups.forEach((x) => { if (x.n > nmax) nmax = x.n; if (x.n < nmin) nmin = x.n; });
    out.rep = nmax; out.repMin = nmin;
    if (nmax < 2) out.warn = '每组只有 1 个重复，标准差算不出来，误差棒会是 0';
    return out;
  }

  /* ---------------- 轴 ---------------- */
  function axisOf(d, s) {
    const mul = +s.errMul > 0 ? +s.errMul : 1;
    const kind = s.err || 'sd';
    let hi = 0, lo = 0;
    d.groups.forEach((g) => {
      const e = errOf(g, kind, mul);
      if (e.hi > hi) hi = e.hi;
      if (e.lo < lo) lo = e.lo;
    });
    const pad = +s.headroom >= 0 ? +s.headroom : 0.15;
    let amax = hi > 0 ? hi * (1 + pad) : 0;
    let amin = lo < 0 ? lo * (1 + pad) : 0;
    if (!(amax > 0) && !(amin < 0)) amax = 1;
    let auto = niceAxis(amin, amax, 5);
    if (!(auto.max > auto.min)) auto = niceAxis(0, 1, 5);

    const l = num(s.yMin), h = num(s.yMax), sp = num(s.yStep);
    const min = l == null ? auto.min : l;
    let max = h == null ? auto.max : h;
    if (!(max > min)) max = min + ((auto.max - auto.min) || 1);
    const step = (sp && sp > 0) ? sp
      : ((l == null && h == null) ? auto.step : niceAxis(min, max, 5).step);
    const n = Math.max(1, Math.round((max - min) / step));
    return { min: min, max: min + n * step, step: step, n: n };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = +s.width || DW, H = +s.height || DH;
    const fs = +s.baseSize;
    const ax = axisOf(d, s);
    const yBot = PT + PH;
    const span = ax.max - ax.min || 1;
    const yOf = (v) => yBot - (v - ax.min) / span * PH;

    const n = d.n;
    const pitch = PW / n;
    const barW = Math.max(1, pitch * Math.max(0.05, Math.min(1, +s.barRatio || 0.687)));
    const cx = (i) => PL + pitch * (i + 0.5);
    const mul = +s.errMul > 0 ? +s.errMul : 1;
    const base = Math.min(Math.max(0, ax.min), ax.max);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + DW + ' ' + DH + '">');
    out.push('<rect x="0" y="0" width="' + DW + '" height="' + DH + '" fill="' + s.bg + '"/>');
    out.push('<g>');

    /* 网格：只有横线，落在每个刻度上 */
    if (s.gridOn) {
      let g = '<g stroke="' + s.gridColor + '" stroke-width="' + (+s.gridW || 1) + '">';
      for (let i = 0; i <= ax.n; i++) {
        const Y = yBot - (i / ax.n) * PH;
        g += '<line x1="' + PL + '" y1="' + Y.toFixed(1) + '" x2="' + (PL + PW) + '" y2="' + Y.toFixed(1) + '"/>';
      }
      out.push(g + '</g>');
    }

    /* 柱子：单色、无描边（原卡片就是这样） */
    if (+s.barAlpha !== 1) out.push('<g opacity="' + (+s.barAlpha) + '">');
    for (let i = 0; i < n; i++) {
      const m = d.groups[i].mean;
      const yTop = yOf(m), yBase = yOf(base);
      const h = Math.abs(yBase - yTop);
      if (h <= 0.2) continue;
      out.push('<rect x="' + (cx(i) - barW / 2).toFixed(2) + '" y="' + Math.min(yTop, yBase).toFixed(2)
        + '" width="' + barW.toFixed(2) + '" height="' + h.toFixed(2) + '" fill="' + s.barColor + '"'
        + (s.barStrokeOn ? ' stroke="' + s.barStroke + '" stroke-width="' + (+s.barStrokeW || 1) + '"' : '')
        + '/>');
    }
    if (+s.barAlpha !== 1) out.push('</g>');

    /* 误差棒：竖线 + 两端短横帽，压在柱子上层（下半截在柱子里也看得见） */
    if (s.err !== 'none') {
      const ew = +s.errW || 1.2;
      const cw = +s.capW || 0;
      let g = '<g stroke="' + s.errColor + '" stroke-width="' + ew + '" stroke-linecap="butt">';
      for (let i = 0; i < n; i++) {
        const e = errOf(d.groups[i], s.err, mul);
        const yh = yOf(Math.min(e.hi, ax.max)), yl = yOf(Math.max(e.lo, ax.min));
        const X = cx(i);
        if (Math.abs(yh - yl) > 0.3) {
          g += '<line x1="' + X.toFixed(1) + '" y1="' + yh.toFixed(1) + '" x2="' + X.toFixed(1) + '" y2="' + yl.toFixed(1) + '"/>';
        }
        if (s.capOn && cw > 0) {
          const ct = +s.capT || ew;
          const half = cw / 2;
          g += '<line x1="' + (X - half).toFixed(1) + '" y1="' + yh.toFixed(1) + '" x2="' + (X + half).toFixed(1)
            + '" y2="' + yh.toFixed(1) + '" stroke-width="' + ct + '"/>';
          g += '<line x1="' + (X - half).toFixed(1) + '" y1="' + yl.toFixed(1) + '" x2="' + (X + half).toFixed(1)
            + '" y2="' + yl.toFixed(1) + '" stroke-width="' + ct + '"/>';
        }
      }
      out.push(g + '</g>');
    }

    /* 轴线：只有左、下两条，画在柱子上层 */
    if (s.axisOn) {
      const ac = s.axisColor, aw = +s.axisW || 1;
      out.push('<g stroke="' + ac + '" stroke-width="' + aw + '" stroke-linecap="butt">'
        + '<line x1="' + PL + '" y1="' + PT + '" x2="' + PL + '" y2="' + yBot + '"/>'
        + '<line x1="' + PL + '" y1="' + yBot + '" x2="' + (PL + PW) + '" y2="' + yBot + '"/></g>');
      const tl = +s.tickLen || 0;
      if (tl > 0) {
        let g = '<g stroke="' + s.tickMarkColor + '" stroke-width="' + aw + '" stroke-linecap="butt">';
        for (let i = 0; i <= ax.n; i++) {
          const Y = yBot - (i / ax.n) * PH;
          g += '<line x1="' + (PL - tl) + '" y1="' + Y.toFixed(1) + '" x2="' + PL + '" y2="' + Y.toFixed(1) + '"/>';
        }
        out.push(g + '</g>');
      }
    }

    /* Y 刻度：右对齐在轴线左侧 7px（原卡片实测就这么贴） */
    for (let i = 0; i <= ax.n; i++) {
      const v = ax.min + i * ax.step;
      const Y = yBot - (i / ax.n) * PH;
      out.push(T(PL - 7, Y + fs * 0.35, fmt(Math.abs(v) < 1e-12 ? 0 : v), {
        size: fs, fill: s.tickColor, anchor: 'end', font: s.font, weight: s.tickWeight,
      }));
    }

    /* X 类目名：柱心下方 15px */
    for (let i = 0; i < n; i++) {
      out.push(T(cx(i), yBot + 15, d.groups[i].name, {
        size: fs, fill: s.tickColor, anchor: 'middle', font: s.font, weight: s.tickWeight,
      }));
    }

    /* 轴标题 */
    if (s.xTitle) {
      out.push(T(PL + PW / 2, yBot + 45, s.xTitle, {
        size: +s.axisTitleSize || 15, fill: s.axisTitleColor, anchor: 'middle', font: s.font,
      }));
    }
    if (s.yTitle) {
      const cyy = PT + PH / 2;
      out.push('<text transform="translate(' + (PL - 49) + ',' + cyy + ') rotate(-90)"'
        + ' font-family="' + esc(fam(s.font)) + '" font-size="' + (+s.axisTitleSize || 15)
        + '" fill="' + s.axisTitleColor + '" text-anchor="middle">' + esc(s.yTitle) + '</text>');
    }

    /* 数值标签：写在误差棒上端之上 */
    if (s.valOn) {
      for (let i = 0; i < n; i++) {
        const e = errOf(d.groups[i], s.err, mul);
        const top = s.err === 'none' ? d.groups[i].mean : e.hi;
        const yTop = yOf(Math.min(top, ax.max));
        out.push(T(cx(i), yTop - 6, fmtNR(d.groups[i].mean, +s.valDec), {
          size: +s.valSize || 10, fill: s.valColor, anchor: 'middle', font: s.font,
        }));
      }
    }

    /* 标题 */
    if (s.titleOn && s.title) {
      out.push(T(DW / 2, PT - 12, s.title, {
        size: +s.titleSize || 16, fill: s.titleColor, anchor: 'middle', font: s.font,
        weight: s.titleBold ? '700' : '',
      }));
    }

    out.push('</g></svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const mul = +s.errMul > 0 ? +s.errMul : 1;
    const rows = [['Group', 'N', 'Mean', 'SD', 'SEM', 'CI95_half', 'ErrType', 'Err_Low', 'Err_High']];
    d.groups.forEach((g) => {
      const e = errOf(g, s.err, mul);
      rows.push([g.name, g.n, g.mean.toFixed(6), g.sd.toFixed(6), g.se.toFixed(6),
        isFinite(g.ci) ? g.ci.toFixed(6) : '', s.err, e.lo.toFixed(6), e.hi.toFixed(6)]);
    });
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.BARERR = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    axisOf: axisOf,
    errOf: errOf,
    tCrit: tCrit,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    fmtNR: fmtNR,
    textW: textW,
    niceAxis: niceAxis,
  };
})(typeof window !== 'undefined' ? window : globalThis);
