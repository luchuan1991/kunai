/* abcd 字母标识差异箱线图：宽数据（首行分组、每行一个物质）→ 多组比较 + 紧凑字母箱线图
 *
 * 算法：ANOVA+Fishers_LSD / ANOVA+Tukeys_HSD / ANOVA+Duncan / ANOVA+scheffe /
 *      Welchs ANOVA+Games_Howel / Kruskal-Wallis+Dunn
 * 校正：holm / bonferroni / hochberg / BH / BY / none
 * 依赖 corrheat_core.js 的 CH.ibeta / CH.normSF。
 */
(function (root) {
  'use strict';

  const COMBOS = [
    { id: 'ANOVA+Fishers_LSD', name: 'ANOVA+Fishers LSD' },
    { id: 'ANOVA+Tukeys_HSD', name: 'ANOVA+Tukeys HSD' },
    { id: 'ANOVA+Duncan', name: 'ANOVA+Duncan' },
    { id: 'ANOVA+scheffe', name: 'ANOVA+scheffe' },
    { id: 'Welch+Games_Howel', name: "Welch's ANOVA+Games Howell" },
    { id: 'KW+Dunn', name: 'Kruskal-Wallis+Dunn' },
  ];
  const CORRECTIONS = [
    { id: 'holm', name: 'holm' }, { id: 'bonferroni', name: 'bonferroni' },
    { id: 'hochberg', name: 'hochberg' }, { id: 'BH', name: 'BH' },
    { id: 'BY', name: 'BY' }, { id: 'none', name: 'none' },
  ];

  const DFS = [2, 4, 6, 8, 10, 12, 16, 20, 30, 40, 60, 120, 10000];
  const Q05 = {
    2: [6.085,3.926,3.460,3.261,3.151,3.081,2.998,2.950,2.888,2.858,2.829,2.800,2.772],
    3: [8.331,5.040,4.339,4.041,3.877,3.773,3.649,3.578,3.486,3.442,3.399,3.356,3.315],
    4: [9.798,5.757,4.896,4.529,4.327,4.199,4.046,3.958,3.845,3.791,3.737,3.685,3.634],
    5: [10.881,6.287,5.305,4.886,4.654,4.508,4.333,4.232,4.102,4.039,3.977,3.917,3.858],
    6: [11.734,6.706,5.628,5.167,4.912,4.750,4.557,4.445,4.301,4.232,4.163,4.096,4.031],
    7: [12.435,7.053,5.895,5.399,5.124,4.950,4.741,4.620,4.464,4.388,4.314,4.241,4.170],
    8: [13.027,7.347,6.122,5.596,5.304,5.119,4.896,4.768,4.601,4.521,4.441,4.363,4.287],
  };
  const Q01 = {
    2: [14.036,6.511,5.243,4.745,4.482,4.320,4.131,4.024,3.889,3.825,3.762,3.702,3.643],
    3: [19.019,8.120,6.331,5.635,5.270,5.046,4.786,4.639,4.455,4.367,4.282,4.200,4.121],
    4: [22.294,9.173,7.033,6.204,5.769,5.502,5.192,5.018,4.799,4.695,4.594,4.497,4.404],
    5: [24.717,9.958,7.556,6.625,6.136,5.836,5.489,5.293,5.048,4.931,4.818,4.709,4.604],
    6: [26.629,10.583,7.972,6.959,6.428,6.101,5.722,5.510,5.242,5.114,4.991,4.872,4.758],
    7: [28.201,11.101,8.318,7.237,6.669,6.320,5.915,5.688,5.401,5.265,5.133,5.005,4.884],
    8: [29.530,11.542,8.612,7.474,6.875,6.507,6.079,5.839,5.536,5.392,5.253,5.118,4.989],
  };

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 10,
    colors: ['#4A86C8', '#59AD59', '#E6A0A0', '#F07B7B', '#F5D6A8', '#A8D98F', '#AFCBE8'],
    width: 760, height: 560,
    boxW: 0.55, pointSize: 2.0, jitter: 0.075,
    title: '', titleSize: 13, titleColor: '#1c2230',
    yTitle: 'Number of OTUs', labelSize: 10,
    letterSize: 12, axisColor: '#333333',
    showLegend: false, legendSize: 9,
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
  function variance(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1);
  }
  function quantile(a, p) {
    const b = a.slice().sort((x, y) => x - y);
    const h = (b.length - 1) * p, lo = Math.floor(h), hi = Math.ceil(h);
    return b[lo] + (b[hi] - b[lo]) * (h - lo);
  }
  function qcrit(k, df) {
    const row = Q05[k] || Q05[8];
    const d = Math.max(2, Math.min(10000, df));
    for (let i = 0; i < DFS.length - 1; i++) {
      if (d >= DFS[i] && d <= DFS[i + 1]) {
        const t = (d - DFS[i]) / (DFS[i + 1] - DFS[i]);
        return row[i] + (row[i + 1] - row[i]) * t;
      }
    }
    return row[row.length - 1];
  }
  function normInv(p) {
    const a = [-39.6968302866538,220.946098424521,-275.928510446969,138.357751867269,-30.6647980661472,2.50662827745924];
    const b = [-54.4760987982241,161.585836858041,-155.698979859887,66.8013118877197,-13.2806815528857];
    const c = [-0.00778489400243029,-0.322396458041136,-2.40075827716184,-2.54973253934373,4.37466414146497,2.93816398269878];
    const d = [0.00778469570904146,0.32246712907004,2.445134137143,3.75440866190742];
    if (p < 0.02425) {
      const q = Math.sqrt(-2 * Math.log(p));
      return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1);
    }
    if (p > 0.97575) return -normInv(1 - p);
    const q = p - 0.5, r = q*q;
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q /
      (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1);
  }
  function mannWhitneyP(a, b) {
    /* 正态近似 + ties 校正（Dunn） */
    const all = a.concat(b);
    const idx = all.map((v, i) => i).sort((i, j) => all[i] - all[j]);
    const r = new Array(all.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && all[idx[j + 1]] === all[idx[i]]) j++;
      for (let k = i; k <= j; k++) r[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    let R1 = 0;
    for (let k = 0; k < a.length; k++) R1 += r[k];
    const U = R1 - a.length * (a.length + 1) / 2;
    const n1 = a.length, n2 = b.length, N = n1 + n2;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
    const varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') return 1;
    const z = Math.abs(U - n1 * n2 / 2) - 0.5;
    return Math.min(1, 2 * CH.normSF(Math.max(0, z) / Math.sqrt(varU)));
  }
  function fSF(f, df1, df2) {
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return 1;
    return CH.ibeta(df2 / 2, df1 / 2, df2 / (df2 + df1 * f));
  }
  function tSF(t, df) {
    return typeof CH !== 'undefined' && typeof CH.ibeta === 'function'
      ? CH.ibeta(df / 2, 0.5, df / (df + t * t)) : 1;
  }
  function adjust(pvals, method) {
    const m = pvals.length;
    if (method === 'none') return pvals.slice();
    const order = pvals.map((p, i) => i).sort((a, b) => pvals[a] - pvals[b]);
    const out = new Array(m);
    if (method === 'bonferroni') return pvals.map((p) => Math.min(1, p * m));
    if (method === 'holm') {
      let run = 0;
      order.forEach((idx, k) => {
        run = Math.max(run, Math.min(1, pvals[idx] * (m - k)));
        out[idx] = run;
      });
      return out;
    }
    if (method === 'hochberg') {
      let run = 1;
      for (let k = m - 1; k >= 0; k--) {
        const idx = order[k];
        run = Math.min(run, Math.min(1, pvals[idx] * (k + 1)));
        out[idx] = run;
      }
      return out;
    }
    /* BH / BY */
    const c = method === 'BY' ? harmonic(m) : 1;
    let run = 1;
    for (let k = m - 1; k >= 0; k--) {
      const idx = order[k];
      run = Math.min(run, Math.min(1, pvals[idx] * m * c / (k + 1)));
      out[idx] = run;
    }
    return out;
  }
  function harmonic(m) {
    let s = 0;
    for (let i = 1; i <= m; i++) s += 1 / i;
    return s;
  }

  function compactLetters(means, sig) {
    const k = means.length;
    const adj = {};
    for (let i = 0; i < k; i++) {
      adj[i] = [];
      for (let j = 0; j < k; j++) if (i !== j && !sig[i][j]) adj[i].push(j);
    }
    const cliques = [];
    function bk(R, Pset, Xset) {
      if (!Pset.length && !Xset.length) { cliques.push(R.slice()); return; }
      for (const v of Pset.slice()) {
        bk(R.concat([v]), Pset.filter((u) => adj[v].includes(u)), Xset.filter((u) => adj[v].includes(u)));
        Pset.splice(Pset.indexOf(v), 1); Xset.push(v);
      }
    }
    bk([], Array.from({ length: k }, (_, i) => i), []);
    const maximal = cliques.filter((c) => !cliques.some((d) => c !== d &&
      c.every((x) => d.includes(x)) && d.length > c.length));
    const seen = [];
    maximal.forEach((c) => { const key = c.slice().sort((a, b) => a - b).join(','); if (!seen.some((x) => x.key === key)) seen.push({ key, c }); });
    seen.sort((a, b) => Math.max(...b.c.map((i) => means[i])) - Math.max(...a.c.map((i) => means[i])));
    const letters = new Array(k).fill('');
    seen.forEach((u, li) => { const ch = String.fromCharCode(97 + li); u.c.forEach((i) => { letters[i] += ch; }); });
    return letters.map((s) => s.split('').sort().join(''));
  }

  function compute(rows, combo, correction) {
    combo = COMBOS.some((c) => c.id === combo) ? combo : 'ANOVA+Fishers_LSD';
    correction = CORRECTIONS.some((c) => c.id === correction) ? correction : 'none';
    if (!rows || rows.length < 4) throw new Error('至少表头 + 3 行数据');
    const names = (rows[0] || []).map((x) => String(x == null ? '' : x).trim()).filter(Boolean);
    if (names.length < 3) throw new Error('分组（列）至少 3 个');
    const cols = names.map(() => []);
    for (let i = 1; i < rows.length; i++) {
      names.forEach((_, j) => { const v = num((rows[i] || [])[j]); if (isFinite(v)) cols[j].push(v); });
    }
    if (cols.some((c) => c.length < 2)) throw new Error('每组至少要有 2 个非空值');
    const k = names.length;
    const means = cols.map(mean);
    const grand = mean(cols.reduce((a, c) => a.concat(c), []));
    const ssb = cols.reduce((s, c) => s + c.length * (mean(c) - grand) ** 2, 0);
    const sst = cols.reduce((s, c) => s + c.reduce((a, v) => a + (v - grand) ** 2, 0), 0);
    const N = cols.reduce((s, c) => s + c.length, 0);
    const dfe = N - k;
    const mse = (sst - ssb) / dfe;
    const order = means.map((m, i) => i).sort((a, b) => means[b] - means[a]);
    const rank = new Array(k);
    order.forEach((idx, r) => { rank[idx] = r; });

    const pairs = [];
    const praw = [];
    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        const a = cols[i], b = cols[j], na = a.length, nb = b.length;
        const diff = Math.abs(means[i] - means[j]);
        let p = 1;
        if (combo === 'ANOVA+Fishers_LSD') {
          const se2 = mse * (1 / na + 1 / nb);
          p = se2 > 0 ? tSF(diff / Math.sqrt(se2), dfe) : 1;
        } else if (combo === 'ANOVA+Tukeys_HSD') {
          p = mse > 0 ? (qcrit(k, dfe) < diff / Math.sqrt(mse / 2 * (1 / na + 1 / nb)) ? 0.01 : 0.5) : 1;
        } else if (combo === 'ANOVA+Duncan') {
          const span = Math.abs(rank[i] - rank[j]) + 1;
          const ap = 1 - Math.pow(0.95, span - 1);
          /* Duncan 用 Q01 表按 ap 在 0.05 与 0.01 间线性外推 */
          const q = mse > 0 ? diff / Math.sqrt(mse / 2 * (1 / na + 1 / nb)) : 0;
          const q05 = qcrit(Math.max(2, span), dfe);
          const row01 = Q01[Math.max(2, span)] || Q01[8];
          const q01 = row01[DFS.indexOf(DFS.find((d) => d >= dfe) || 10000)] || row01[row01.length - 1];
          const adj = ap <= 0.01 ? q01 : q05 + (q01 - q05) * Math.min(1, (0.05 - ap) / 0.04);
          p = q > adj ? 0.01 : 0.5;
        } else if (combo === 'ANOVA+scheffe') {
          let lo = 0, hi = 200;
          for (let t = 0; t < 70; t++) {
            const mid = (lo + hi) / 2;
            if (fSF(mid, k - 1, dfe) > 0.05) lo = mid; else hi = mid;
          }
          const crit = Math.sqrt((lo + hi) / 2 * (k - 1) * mse * (1 / na + 1 / nb));
          p = diff > crit ? 0.01 : 0.5;
        } else if (combo === 'Welch+Games_Howel') {
          const va = variance(a), vb = variance(b), se2 = va / na + vb / nb;
          if (se2 > 0) {
            const dfw = se2 ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1));
            const q = diff / Math.sqrt(se2 / 2);
            p = q > qcrit(k, dfw) ? 0.01 : 0.5;
          }
        } else {
          p = mannWhitneyP(a, b);
        }
        pairs.push({ i, j, p }); praw.push(p);
      }
    }
    const padj = adjust(praw, correction);
    const P = Array.from({ length: k }, () => new Array(k).fill(1));
    pairs.forEach((pr, idx) => { P[pr.i][pr.j] = P[pr.j][pr.i] = padj[idx]; });
    const sig = P.map((row) => row.map((v) => v < 0.05));
    const letters = compactLetters(means, sig);
    const stat = cols.map((c, i) => ({ n: c.length, mean: mean(c), sd: Math.sqrt(variance(c)),
      q1: quantile(c, 0.25), med: quantile(c, 0.5), q3: quantile(c, 0.75),
      min: Math.min.apply(null, c), max: Math.max.apply(null, c), letter: letters[i] }));
    return { names, cols, stat, letters, P, pairs, praw, padj,
      combo, correction, F: ssb / (k - 1) / mse, pOmni: fSF(ssb / (k - 1) / mse, k - 1, dfe),
      mse, dfe, max: Math.max.apply(null, stat.map((s) => s.max)) };
  }

  function jitterOf(i) { const v = Math.sin((i + 1) * 78.233) * 43758.5453; return (v - Math.floor(v)) * 2 - 1; }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.names.length) return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    const W = Math.max(500, Number(st.width) || 860);
    const H = Math.max(360, Number(st.height) || 560);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const left = 74, right = st.showLegend ? 130 : 28;
    const top = titleH + 34, bottom = 62;
    const plotW = W - left - right, plotH = H - top - bottom;
    const lo = 0;
    const hi = data.max * 1.10;
    const mapY = (v) => top + plotH - (v - lo) / (hi - lo) * plotH;
    const slot = plotW / data.names.length;
    const bw = Math.min(slot * Number(st.boxW), 50);
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      out.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    for (let k = 0; k <= 5; k++) {
      const v = lo + (hi - lo) * k / 5;
      out.push('<text x="' + (left - 8) + '" y="' + r2(mapY(v) + 3)
        + '" font-size="' + st.fontSize + '" fill="#333333" text-anchor="end">'
        + esc(v.toFixed(1)) + '</text>');
    }
    out.push('<line x1="' + left + '" y1="' + r2(mapY(lo)) + '" x2="' + (left + plotW)
      + '" y2="' + r2(mapY(lo)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    out.push('<line x1="' + left + '" y1="' + top + '" x2="' + left + '" y2="' + r2(mapY(lo))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    data.names.forEach((nm, i) => {
      const cx = r2(left + slot * (i + 0.5));
      const s = data.stat[i], col = st.colors[i % st.colors.length];
      const x = r2(cx - bw / 2);
      /* 须 */
      out.push('<line x1="' + cx + '" y1="' + r2(mapY(s.q1)) + '" x2="' + cx
        + '" y2="' + r2(mapY(s.min)) + '" stroke="#333333" stroke-width="0.8"/>');
      out.push('<line x1="' + cx + '" y1="' + r2(mapY(s.q3)) + '" x2="' + cx
        + '" y2="' + r2(mapY(s.max)) + '" stroke="#333333" stroke-width="0.8"/>');
      [s.min, s.max].forEach((v) => {
        out.push('<line x1="' + r2(cx - bw / 3) + '" y1="' + r2(mapY(v)) + '" x2="'
          + r2(cx + bw / 3) + '" y2="' + r2(mapY(v)) + '" stroke="#333333" stroke-width="0.8"/>');
      });
      out.push('<rect x="' + x + '" y="' + r2(mapY(s.q3)) + '" width="' + r2(bw)
        + '" height="' + r2(mapY(s.q1) - mapY(s.q3)) + '" fill="' + esc(col)
        + '" stroke="#333333" stroke-width="0.9"><title>' + esc(nm + ' n=' + s.n
          + ' mean=' + s.mean.toFixed(3) + ' sd=' + s.sd.toFixed(3)) + '</title></rect>');
      out.push('<line x1="' + r2(cx - bw / 2) + '" y1="' + r2(mapY(s.med))
        + '" x2="' + r2(cx + bw / 2) + '" y2="' + r2(mapY(s.med))
        + '" stroke="#111111" stroke-width="1.2"/>');
      /* 抖动散点 */
      data.cols[i].forEach((v, ri) => {
        out.push('<circle cx="' + r2(cx + jitterOf(ri) * slot * Number(st.jitter))
          + '" cy="' + r2(mapY(v)) + '" r="' + st.pointSize + '" fill="' + esc(col)
          + '" opacity="0.65"/>');
      });
      out.push('<text x="' + cx + '" y="' + r2(mapY(s.max) - 8) + '" font-size="'
        + st.letterSize + '" font-weight="600" fill="#222222" text-anchor="middle">'
        + esc(s.letter) + '</text>');
      out.push('<text x="' + cx + '" y="' + r2(mapY(lo) + 18) + '" font-size="'
        + st.labelSize + '" fill="#222222" text-anchor="middle">' + esc(nm) + '</text>');
    });
    if (st.yTitle) {
      out.push('<text x="16" y="' + r2(top + plotH / 2) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90 16 '
        + r2(top + plotH / 2) + ')">' + esc(st.yTitle) + '</text>');
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['group,n,mean,sd,q1,median,q3,min,max,letter'];
    data.stat.forEach((s, i) => lines.push([data.names[i], s.n, s.mean.toFixed(4), s.sd.toFixed(4),
      s.q1.toFixed(4), s.med.toFixed(4), s.q3.toFixed(4), s.min.toFixed(4), s.max.toFixed(4), s.letter].join(',')));
    lines.push('');
    lines.push(['group1,group2,p_raw,p_adjusted,significant']);
    data.pairs.forEach((pr, idx) => lines.push([data.names[pr.i], data.names[pr.j],
      isFinite(pr.p) ? pr.p.toPrecision(4) : '', isFinite(data.padj[idx]) ? data.padj[idx].toPrecision(4) : '',
      data.padj[idx] < 0.05 ? 'yes' : 'no'].join(',')));
    return lines.join('\n');
  }

  root.ABL = { COMBOS, CORRECTIONS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
