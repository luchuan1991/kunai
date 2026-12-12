/* 矩阵字母标识图：首列分组，其余列为指标；组内对各指标做多重比较并生成紧凑字母
 *
 * 五种算法：Fishers_LSD / Tukeys_HSD / Duncan / scheffe / Games_Howel。
 * Tukey/Duncan/Games-Howell 用嵌入的学生化极差临界值表（α=0.05/0.01，k=2..8，df 插值）；
 * Duncan 的 span 调整用正态分位近似，Scheffe 用不完全 beta 二分求 F 临界值。
 * 字母用「不显著差异图」的最大团覆盖：共享字母=无显著差异，a 给均值最高组。
 * 依赖 corrheat_core.js 的 CH.ibeta（t 检验与 F 分布），须先加载。
 */
(function (root) {
  'use strict';

  const METHODS = [
    { id: 'Fishers_LSD', name: 'Fishers_LSD', note: '合并方差 t 检验，最宽松；适合方差齐性、残差正态。' },
    { id: 'Tukeys_HSD', name: 'Tukeys_HSD', note: '学生化极差，控制整体错误率；等方差、样本量相近时用。' },
    { id: 'Duncan', name: 'Duncan', note: '按跨度调整 α 的多重极差检验，较宽松。' },
    { id: 'scheffe', name: 'scheffe', note: '基于 F 分布，最保守；适用于任意对比与不等方差。' },
    { id: 'Games_Howel', name: 'Games_Howel', note: 'Welch 型学生化极差，方差不齐 / 样本量不等时用。' },
  ];

  const DFS = [2, 4, 6, 8, 10, 12, 16, 20, 30, 40, 60, 120, 10000];
  const Q05 = {
    2: [6.085, 3.926, 3.460, 3.261, 3.151, 3.081, 2.998, 2.950, 2.888, 2.858, 2.829, 2.800, 2.772],
    3: [8.331, 5.040, 4.339, 4.041, 3.877, 3.773, 3.649, 3.578, 3.486, 3.442, 3.399, 3.356, 3.315],
    4: [9.798, 5.757, 4.896, 4.529, 4.327, 4.199, 4.046, 3.958, 3.845, 3.791, 3.737, 3.685, 3.634],
    5: [10.881, 6.287, 5.305, 4.886, 4.654, 4.508, 4.333, 4.232, 4.102, 4.039, 3.977, 3.917, 3.858],
    6: [11.734, 6.706, 5.628, 5.167, 4.912, 4.750, 4.557, 4.445, 4.301, 4.232, 4.163, 4.096, 4.031],
    7: [12.435, 7.053, 5.895, 5.399, 5.124, 4.950, 4.741, 4.620, 4.464, 4.388, 4.314, 4.241, 4.170],
    8: [13.027, 7.347, 6.122, 5.596, 5.304, 5.119, 4.896, 4.768, 4.601, 4.521, 4.441, 4.363, 4.287],
  };
  const Q01 = {
    2: [14.036, 6.511, 5.243, 4.745, 4.482, 4.320, 4.131, 4.024, 3.889, 3.825, 3.762, 3.702, 3.643],
    3: [19.019, 8.120, 6.331, 5.635, 5.270, 5.046, 4.786, 4.639, 4.455, 4.367, 4.282, 4.200, 4.121],
    4: [22.294, 9.173, 7.033, 6.204, 5.769, 5.502, 5.192, 5.018, 4.799, 4.695, 4.594, 4.497, 4.404],
    5: [24.717, 9.958, 7.556, 6.625, 6.136, 5.836, 5.489, 5.293, 5.048, 4.931, 4.818, 4.709, 4.604],
    6: [26.629, 10.583, 7.972, 6.959, 6.428, 6.101, 5.722, 5.510, 5.242, 5.114, 4.991, 4.872, 4.758],
    7: [28.201, 11.101, 8.318, 7.237, 6.669, 6.320, 5.915, 5.688, 5.401, 5.265, 5.133, 5.005, 4.884],
    8: [29.530, 11.542, 8.612, 7.474, 6.875, 6.507, 6.079, 5.839, 5.536, 5.392, 5.253, 5.118, 4.989],
  };

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#E6A54B', '#9B2FA8', '#6E86D8', '#F0BFC8', '#7FC4B4'],
    panelW: 250, panelH: 230,
    title: '', titleSize: 13, titleColor: '#1c2230',
    letterSize: 10, labelSize: 7, axisColor: '#333333',
    boxW: 0.55, barW: 0.62, showLegend: false,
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
    if (!b.length) return NaN;
    const h = (b.length - 1) * p, lo = Math.floor(h), hi = Math.ceil(h);
    return b[lo] + (b[hi] - b[lo]) * (h - lo);
  }
  function qcrit(k, df, alpha) {
    const tab = alpha <= 0.01 ? Q01 : Q05;
    const row = tab[k] || tab[8];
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
    /* Acklam 近似，用于 Duncan 的 alpha 调整 */
    const a = [-39.6968302866538, 220.946098424521, -275.928510446969,
      138.357751867269, -30.6647980661472, 2.50662827745924];
    const b = [-54.4760987982241, 161.585836858041, -155.698979859887,
      66.8013118877197, -13.2806815528857];
    const c = [-0.00778489400243029, -0.322396458041136, -2.40075827716184,
      -2.54973253934373, 4.37466414146497, 2.93816398269878];
    const d = [0.00778469570904146, 0.32246712907004, 2.445134137143, 3.75440866190742];
    const pl = 0.02425;
    if (p < pl) {
      const q = Math.sqrt(-2 * Math.log(p));
      return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) /
        ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1);
    }
    if (p > 1-pl) return -normInv(1-p);
    const q = p - 0.5, r = q*q;
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q /
      (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1);
  }

  function sigMatrix(mat, method) {
    const n = mat.length, k = n ? mat[0].length : 0;
    const means = Array.from({ length: k }, (_, j) => mean(mat.map((r) => r[j])));
    const grand = mean(means);
    const ssb = n * means.reduce((s, m) => s + (m - grand) ** 2, 0);
    const sst = mat.reduce((s, row) => s + row.reduce((a, v) => a + (v - grand) ** 2, 0), 0);
    const dfe = k * (n - 1);
    const mse = (sst - ssb) / dfe;
    const order = means.map((m, i) => i).sort((a, b) => means[b] - means[a]);
    const rankOf = new Array(k);
    order.forEach((idx, i) => { rankOf[idx] = i; });
    const S = Array.from({ length: k }, () => new Array(k).fill(false));
    const P = Array.from({ length: k }, () => new Array(k).fill(1));

    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        const a = mat.map((r) => r[i]), b = mat.map((r) => r[j]);
        const diff = Math.abs(means[i] - means[j]);
        let sig = false, pv = 1;
        if (method === 'Fishers_LSD') {
          const s2 = mse * 2 / n;
          const t = diff / Math.sqrt(s2);
          if (typeof CH !== 'undefined' && typeof CH.ibeta === 'function' && s2 > 0) {
            pv = CH.ibeta(dfe / 2, 0.5, dfe / (dfe + t * t));
          }
          sig = pv < 0.05;
        } else if (method === 'Tukeys_HSD') {
          const q = diff / Math.sqrt(mse / n);
          sig = q > qcrit(k, dfe, 0.05);
          pv = sig ? 0.01 : 0.5;
        } else if (method === 'Duncan') {
          const span = Math.abs(rankOf[i] - rankOf[j]) + 1;
          const ap = 1 - Math.pow(0.95, span - 1);
          const adj = normInv(1 - ap / 2) / normInv(0.975);
          const q = diff / Math.sqrt(mse / n);
          sig = q > qcrit(Math.max(2, span), dfe, 0.05) * adj;
          pv = sig ? 0.01 : 0.5;
        } else if (method === 'scheffe') {
          /* F 临界值二分求解 */
          let lo = 0, hi = 100;
          const fsf = (f) => (typeof CH !== 'undefined' && typeof CH.ibeta === 'function')
            ? CH.ibeta(dfe / 2, (k - 1) / 2, dfe / (dfe + (k - 1) * f)) : 0.05;
          for (let t = 0; t < 80; t++) {
            const mid = (lo + hi) / 2;
            if (fsf(mid) > 0.05) lo = mid; else hi = mid;
          }
          const fcrit = (lo + hi) / 2;
          sig = diff > Math.sqrt(fcrit * (k - 1) * mse * (2 / n));
          pv = sig ? 0.01 : 0.5;
        } else {  // Games_Howel
          const va = variance(a), vb = variance(b), se2 = (va + vb) / n;
          if (se2 > 0) {
            const dfw = se2 ** 2 / ((va / n) ** 2 / (n - 1) + (vb / n) ** 2 / (n - 1));
            const q = diff / Math.sqrt(se2 / 2);
            sig = q > qcrit(k, dfw, 0.05);
          }
          pv = sig ? 0.01 : 0.5;
        }
        S[i][j] = S[j][i] = sig;
        P[i][j] = P[j][i] = pv;
      }
    }
    return { S, P, means, mse, dfe };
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
    const maximal = cliques.filter((c) => !cliques.some((d) => c !== d
      && c.every((x) => d.includes(x)) && d.length > c.length));
    const uniq = [];
    maximal.forEach((c) => { const key = c.slice().sort((a, b) => a - b).join(','); if (!uniq.some((u) => u.key === key)) uniq.push({ key, c }); });
    uniq.sort((a, b) => Math.max(...b.c.map((i) => means[i])) - Math.max(...a.c.map((i) => means[i])));
    const letters = new Array(k).fill('');
    uniq.forEach((u, li) => {
      const ch = String.fromCharCode(97 + li);
      u.c.forEach((i) => { letters[i] += ch; });
    });
    return letters.map((s) => s.split('').sort().join(''));
  }

  function compute(rows, method) {
    method = METHODS.some((m) => m.id === method) ? method : 'Fishers_LSD';
    if (!rows || rows.length < 4) throw new Error('至少表头 + 3 行数据');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const vars = head.slice(1).filter(Boolean);
    if (vars.length < 2) throw new Error('指标列至少 2 列');
    const groups = [], buckets = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) continue;
      let gi = groups.indexOf(g);
      if (gi < 0) { groups.push(g); gi = groups.length - 1; buckets.push([]); }
      const row = vars.map((_, j) => num(r[j + 1]));
      if (row.every(isFinite)) buckets[gi].push(row);
    }
    if (groups.length < 2) throw new Error('分组至少 2 个');
    const panels = groups.map((g, gi) => {
      const mat = buckets[gi];
      if (mat.length < 2) throw new Error('分组 ' + g + ' 的有效行不足 2 行');
      const r = sigMatrix(mat, method);
      const letters = compactLetters(r.means, r.S);
      const stat = vars.map((_, j) => {
        const v = mat.map((row) => row[j]);
        return { n: v.length, mean: mean(v), sd: Math.sqrt(variance(v)),
          q1: quantile(v, 0.25), med: quantile(v, 0.5), q3: quantile(v, 0.75),
          min: Math.min.apply(null, v), max: Math.max.apply(null, v), letter: letters[j] };
      });
      return { group: g, stat, letters, sig: r.S, p: r.P, means: r.means, mse: r.mse, dfe: r.dfe };
    });
    return { groups, vars, panels, method };
  }

  /* ---------------- 出图：2×4 网格（每组 box + bar） ---------------- */
  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.panels.length) return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    const pw = Math.max(180, Number(st.panelW) || 250);
    const ph = Math.max(160, Number(st.panelH) || 230);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const cols = 4, rows = Math.ceil(data.panels.length / 2);
    const W = 20 + cols * pw + (cols - 1) * 16;
    const H = titleH + 20 + rows * ph + (rows - 1) * 18 + 16;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      out.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    data.panels.forEach((panel, gi) => {
      const row = Math.floor(gi / 2), slot = gi % 2;
      [slot, slot + 2].forEach((col, kindIdx) => {
        const x0 = 20 + col * (pw + 16);
        const y0 = titleH + 20 + row * (ph + 18);
        const L = x0 + 32, R = x0 + pw - 8, T = y0 + 20, B = y0 + ph - 30;
        const vals = panel.stat;
        const vmax = Math.max.apply(null, vals.map((s) => s.max)) * 1.02;
        const vmin = Math.min.apply(null, vals.map((s) => s.min));
        const pad = (vmax - vmin) * 0.08;
        const lo = Math.max(0, vmin - pad), hi = vmax + pad * 2;
        const mapY = (v) => B - (v - lo) / (hi - lo) * (B - T);
        const slotW = (R - L) / data.vars.length;
        const colW = Math.min(slotW * 0.62, 34);

        out.push('<line x1="' + r2(L) + '" y1="' + r2(B) + '" x2="' + r2(R)
          + '" y2="' + r2(B) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.8"/>');
        out.push('<line x1="' + r2(L) + '" y1="' + r2(T) + '" x2="' + r2(L)
          + '" y2="' + r2(B) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.8"/>');
        /* y 刻度 */
        for (let k = 0; k <= 3; k++) {
          const v = lo + (hi - lo) * k / 3;
          out.push('<text x="' + r2(L - 4) + '" y="' + r2(mapY(v) + 3)
            + '" font-size="' + st.labelSize + '" fill="#333333" text-anchor="end">'
            + esc(v.toFixed(0)) + '</text>');
        }
        vals.forEach((s, i) => {
          const cx = r2(L + slotW * (i + 0.5));
          const col = st.colors[i % st.colors.length];
          if (kindIdx === 0) {
            const x = r2(cx - colW / 2);
            out.push('<line x1="' + cx + '" y1="' + r2(mapY(s.min)) + '" x2="' + cx
              + '" y2="' + r2(mapY(s.q1)) + '" stroke="#333333" stroke-width="0.8"/>');
            out.push('<line x1="' + cx + '" y1="' + r2(mapY(s.q3)) + '" x2="' + cx
              + '" y2="' + r2(mapY(s.max)) + '" stroke="#333333" stroke-width="0.8"/>');
            out.push('<line x1="' + r2(cx - colW / 3) + '" y1="' + r2(mapY(s.min)) + '" x2="'
              + r2(cx + colW / 3) + '" y2="' + r2(mapY(s.min)) + '" stroke="#333333" stroke-width="0.8"/>');
            out.push('<line x1="' + r2(cx - colW / 3) + '" y1="' + r2(mapY(s.max)) + '" x2="'
              + r2(cx + colW / 3) + '" y2="' + r2(mapY(s.max)) + '" stroke="#333333" stroke-width="0.8"/>');
            out.push('<rect x="' + x + '" y="' + r2(mapY(s.q3)) + '" width="' + r2(colW)
              + '" height="' + r2(mapY(s.q1) - mapY(s.q3)) + '" fill="' + esc(col)
              + '" stroke="#555555" stroke-width="0.6"><title>' + esc(data.vars[i]
                + ' n=' + s.n + ' mean=' + s.mean.toFixed(3) + ' sd=' + s.sd.toFixed(3)) + '</title></rect>');
            out.push('<line x1="' + r2(cx - colW / 2) + '" y1="' + r2(mapY(s.med))
              + '" x2="' + r2(cx + colW / 2) + '" y2="' + r2(mapY(s.med))
              + '" stroke="#111111" stroke-width="1"/>');
          } else {
            out.push('<rect x="' + r2(cx - colW / 2) + '" y="' + r2(mapY(s.mean))
              + '" width="' + r2(colW) + '" height="' + r2(B - mapY(s.mean))
              + '" fill="' + esc(col) + '" stroke="#777777" stroke-width="0.5"><title>'
              + esc(data.vars[i] + ' mean=' + s.mean.toFixed(3) + ' sd=' + s.sd.toFixed(3)) + '</title></rect>');
          }
          out.push('<text x="' + cx + '" y="' + r2(T - 6) + '" font-size="' + st.letterSize
            + '" font-weight="600" fill="#222222" text-anchor="middle">' + esc(s.letter) + '</text>');
          out.push('<text x="' + cx + '" y="' + r2(B + 11) + '" font-size="' + st.labelSize
            + '" fill="#222222" text-anchor="middle">' + esc(data.vars[i]) + '</text>');
        });
        out.push('<text x="' + (x0 + 4) + '" y="' + (y0 + 12) + '" font-size="8" fill="#333333">'
          + esc(panel.group) + '</text>');
      });
    });
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['group,variable,n,mean,sd,letter'];
    data.panels.forEach((p) => p.stat.forEach((s, i) => lines.push(
      [p.group, data.vars[i], s.n, s.mean.toFixed(4), s.sd.toFixed(4), s.letter].join(','))));
    return lines.join('\n');
  }

  root.ML = { METHODS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
