/* 事后检验：宽/长数据 → 全局检验（ANOVA / Kruskal-Wallis）+ 所有组别两两比较
 * 三种图形：柱状图（bar）/ 箱线图（box，散点为异常值）/ 小提琴图（violin）
 * p 值复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 */
(function (root) {
  'use strict';

  const METHODS = [
    { id: 'kruskal', name: 'Kruskal_Wallis', note: '全局用 Kruskal-Wallis H 检验（秩和、卡方近似），两两比较用 Mann-Whitney U 秩和检验；适用于非正态或等级数据。' },
    { id: 'anova', name: 'ANOVA', note: '全局用单因素方差分析 F 检验，两两比较用合并方差 t 检验；要求近似正态、方差齐性。' },
  ];
  const KINDS = [
    { id: 'all', name: '三联图' }, { id: 'bar', name: '柱状图' },
    { id: 'box', name: '箱式图' }, { id: 'violin', name: '小提琴图' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#F2749C', '#8E24C7', '#E040FB', '#1E4FE0', '#26A69A', '#EF6C00'],
    kind: 'all', width: 760, height: 700,
    showBrackets: true, bracketSize: 6.5, bracketStep: 0.045,
    showP: true, pSize: 8, barWidth: 0.62, showPoints: true, pointSize: 2.4,
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: '', yTitle: '', labelSize: 9, axisColor: '#888888',
    showLegend: false,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function mean(a) { return a.reduce((s, x) => s + x, 0) / (a.length || 1); }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
  }
  function quantile(a, q) {
    if (!a.length) return NaN;
    const s = a.slice().sort((x, y) => x - y);
    const pos = (s.length - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
    return lo === hi ? s[lo] : s[lo] + (s[hi] - s[lo]) * (pos - lo);
  }
  function stars(p) {
    if (!isFinite(p)) return 'ns';
    if (p < 0.001) return '****';
    if (p < 0.005) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }
  function rankAvg(a) {
    const idx = a.map((v, i) => i).sort((x, y) => a[x] - a[y]);
    const r = new Array(a.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && a[idx[j + 1]] === a[idx[i]]) j++;
      for (let k = i; k <= j; k++) r[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    return r;
  }
  function tTest(a, b) {
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return { stat: NaN, p: NaN };
    const s2 = ((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2);
    const se = Math.sqrt(s2 * (1 / n1 + 1 / n2));
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = (mean(a) - mean(b)) / se, df = n1 + n2 - 2;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
    return { stat: t, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
  }
  function mannWhitney(a, b) {
    const n1 = a.length, n2 = b.length;
    if (!n1 || !n2) return { stat: NaN, p: NaN };
    const all = a.concat(b), r = rankAvg(all);
    let R1 = 0;
    for (let i = 0; i < n1; i++) R1 += r[i];
    const U = R1 - n1 * (n1 + 1) / 2;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
    const N = n1 + n2;
    const varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') {
      return { stat: U, p: NaN };
    }
    const zRaw = (U - n1 * n2 / 2) / Math.sqrt(varU);
    const cc = Math.max(0, Math.abs(zRaw) - 0.5 / Math.sqrt(varU));
    return { stat: U, p: Math.min(1, 2 * CH.normSF(cc)) };
  }
  function pairTest(a, b, method) {
    return method === 'anova' ? tTest(a, b) : mannWhitney(a, b);
  }
  /* 正则化上不完全 gamma Q(a,x)（Numerical Recipes：级数 + 连分式） */
  function gammq(a, x) {
    if (x < 0 || a <= 0) return NaN;
    if (x === 0) return 1;
    const gln = Math.logGamma ? Math.logGamma(a) : lgamma(a);
    if (x < a + 1) {
      let ap = a, sum = 1 / a, del = sum;
      for (let n = 1; n < 300; n++) {
        ap++; del *= x / ap; sum += del;
        if (Math.abs(del) < Math.abs(sum) * 1e-12) break;
      }
      return Math.max(0, Math.min(1, 1 - sum * Math.exp(-x + a * Math.log(x) - gln)));
    }
    let b = x + 1 - a, c = 1e300, d = 1 / b, h = d;
    for (let i = 1; i < 300; i++) {
      const an = -i * (i - a);
      b += 2;
      d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
      c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < 1e-12) break;
    }
    return Math.max(0, Math.min(1, Math.exp(-x + a * Math.log(x) - gln) * h));
  }
  function lgamma(x) {
    /* Lanczos 近似 */
    const g = [676.5203681218851, -1259.1392167224028, 771.32342877765313,
      -176.61502916214059, 12.507343278686905, -0.13857109526572012,
      9.9843695780195716e-6, 1.5056327351493116e-7];
    if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x);
    x -= 1;
    let a = 0.9999999999998099;
    const t = x + 7.5;
    for (let i = 0; i < g.length; i++) a += g[i] / (x + i + 1);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
  }
  function chi2SF(x, k) { return gammq(k / 2, x / 2); }

  /* 宽数据：首行组名、其后每行观测；长数据：Group + Experssions 两列 */
  function parse(rows, kind) {
    if (!rows || rows.length < 3) throw new Error('至少表头 + 2 行数据');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    let names, values;
    if (kind === 'long') {
      const gi = head.findIndex((h) => h.toLowerCase() === 'group');
      /* 兼容卡片里的拼写 Experssions 与标准 Expression */
      const vi = head.findIndex((h) => /^exp/i.test(h));
      if (gi < 0 || vi < 0) throw new Error('长数据需有 Group 与 Experssions 两列');
      const map = {};
      for (let i = 1; i < rows.length; i++) {
        const r = rows[i] || [], g = String(r[gi] == null ? '' : r[gi]).trim();
        const v = num(r[vi]);
        if (!g || !isFinite(v)) continue;
        (map[g] = map[g] || []).push(v);
      }
      names = Object.keys(map);
      values = names.map((g) => map[g]);
    } else {
      names = head.filter(Boolean);
      values = names.map(() => []);
      for (let i = 1; i < rows.length; i++) {
        const r = rows[i] || [];
        names.forEach((_, j) => { const v = num(r[j]); if (isFinite(v)) values[j].push(v); });
      }
    }
    const keep = names.map((_, i) => values[i].length >= 2);
    names = names.filter((_, i) => keep[i]);
    values = values.filter((_, i) => keep[i]);
    if (names.length < 2) throw new Error('至少要有 2 个有效分组（每组 ≥2 个非空值）');
    return { names, values };
  }

  function compute(rows, method, kind) {
    method = method === 'anova' ? 'anova' : 'kruskal';
    kind = kind === 'long' ? 'long' : 'wide';
    const { names, values } = parse(rows, kind);

    /* 全局检验 */
    let globalStat = NaN, globalP = NaN, globalName;
    if (method === 'anova') {
      globalName = 'anova';
      const all = values.flat(), gm = mean(all);
      const ssb = values.reduce((s, a) => s + a.length * (mean(a) - gm) ** 2, 0);
      const ssw = values.reduce((s, a) => s + a.reduce((t, v) => t + (v - mean(a)) ** 2, 0), 0);
      const dfB = values.length - 1, dfW = all.length - values.length;
      if (dfW > 0 && ssw > 0) {
        globalStat = (ssb / dfB) / (ssw / dfW);
        if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') globalP = NaN;
        else globalP = CH.ibeta(dfW / 2, dfB / 2, dfW / (dfW + dfB * globalStat));
      }
    } else {
      globalName = 'kruskal';
      const all = values.flat(), r = rankAvg(all);
      let offset = 0, H = 0;
      const counts = {};
      all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
      let tie = 0;
      Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
      values.forEach((a) => {
        let R = 0;
        for (let i = 0; i < a.length; i++) R += r[offset + i];
        H += R * R / a.length;
        offset += a.length;
      });
      const N = all.length;
      globalStat = 12 / (N * (N + 1)) * H - 3 * (N + 1);
      globalStat /= (1 - tie / (N ** 3 - N));
      globalP = chi2SF(globalStat, values.length - 1);
    }

    /* 两两检验 */
    const tests = [];
    for (let i = 0; i < names.length; i++) {
      for (let j = i + 1; j < names.length; j++) {
        const t = pairTest(values[i], values[j], method);
        tests.push({ i, j, g1: names[i], g2: names[j], stat: t.stat, p: t.p, star: stars(t.p) });
      }
    }
    let gmax = -Infinity, gmin = Infinity;
    values.forEach((a) => { gmax = Math.max(gmax, Math.max.apply(null, a)); gmin = Math.min(gmin, Math.min.apply(null, a)); });
    return { names, values, method, kind, tests, globalStat, globalP, globalName,
      nObs: values.reduce((s, a) => s + a.length, 0),
      max: isFinite(gmax) ? gmax : 1, min: isFinite(gmin) ? gmin : 0,
      span: (isFinite(gmax) && isFinite(gmin)) ? (gmax - gmin || 1) : 1 };
  }

  /* 高斯核密度（Silverman 带宽），返回 [v, density] 采样点 */
  function kde(a, vmin, vmax, n) {
    if (a.length < 2) return [];
    const s = sd(a) || 1;
    const h = 0.9 * s * Math.pow(a.length, -0.2);
    if (!(h > 0)) return [];
    const out = [];
    for (let k = 0; k <= n; k++) {
      const v = vmin + (vmax - vmin) * k / n;
      let sum = 0;
      for (let i = 0; i < a.length; i++) {
        const z = (v - a[i]) / h;
        sum += Math.exp(-0.5 * z * z);
      }
      out.push([v, sum / (a.length * h * Math.sqrt(2 * Math.PI))]);
    }
    return out;
  }

  function renderPanel(data, st, W, H, style) {
    const groups = data.names;
    const ml = 52, mr = 16, mt = style.showP ? 30 : 16, mb = 34;
    const plotW = Math.max(120, W - ml - mr), plotH = Math.max(120, H - mt - mb);
    const yMax = data.max + data.span * 0.55, yMin = 0;
    const mapY = (v) => mt + plotH - (v - yMin) / (yMax - yMin) * plotH;
    const slot = plotW / groups.length;
    const xOf = (i) => ml + slot * (i + 0.5);
    const bw = slot * Number(st.barWidth);
    const p = [];
    const kind = st.kind || style.kind || 'bar';
    const title = kind === 'bar' ? 'Bar plot' : kind === 'box' ? 'Box plot' : 'Violin plot';
    p.push('<text x="' + r2(W / 2) + '" y="' + r2(mt - 12) + '" font-size="' + (st.fontSize + 2)
      + '" font-weight="600" fill="#222222" text-anchor="middle">' + title + '</text>');
    if (st.showP) {
      const pv = isFinite(data.globalP) ? (data.globalP < 1e-4 ? data.globalP.toExponential(2) : data.globalP.toFixed(4)) : 'NA';
      p.push('<text x="' + ml + '" y="' + r2(mt - 12) + '" font-size="' + st.pSize
        + '" fill="#333333">' + esc(data.globalName) + ' p=' + esc(pv) + '</text>');
    }
    /* y 网格与刻度 */
    const stepY = Math.pow(10, Math.floor(Math.log10(yMax))) / 2;
    for (let v = 0; v <= yMax + 1e-9; v += stepY) {
      const y = r2(mapY(v));
      p.push('<line x1="' + ml + '" y1="' + y + '" x2="' + r2(ml + plotW)
        + '" y2="' + y + '" stroke="#F0F0F0" stroke-width="0.8"/>');
      p.push('<text x="' + (ml - 6) + '" y="' + r2(y + st.fontSize * 0.35) + '" font-size="'
        + st.fontSize + '" fill="#333333" text-anchor="end">' + esc(String(Number(v.toFixed(3)))) + '</text>');
    }
    p.push('<line x1="' + ml + '" y1="' + r2(mapY(0)) + '" x2="' + r2(ml + plotW) + '" y2="'
      + r2(mapY(0)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    p.push('<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + r2(mapY(0))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');

    groups.forEach((g, i) => {
      const a = data.values[i], cx = xOf(i), fill = st.colors[i % st.colors.length];
      if (kind === 'bar') {
        const m = mean(a), s = sd(a);
        const y1 = mapY(m), y2 = mapY(m + s);
        p.push('<rect x="' + r2(cx - bw / 2) + '" y="' + r2(y1) + '" width="' + r2(bw)
          + '" height="' + r2(mapY(0) - y1) + '" fill="' + esc(fill)
          + '" stroke="#333333" stroke-width="0.6"/>');
        p.push('<line x1="' + r2(cx) + '" y1="' + r2(y2) + '" x2="' + r2(cx) + '" y2="' + r2(y1)
          + '" stroke="#333333" stroke-width="0.8"/>');
        p.push('<line x1="' + r2(cx - 4) + '" y1="' + r2(y2) + '" x2="' + r2(cx + 4)
          + '" y2="' + r2(y2) + '" stroke="#333333" stroke-width="0.8"/>');
      } else if (kind === 'box') {
        const q1 = quantile(a, 0.25), q3 = quantile(a, 0.75), med = quantile(a, 0.5);
        const iqr = q3 - q1;
        const inl = a.filter((v) => v >= q1 - 1.5 * iqr && v <= q3 + 1.5 * iqr);
        const lo = Math.min.apply(null, inl), hi = Math.max.apply(null, inl);
        const w = bw * 0.86;
        p.push('<line x1="' + r2(cx) + '" y1="' + r2(mapY(hi)) + '" x2="' + r2(cx) + '" y2="'
          + r2(mapY(lo)) + '" stroke="#333333" stroke-width="1"/>');
        [lo, hi].forEach((v) => p.push('<line x1="' + r2(cx - w * 0.35) + '" y1="' + r2(mapY(v))
          + '" x2="' + r2(cx + w * 0.35) + '" y2="' + r2(mapY(v)) + '" stroke="#333333" stroke-width="1"/>'));
        p.push('<rect x="' + r2(cx - w / 2) + '" y="' + r2(mapY(q3)) + '" width="' + r2(w)
          + '" height="' + r2(mapY(q1) - mapY(q3)) + '" fill="' + esc(fill)
          + '" stroke="#333333" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - w / 2) + '" y1="' + r2(mapY(med)) + '" x2="' + r2(cx + w / 2)
          + '" y2="' + r2(mapY(med)) + '" stroke="#222222" stroke-width="1.3"/>');
        /* 散点只画异常值 */
        if (st.showPoints) {
          a.filter((v) => v < q1 - 1.5 * iqr || v > q3 + 1.5 * iqr).forEach((v) => {
            p.push('<circle cx="' + r2(cx) + '" cy="' + r2(mapY(v)) + '" r="' + st.pointSize
              + '" fill="#333333"/>');
          });
        }
      } else {
        const pts = kde(a, Math.min.apply(null, a), Math.max.apply(null, a), 60);
        if (pts.length) {
          const dmax = Math.max.apply(null, pts.map((q) => q[1])) || 1;
          const halfW = bw * 0.5;
          let left = '', right = '';
          pts.forEach((q) => {
            const xw = q[1] / dmax * halfW;
            left += (left ? ' L' : 'M') + r2(cx - xw) + ' ' + r2(mapY(q[0]));
            right = 'L' + r2(cx + xw) + ' ' + r2(mapY(q[0])) + ' ' + right;
          });
          p.push('<path d="' + left + ' ' + right + ' Z" fill="' + esc(fill)
            + '" fill-opacity="0.9" stroke="#333333" stroke-width="0.8"/>');
          const med = quantile(a, 0.5);
          p.push('<line x1="' + r2(cx - halfW * 0.3) + '" y1="' + r2(mapY(med)) + '" x2="'
            + r2(cx + halfW * 0.3) + '" y2="' + r2(mapY(med)) + '" stroke="#222222" stroke-width="1.4"/>');
        }
      }
      p.push('<text x="' + r2(cx) + '" y="' + r2(mt + plotH + st.labelSize + 8) + '" font-size="'
        + st.labelSize + '" fill="#222222" text-anchor="middle">' + esc(g) + '</text>');
    });

    /* 显著性括号 */
    if (st.showBrackets) {
      const pairs = data.tests.filter((t) => isFinite(t.p) && t.p < 0.05)
        .sort((a, b) => (b.j - b.i) - (a.j - a.i));
      const levels = {}, step = data.span * Number(st.bracketStep);
      const base = data.max + data.span * 0.06;
      pairs.forEach((t) => {
        let lv = 0;
        while (Object.keys(levels).some((k) => {
          const q = levels[k], ij = k.split('-').map(Number);
          return q === lv && !(t.j < ij[0] || t.i > ij[1]);
        })) lv++;
        levels[t.i + '-' + t.j] = lv;
        const h = base + lv * step, y = r2(mapY(h));
        const x1 = xOf(t.i), x2 = xOf(t.j), tick = 3;
        p.push('<path d="M' + r2(x1) + ' ' + r2(y + tick) + ' L' + r2(x1) + ' ' + y
          + ' L' + r2(x2) + ' ' + y + ' L' + r2(x2) + ' ' + r2(y + tick)
          + '" fill="none" stroke="#555555" stroke-width="0.7"/>');
        p.push('<text x="' + r2((x1 + x2) / 2) + '" y="' + r2(y - 1) + '" font-size="'
          + st.bracketSize + '" fill="#222222" text-anchor="middle">' + esc(t.star) + '</text>');
      });
    }
    return p.join('');
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.names.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    }
    const W = Math.max(500, Number(st.width) || 780);
    const H = Math.max(400, Number(st.height) || 620);
    const panelStyle = Object.assign({}, st, { font: st.font, fontSize: st.fontSize,
      colors: st.colors, showP: st.showP, kind: st.kind });
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    const titleH = st.title ? Number(st.titleSize) + 8 : 0;
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(Number(st.titleSize) + 2)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    const availH = H - titleH - 12;
    const kind = st.kind || 'bar';
    let panels;
    if (kind === 'box' || kind === 'violin') {
      /* 单图模式：一张图占满 */
      panels = [[6, titleH + 6, W - 12, availH, kind]];
    } else if (kind === 'all') {
      /* 三联：左上柱、右上箱、左下小提琴居中 */
      const gap = 6;
      const pw = (W - 3 * gap) / 2;
      const ph = (availH - 2 * gap) / 2;
      panels = [
        [gap, titleH + gap, pw, ph, 'bar'],
        [2 * gap + pw, titleH + gap, pw, ph, 'box'],
        [gap + pw / 2 + gap / 2, titleH + 2 * gap + ph, pw, ph, 'violin'],
      ];
    } else {
      /* 默认 bar：单图占满 */
      panels = [[6, titleH + 6, W - 12, availH, 'bar']];
    }
    panels.forEach((q) => {
      const local = Object.assign({}, panelStyle, { kind: q[4] });
      p.push('<g transform="translate(' + r2(q[0]) + ',' + r2(q[1]) + ')">'
        + renderPanel(data, local, q[2], q[3], st) + '</g>');
    });
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['group1,group2,method,statistic,p,significance'];
    data.tests.forEach((t) => lines.push([t.g1, t.g2, data.method,
      isFinite(t.stat) ? t.stat.toFixed(6) : '', isFinite(t.p) ? t.p.toExponential(6) : '',
      t.star].join(',')));
    return lines.join('\n');
  }

  root.POSTHOC = { METHODS, KINDS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
