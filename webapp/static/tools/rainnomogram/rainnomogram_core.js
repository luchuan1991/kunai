/* 云雨箱线列线图：列线图的每个连续因子上叠一条 half-violin（云）+ 箱线（雨）
 *
 * 为什么值得单独做一张：普通列线图只给刻度，读者不知道这个变量在样本里长什么样——
 * 「年龄从 14 到 89」到底是均匀分布还是挤在 50 岁附近，会直接影响读者对这个因子的判断。
 * 把密度和四分位画在轴上，等于把「分布」也放进了打分卡。
 *
 * 统计口径（与 nomogram 卡一致）：
 *   - Cox 偏似然 Newton-Raphson（Breslow ties，标准化 + line search）
 *   - 分类变量做哑变量（第一个水平为参照），所以各水平的位置不是等距的
 *   - 得分：Δ_j = 该因子 LP 贡献的极差，最大者记 100 分
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 780,
    height: 0,              // 0 = 按内容自适应
    pad: 14,
    labelW: 96,
    axisW: 560,
    rowH: 30,               // 分类变量行 / 普通行
    contH: 60,              // 连续变量行（云 + 雨 + 轴）
    font: 'Arial',
    labelSize: 10,
    tickSize: 8.5,
    axisColor: '#333333',
    tickLen: 4,
    lineWidth: 1,
    cloudH: 22,
    boxH: 9,
    cloudFill: '#B9C8F5',
    cloudEdge: '#4A6FDC',
    cloudAlpha: 0.95,
    boxFill: '#FFFFFF',
    boxEdge: '#333333',
    showCloud: true,
    showBox: true,
    catLabelSize: 8.5,
    title: '',
    titleSize: 14,
    titleColor: '#1c2230',
    background: '#FFFFFF',
  };

  const DEFAULT_OPTS = {
    timeCol: 'Time',
    statusCol: 'Status',
    timeUnit: 'day',
    predTime: 366,          // 预测时点（与 time 同单位）
    dropCols: 'Sample',
  };

  /* ------------------------------ 工具 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u4e00-\u9fa5\uff00-\uffef]/.test(ch) ? 1 : 0.55;
    return w * size;
  }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function solve(A, b) {
    const n = b.length;
    const M = A.map((row, i) => row.slice().concat([b[i]]));
    for (let c = 0; c < n; c++) {
      let piv = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      if (Math.abs(M[piv][c]) < 1e-12) return null;
      if (piv !== c) { const t = M[piv]; M[piv] = M[c]; M[c] = t; }
      const d = M[c][c];
      for (let k = c; k <= n; k++) M[c][k] /= d;
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const f = M[r][c];
        if (!f) continue;
        for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k];
      }
    }
    return M.map((row) => row[n]);
  }
  function mean(a) { return a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0; }
  function quantile(sorted, q) {
    if (!sorted.length) return NaN;
    const pos = (sorted.length - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  /* ------------------------------ 解析 ------------------------------ */
  /* 分类变量转哑变量：水平 ≤ 8 且非纯数值连续 → 视为分类，第一水平为参照 */
  function parse(rows, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    if (!rows || rows.length < 20) throw new Error('至少要有 20 行样本');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const ti = head.findIndex((h) => h.toLowerCase() === String(o.timeCol).toLowerCase());
    const si = head.findIndex((h) => h.toLowerCase() === String(o.statusCol).toLowerCase());
    if (ti < 0 || si < 0) throw new Error('需要 Time 与 Status 两列（当前列名：' + head.join('、') + '）');

    const drop = String(o.dropCols || '').split(/[,，\s]+/).filter(Boolean).map((s) => s.toLowerCase());
    const factorCols = [];
    head.forEach((h, i) => {
      if (!h || i === ti || i === si) return;
      if (drop.indexOf(h.toLowerCase()) >= 0) return;
      factorCols.push(i);
    });
    if (!factorCols.length) throw new Error('除 Time/Status 外没有预测因子');

    const raw = rows.slice(1).filter((r) => r && r.length);
    const time = [], status = [], keep = [];
    raw.forEach((r) => {
      const t = num(r[ti]), s = num(r[si]);
      if (!isFinite(t) || !isFinite(s)) return;
      keep.push(r);
      time.push(t);
      status.push(s > 0 ? 1 : 0);
    });
    if (keep.length < 20) throw new Error('有效样本不足 20 行');
    if (status.reduce((a, b) => a + b, 0) < 10) throw new Error('事件数太少（<10）');

    /* 逐列判定类型 */
    const factors = [];
    const designCols = [];        // 设计矩阵列 → 属于哪个因子、哪个水平
    factorCols.forEach((ci) => {
      const name = head[ci];
      const vals = keep.map((r) => String(r[ci] == null ? '' : r[ci]).trim());
      const nums = vals.map((v) => (v === '' ? NaN : num(v)));
      /* 判断「是不是数值列」不能只看 num() 是否为 NaN——缺失值和 "Male" 都是 NaN。
       * 要看原始字符串：有非空且非数字的内容 → 分类。 */
      const isNumStr = (v) => /^[-+]?\d*\.?\d+([eE][-+]?\d+)?$/.test(v);
      const textCnt = vals.filter((v) => v !== '' && !isNumStr(v)).length;
      const numCnt = vals.filter((v) => isNumStr(v)).length;
      const allNum = textCnt === 0 && numCnt > 0;
      const uniq = Array.from(new Set(vals.filter((v) => v !== '')));
      const isCat = (!allNum) || (uniq.length <= 6 && uniq.every((u) => /^-?\d+$/.test(u)));
      if (isCat) {
        const levels = uniq.slice();
        /* 参照水平取样本最多的那个，系数解释更稳 */
        levels.sort((a, b) => vals.filter((v) => v === b).length - vals.filter((v) => v === a).length);
        const cols = [];
        for (let k = 1; k < levels.length; k++) {
          cols.push({ level: levels[k], col: designCols.length + cols.length });
        }
        cols.forEach((c) => designCols.push({ f: factors.length, level: c.level }));
        factors.push({
          name, kind: 'cat', levels,
          /* 每个水平在 LP 里的贡献（参照水平 = 0，稍后填 β） */
          colOf: cols.reduce((acc, c) => { acc[c.level] = c.col; return acc; }, {}),
          values: vals,
        });
      } else {
        const col = designCols.length;
        designCols.push({ f: factors.length, level: null });
        const finite = nums.filter((v) => isFinite(v)).sort((a, b) => a - b);
        const med = finite.length ? finite[Math.floor(finite.length / 2)] : 0;
        factors.push({
          name, kind: 'cont', col, values: finite, fill: med, filled: nums.length - finite.length,
          min: Math.min.apply(null, finite), max: Math.max.apply(null, finite),
        });
      }
    });

    /* 设计矩阵：连续取原值，分类做哑变量（参照水平整行为 0） */
    const X = keep.map((r) => {
      const row = new Array(designCols.length).fill(0);
      factors.forEach((f, fi) => {
        const ci = factorCols[fi];
        if (f.kind === 'cont') {
          const v = num(r[ci]);
          row[f.col] = isFinite(v) ? v : f.fill;    // 缺失用中位数补，不要补 0
        } else {
          const lv = String(r[ci] == null ? '' : r[ci]).trim();
          if (f.colOf[lv] != null) row[f.colOf[lv]] = 1;
        }
      });
      return row;
    });

    return {
      X, time, status, factors,
      n: keep.length, events: status.reduce((a, b) => a + b, 0),
      names: head, designCols, timeUnit: o.timeUnit, predTime: o.predTime,
    };
  }

  /* ------------------------------ Cox ------------------------------ */
  function coxFit(X, time, status, maxIter) {
    const n = time.length, p = X[0].length;
    const mu = [], sd = [];
    for (let j = 0; j < p; j++) {
      let m = 0;
      for (let i = 0; i < n; i++) m += X[i][j];
      m /= n;
      let v = 0;
      for (let i = 0; i < n; i++) { const d = X[i][j] - m; v += d * d; }
      v /= n;
      mu.push(m); sd.push(Math.sqrt(v) || 1);
    }
    const Z = X.map((row) => row.map((val, j) => (val - mu[j]) / sd[j]));
    const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => time[b] - time[a]);

    function evaluate(beta) {
      const eta = new Array(n);
      for (let i = 0; i < n; i++) eta[i] = beta.reduce((s, v, k) => s + v * Z[i][k], 0);
      let emax = -Infinity;
      for (let i = 0; i < n; i++) if (eta[i] > emax) emax = eta[i];
      const w = new Array(n);
      for (let i = 0; i < n; i++) w[i] = Math.exp(eta[i] - emax);
      const U = new Array(p).fill(0);
      const H = Array.from({ length: p }, () => new Array(p).fill(0));
      const rX = new Array(p).fill(0);
      const rXX = Array.from({ length: p }, () => new Array(p).fill(0));
      let rW = 0, ll = 0;
      let i = 0;
      while (i < n) {
        let j = i;
        while (j + 1 < n && time[order[j + 1]] === time[order[i]]) j += 1;
        for (let k = i; k <= j; k++) {
          const id = order[k];
          rW += w[id];
          for (let a = 0; a < p; a++) {
            const xa = Z[id][a];
            rX[a] += w[id] * xa;
            for (let b = 0; b < p; b++) rXX[a][b] += w[id] * xa * Z[id][b];
          }
        }
        for (let k = i; k <= j; k++) {
          const id = order[k];
          if (!status[id]) continue;
          ll += eta[id] - (emax + Math.log(rW));
          for (let a = 0; a < p; a++) {
            const ma = rX[a] / rW;
            U[a] += Z[id][a] - ma;
            for (let b = 0; b < p; b++) H[a][b] -= rXX[a][b] / rW - ma * (rX[b] / rW);
          }
        }
        i = j + 1;
      }
      return { eta, loglik: ll, U, H };
    }

    let beta = new Array(p).fill(0);
    let cur = evaluate(beta);
    let converged = false, iter = 0;
    for (iter = 0; iter < (maxIter || 40); iter++) {
      const negH = cur.H.map((row) => row.map((v) => -v));
      const step = solve(negH, cur.U);
      if (!step) throw new Error('Cox Hessian 奇异：某个因子可能只有一个水平，或与其他因子完全共线');
      let s = 1, ok = false;
      for (let t = 0; t < 12; t++) {
        const cand = beta.map((v, k) => v + s * step[k]);
        const ev = evaluate(cand);
        if (!(ev.loglik !== ev.loglik) && ev.loglik >= cur.loglik - 1e-9) {
          beta = cand; cur = ev; ok = true; break;
        }
        s /= 2;
      }
      if (!ok) { converged = true; break; }
      if (Math.max.apply(null, step.map(Math.abs)) * s < 1e-9) { converged = true; break; }
    }

    const betaRaw = beta.map((b, j) => b / sd[j]);
    /* Breslow 基线累积风险（保持原始时间单位） */
    const orderUp = Array.from({ length: n }, (_, i) => i).sort((a, b) => time[a] - time[b]);
    const etaRaw = X.map((row) => row.reduce((s, v, k) => s + betaRaw[k] * v, 0));
    let emaxRaw = -Infinity;
    for (let i = 0; i < n; i++) if (etaRaw[i] > emaxRaw) emaxRaw = etaRaw[i];
    const H0 = [];
    let cum = 0, i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && time[orderUp[j + 1]] === time[orderUp[i]]) j += 1;
      const t = time[orderUp[i]];
      let d = 0;
      for (let k = i; k <= j; k++) if (status[orderUp[k]]) d += 1;
      if (d > 0) {
        let rs = 0;
        for (let k = 0; k < n; k++) if (time[k] >= t) rs += Math.exp(etaRaw[k] - emaxRaw);
        cum += d / (rs * Math.exp(emaxRaw));
        H0.push({ t, cum });
      }
      i = j + 1;
    }
    return {
      beta: betaRaw, H0, n, p, converged, iter, loglik: cur.loglik,
      events: status.reduce((a, b) => a + b, 0),
    };
  }

  /* ------------------------------ 得分换算 ------------------------------ */
  function niceTicks(min, max, n) {
    if (!(max > min)) return [min];
    const raw = (max - min) / (n || 5);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-6; v += step) {
      out.push(Math.abs(v) < 1e-12 ? 0 : Math.round(v * 1000) / 1000);
    }
    return out;
  }

  /* 每个因子在 LP 里的贡献函数 */
  function buildNomogram(fit, data, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    const contrib = (f, v) => {
      if (f.kind === 'cont') return fit.beta[f.col] * v;
      const k = f.colOf[v];
      return k == null ? 0 : fit.beta[k];          // 参照水平贡献 0
    };
    const levelsOf = (f) => (f.kind === 'cont'
      ? [f.min, f.max]
      : f.levels);

    const info = data.factors.map((f) => {
      const ls = levelsOf(f);
      const cs = ls.map((v) => contrib(f, v));
      const lo = Math.min.apply(null, cs), hi = Math.max.apply(null, cs);
      return {
        f, levels: ls, contribs: cs, lo, hi,
        delta: Math.abs(hi - lo),
      };
    });
    const dmax = Math.max.apply(null, info.map((x) => x.delta)) || 1;
    info.forEach((x) => {
      x.score = x.delta / dmax * 100;
      /* 得分 0 的那端放左边：贡献最小 → 0 分 */
      x.scoreOf = (v) => {
        const c = contrib(x.f, v);
        return x.delta > 0 ? ((c - x.lo) / x.delta) * x.score : 0;
      };
    });

    const maxTotal = info.reduce((s, x) => s + x.score, 0);
    const lpMin = info.reduce((s, x) => s + x.lo, 0);
    const lpMax = info.reduce((s, x) => s + x.hi, 0);

    /* 概率轴：S(t) = exp(−H0(t)·exp(LP))，把给定的生存概率反解成总得分 */
    let h0 = 0;
    fit.H0.forEach((h) => { if (h.t <= o.predTime) h0 = h.cum; });
    const marks = [];
    if (h0 > 0) {
      [0.9, 0.8, 0.7, 0.5, 0.3, 0.1, 0.05].forEach((S) => {
        const lp = Math.log(-Math.log(S) / h0);
        const T = (lp - lpMin) / (lpMax - lpMin) * maxTotal;
        if (T >= -1e-6 && T <= maxTotal + 1e-6) marks.push({ label: String(S), T: Math.max(0, T) });
      });
    }

    /* 连续变量的刻度用 nice 值；分类直接用水平 */
    info.forEach((x) => {
      if (x.f.kind === 'cont') {
        const tks = niceTicks(x.f.min, x.f.max, 5);
        x.ticks = tks.filter((v) => v >= x.f.min - 1e-9 && v <= x.f.max + 1e-9);
        if (!x.ticks.length) x.ticks = [x.f.min, x.f.max];
        const sorted = x.f.values.slice().sort((a, b) => a - b);
        x.box = {
          q1: quantile(sorted, 0.25),
          med: quantile(sorted, 0.5),
          q3: quantile(sorted, 0.75),
          lo: sorted[0], hi: sorted[sorted.length - 1],
        };
        const iqr = x.box.q3 - x.box.q1;
        x.box.wLo = Math.max(x.box.lo, x.box.q1 - 1.5 * iqr);
        x.box.wHi = Math.min(x.box.hi, x.box.q3 + 1.5 * iqr);
      } else {
        x.ticks = x.levels.slice();
      }
    });

    return {
      fit, data, info, maxTotal, dmax, lpMin, lpMax, marks, predTime: o.predTime,
      n: data.n, events: data.events,
    };
  }

  /* ------------------------------ 密度估计 ------------------------------ */
  function kde(values, grid) {
    const n = values.length;
    if (n < 3) return grid.map(() => 0);
    const m = mean(values);
    let v = 0;
    for (let i = 0; i < n; i++) { const d = values[i] - m; v += d * d; }
    const sd = Math.sqrt(v / (n - 1)) || 1e-6;
    /* Silverman 经验带宽 */
    const bw = 1.06 * sd * Math.pow(n, -0.2) || 1e-6;
    const c = 1 / (n * bw * Math.sqrt(2 * Math.PI));
    return grid.map((x) => {
      let s = 0;
      for (let i = 0; i < n; i++) { const z = (x - values[i]) / bw; s += Math.exp(-0.5 * z * z); }
      return s * c;
    });
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(nomo, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const font = st.font;
    const pad = st.pad;
    /* 左侧标签列宽按最长因子名算：MGMT_promoter_status 这种长名用固定 96 会被裁掉 */
    const maxLabW = Math.max.apply(null, nomo.info.map((x) => textW(x.f.name, st.labelSize)));
    const labelW = Math.max(Number(st.labelW) || 0, maxLabW + 12);
    const x0 = pad + labelW;
    const axW = Math.max(180, Number(st.axisW) || DEFAULT_STYLE.axisW);

    /* 行高按因子类型累加 */
    let rows = 1;   // Points
    nomo.info.forEach((x) => { rows += 1; });
    rows += 1;      // Total Points
    if (nomo.marks.length) rows += 1;

    let contentH = st.rowH;                                    // Points
    nomo.info.forEach((x) => { contentH += x.f.kind === 'cont' ? st.contH : st.rowH + 12; });
    contentH += st.rowH;                                       // Total
    if (nomo.marks.length) contentH += st.rowH;

    const titleH = st.title ? st.titleSize + 14 : 0;
    const H = Math.max(200, Number(st.height) > 0 ? Number(st.height) : Math.ceil(pad * 2 + titleH + contentH + 4));
    const W = Math.max(360, Number(st.width) || DEFAULT_STYLE.width);

    let y = pad + titleH + st.rowH * 0.55;
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');
    if (st.title) {
      p.push('<text x="' + r1(W / 2) + '" y="' + r1(pad + st.titleSize) + '" font-family="' + esc(family(font))
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    const label = (txt) => p.push('<text x="' + r1(x0 - 8) + '" y="' + r1(y + 1)
      + '" font-family="' + esc(family(font)) + '" font-size="' + st.labelSize
      + '" fill="' + esc(st.axisColor) + '" text-anchor="end">' + esc(txt) + '</text>');
    const axis = (len) => p.push('<line x1="' + r1(x0) + '" y1="' + r1(y) + '" x2="' + r1(x0 + len)
      + '" y2="' + r1(y) + '" stroke="' + esc(st.axisColor) + '" stroke-width="' + st.lineWidth + '"/>');
    const tick = (x, lab, anchor) => {
      p.push('<line x1="' + r1(x) + '" y1="' + r1(y) + '" x2="' + r1(x) + '" y2="' + r1(y + st.tickLen)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="' + st.lineWidth + '"/>');
      if (lab != null) {
        p.push('<text x="' + r1(x) + '" y="' + r1(y + st.tickLen + st.tickSize + 2)
          + '" font-family="' + esc(family(font)) + '" font-size="' + st.tickSize
          + '" fill="' + esc(st.axisColor) + '" text-anchor="' + (anchor || 'middle') + '">'
          + esc(lab) + '</text>');
      }
    };

    /* Points */
    label('Points');
    axis(axW);
    [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100].forEach((v) => tick(x0 + (v / 100) * axW, String(v)));
    y += st.rowH;

    /* 各因子 */
    nomo.info.forEach((x) => {
      const f = x.f;
      const len = (x.score / 100) * axW;
      if (f.kind === 'cont') {
        /* 连续行的纵向排布（行高 contH=58）：
         *   云 22px → 间隙 → 箱线 9px → 轴 → 刻度标签
         * 轴固定在 y+36，云基线在轴上 14、箱线中心在轴上 7，三者不互相压。
         * 之前用「轴画在 y、云从 y+16.5 起」导致箱线跑到刻度上，整行糊成一团。 */
        const axisY = y + 40;
        const baseY = axisY - 17;
        const boxCy = axisY - 9;
        const pts = [];
        const N = 64;
        const grid = Array.from({ length: N }, (_, i) => f.min + (f.max - f.min) * i / (N - 1));
        const den = kde(f.values, grid);
        const dmax2 = Math.max.apply(null, den) || 1;
        grid.forEach((gv, i) => {
          const xx = x0 + (x.scoreOf(gv) / 100) * axW;
          const hh = (den[i] / dmax2) * st.cloudH;
          pts.push([xx, baseY - hh]);
        });
        if (st.showCloud) {
          let d = 'M' + r2(pts[0][0]) + ' ' + r2(baseY);
          pts.forEach((q) => { d += 'L' + r2(q[0]) + ' ' + r2(q[1]); });
          d += 'L' + r2(pts[pts.length - 1][0]) + ' ' + r2(baseY) + 'Z';
          p.push('<path d="' + d + '" fill="' + esc(st.cloudFill) + '" fill-opacity="' + st.cloudAlpha
            + '" stroke="' + esc(st.cloudEdge) + '" stroke-width="0.9" stroke-linejoin="round"/>');
        }
        if (st.showBox) {
          const bx = (v) => x0 + (x.scoreOf(v) / 100) * axW;
          const by = boxCy;
          p.push('<rect x="' + r2(bx(x.box.q1)) + '" y="' + r2(by - st.boxH / 2) + '" width="'
            + r2(Math.max(1, bx(x.box.q3) - bx(x.box.q1))) + '" height="' + st.boxH
            + '" fill="' + esc(st.boxFill) + '" stroke="' + esc(st.boxEdge) + '" stroke-width="0.9"/>');
          p.push('<line x1="' + r2(bx(x.box.med)) + '" y1="' + r2(by - st.boxH / 2) + '" x2="'
            + r2(bx(x.box.med)) + '" y2="' + r2(by + st.boxH / 2) + '" stroke="' + esc(st.boxEdge)
            + '" stroke-width="1.2"/>');
          p.push('<line x1="' + r2(bx(x.box.wLo)) + '" y1="' + r2(by) + '" x2="' + r2(bx(x.box.q1))
            + '" y2="' + r2(by) + '" stroke="' + esc(st.boxEdge) + '" stroke-width="0.9"/>');
          p.push('<line x1="' + r2(bx(x.box.q3)) + '" y1="' + r2(by) + '" x2="' + r2(bx(x.box.wHi))
            + '" y2="' + r2(by) + '" stroke="' + esc(st.boxEdge) + '" stroke-width="0.9"/>');
        }
        /* 标签与轴都落在 axisY 这一行 */
        p.push('<text x="' + r1(x0 - 8) + '" y="' + r1(axisY + 1) + '" font-family="' + esc(family(font))
          + '" font-size="' + st.labelSize + '" fill="' + esc(st.axisColor) + '" text-anchor="end">'
          + esc(f.name) + '</text>');
        p.push('<line x1="' + r1(x0) + '" y1="' + r1(axisY) + '" x2="' + r1(x0 + len) + '" y2="' + r1(axisY)
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="' + st.lineWidth + '"/>');
        x.ticks.forEach((v) => {
          const xx = x0 + (x.scoreOf(v) / 100) * axW;
          const lv = Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : String(v);
          p.push('<line x1="' + r1(xx) + '" y1="' + r1(axisY) + '" x2="' + r1(xx) + '" y2="'
            + r1(axisY + st.tickLen) + '" stroke="' + esc(st.axisColor) + '" stroke-width="' + st.lineWidth + '"/>');
          p.push('<text x="' + r1(xx) + '" y="' + r1(axisY + st.tickLen + st.tickSize + 2)
            + '" font-family="' + esc(family(font)) + '" font-size="' + st.tickSize
            + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + esc(lv) + '</text>');
        });
        y += st.contH;
      } else {
        label(f.name);
        axis(len);
        /* 分类水平：标签写在轴下方，按得分位置摆放，重叠时错行 */
        const marks = x.levels.map((lv) => ({
          x: x0 + (x.scoreOf(lv) / 100) * axW,
          lab: lv,
        }));
        let lastRight = -Infinity;
        marks.forEach((m) => {
          const w = textW(m.lab, st.catLabelSize);
          const clash = m.x - w / 2 < lastRight + 3;
          p.push('<line x1="' + r2(m.x) + '" y1="' + r2(y) + '" x2="' + r2(m.x) + '" y2="'
            + r2(y + st.tickLen) + '" stroke="' + esc(st.axisColor) + '" stroke-width="' + st.lineWidth + '"/>');
          p.push('<text x="' + r2(m.x) + '" y="' + r2(y + st.tickLen + st.catLabelSize + 2
            + (clash ? st.catLabelSize + 2 : 0)) + '" font-family="' + esc(family(font)) + '" font-size="'
            + st.catLabelSize + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + esc(m.lab) + '</text>');
          lastRight = m.x + w / 2;
        });
        y += st.rowH + 12;
      }
    });

    /* Total Points */
    label('Total Points');
    axis(axW);
    const totalTicks = niceTicks(0, nomo.maxTotal, 6);
    totalTicks.forEach((v) => tick(x0 + (v / (nomo.maxTotal || 1)) * axW, String(v)));
    y += st.rowH;

    /* 概率轴 */
    if (nomo.marks.length) {
      const unit = nomo.data.timeUnit === 'year' ? '-year' : nomo.data.timeUnit === 'month' ? '-month' : '-day';
      const axName = nomo.predTime + unit + ' survival';
      label(axName);
      const ms = nomo.marks.slice().sort((a, b) => a.T - b.T);
      const xs = ms.map((m) => x0 + (m.T / (nomo.maxTotal || 1)) * axW);
      p.push('<line x1="' + r1(Math.min.apply(null, xs)) + '" y1="' + r1(y) + '" x2="'
        + r1(Math.max.apply(null, xs)) + '" y2="' + r1(y) + '" stroke="' + esc(st.axisColor)
        + '" stroke-width="' + st.lineWidth + '"/>');
      let lastRight = -Infinity;
      ms.forEach((m, i) => {
        const w = textW(m.label, st.tickSize);
        const clash = xs[i] - w / 2 < lastRight + 3;
        tick(xs[i], m.label);
        if (clash) {
          p.push('<rect x="0" y="0" width="0" height="0" fill="none"/>');   // 占位，保持结构一致
        }
        lastRight = xs[i] + w / 2;
      });
      y += st.rowH;
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(nomo) {
    const lines = ['factor,level,points'];
    nomo.info.forEach((x) => {
      x.ticks.forEach((v) => {
        lines.push([x.f.name, String(v), x.scoreOf(v).toFixed(3)].join(','));
      });
    });
    lines.push('');
    lines.push('TotalPoints,' + nomo.maxTotal.toFixed(2));
    nomo.marks.forEach((m) => lines.push([nomo.predTime + 'd survival=' + m.label, m.T.toFixed(2)].join(',')));
    lines.push('');
    lines.push('n,' + nomo.n);
    lines.push('events,' + nomo.events);
    nomo.info.forEach((x) => {
      if (x.f.kind === 'cont') {
        lines.push(['beta:' + x.f.name, nomo.fit.beta[x.f.col].toFixed(5)].join(','));
      } else {
        x.levels.forEach((lv) => {
          const k = x.f.colOf[lv];
          lines.push(['beta:' + x.f.name + '=' + lv, (k == null ? 0 : nomo.fit.beta[k]).toFixed(5)].join(','));
        });
      }
    });
    return lines.join('\n');
  }

  root.RN = {
    DEFAULT_STYLE, DEFAULT_OPTS,
    parse, coxFit, buildNomogram, render, toCsv, kde, niceTicks, textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
