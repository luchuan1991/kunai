/* 火山图核心渲染（纯函数，无 DOM 依赖）
 *
 * 设计约束：
 *  1) 输入是「已算好的差异表」——第2列 log2FC、第3列 p/q、第4列 VIP、第5列标签；
 *     本模块不重算统计量，只负责判定分组、映射坐标、排版与图例，避免与上游 OPLS-DA 打架。
 *  2) 输出是 SVG 字符串：矢量可无损导出 PNG/PDF/TIFF，也便于直接塞进 <div>。
 *  3) 同一份代码在浏览器与 node 里都能跑（node 下用来做回归测试与出图检查）。
 */
(function (root) {
  'use strict';

  const DEFAULT_PARAMS = { p: 0.05, lfc: 1, vip: 1 };

  const DEFAULT_STYLE = {
    width: 1680,
    height: 905,
    // 点
    colorDown: '#4CAF50',
    colorNs: '#9E9E9E',
    colorUp: '#E53935',
    pointAlpha: 0.85,
    // 标签
    showLabels: true,
    labelMode: 'specified',   // specified=按第5列 | top=每侧最显著的 N 个
    topN: 5,
    labelFont: 'Arial',
    labelSize: 11,
    labelColor: '#333333',
    // 背景与网格
    showBg: false,
    bgLeft: '#4C72B0',
    bgRight: '#C44E52',
    bgAlpha: 0.1,
    grid: true,
    gridColor: '#EAEEF5',
    // 标题
    title: '',
    titleFont: 'Arial',
    titleSize: 20,
    titleColor: '#1C2230',
    // 坐标轴
    xLab: 'log2FC',
    yLab: '-log10(P.value)',
    axisFont: 'Arial',
    axisSize: 16,
    axisColor: '#1C2230',
    tickSize: 13,
    xMin: null,
    xMax: null,
    yMin: null,
    yMax: null,
    // 图例
    legFont: 'Arial',
    legSize: 14,
    vipMin: null,   // 图例圆点起始 VIP；null=自动
    vipStep: null,  // 图例圆点 VIP 间隔；null=自动
  };

  const CJK = /[\u3400-\u9FFF\uF900-\uFAFF\u3000-\u303F\uFF00-\uFFEF]/;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function num(v) {
    if (typeof v === 'number') return v;
    if (v == null) return NaN;
    const s = String(v).trim().replace(/,/g, '').replace(/[−–]/g, '-');
    if (!s || s === '-' || s === 'NA' || s === 'NaN' || s === 'null') return NaN;
    return Number(s);
  }

  function family(f) {
    return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif';
  }

  function fmtTick(v) {
    const a = Math.abs(v);
    if (a === 0) return '0';
    if (a >= 1e4) return v.toExponential(0).replace('e+', 'e');
    if (a < 0.01) return v.toPrecision(1).replace('e+', 'e');
    let s = a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : v.toFixed(2);
    s = s.replace(/\.?0+$/, '');
    return s;
  }

  /* 取「好看」的刻度：步长落在 1/2/5×10^k 上，避免出现 0.37 这种刻度 */
  function niceTicks(min, max, n) {
    n = n || 5;
    if (!isFinite(min) || !isFinite(max) || min === max) {
      min = (min || 0) - 1;
      max = (max || 0) + 1;
    }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step;
    const hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) {
      ticks.push({ v: Math.abs(v) < step / 1e6 ? 0 : v, l: fmtTick(v) });
    }
    return { ticks, lo, hi, step };
  }

  function quantile(arr, q) {
    if (!arr.length) return 0;
    const a = arr.slice().sort((x, y) => x - y);
    const pos = (a.length - 1) * q;
    const lo = Math.floor(pos);
    const hi = Math.ceil(pos);
    return a[lo] + (a[hi] - a[lo]) * (pos - lo);
  }

  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x + ' ' + y + ')"' : '';
    return '<text x="' + (Math.round(x * 10) / 10) + '" y="' + (Math.round(y * 10) / 10) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + o.size + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.opacity != null ? ' fill-opacity="' + o.opacity + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }

  /* 判定分组：三条件同时满足才算显著——这也是「VIP>1」被称为经验阈值的原因，
   * 它只是 OPLS-DA 里变量投影重要性的经验界值，本身不构成统计学证据。 */
  function classify(r, pa) {
    if (!(r.p <= pa.p) || r.vip < pa.vip) return 'ns';
    if (r.lfc >= pa.lfc) return 'up';
    if (r.lfc <= -pa.lfc) return 'down';
    return 'ns';
  }

  function textW(str, size) {
    let w = 0;
    for (const ch of String(str)) w += CJK.test(ch) ? size : size * 0.56;
    return w;
  }

  function render(rows, styleIn, paramsIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const pa = Object.assign({}, DEFAULT_PARAMS, paramsIn || {});
    // 表单清空时会出现 null/''，落到这里统一回退，避免 NaN 直接进 SVG 属性
    const nv = (v) => (v === '' || v == null || !isFinite(Number(v)) ? NaN : Number(v));
    const pn = nv(pa.p);
    pa.p = isFinite(pn) && pn > 0 && pn <= 1 ? pn : DEFAULT_PARAMS.p;
    const ln = nv(pa.lfc);
    pa.lfc = isFinite(ln) && ln >= 0 ? ln : DEFAULT_PARAMS.lfc;
    const vn = nv(pa.vip);
    pa.vip = isFinite(vn) && vn >= 0 ? vn : DEFAULT_PARAMS.vip;
    ['pointAlpha', 'bgAlpha'].forEach((k) => {
      const v = Number(st[k]);
      st[k] = isFinite(v) ? Math.max(0, Math.min(1, v)) : DEFAULT_STYLE[k];
    });
    ['labelSize', 'titleSize', 'axisSize', 'tickSize', 'legSize', 'topN'].forEach((k) => {
      const v = Number(st[k]);
      st[k] = isFinite(v) && v > 0 ? v : DEFAULT_STYLE[k];
    });
    ['width', 'height'].forEach((k) => {
      const v = Number(st[k]);
      if (!isFinite(v)) st[k] = DEFAULT_STYLE[k];
    });
    const W = Math.max(360, Math.round(st.width || 1680));
    const H = Math.max(260, Math.round(st.height || 905));
    const pad = {
      l: Math.round(W * 0.062),
      r: Math.round(W * 0.135),
      t: Math.round(H * 0.085),
      b: Math.round(H * 0.105),
    };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;

    const pts = [];
    let skipped = 0;
    (rows || []).forEach((r, i) => {
      const lfc = num(r.lfc), p = num(r.p);
      let vip = num(r.vip);
      if (!isFinite(lfc) || !isFinite(p) || p <= 0) { skipped += 1; return; }
      if (!isFinite(vip)) vip = 1;
      const pt = {
        i, name: r.name == null ? '' : String(r.name), lfc, p,
        vip: vip, y: -Math.log10(Math.min(p, 1)),
        label: r.label === 1 || r.label === '1' || r.label === true,
      };
      pt.g = classify(pt, pa);
      pts.push(pt);
    });

    const stats = { n: pts.length, up: 0, down: 0, ns: 0, skipped, labeled: 0 };
    pts.forEach((p) => { stats[p.g] += 1; });

    // ---------- 坐标域 ----------
    const xs = pts.map((p) => p.lfc), ys = pts.map((p) => p.y);
    const vips = pts.map((p) => p.vip);
    const rawMin = xs.length ? Math.min.apply(null, xs) : -1;
    const rawMax = xs.length ? Math.max.apply(null, xs) : 1;
    const span = rawMax - rawMin || 1;
    const tx = niceTicks(rawMin - span * 0.04, rawMax + span * 0.04, 6);
    const ty = niceTicks(0, (ys.length ? Math.max.apply(null, ys) : 1) * 1.05, 5);
    const dx0 = st.xMin != null && st.xMin !== '' ? num(st.xMin) : tx.lo;
    const dx1 = st.xMax != null && st.xMax !== '' ? num(st.xMax) : tx.hi;
    const dy0 = st.yMin != null && st.yMin !== '' ? num(st.yMin) : 0;
    const dy1 = st.yMax != null && st.yMax !== '' ? num(st.yMax) : ty.hi;
    const xr = (dx1 - dx0) || 1, yr = (dy1 - dy0) || 1;
    const X = (v) => x0 + (v - dx0) / xr * (x1 - x0);
    const Y = (v) => y0 - (v - dy0) / yr * (y0 - y1);

    // ---------- 点半径：VIP 映射 ----------
    // 上界用 98 分位而不是最大值：单个 VIP=19 的离群点会把其余 2000 个点压成一样大
    const vLo = vips.length ? Math.min.apply(null, vips) : 0;
    const vHi = vips.length ? Math.max(quantile(vips, 0.98), vLo + 1e-6) : 1;
    const rMin = Math.max(2, Math.round(W / 420));       // 1680 → 4
    const rMax = Math.max(5, Math.round(W / 190));       // 1680 → 9
    const R = (v) => {
      const t = Math.max(0, Math.min(1, (v - vLo) / (vHi - vLo)));
      return rMin + Math.pow(t, 0.7) * (rMax - rMin);
    };

    let s = '';
    s += '<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';

    // ---------- 左右背景 ----------
    if (st.showBg) {
      const split = Math.max(x0, Math.min(x1, X(0)));
      const alpha = Math.max(0, Math.min(1, st.bgAlpha));
      s += '<rect x="' + x0 + '" y="' + y1 + '" width="' + Math.round(split - x0) + '" height="' + (y0 - y1)
        + '" fill="' + esc(st.bgLeft) + '" fill-opacity="' + alpha + '"></rect>'
        + '<rect x="' + Math.round(split) + '" y="' + y1 + '" width="' + Math.round(x1 - split) + '" height="' + (y0 - y1)
        + '" fill="' + esc(st.bgRight) + '" fill-opacity="' + alpha + '"></rect>';
    }

    // ---------- 网格与刻度 ----------
    const yTicks = ty.ticks.filter((t) => t.v >= dy0 - 1e-9 && t.v <= dy1 + 1e-9);
    const xTicks = tx.ticks.filter((t) => t.v >= dx0 - 1e-9 && t.v <= dx1 + 1e-9);
    if (st.grid) {
      yTicks.forEach((t) => {
        const y = Y(t.v);
        s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"></line>';
      });
      xTicks.forEach((t) => {
        const x = X(t.v);
        s += '<line x1="' + x + '" y1="' + y1 + '" x2="' + x + '" y2="' + y0 + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"></line>';
      });
    }

    // ---------- 阈值虚线 ----------
    const dash = ' stroke="#B9C0CC" stroke-width="1.6" stroke-dasharray="7 5"';
    [-pa.lfc, pa.lfc].forEach((v) => {
      if (v < dx0 || v > dx1) return;
      const x = X(v);
      s += '<line x1="' + x + '" y1="' + y1 + '" x2="' + x + '" y2="' + y0 + '"' + dash + '></line>';
    });
    const yCut = -Math.log10(Math.max(pa.p, 1e-300));
    if (yCut >= dy0 && yCut <= dy1) {
      const y = Y(yCut);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '"' + dash + '></line>';
    }
    s += '<rect x="' + x0 + '" y="' + y1 + '" width="' + (x1 - x0) + '" height="' + (y0 - y1)
      + '" fill="none" stroke="#9AA3B2" stroke-width="1.6"></rect>';

    // ---------- 散点：先不显著，后显著，避免显著点被灰点盖住 ----------
    const order = ['ns', 'down', 'up'];
    const colorOf = { down: st.colorDown, ns: st.colorNs, up: st.colorUp };
    order.forEach((g) => {
      pts.filter((p) => p.g === g).forEach((p) => {
        if (p.lfc < dx0 || p.lfc > dx1 || p.y < dy0 || p.y > dy1) return;
        s += '<circle cx="' + Math.round(X(p.lfc) * 10) / 10 + '" cy="' + Math.round(Y(p.y) * 10) / 10
          + '" r="' + (Math.round(R(p.vip) * 10) / 10) + '" fill="' + colorOf[g]
          + '" fill-opacity="' + (g === 'ns' ? Math.min(st.pointAlpha, 0.6) : st.pointAlpha)
          + '" stroke="none" data-i="' + p.i + '" style="cursor:pointer"><title>'
          + esc(p.name + ' | log2FC=' + p.lfc.toFixed(3) + ' | p=' + (p.p < 0.001 ? p.p.toExponential(2) : p.p.toFixed(4))
            + ' | VIP=' + p.vip.toFixed(2) + ' | ' + (g === 'up' ? '上调' : g === 'down' ? '下调' : '不显著'))
          + '</title></circle>';
      });
    });

    // ---------- 标签 ----------
    let labelList = [];
    if (st.showLabels) {
      if (st.labelMode === 'top') {
        const n = Math.max(1, Math.round(st.topN || 5));
        ['up', 'down'].forEach((g) => {
          labelList = labelList.concat(pts.filter((p) => p.g === g)
            .sort((a, b) => a.p - b.p).slice(0, n));
        });
      } else {
        labelList = pts.filter((p) => p.label);
      }
    }
    const boxes = [];
    let placed = 0;
    // 标签避让：先右后左、逐级下移；实在放不下就丢掉这个标签，
    // 一篇图里叠成一团的标签比少标两个更难解释。
    const tryPlace = (cand) => !boxes.some((b) => !(cand.x + cand.w < b.x || cand.x > b.x + b.w
      || cand.y + cand.h < b.y || cand.y > b.y + b.h)) && !(
      cand.x < x0 + 2 || cand.x + cand.w > x1 - 2 || cand.y < y1 + 2 || cand.y + cand.h > y0 - 2
    );
    labelList.forEach((p) => {
      if (!p.name) return;
      if (p.lfc < dx0 || p.lfc > dx1 || p.y < dy0 || p.y > dy1) return;
      const px = X(p.lfc), py = Y(p.y), r = R(p.vip);
      const name = p.name.length > 18 ? p.name.slice(0, 17) + '…' : p.name;
      const h = st.labelSize + 4, w = textW(name, st.labelSize) + 6;
      // 靠近右侧边界时把标签放到点左边，避免被裁掉
      const flip = px > x1 - 0.3 * (x1 - x0);
      const offs = [0, -1.15, 1.15, -2.3, 2.3, -3.45];
      let done = null;
      for (const o of offs) {
        const bx = flip ? px - r - 6 - w : px + r + 6;
        const cand = { x: bx, y: py - h * 0.55 + o * h, w, h };
        if (tryPlace(cand)) { done = cand; break; }
      }
      if (!done) return;
      boxes.push(done);
      placed += 1;
      const ax = flip ? done.x + done.w : done.x;
      const ay = done.y + h * 0.55;
      s += '<line x1="' + (flip ? px - r - 1 : px + r + 1) + '" y1="' + py + '" x2="' + ax + '" y2="' + ay
        + '" stroke="' + esc(st.labelColor) + '" stroke-width="0.7" stroke-opacity="0.45"></line>'
        + T(flip ? done.x : done.x + 2, done.y + h * 0.78, name,
          { size: st.labelSize, fill: st.labelColor, font: st.labelFont, anchor: flip ? 'start' : 'start' });
    });
    stats.labeled = labelList.length;
    stats.labeledPlaced = placed;

    // ---------- 坐标轴 ----------
    const axisC = st.axisColor;
    xTicks.forEach((t) => {
      const x = X(t.v);
      s += '<line x1="' + x + '" y1="' + y0 + '" x2="' + x + '" y2="' + (y0 + 6) + '" stroke="#9AA3B2" stroke-width="1.6"></line>'
        + T(x, y0 + 6 + st.tickSize + 3, t.l, { anchor: 'middle', size: st.tickSize, fill: '#4A5262', font: st.axisFont });
    });
    yTicks.forEach((t) => {
      const y = Y(t.v);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + (x0 - 6) + '" y2="' + y + '" stroke="#9AA3B2" stroke-width="1.6"></line>'
        + T(x0 - 10, y + st.tickSize * 0.36, t.l, { anchor: 'end', size: st.tickSize, fill: '#4A5262', font: st.axisFont });
    });
    s += T((x0 + x1) / 2, y0 + 18 + st.tickSize * 2.1, st.xLab || '', { anchor: 'middle', size: st.axisSize, fill: axisC, font: st.axisFont })
      + T(x0 - st.tickSize * 3.2, (y0 + y1) / 2, st.yLab || '', { anchor: 'middle', size: st.axisSize, fill: axisC, font: st.axisFont, rotate: -90 });

    // ---------- 标题 ----------
    if (st.title) {
      s += T(W / 2, Math.max(st.titleSize + 6, pad.t * 0.62), st.title, {
        anchor: 'middle', size: st.titleSize, weight: 600, fill: st.titleColor, font: st.titleFont,
      });
    }

    // ---------- 图例 ----------
    const lx = x1 + Math.round(W * 0.02);
    let ly = y1 + st.legSize * 1.4;
    s += T(lx, ly, 'group', { size: st.legSize, fill: '#1C2230', font: st.legFont, weight: 600 });
    ly += st.legSize * 1.25;
    [['down', 'Down', st.colorDown], ['ns', 'Not sig', st.colorNs], ['up', 'Up', st.colorUp]].forEach((g, k) => {
      const y = ly + k * st.legSize * 1.55;
      s += '<circle cx="' + (lx + st.legSize * 0.42) + '" cy="' + (y - st.legSize * 0.32) + '" r="' + (st.legSize * 0.42)
        + '" fill="' + esc(g[2]) + '"></circle>'
        + T(lx + st.legSize * 1.15, y, g[1] + '  ' + stats[g[0]], { size: st.legSize, fill: '#3A4252', font: st.legFont });
    });
    ly += st.legSize * 1.55 * 3 + st.legSize * 0.6;
    s += T(lx, ly, 'VIP', { size: st.legSize, fill: '#1C2230', font: st.legFont, weight: 600 });
    ly += st.legSize * 1.2;
    const vStart = st.vipMin != null && st.vipMin !== '' ? num(st.vipMin) : vLo;
    const vStep = st.vipStep != null && st.vipStep !== '' ? num(st.vipStep) : (vHi - vLo) / 3;
    const step = vStep > 0 ? vStep : (vHi - vLo) / 3 || 1;
    const vTicks = [];
    for (let k = 0; k < 4; k++) {
      const v = vStart + k * step;
      if (v > vHi * 1.6 && k > 0) break;
      vTicks.push(v);
    }
    const gap = st.legSize * 1.9;
    vTicks.forEach((v, k) => {
      const cy = ly + k * gap + rMax;
      s += '<circle cx="' + (lx + rMax) + '" cy="' + cy + '" r="' + (Math.round(R(v) * 10) / 10)
        + '" fill="none" stroke="#6B7484" stroke-width="1.4"></circle>'
        + T(lx + rMax * 2 + 12, cy + st.legSize * 0.34, fmtTick(v), { size: st.legSize, fill: '#4A5262', font: st.legFont });
    });

    const svg = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
      + ' width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '"'
      + ' font-family="' + esc(family(st.axisFont)) + '">' + s + '</svg>';

    return { svg, stats, domain: { x: [dx0, dx1], y: [dy0, dy1] }, vipDomain: [vLo, vHi] };
  }

  /* ---------------- 表格解析（CSV / TSV / 粘贴） ---------------- */
  const COLMAP = {
    name: ['name', '名称', '代谢物', 'metabolite', 'feature', 'id', 'gene', '蛋白', '化合物'],
    lfc: ['log2fc', 'log2(fc)', 'log2fc值', 'logfc', 'fc', '差异倍数', 'log2(foldchange)'],
    p: ['pvalue', 'p.value', 'p', 'pval', 'padj', 'fdr', 'qvalue', 'q', '检验阈值', 'p值'],
    vip: ['vip', 'vip值', 'importance'],
    label: ['label', '标签', 'tag', '显示', 'flag'],
  };

  function detectCol(headers, keys) {
    const norm = headers.map((h) => String(h).toLowerCase().replace(/[\s_\-.]/g, ''));
    for (const k of keys) {
      const kk = k.replace(/[\s_\-.]/g, '');
      const idx = norm.indexOf(kk);
      if (idx >= 0) return idx;
    }
    for (const k of keys) {
      const kk = k.replace(/[\s_\-.]/g, '');
      const idx = norm.findIndex((h) => h.indexOf(kk) >= 0);
      if (idx >= 0) return idx;
    }
    return -1;
  }

  function splitLine(line, delim) {
    const out = [];
    let cur = '', q = false;
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (q) {
        if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false;
        else cur += c;
      } else if (c === '"') q = true;
      else if (c === delim) { out.push(cur); cur = ''; }
      else cur += c;
    }
    out.push(cur);
    return out;
  }

  function parseTable(text) {
    const lines = String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim() !== '');
    if (!lines.length) return { rows: [], headers: [], mapped: null };
    const head = lines[0];
    const delim = (head.match(/\t/g) || []).length >= (head.match(/,/g) || []).length ? '\t' : ',';
    const headers = splitLine(head, delim).map((h) => h.trim());
    const ci = {
      name: detectCol(headers, COLMAP.name),
      lfc: detectCol(headers, COLMAP.lfc),
      p: detectCol(headers, COLMAP.p),
      vip: detectCol(headers, COLMAP.vip),
      label: detectCol(headers, COLMAP.label),
    };
    // 没有表头（首行第二列就是数字）时按位置取：1=名称 2=log2FC 3=p 4=VIP 5=标签
    let body = lines.slice(1);
    if (ci.lfc < 0 && !isNaN(num(splitLine(head, delim)[1]))) {
      body = lines;
      Object.assign(ci, { name: 0, lfc: 1, p: 2, vip: 3, label: 4 });
      headers.length = 0;
      ['name', 'log2FC', 'pvalue', 'VIP', 'label'].forEach((h) => headers.push(h));
    }
    const rows = body.map((line, i) => {
      const c = splitLine(line, delim);
      const pick = (k) => (ci[k] >= 0 ? (c[ci[k]] || '').trim() : '');
      return {
        name: pick('name') || 'row' + (i + 1),
        lfc: pick('lfc'),
        p: pick('p'),
        vip: pick('vip'),
        label: pick('label') === '1' ? 1 : 0,
      };
    });
    return { rows, headers, mapped: ci };
  }

  function toCsv(rows) {
    const head = 'name,log2FC,pvalue,VIP,label';
    const body = rows.map((r) => [r.name, r.lfc, r.p, r.vip, r.label === 1 || r.label === '1' ? 1 : 0]
      .map((v) => {
        const s = String(v == null ? '' : v);
        return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
      }).join(','));
    return '\ufeff' + [head].concat(body).join('\n');
  }

  /* 示例数据：固定种子，保证每次打开图形一致；数值为模拟，仅用于演示交互 */
  function demo(n) {
    let seed = 20261123;
    const rnd = () => {
      seed = (seed * 1103515245 + 12345) & 0x7fffffff;
      return seed / 0x7fffffff;
    };
    const gauss = () => {
      let u = 0, v = 0;
      while (u === 0) u = rnd();
      while (v === 0) v = rnd();
      return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    };
    const rows = [];
    const total = n || 300;
    for (let i = 1; i <= total; i++) {
      const eff = Math.abs(gauss()) * (i % 7 === 0 ? 1.6 : 0.8);
      const sgn = rnd() > 0.5 ? 1 : -1;
      const lfc = +(sgn * eff).toFixed(6);
      const noise = Math.exp(-eff * 0.9);
      const p = Math.min(0.999999, Math.max(1e-7, noise * rnd() * 0.9));
      const vip = +(Math.abs(lfc) * 0.7 + rnd() * 2.6).toFixed(6);
      const label = p <= 0.05 && Math.abs(lfc) >= 1 && vip >= 1 ? 1 : 0;
      rows.push({ name: 'M' + String(i).padStart(3, '0'), lfc, p: +p.toFixed(9), vip, label: label && i % 12 === 0 ? 1 : 0 });
    }
    return rows;
  }

  root.VC = {
    render, parseTable, toCsv, demo, classify, num, niceTicks,
    DEFAULT_STYLE, DEFAULT_PARAMS,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
