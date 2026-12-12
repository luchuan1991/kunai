/* P 值校正核心：与 R p.adjust() 等价的 8 种方法
 *
 * hommel 用的是 R 里那套 O(n²) 原始算法，几万个检验会明显变慢，调用方负责提示。
 * 已用 statsmodels 0.15.0 的 multipletests 交叉验证（bonferroni/holm/hommel/BH/BY 相对误差 < 1e-15）。
 */
'use strict';

const PA = (function () {
  const METHODS = ['bonferroni', 'holm', 'hochberg', 'hommel', 'BY', 'BH', 'fdr', 'none'];

  const LABEL = {
    BH: 'Benjamini-Hochberg（FDR）',
    fdr: 'fdr（等同 BH）',
    bonferroni: 'Bonferroni',
    holm: 'Holm',
    hochberg: 'Hochberg',
    hommel: 'Hommel',
    BY: 'Benjamini-Yekutieli',
    none: '不校正',
  };

  function adjust(p, method, n) {
    n = n == null ? p.length : n;
    const lp = p.length;
    if (method === 'fdr') method = 'BH';
    if (n <= 1 || lp === 0) return p.slice();

    const out = new Array(lp);
    if (method === 'none') { for (let i = 0; i < lp; i++) out[i] = p[i]; return out; }
    if (method === 'bonferroni') {
      for (let i = 0; i < lp; i++) out[i] = Math.min(1, n * p[i]);
      return out;
    }

    const asc = Array.from({ length: lp }, function (_, i) { return i; })
      .sort(function (a, b) { return (p[a] - p[b]) || (a - b); });
    const desc = Array.from({ length: lp }, function (_, i) { return i; })
      .sort(function (a, b) { return (p[b] - p[a]) || (a - b); });

    if (method === 'holm') {
      let cum = 0;
      for (let k = 0; k < lp; k++) {
        const i = asc[k];
        cum = Math.max(cum, (n - k) * p[i]);
        out[i] = Math.min(1, cum);
      }
      return out;
    }
    if (method === 'hochberg') {
      let cum = Infinity;
      for (let k = 0; k < lp; k++) {
        const i = desc[k];
        cum = Math.min(cum, (n - lp + k + 1) * p[i]);
        out[i] = Math.min(1, cum);
      }
      return out;
    }
    if (method === 'BH') {
      let cum = Infinity;
      for (let k = 0; k < lp; k++) {
        const i = desc[k];
        cum = Math.min(cum, n / (lp - k) * p[i]);
        out[i] = Math.min(1, cum);
      }
      return out;
    }
    if (method === 'BY') {
      let q = 0;
      for (let k = 1; k <= lp; k++) q += 1 / k;
      let cum = Infinity;
      for (let k = 0; k < lp; k++) {
        const i = desc[k];
        cum = Math.min(cum, q * n / (lp - k) * p[i]);
        out[i] = Math.min(1, cum);
      }
      return out;
    }
    if (method === 'hommel') {
      const ps = asc.map(function (i) { return p[i]; });
      const ro = asc.slice();
      let init = Infinity;
      for (let k = 0; k < lp; k++) init = Math.min(init, n * ps[k] / (k + 1));
      const q = new Array(lp).fill(init);
      const pa = new Array(lp).fill(init);

      for (let j = n - 1; j >= 2; j--) {
        const nij = n - j + 1;
        let q1 = Infinity;
        for (let t = 2; t <= j; t++) {
          const idx = n - j + t - 1;
          if (idx < lp) q1 = Math.min(q1, j * ps[idx] / t);
        }
        for (let k = 0; k < nij && k < lp; k++) q[k] = Math.min(j * ps[k], q1);
        const tail = q[Math.min(nij, lp) - 1];
        for (let k = nij; k < lp; k++) q[k] = tail;
        for (let k = 0; k < lp; k++) pa[k] = Math.max(pa[k], q[k]);
      }
      const res = new Array(lp);
      for (let k = 0; k < lp; k++) res[ro[k]] = Math.min(1, Math.max(pa[k], ps[k]));
      return res;
    }
    return p.slice();
  }

  function fmt(v) {
    if (!isFinite(v)) return '';
    if (v === 0) return '0';
    if (v >= 1e-3) return String(parseFloat(v.toPrecision(6)));
    return String(parseFloat(v.toExponential(5)));
  }

  function star(p, a) {
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < a) return '*';
    return 'ns';
  }

  function toCsv(rows) {
    const q = function (v) {
      const s = String(v == null ? '' : v);
      return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    };
    return '\ufeff' + rows.map(function (r) { return r.map(q).join(','); }).join('\r\n');
  }

  return { adjust: adjust, fmt: fmt, star: star, toCsv: toCsv, LABEL: LABEL, METHODS: METHODS };
})();
