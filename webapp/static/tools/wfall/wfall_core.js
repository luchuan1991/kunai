/* 基础瀑布图（waterfall / bridge chart）
 *
 * 输入两列：名称 + 数值（增量可为负）。第 i 根柱从「前面各项的累计」画到「加上本项后的累计」，
 * 末尾再补一根灰色 Total 柱，从 0 画到总和。
 *
 * 版式（对齐平台原卡片「基础瀑布图」）
 * ------------------------------------
 *   绘图区 629.5×617（比值 1.020）、柱宽/类目间距 0.578；横竖两向淡灰网格 #f0f0f0，
 *   没有 Y 轴线，X 轴是一条淡蓝灰线 #d8e0f0；相邻柱之间用 1px 浅灰虚线连在累计高度上。
 *   上升柱深紫 #544fc5、下降柱亮蓝 #2caffe、合计柱中灰 #8c8c8c，柱内白色数值标签居中。
 *   实测：绘图区 x310~939.5 / y153~770，Y 0~1400 步长 100（= 最高 1250 × 1.1 后取整档）。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL，导出即矢量）。
 */
(function (root) {
  'use strict';

  const DW = 780, DH = 800;          /* 设计稿尺寸 */
  const PL = 104, PT = 92;           /* 绘图区左上角 */
  const PW = 636, PH = 624;          /* 绘图区宽高（比值 1.019，与原卡片 1.020 一致） */

  const COLORS = { up: '#544fc5', down: '#2caffe', total: '#8c8c8c' };

  const DEFAULT_STYLE = {
    width: DW, height: DH,
    bg: '#ffffff',
    /* 柱 */
    barRatio: 0.578,          /* 柱宽 / 类目间距，原卡片实测 28/48.4 */
    upColor: COLORS.up, downColor: COLORS.down, totalColor: COLORS.total,
    barAlpha: 1,
    barStrokeOn: true, barStrokeAuto: true, barStroke: '#3f3a99', barStrokeW: 0.8,
    /* 连接线 */
    linkOn: true, linkColor: '#e0e0e0', linkW: 1, linkDash: '3 3',
    /* 合计柱 */
    totalOn: true, totalName: 'Total',
    /* 字 */
    font: 'Arial', baseSize: 9, tickColor: '#1a1a1a', tickWeight: '',
    titleOn: true, title: 'waterfall', titleSize: 16, titleColor: '#000000', titleBold: true,
    /* 轴 */
    xTitle: 'month', yTitle: 'Number', axisTitleSize: 10, axisTitleColor: '#1a1a1a',
    yMin: '', yMax: '', yStep: '', headroom: 0.1,
    axisOn: true, axisColor: '#d8e0f0', axisW: 1,
    gridOn: true, gridColor: '#f0f0f0', gridW: 1, gridXOn: true,
    /* 数值标签 */
    valOn: true, valFont: 'Arial', valSize: 8, valColor: '#ffffff', valDec: 2,
    valSep: ' ',              /* 千分位分隔符，空字符串 = 不加 */
    valOutColor: '#333333',   /* 柱太矮时标签挪到柱外，用这个深色 */
    /* 类目名 */
    xLabelOn: true, xRotate: 0,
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
    const s = String(v).trim().replace(/,/g, '').replace(/\s/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    return parseFloat(s);
  }
  /* 整数原样、小数最多 2 位 */
  function fmt(v) {
    if (v == null || !isFinite(v)) return '';
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    const s = v.toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }
  /* 千分位：1070 -> "1 070"（原卡片用的就是空格分位，不是逗号） */
  function group(v, sep, dec) {
    if (v == null || !isFinite(v)) return '';
    const d = dec == null ? 0 : dec;
    const neg = v < 0;
    const s = Math.abs(v).toFixed(d);
    let ip = s, fp = '';
    const dot = s.indexOf('.');
    if (dot >= 0) { ip = s.slice(0, dot); fp = s.slice(dot); }
    if (sep) ip = ip.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
    return (neg ? '-' : '') + ip + fp;
  }
  /* 步长是 2.5 这种非整数时，刻度必须带小数位，否则 2.5/5/7.5 会被抹成 3/5/8 */
  function decOf(step) {
    if (Math.abs(step - Math.round(step)) < 1e-9) return 0;
    const t = String(step);
    if (/e/i.test(t)) return 4;
    const dot = t.indexOf('.');
    return dot < 0 ? 0 : Math.min(4, t.length - dot - 1);
  }
  /* 数值标签：整数不补零，小数按用户设的位数（默认 2） */
  function label(v, sep, dec) {
    const d = Math.abs(v - Math.round(v)) < 1e-9 ? 0 : (dec == null ? 2 : dec);
    let t = group(v, sep, d);
    if (d > 0 && t.indexOf('.') >= 0) t = t.replace(/0+$/, '').replace(/\.$/, '');
    return t;
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[iIlj.,;:'!|]/.test(ch)) w += 0.28;
      else if (/[ \t\u2009]/.test(ch)) w += 0.3;
      else if (/[mwMW]/.test(ch)) w += 0.86;
      else if (/[A-Z]/.test(ch)) w += 0.68;
      else if (/[0-9]/.test(ch)) w += 0.56;
      else if (/[\u4e00-\u9fa5]/.test(ch)) w += 1;
      else if (ch === '-') w += 0.33;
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
      + (o.opacity ? ' opacity="' + o.opacity + '"' : '')
      + '>' + esc(s) + '</text>';
  }

  /* ---------------- 轴 ---------------- */
  function niceStep(raw) {
    if (!(raw > 0)) return 1;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 5, 10];
    for (let i = 0; i < cands.length; i++) if (cands[i] * mag >= raw - 1e-9) return cands[i] * mag;
    return 10 * mag;
  }

  /* ---------------- 解析 ---------------- */
  /* 两列：A 名称 / B 数值。首行是文字就当表头。
   * 只给一列数值时，名称自动编号 1..n。 */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('表是空的');
    const g = [];
    rows.forEach((r) => {
      if (!r) return;
      if (r.some((v) => String(v == null ? '' : v).trim() !== '')) g.push(r.map((v) => v));
    });
    if (!g.length) throw new Error('表是空的');

    const ncol = Math.max.apply(null, g.map((r) => r.length));
    /* 首行判定：第一格不是数字，且第二格也不是数字（或第二列不存在） */
    const h0 = num(g[0][0]);
    const h1 = ncol > 1 ? num(g[0][1]) : 0;
    const hasHead = (h0 == null && (ncol < 2 || h1 == null)) && g.length > 1;

    const items = [];
    let skipped = 0;
    for (let i = hasHead ? 1 : 0; i < g.length; i++) {
      const r = g[i] || [];
      let name, val;
      if (ncol >= 2) {
        name = String(r[0] == null ? '' : r[0]).trim();
        val = num(r[1]);
      } else {
        name = String(items.length + 1);
        val = num(r[0]);
      }
      if (val == null) { skipped++; continue; }
      if (!name) name = String(items.length + 1);
      items.push({ name: name, value: val });
    }
    if (!items.length) throw new Error('没读到数值：需要两列「名称 + 数值」，数值列必须是数字');
    return { items: items, n: items.length, skipped: skipped, head: hasHead };
  }

  /* 累计：第 i 段 from = 前面所有项之和，to = from + value */
  function build(d, s) {
    s = Object.assign({}, DEFAULT_STYLE, s || {});
    const steps = [];
    let run = 0;
    d.items.forEach((it) => {
      const from = run;
      const to = run + it.value;
      steps.push({ name: it.name, value: it.value, from: from, to: to, isTotal: false });
      run = to;
    });
    const total = run;
    if (s.totalOn !== false) {
      steps.push({ name: s.totalName || 'Total', value: total, from: 0, to: total, isTotal: true });
    }
    return { steps: steps, total: total, n: steps.length, rawN: d.n, skipped: d.skipped };
  }

  function axisOf(w, s) {
    s = Object.assign({}, DEFAULT_STYLE, s || {});
    let hi = 0, lo = 0;
    w.steps.forEach((st) => {
      if (st.to > hi) hi = st.to;
      if (st.from > hi) hi = st.from;
      if (st.to < lo) lo = st.to;
      if (st.from < lo) lo = st.from;
    });
    const pad = +s.headroom >= 0 ? +s.headroom : 0.1;
    let amax = hi > 0 ? hi * (1 + pad) : 0;
    let amin = lo < 0 ? lo * (1 + pad) : 0;
    if (!(amax > 0) && !(amin < 0)) amax = 1;

    let step = niceStep((amax - amin) / 14);
    let top = Math.ceil(amax / step - 1e-9) * step;
    let bot = Math.floor(amin / step + 1e-9) * step;
    if (!(top > bot)) top = bot + step;

    const l = num(s.yMin), h = num(s.yMax), sp = num(s.yStep);
    if (l != null) bot = l;
    if (h != null) top = h;
    if (!(top > bot)) top = bot + step;
    if (sp != null && sp > 0) step = sp;
    else if (l != null || h != null) step = niceStep((top - bot) / 8);
    const cnt = Math.max(1, Math.round((top - bot) / step));
    return { min: bot, max: bot + cnt * step, step: step, n: cnt };
  }

  /* ---------------- 出图 ---------------- */
  function render(w, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = +s.width || DW, H = +s.height || DH;
    const fs = +s.baseSize;
    const ax = axisOf(w, s);
    const yBot = PT + PH;
    const span = ax.max - ax.min || 1;
    const yOf = (v) => yBot - (v - ax.min) / span * PH;

    const n = w.n;
    const pitch = PW / n;
    const barW = Math.max(1, pitch * Math.max(0.05, Math.min(1, +s.barRatio || 0.578)));
    const cx = (i) => PL + pitch * (i + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + DW + ' ' + DH + '">');
    out.push('<rect x="0" y="0" width="' + DW + '" height="' + DH + '" fill="' + s.bg + '"/>');
    out.push('<g>');

    /* 网格：横向落在每个刻度上，纵向落在类目分界（n+1 条） */
    if (s.gridOn) {
      let g = '<g stroke="' + s.gridColor + '" stroke-width="' + (+s.gridW || 1) + '">';
      for (let i = 0; i <= ax.n; i++) {
        const Y = yBot - (i / ax.n) * PH;
        g += '<line x1="' + PL + '" y1="' + Y.toFixed(1) + '" x2="' + (PL + PW) + '" y2="' + Y.toFixed(1) + '"/>';
      }
      if (s.gridXOn) {
        for (let i = 0; i <= n; i++) {
          const X = PL + pitch * i;
          g += '<line x1="' + X.toFixed(1) + '" y1="' + PT + '" x2="' + X.toFixed(1) + '" y2="' + yBot + '"/>';
        }
      }
      out.push(g + '</g>');
    }

    /* 连接线：前一根柱的顶端水平接到下一根柱的起点，画在柱子下层 */
    if (s.linkOn) {
      let g = '<g stroke="' + s.linkColor + '" stroke-width="' + (+s.linkW || 1) + '"'
        + (s.linkDash ? ' stroke-dasharray="' + s.linkDash + '"' : '') + '>';
      for (let i = 0; i < n - 1; i++) {
        const y = yOf(w.steps[i].to);
        if (y < PT - 0.5 || y > yBot + 0.5) continue;
        const x1 = cx(i) + barW / 2;
        const x2 = cx(i + 1) - barW / 2;
        if (x2 <= x1) continue;
        g += '<line x1="' + x1.toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="' + x2.toFixed(1)
          + '" y2="' + y.toFixed(1) + '"/>';
      }
      out.push(g + '</g>');
    }

    /* 柱子：从 from 画到 to，上升深紫、下降亮蓝、合计中灰 */
    if (+s.barAlpha !== 1) out.push('<g opacity="' + (+s.barAlpha) + '">');
    for (let i = 0; i < n; i++) {
      const st = w.steps[i];
      const col = st.isTotal ? s.totalColor : (st.value < 0 ? s.downColor : s.upColor);
      const yA = yOf(Math.min(Math.max(st.from, ax.min), ax.max));
      const yB = yOf(Math.min(Math.max(st.to, ax.min), ax.max));
      const h = Math.abs(yA - yB);
      const stroke = s.barStrokeOn
        ? ' stroke="' + (s.barStrokeAuto ? shade(col, -0.28) : s.barStroke) + '"'
          + ' stroke-width="' + (+s.barStrokeW || 0.8) + '"'
        : '';
      if (h <= 0.2) {
        /* 数值为 0：留一条细线，免得类目凭空缺一根 */
        out.push('<line x1="' + (cx(i) - barW / 2).toFixed(2) + '" y1="' + yA.toFixed(2)
          + '" x2="' + (cx(i) + barW / 2).toFixed(2) + '" y2="' + yA.toFixed(2) + '" stroke="' + col + '"/>');
        continue;
      }
      out.push('<rect x="' + (cx(i) - barW / 2).toFixed(2) + '" y="' + Math.min(yA, yB).toFixed(2)
        + '" width="' + barW.toFixed(2) + '" height="' + h.toFixed(2) + '" fill="' + col + '"' + stroke + '/>');
    }
    if (+s.barAlpha !== 1) out.push('</g>');

    /* X 轴线：只有这一条，淡蓝灰（原卡片 Y 轴没有实线） */
    if (s.axisOn) {
      out.push('<line x1="' + PL + '" y1="' + yBot + '" x2="' + (PL + PW) + '" y2="' + yBot
        + '" stroke="' + s.axisColor + '" stroke-width="' + (+s.axisW || 1) + '"/>');
    }

    /* Y 刻度：右对齐在绘图区左侧 7px；原卡片没有刻度短线 */
    for (let i = 0; i <= ax.n; i++) {
      const v = ax.min + i * ax.step;
      const Y = yBot - (i / ax.n) * PH;
      const vv = Math.abs(v) < 1e-12 ? 0 : v;
      /* 整数刻度不带小数位（0 而不是 0.0），非整数才跟着步长走 */
      const dv = Math.abs(vv - Math.round(vv)) < 1e-9 ? 0 : decOf(ax.step);
      out.push(T(PL - 11, Y + fs * 0.34, group(vv, '', dv), {
        size: fs, fill: s.tickColor, anchor: 'end', font: s.font, weight: s.tickWeight,
      }));
    }

    /* X 类目名：柱心下方 13px */
    if (s.xLabelOn) {
      for (let i = 0; i < n; i++) {
        const nm = w.steps[i].name;
        const rot = +s.xRotate || 0;
        if (!rot) {
          out.push(T(cx(i), yBot + 14, nm, {
            size: fs, fill: s.tickColor, anchor: 'middle', font: s.font, weight: s.tickWeight,
          }));
        } else {
          out.push('<text transform="translate(' + cx(i).toFixed(1) + ',' + (yBot + 14).toFixed(1)
            + ') rotate(' + rot + ')" font-family="' + esc(fam(s.font)) + '" font-size="' + fs
            + '" fill="' + s.tickColor + '" text-anchor="end"'
            + (s.tickWeight ? ' font-weight="' + s.tickWeight + '"' : '') + '>' + esc(nm) + '</text>');
        }
      }
    }

    /* 轴标题 */
    if (s.xTitle) {
      out.push(T(PL + PW / 2, yBot + 30, s.xTitle, {
        size: +s.axisTitleSize || 10, fill: s.axisTitleColor, anchor: 'middle', font: s.font,
      }));
    }
    if (s.yTitle) {
      const cyy = PT + PH / 2;
      out.push('<text transform="translate(' + (PL - 42) + ',' + cyy.toFixed(1) + ') rotate(-90)"'
        + ' font-family="' + esc(fam(s.font)) + '" font-size="' + (+s.axisTitleSize || 10)
        + '" fill="' + s.axisTitleColor + '" text-anchor="middle">' + esc(s.yTitle) + '</text>');
    }

    /* 数值标签：柱内垂直居中；柱太矮时挪到柱外并换成深色 */
    if (s.valOn) {
      const vs = +s.valSize || 8.5;
      for (let i = 0; i < n; i++) {
        const st = w.steps[i];
        const txt = label(st.value, s.valSep, +s.valDec);
        const yA = yOf(Math.min(Math.max(st.from, ax.min), ax.max));
        const yB = yOf(Math.min(Math.max(st.to, ax.min), ax.max));
        const h = Math.abs(yA - yB);
        const mid = (yA + yB) / 2;
        if (h >= vs * 0.95) {
          out.push(T(cx(i), mid + vs * 0.35, txt, {
            size: vs, fill: s.valColor, anchor: 'middle', font: s.valFont,
          }));
        } else {
          /* 太窄放不进：正值放柱顶上方，负值放柱底下方 */
          const up = st.value >= 0;
          const y = up ? Math.min(yA, yB) - 3 : Math.max(yA, yB) + vs + 1;
          out.push(T(cx(i), y, txt, {
            size: vs, fill: s.valOutColor, anchor: 'middle', font: s.valFont,
          }));
        }
      }
    }

    /* 标题 */
    if (s.titleOn && s.title) {
      out.push(T(PL + PW / 2, PT - 16, s.title, {
        size: +s.titleSize || 16, fill: s.titleColor, anchor: 'middle', font: s.font,
        weight: s.titleBold ? '700' : '',
      }));
    }

    out.push('</g></svg>');
    return out.join('');
  }

  /* 颜色加深/提亮：k<0 变深，k>0 变浅 */
  function shade(hex, k) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
    if (!m) return hex;
    const v = parseInt(m[1], 16);
    let r = (v >> 16) & 255, g = (v >> 8) & 255, b = v & 255;
    if (k < 0) { r = Math.round(r * (1 + k)); g = Math.round(g * (1 + k)); b = Math.round(b * (1 + k)); }
    else { r = Math.round(r + (255 - r) * k); g = Math.round(g + (255 - g) * k); b = Math.round(b + (255 - b) * k); }
    return '#' + [r, g, b].map((x) => ('0' + Math.max(0, Math.min(255, x)).toString(16)).slice(-2)).join('');
  }

  function toCsv(w, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const rows = [['Step', 'Name', 'Value', 'From', 'To', 'Kind']];
    w.steps.forEach((st) => {
      rows.push([rows.length, st.name, st.value, st.from, st.to, st.isTotal ? 'total' : 'step']);
    });
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.WFALL = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    COLORS: COLORS,
    parseRows: parseRows,
    build: build,
    axisOf: axisOf,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    group: group,
    label: label,
    decOf: decOf,
    textW: textW,
    niceStep: niceStep,
    shade: shade,
  };
})(typeof window !== 'undefined' ? window : globalThis);
