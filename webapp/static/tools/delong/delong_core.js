/* DeLong 检验热图内核
 *
 * 这张图回答的是"两个指标的 AUC 到底差得有没有意义"
 * ------------------------------------------------
 * 两个指标各自的 AUC 有大小，不能直接说"gene2 比 gene1 好"——AUC 是估出来的，
 * 同一批病人上还有抽样误差。DeLong 检验利用两条 ROC 曲线在同一批样本上的相关性
 * 构造 z 统计量，给的是"AUC 之差是否显著不为 0"。
 *
 * 实现按 Sun & Xu (2014) 的快速算法：把 AUC 拆成"放置值"（placement value），
 *   对正类第 i 个样本：V10_i = （它比多少个负类样本得分高）/ n0
 *   对负类第 j 个样本：V01_j = （多少个正类样本比它高）/ n1
 *   AUC = mean(V10) = mean(V01)
 * 两个模型的协方差只依赖 V10、V01 的样本协方差：
 *   S_kl = cov(V10_k, V10_l)/n1 + cov(V01_k, V01_l)/n0
 *   z = (AUC_k − AUC_l) / sqrt(S_kk + S_ll − 2·S_kl)
 * 这样只需算一次 V10/V01，全部两两比较都是 O(1)，不用为每一对重跑置换。
 *
 * 注意这是**配对**检验：两个指标在同一批样本上评估，协方差项不能省。
 * 省掉它（当成独立两组）会高估方差、p 值偏大。
 */
(function (root) {
  'use strict';

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const x = Number(s.replace(/,/g, ''));
    return isFinite(x) ? x : NaN;
  }

  function parse(rows) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头 + 11 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (!head.length) throw new Error('表头是空的');

    const names = head.slice(1).filter(Boolean);
    if (names.length < 2) throw new Error('除分组列外至少要有 2 个指标列，否则没有可比的');
    if (names.length > 15) throw new Error('指标有 ' + names.length + ' 个，热图会超过 15×15，先筛一轮再来比较');

    const lv = [];
    for (const r of body) {
      const s = String(r[0] == null ? '' : r[0]).trim();
      if (s && lv.indexOf(s) < 0) lv.push(s);
    }
    if (lv.length !== 2) {
      throw new Error('分组列必须正好两组（当前 ' + lv.length + ' 组：' + lv.slice(0, 5).join('/') + '）');
    }
    /* 正类取第二个水平：DeLong 的 AUC 是"正类得分高于负类"的概率，
     * 取哪一组当正类会让 AUC 变成 1−AUC，必须与图上的分组标签对上。 */
    const posLabel = lv[1];

    const keep = [];
    const y = [];
    for (let i = 0; i < body.length; i++) {
      const s = String(body[i][0] == null ? '' : body[i][0]).trim();
      if (lv.indexOf(s) < 0) continue;
      keep.push(i);
      y.push(s === posLabel ? 1 : 0);
    }
    if (keep.length < 12) throw new Error('两组里有效样本只有 ' + keep.length + ' 行');

    const n = keep.length;
    const nPos = y.reduce((s, v) => s + v, 0);
    if (nPos < 5 || n - nPos < 5) {
      throw new Error('每组至少 5 例才能做 DeLong（当前 ' + nPos + ' / ' + (n - nPos) + '）');
    }

    const cols = [];
    const imputed = [];
    for (let j = 0; j < names.length; j++) {
      const a = new Float64Array(n);
      let miss = 0;
      for (let i = 0; i < n; i++) {
        const v = toNum(body[keep[i]][j + 1]);
        if (!isFinite(v)) { miss++; a[i] = NaN; } else a[i] = v;
      }
      const ok = Array.from(a).filter((v) => isFinite(v)).sort((p, q) => p - q);
      const med = ok.length ? ok[Math.floor(ok.length / 2)] : 0;
      let lo = Infinity, hi = -Infinity;
      for (let i = 0; i < n; i++) {
        if (!isFinite(a[i])) a[i] = med;
        if (a[i] < lo) lo = a[i];
        if (a[i] > hi) hi = a[i];
      }
      if (!(hi > lo)) throw new Error('「' + names[j] + '」是常数列，AUC 无法定义');
      if (miss) imputed.push(names[j] + '（中位数补 ' + miss + ' 个）');
      cols.push(a);
    }

    return {
      n, names, cols, y, levels: lv, posLabel, negLabel: lv[0], nPos, nNeg: n - nPos,
      imputed, dropped: body.length - n,
    };
  }

  /* ============================ DeLong ============================ */
  function placements(scores, y) {
    const pos = [], neg = [];
    for (let i = 0; i < y.length; i++) (y[i] ? pos : neg).push(scores[i]);
    const n1 = pos.length, n0 = neg.length;
    const v10 = new Float64Array(n1), v01 = new Float64Array(n0);
    for (let i = 0; i < n1; i++) {
      let s = 0;
      const x = pos[i];
      for (let j = 0; j < n0; j++) {
        const d = x - neg[j];
        s += d > 0 ? 1 : (d === 0 ? 0.5 : 0);
      }
      v10[i] = s / n0;
    }
    for (let j = 0; j < n0; j++) {
      let s = 0;
      const t = neg[j];
      for (let i = 0; i < n1; i++) {
        const d = pos[i] - t;
        s += d > 0 ? 1 : (d === 0 ? 0.5 : 0);
      }
      v01[j] = s / n1;
    }
    let auc = 0;
    for (let i = 0; i < n1; i++) auc += v10[i];
    auc /= n1;
    return { auc, v10, v01, n1, n0 };
  }

  function covSample(a, b) {
    const n = a.length;
    if (n < 2) return 0;
    let ma = 0, mb = 0;
    for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
    ma /= n; mb /= n;
    let s = 0;
    for (let i = 0; i < n; i++) s += (a[i] - ma) * (b[i] - mb);
    return s / (n - 1);
  }

  /* 正态分布上尾：用 Abramowitz-Stegun 7.1.26 的 erf 近似，误差 < 1.5e-7，
   * 对 p 值来说远超需要的精度（p 值本身只报到 4 位） */
  function normCdf(z) {
    const x = Math.abs(z) / Math.SQRT2;
    const t = 1 / (1 + 0.3275911 * x);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
      - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
    return z >= 0 ? 0.5 * (1 + y) : 0.5 * (1 - y);
  }

  function run(data) {
    const k = data.names.length;
    const res = data.cols.map((c) => placements(c, data.y));
    const S = [];
    for (let a = 0; a < k; a++) {
      S.push(new Float64Array(k));
      for (let b = 0; b < k; b++) {
        S[a][b] = covSample(res[a].v10, res[b].v10) / res[a].n1
          + covSample(res[a].v01, res[b].v01) / res[a].n0;
      }
    }
    const pmat = [];
    const zmat = [];
    for (let a = 0; a < k; a++) {
      pmat.push(new Float64Array(k));
      zmat.push(new Float64Array(k));
      for (let b = 0; b < k; b++) {
        if (a === b) { pmat[a][b] = 1; zmat[a][b] = 0; continue; }
        const v = S[a][a] + S[b][b] - 2 * S[a][b];
        if (!(v > 0)) { pmat[a][b] = 1; zmat[a][b] = 0; continue; }
        const z = (res[a].auc - res[b].auc) / Math.sqrt(v);
        zmat[a][b] = z;
        pmat[a][b] = 2 * (1 - normCdf(Math.abs(z)));
      }
    }
    return {
      names: data.names,
      auc: res.map((r) => r.auc),
      se: res.map((r, i) => Math.sqrt(Math.max(0, S[i][i]))),
      p: pmat, z: zmat, n: data.n, nPos: data.nPos,
    };
  }

  function csvOf(r, data) {
    const lines = ['model,auc,se'];
    r.names.forEach((nm, i) => lines.push([nm, r.auc[i].toFixed(6), r.se[i].toFixed(6)].join(',')));
    lines.push('');
    lines.push(['pair', 'auc_diff', 'z', 'p'].join(','));
    for (let a = 0; a < r.names.length; a++) {
      for (let b = 0; b < a; b++) {
        lines.push([r.names[b] + ' vs ' + r.names[a],
          (r.auc[b] - r.auc[a]).toFixed(6), r.z[b][a].toFixed(4), r.p[b][a].toFixed(6)].join(','));
      }
    }
    lines.push('');
    lines.push('# DeLong 配对检验；样本 ' + data.n + '（' + data.levels[1] + ' ' + data.nPos
      + ' / ' + data.levels[0] + ' ' + data.nNeg + '），正类 = ' + data.posLabel);
    return lines.join('\n');
  }

  root.DELONG = { parse, placements, run, csvOf, normCdf };
})(typeof globalThis !== 'undefined' ? globalThis : this);
