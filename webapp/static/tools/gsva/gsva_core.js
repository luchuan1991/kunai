/* GSVA 出图：双色发散条形图（按 t 值），纯 SVG 无依赖。
 *
 * 流程：表达矩阵 → 逐样本逐基因集评分（复用 ssGSEA 的秩和累积法，即 GSVA(method="ssgsea")）
 * → 两组 Welch t 检验 → 按 |t| 排序取前 N → 画条形。
 * 与 R 的 limma::gsva 默认 kernel 法不同（数值不一一对应，方向与排序高度一致），README 有说明。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 820,
    height: 620,
    topN: 20,
    upColor: '#EC2E8C',
    downColor: '#2B33D9',
    labelSize: 10.5,
    titleSize: 15,
    barH: 0.62,
    showValue: false,
    grid: true,
    xLabel: 't value',
    yLabel: 'Gene set',
    title: '',
    font: 'Arial',
    truncate: 46,
    alpha: 0.75,      // ssGSEA 秩权重
    minOverlap: 2,    // 基因集至少命中几个输入基因（只命中 1 个时 ES 就是那一个基因的名次，t 无意义）
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function cut(s, n) {
    s = String(s || '');
    let w = 0, out = '';
    for (const ch of s) {
      w += cjk(ch) ? 2 : 1;
      if (w > n * 2) return out + '…';
      out += ch;
    }
    return out;
  }
  function T(x, y, text, o) {
    o = o || {};
    /* rotate 必须绕自身锚点转（rotate(a x y)），只给角度会把文字甩到画布外 */
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(family(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }

  /* ============================ 统计 ============================ */
  function mean(a) { return a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN; }
  function sd(a) {
    if (a.length < 2) return NaN;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) * (x - m), 0) / (a.length - 1));
  }
  /* 不完全 beta（连分数），用于 t 分布尾概率 */
  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-12, FPMIN = 1e-300;
    let qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= MAXIT; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }
  function lgamma(z) {
    const g = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = z, tmp = z + 5.5;
    tmp -= (z + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += g[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / z);
  }
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }
  function tTwoSided(t, df) {
    const x = df / (df + t * t);
    return betai(df / 2, 0.5, x);
  }
  function bh(pvals) {
    const m = pvals.length;
    const order = pvals.map((p, i) => [p, i]).sort((a, b) => a[0] - b[0]);
    const q = new Array(m).fill(1);
    let prev = 1;
    for (let rank = m; rank >= 1; rank--) {
      const [p, i] = order[rank - 1];
      prev = Math.min(prev, p * m / rank);
      q[i] = prev;
    }
    return q;
  }

  /* ============================ 输入解析 ============================ */
  function parseExpr(rows) {
    if (!rows || rows.length < 2) throw new Error('表达矩阵至少要一行表头 + 一行数据');
    const head = rows[0].map((x) => String(x == null ? '' : x).trim());
    const samples = head.slice(1).filter((s) => s !== '');
    const genes = [], mat = [];
    for (let i = 1; i < rows.length; i++) {
      const c = rows[i];
      if (!c || !String(c[0] || '').trim()) continue;
      const vals = [];
      for (let j = 1; j <= samples.length; j++) {
        const v = Number(c[j]);
        vals.push(isFinite(v) ? v : 0);
      }
      genes.push(String(c[0]).trim());
      mat.push(vals);
    }
    if (!genes.length) throw new Error('没有读到基因行');
    /* X 是 sg（ssGSEA）评分模块要的字段名，mat 保留给本文件内部用 */
    return { genes, samples, mat, X: mat };
  }

  function parseGroup(rows, samples) {
    const recs = [];
    (rows || []).forEach((r) => {
      const s = String((r && r[0]) || '').trim();
      const g = String((r && r[1]) || '').trim();
      if (!s || !g) return;
      if (/^(sample|样本)$/i.test(s) || /^(group|分组|组别)$/i.test(g)) return;
      recs.push({ s, g });
    });
    const levels = [];
    recs.forEach((r) => { if (levels.indexOf(r.g) < 0) levels.push(r.g); });
    if (levels.length !== 2) {
      throw new Error('分组表里有 ' + levels.length + ' 个组，本工具只做两组比较（第一组=实验组）');
    }
    const inExpr = new Set(samples.map((x) => String(x).trim()));
    const miss = recs.filter((r) => !inExpr.has(r.s)).map((r) => r.s);
    const caseS = recs.filter((r) => r.g === levels[0] && inExpr.has(r.s)).map((r) => r.s);
    const ctrlS = recs.filter((r) => r.g === levels[1] && inExpr.has(r.s)).map((r) => r.s);
    if (caseS.length < 2 || ctrlS.length < 2) {
      throw new Error('每组至少 2 个样本（当前 ' + levels[0] + ' ' + caseS.length + ' 个、'
        + levels[1] + ' ' + ctrlS.length + ' 个）');
    }
    return { levels, caseS, ctrlS, missing: miss };
  }

  /* ============================ 主流程 ============================ */
  function analyze(expr, grp, sets, opts) {
    const P = Object.assign({}, DEFAULTS, opts || {});
    const nS = expr.samples.length;
    const idx = {};
    expr.samples.forEach((s, i) => { idx[String(s).trim()] = i; });

    /* 复用 ssGSEA 的评分（秩加权累积和），一次算完所有基因集 */
    if (typeof SG === 'undefined' || !SG.score) throw new Error('缺少 ssGSEA 评分模块（sg 未加载）');
    const scored = SG.score(expr, sets, { minOverlap: P.minOverlap, alpha: P.alpha });
    if (!scored.rows.length) {
      throw new Error('所有基因集命中都少于 ' + P.minOverlap + ' 个输入基因。'
        + '输入基因太少（如只有几十个）时请提高基因数或换更小的基因集库。');
    }

    const caseIdx = grp.caseS.map((s) => idx[s]).filter((i) => i != null);
    const ctrlIdx = grp.ctrlS.map((s) => idx[s]).filter((i) => i != null);

    const rows = scored.rows.map((r) => {
      const a = caseIdx.map((i) => r.values[i]);
      const b = ctrlIdx.map((i) => r.values[i]);
      const ma = mean(a), mb = mean(b);
      const va = sd(a) ** 2, vb = sd(b) ** 2;
      const se = Math.sqrt(va / a.length + vb / b.length);
      /* 两组内部方差都为 0 时 se=0，t 会变成 ±Inf 或 1e17；这种集合的 t 没有意义，直接记 0 */
      const ok = se > 1e-9;
      const t = ok ? (ma - mb) / se : 0;
      const df = (va / a.length + vb / b.length) ** 2
        / ((va / a.length) ** 2 / Math.max(1, a.length - 1) + (vb / b.length) ** 2 / Math.max(1, b.length - 1));
      const p = ok ? tTwoSided(Math.abs(t), Math.max(1, df)) : 1;
      return {
        name: r.name, overlap: r.overlap, t, p,
        meanCase: ma, meanCtrl: mb, diff: ma - mb,
      };
    });
    const q = bh(rows.map((r) => r.p));
    rows.forEach((r, i) => { r.q = q[i]; });
    rows.sort((x, y) => Math.abs(y.t) - Math.abs(x.t));

    return {
      rows, nGenes: expr.genes.length, nSamples: nS,
      design: grp.levels[0] + ' vs ' + grp.levels[1],
      nCase: caseIdx.length, nCtrl: ctrlIdx.length,
      nSets: scored.meta.nKept, nDropped: scored.meta.nDropped,
      missing: grp.missing, alpha: P.alpha, minOverlap: P.minOverlap,
    };
  }

  /* ============================ 出图 ============================ */
  function render(res, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const rows = (res.rows || []).slice(0, Math.max(1, st.topN));
    if (!rows.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
        + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">没有可展示的基因集</text></svg>';
    }

    const titleH = st.title ? 34 : 12;
    const labels = rows.map((r) => cut(r.name, st.truncate));
    const padL = Math.min(W * 0.52, Math.max(120, Math.max.apply(null, labels.map((l) => textW(l, st.labelSize))) + 18));
    const pad = { l: padL, r: 96, t: titleH + 18, b: 54 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;

    const tmax = Math.max(1e-6, Math.max.apply(null, rows.map((r) => Math.abs(r.t))));
    const lim = tmax * 1.08;
    const X = (v) => x0 + (v + lim) / (2 * lim) * (x1 - x0);
    const rowH = (y0 - y1) / rows.length;

    const p = [];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      p.push(T(W / 2, 22, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 网格 + 刻度（对称） */
    const step = niceStep(lim / 3);
    const ticks = [];
    for (let v = -Math.floor(lim / step) * step; v <= lim + 1e-9; v += step) ticks.push(Math.abs(v) < step / 1e6 ? 0 : v);
    if (st.grid) {
      ticks.forEach((v) => {
        if (Math.abs(v) < 1e-9) return;
        p.push('<line x1="' + r1(X(v)) + '" y1="' + y1 + '" x2="' + r1(X(v)) + '" y2="' + y0
          + '" stroke="#EDF0F6" stroke-width="1"></line>');
      });
    }

    rows.forEach((r, i) => {
      const yc = y1 + rowH * (i + 0.5);
      const h = rowH * st.barH;
      const up = r.t >= 0;
      const xFrom = X(0), xTo = X(r.t);
      const color = up ? st.upColor : st.downColor;
      p.push('<rect x="' + r1(Math.min(xFrom, xTo)) + '" y="' + r1(yc - h / 2) + '" width="'
        + Math.max(1, Math.abs(xTo - xFrom)).toFixed(1) + '" height="' + r1(h) + '" fill="' + color + '">'
        + '<title>' + esc(r.name + '：t=' + r.t.toFixed(2) + '，命中 ' + r.overlap
          + ' 个基因，p=' + r.p.toExponential(2)) + '</title></rect>');
      p.push(T(x0 - 8, yc + st.labelSize * 0.34, labels[i],
        { size: st.labelSize, anchor: 'end', fill: '#3A4252', font: st.font }));
      if (st.showValue) {
        p.push(T(xTo + (up ? 5 : -5), yc + st.labelSize * 0.34, r.t.toFixed(2),
          { size: st.labelSize - 1, anchor: up ? 'start' : 'end', fill: '#6B7484', font: st.font }));
      }
    });

    /* 坐标轴 */
    p.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#9AA3B2" stroke-width="1.3"></line>');
    p.push('<line x1="' + r1(X(0)) + '" y1="' + y1 + '" x2="' + r1(X(0)) + '" y2="' + y0 + '" stroke="#6B7484" stroke-width="1"></line>');
    ticks.forEach((v) => {
      p.push('<line x1="' + r1(X(v)) + '" y1="' + y0 + '" x2="' + r1(X(v)) + '" y2="' + (y0 + 4) + '" stroke="#9AA3B2"></line>');
      p.push(T(X(v), y0 + 16, String(+v.toFixed(2)), { size: st.labelSize, anchor: 'middle', fill: '#4A5262', font: st.font }));
    });
    p.push(T((x0 + x1) / 2, H - 14, st.xLabel, { size: st.labelSize + 1.5, anchor: 'middle', fill: '#26303F', font: st.font }));
    p.push(T(15, (y1 + y0) / 2, st.yLabel, {
      size: st.labelSize + 1.5, anchor: 'middle', fill: '#26303F', font: st.font, rotate: -90,
    }));

    /* 图例：UP / DOWN */
    const lx = W - 78, ly = y1 + 24;
    p.push('<rect x="' + lx + '" y="' + (ly - 9) + '" width="11" height="11" fill="' + st.upColor + '"></rect>');
    p.push(T(lx + 16, ly, 'Up', { size: st.labelSize + 1, fill: '#3A4252', font: st.font }));
    p.push('<rect x="' + lx + '" y="' + (ly + 12) + '" width="11" height="11" fill="' + st.downColor + '"></rect>');
    p.push(T(lx + 16, ly + 21, 'Down', { size: st.labelSize + 1, fill: '#3A4252', font: st.font }));

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(family(st.font)) + '">' + p.join('') + '</svg>';
  }

  function niceStep(raw) {
    const mag = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1e-9))));
    const k = raw / mag;
    return (k >= 5 ? 5 : k >= 2 ? 2 : 1) * mag;
  }

  function tableCsv(res) {
    const head = ['gene_set', 't_value', 'pvalue', 'qvalue', 'mean_case', 'mean_ctrl', 'diff', 'overlap'];
    const body = (res.rows || []).map((r) => [r.name, r.t.toFixed(4), r.p.toExponential(3), r.q.toExponential(3),
      r.meanCase.toFixed(4), r.meanCtrl.toFixed(4), r.diff.toFixed(4), r.overlap].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.GSVA = { analyze, render, parseExpr, parseGroup, tableCsv, DEFAULTS };
})(typeof window !== 'undefined' ? window : globalThis);
