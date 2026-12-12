/* 列线图（nomogram）：Cox / Logistic 回归 → 变量得分轴 + 总分轴 + 概率轴
 *
 * 统计部分要自己实现：Cox 的偏似然用 Newton–Raphson 求 β（Breslow 处理 ties），
 * Logistic 用 IRLS。基线累积风险按 Breslow 估计，概率轴靠它反解。
 *
 * 得分换算遵循 rms::nomogram 的口径：
 *   1. 变量 j 的效应范围 Δ_j = |β_j| × (x_max − x_min)
 *   2. 取最大的 Δ 记为 100 分，其余按比例缩放 → 变量轴长度 ∝ 该变量的最大得分
 *   3. 总得分 T 与线性预测值的关系：LP = LP_min + T/100 × Δ_max
 *   4. 概率轴：把 P 反解成 LP，再换算成 Total Points 上的位置
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760,
    height: 0,
    rowH: 24,
    labelW: 118,
    axisW: 430,
    pad: 12,
    font: 'Arial',
    labelSize: 9.5,
    tickSize: 8.5,
    axisColor: '#333333',
    tickLen: 4,
    lineWidth: 1,
    showPoints: true,
    showTotal: true,
    showGrid: false,
    title: '',
    titleSize: 14,
    titleColor: '#1c2230',
    background: '#FFFFFF',
    /* 刻度文本：概率轴保留有效数字，得分轴整数 */
    probDigits: 2,
  };

  const DEFAULT_OPTS = {
    model: 'cox',              // cox | logist
    timeUnit: 'year',          // year | month | day
    times: [1, 3, 5],          // 生存时间点（年）
    probs: [0.9, 0.8, 0.7, 0.5, 0.3, 0.1, 0.01],
    predName: 'Risk',
    timeCol: 'time',
    statusCol: 'status',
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
  const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };

  /* 高斯消元解 A x = b（A 为方阵，就地覆写副本） */
  function solve(A, b) {
    const n = b.length;
    const M = A.map((row, i) => row.slice().concat([b[i]]));
    for (let c = 0; c < n; c++) {
      let piv = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      if (Math.abs(M[piv][c]) < 1e-12) return null;    // 奇异：多半是某列全同值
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

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    if (!rows || rows.length < 12) throw new Error('至少要有 12 行样本');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const col = (name) => head.findIndex((h) => h.toLowerCase() === name.toLowerCase());

    /* status 两种模型都要（Cox 当事件指示，Logistic 当结局），time 只有 Cox 要。
     * 之前把 si 的查找写在 cox 分支里，切到 logist 时 si 仍是 -1，整表被当成缺失剔光。 */
    const ti = col(o.timeCol);
    const si = col(o.statusCol);
    if (si < 0) throw new Error('找不到 status 列（当前列名：' + head.join('、') + '）');
    if (o.model === 'cox' && ti < 0) {
      throw new Error('Cox 模型需要 time 列（当前列名：' + head.join('、') + '）');
    }
    const factors = [];
    head.forEach((h, i) => {
      if (!h) return;
      if (i === ti || i === si) return;
      factors.push({ name: h, idx: i });
    });
    if (!factors.length) throw new Error('除 time/status 外没有预测因子列');

    const raw = rows.slice(1).filter((r) => r && r.length);
    const time = [];
    const status = [];
    const X = [];
    let dropped = 0;
    const div = o.timeUnit === 'month' ? 12 : o.timeUnit === 'day' ? 365.25 : 1;
    raw.forEach((r) => {
      /* status 列两种模型都读（Cox 当事件、Logistic 当结局）；time 只有 Cox 读 */
      const rawStatus = num(r[si]);
      const rawTime = o.model === 'cox' ? num(r[ti]) : 0;
      if (!isFinite(rawStatus) || (o.model === 'cox' && !isFinite(rawTime))) { dropped += 1; return; }
      const vals = factors.map((f) => num(r[f.idx]));
      if (vals.some((v) => !isFinite(v))) { dropped += 1; return; }
      /* 时间单位统一换算成年（Cox 的基线风险按年计） */
      time.push(rawTime / div);
      status.push(rawStatus > 0 ? 1 : 0);
      X.push(vals);
    });
    if (X.length < 12) throw new Error('有效样本不足（缺失行会被剔除）');
    const events = status.reduce((a, b) => a + b, 0);
    if (o.model === 'cox' && events < 5) throw new Error('事件数太少（<5），Cox 模型无法稳定估计');
    if (o.model === 'logist' && (events === 0 || events === X.length)) {
      throw new Error('status 列只有一个取值，无法做 Logistic 回归');
    }
    return {
      X, time, status, factors: factors.map((f) => f.name),
      n: X.length, p: factors.length, events, dropped,
      timeMax: Math.max.apply(null, time),
      names: head,
    };
  }

  /* ------------------------------ Cox 模型 ------------------------------ */
  /* Newton–Raphson 最大化 Breslow 偏似然。
   * 两个必要的稳健化：
   *   1) 先 z-score 标准化——riskScore 方差 40+、Gender 方差 0.2，不标准化时 Hessian 条件数上千，
   *      第一步就会跳出去、后面 exp 溢出成 NaN；标准化后对角统一在 n/4 量级。
   *   2) 步长折半（line search）——偏似然不是全局凹的，整步走会让对数似然反降。
   * 最后 β 除回标准差，仍在原始尺度上解释（HR = exp(β)）。 */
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
      for (let i = 0; i < n; i++) eta[i] = dot(beta, Z[i]);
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
        /* 同时间的一整组先进风险集（Breslow），再累加该组事件 */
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
      if (!step) throw new Error('Cox 模型 Hessian 奇异：某列可能在所有样本上取值相同，或与其他列完全共线');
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
      const mx = Math.max.apply(null, step.map(Math.abs)) * s;
      if (mx < 1e-9) { converged = true; break; }
    }

    const betaRaw = beta.map((b, j) => b / sd[j]);

    /* Breslow 基线累积风险：H0(t) = Σ_{t_k ≤ t} d_k / Σ_{j∈R_k} exp(βx_j) */
    const orderUp = Array.from({ length: n }, (_, i) => i).sort((a, b) => time[a] - time[b]);
    const etaRaw = X.map((row) => dot(betaRaw, row));
    let emaxRaw = -Infinity;
    for (let i = 0; i < n; i++) if (etaRaw[i] > emaxRaw) emaxRaw = etaRaw[i];
    const H0 = [];
    let cum = 0;
    let i = 0;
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
      type: 'cox', beta: betaRaw, intercept: 0, H0,
      n, p, events: status.reduce((a, b) => a + b, 0),
      converged, iter, loglik: cur.loglik, mu, sd,
    };
  }

  /* ------------------------------ Logistic ------------------------------ */
  function logistFit(X, y) {
    const n = X.length, p0 = X[0].length;
    const mu = [], sd = [];
    for (let j = 0; j < p0; j++) {
      let m = 0;
      for (let i = 0; i < n; i++) m += X[i][j];
      m /= n;
      let v = 0;
      for (let i = 0; i < n; i++) { const d = X[i][j] - m; v += d * d; }
      v /= n;
      mu.push(m); sd.push(Math.sqrt(v) || 1);
    }
    const Z = X.map((row) => [1].concat(row.map((val, j) => (val - mu[j]) / sd[j])));
    const p = p0 + 1;
    let b = new Array(p).fill(0);
    for (let iter = 0; iter < 60; iter++) {
      const g = new Array(p).fill(0);
      const H = Array.from({ length: p }, () => new Array(p).fill(0));
      for (let i = 0; i < n; i++) {
        const eta = dot(b, Z[i]);
        const muI = 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, eta))));
        const w = Math.max(1e-6, muI * (1 - muI));
        const res = y[i] - muI;
        for (let a = 0; a < p; a++) {
          g[a] += res * Z[i][a];
          for (let c = 0; c < p; c++) H[a][c] += w * Z[i][a] * Z[i][c];
        }
      }
      const step = solve(H, g);
      if (!step) throw new Error('Logistic 模型 Hessian 奇异：可能某列全同值，或数据出现完全分离');
      b = b.map((v, k) => v + step[k]);
      if (Math.max.apply(null, step.map(Math.abs)) < 1e-9) break;
    }
    /* 截距要按未标准化的尺度还原：β0_raw = b0 − Σ β_j μ_j / sd_j */
    const betaRaw = b.slice(1).map((v, j) => v / sd[j]);
    const intercept = b[0] - betaRaw.reduce((s, bj, j) => s + bj * mu[j], 0);
    return {
      type: 'logist', beta: betaRaw, intercept, n, p: p0,
      events: y.reduce((a, c) => a + c, 0), converged: true, mu, sd,
    };
  }

  /* ------------------------------ 列线图构建 ------------------------------ */
  function niceTicks(min, max, n) {
    if (!(max > min)) return [min];
    const raw = (max - min) / (n || 5);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-6; v += step) out.push(Math.abs(v) < 1e-12 ? 0 : v);
    return out;
  }

  function buildNomogram(fit, data, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    const p = fit.p;
    const mins = [], maxs = [], deltas = [];
    for (let j = 0; j < p; j++) {
      const col = data.X.map((r) => r[j]);
      const mn = Math.min.apply(null, col), mx = Math.max.apply(null, col);
      mins.push(mn); maxs.push(mx);
      deltas.push(Math.abs(fit.beta[j]) * (mx - mn));
    }
    const dmax = Math.max.apply(null, deltas) || 1;
    const scores = deltas.map((d) => d / dmax * 100);          // 每个变量的满分
    const maxTotal = scores.reduce((a, b) => a + b, 0);

    /* LP 的最小值：每个变量取使 βx 最小的那一端 */
    let lpMin = 0;
    for (let j = 0; j < p; j++) {
      lpMin += Math.min(fit.beta[j] * mins[j], fit.beta[j] * maxs[j]);
    }
    const lpOfTotal = (T) => lpMin + (T / 100) * dmax;

    /* 变量的刻度：唯一值 ≤6 就用原值（分类），否则取 nice 刻度 */
    const factors = data.factors.map((name, j) => {
      const col = data.X.map((r) => r[j]);
      const uniq = Array.from(new Set(col)).sort((a, b) => a - b);
      const ticks = uniq.length <= 6 ? uniq : niceTicks(mins[j], maxs[j], 5);
      const isInt = ticks.every((v) => Math.abs(v - Math.round(v)) < 1e-9);
      return {
        name, j, min: mins[j], max: maxs[j], beta: fit.beta[j],
        score: scores[j], ticks, isInt,
        scoreOf: (x) => ((fit.beta[j] >= 0 ? (x - mins[j]) : (maxs[j] - x)) / ((maxs[j] - mins[j]) || 1)) * scores[j],
      };
    });

    /* 概率轴：把 P 反解成总得分位置 */
    const axes = [];
    const probDigits = o.probs.some((v) => v < 0.1) ? 2 : 1;
    if (fit.type === 'cox') {
      o.times.forEach((t) => {
        /* 基线累积风险：取 ≤ t 的最大 H0 */
        let h0 = 0;
        fit.H0.forEach((h) => { if (h.t <= t) h0 = h.cum; });
        if (!(h0 > 0)) return;
        const marks = [];
        /* 刻度值是**生存概率** S（不是死亡概率）：S 越高对应分数越低，
         * 所以高值落在轴左侧、0.01 落在右侧——与原平台一致。 */
        o.probs.forEach((S) => {
          if (!(S > 0 && S < 1)) return;
          const lp = Math.log(-Math.log(S) / h0);
          const T = (lp - lpMin) / dmax * 100;
          if (T >= -1e-6 && T <= maxTotal + 1e-6) marks.push({ label: String(S), T: Math.max(0, T) });
        });
        if (marks.length) axes.push({ name: t + '-year survival', t, marks });
      });
    } else {
      const marks = [];
      o.probs.forEach((P) => {
        if (!(P > 0 && P < 1)) return;
        const lp = Math.log(P / (1 - P)) - fit.intercept;
        const T = (lp - lpMin) / dmax * 100;
        if (T >= -1e-6 && T <= maxTotal + 1e-6) marks.push({ label: String(P), T: Math.max(0, T) });
      });
      if (marks.length) axes.push({ name: o.predName || 'Risk', marks });
    }

    return {
      fit, factors, maxTotal, dmax, lpMin, lpOfTotal, axes,
      n: data.n, events: data.events, model: fit.type,
      totalTicks: niceTicks(0, maxTotal, 6),
    };
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(nomo, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const font = st.font;
    const nRows = (st.showPoints ? 1 : 0) + nomo.factors.length + (st.showTotal ? 1 : 0) + nomo.axes.length;
    const Wraw = Math.max(420, Number(st.width) || DEFAULT_STYLE.width);
    const H = Math.max(160, Number(st.height) || (st.pad * 2 + nRows * st.rowH + (st.title ? st.titleSize + 16 : 0) + 16));
    const x0 = st.pad + st.labelW;
    const axW = Math.min(st.axisW, Wraw - x0 - st.pad - 8);
    /* 轴长被 st.axisW 卡住时，画布比内容宽出一大截，右侧只剩白边（实测 25%）。
     * 收到「轴末端 + 边距」，但至少容得下标题，否则居中标题会被裁。 */
    const titleNeed = st.title ? String(st.title).length * st.titleSize + st.pad * 2 : 0;
    const W = Math.min(Wraw, Math.max(Math.ceil(x0 + axW + st.pad + 8), Math.ceil(titleNeed)));
    let y = st.pad + (st.title ? st.titleSize + 14 : 0) + st.rowH * 0.4;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');
    if (st.title) {
      p.push('<text x="' + r1(W / 2) + '" y="' + r1(st.pad + st.titleSize) + '" font-family="' + esc(family(font))
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    function rowLabel(text) {
      p.push('<text x="' + r1(x0 - 8) + '" y="' + r1(y + 1) + '" font-family="' + esc(family(font))
        + '" font-size="' + st.labelSize + '" fill="' + esc(st.axisColor) + '" text-anchor="end">'
        + esc(text) + '</text>');
    }
    function axisLine(len) {
      p.push('<line x1="' + r1(x0) + '" y1="' + r1(y) + '" x2="' + r1(x0 + len) + '" y2="' + r1(y)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="' + st.lineWidth + '"/>');
    }
    function tickAt(x, label, anchorMiddle, rowOffset) {
      p.push('<line x1="' + r1(x) + '" y1="' + r1(y) + '" x2="' + r1(x) + '" y2="' + r1(y + st.tickLen)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="' + st.lineWidth + '"/>');
      if (label == null) return;
      const dy = (rowOffset || 0) * (st.tickSize + 2);
      p.push('<text x="' + r1(x) + '" y="' + r1(y + st.tickLen + st.tickSize + 2 + dy)
        + '" font-family="' + esc(family(font)) + '" font-size="' + st.tickSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="' + (anchorMiddle ? 'middle' : 'start') + '">'
        + esc(label) + '</text>');
    }

    /* Points 轴：0–100 */
    if (st.showPoints) {
      rowLabel('Points');
      axisLine(axW);
      [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100].forEach((v) => {
        tickAt(x0 + (v / 100) * axW, String(v), true);
      });
      y += st.rowH;
    }

    /* 各预测因子：轴长 = 该变量满分占 100 的比例。
     * 贡献很小的变量轴会很短（Grade 在 logit 里只占 1.3 分 ≈ 8px），
     * 刻度标签必然叠在一起——这里保留首尾、跳过中间重叠项，不放大轴长，
     * 免得「轴长 ∝ 重要性」这条读图规则被破坏。 */
    nomo.factors.forEach((f) => {
      rowLabel(f.name);
      const len = (f.score / 100) * axW;
      axisLine(len);
      const marks = f.ticks.map((v) => ({
        x: x0 + (f.scoreOf(v) / 100) * axW,
        lab: f.isInt ? String(Math.round(v)) : (Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(1)),
      }));
      const placed = [];
      marks.forEach((m, i) => {
        const w = textW(m.lab, st.tickSize);
        const clash = placed.some((q) => Math.abs(q.x - m.x) < (q.w + w) / 2 + 2);
        const edge = i === 0 || i === marks.length - 1;
        if (clash && !edge) return;
        tickAt(m.x, m.lab, true);
        placed.push({ x: m.x, w });
      });
      y += st.rowH;
    });

    /* Total Points：0 – maxTotal，独立缩放到整轴宽 */
    if (st.showTotal) {
      rowLabel('Total Points');
      axisLine(axW);
      nomo.totalTicks.forEach((v) => {
        const x = x0 + (v / (nomo.maxTotal || 1)) * axW;
        tickAt(x, String(Math.abs(v) < 1e-9 ? 0 : Math.round(v * 10) / 10), true);
      });
      y += st.rowH;
    }

    /* 概率轴：刻度落在 Total Points 的对应位置上 */
    nomo.axes.forEach((ax) => {
      rowLabel(ax.name);
      if (!ax.marks.length) { y += st.rowH; return; }
      /* 概率刻度在对数尺度上疏密不均（0.7/0.8/0.9 挤在右端），
       * 相邻标签会叠——间距不够就把后一个下移一行，不缩小字号。 */
      const marks = ax.marks.slice().sort((a, b) => a.T - b.T);
      const xs = marks.map((m) => x0 + (m.T / (nomo.maxTotal || 1)) * axW);
      p.push('<line x1="' + r1(Math.min.apply(null, xs)) + '" y1="' + r1(y) + '" x2="'
        + r1(Math.max.apply(null, xs)) + '" y2="' + r1(y) + '" stroke="' + esc(st.axisColor)
        + '" stroke-width="' + st.lineWidth + '"/>');
      let lastRight = -Infinity;
      marks.forEach((m, i) => {
        const w = textW(m.label, st.tickSize);
        const clash = xs[i] - w / 2 < lastRight + 3;
        tickAt(xs[i], m.label, true, clash ? 1 : 0);
        lastRight = clash ? xs[i] + w / 2 : xs[i] + w / 2;
      });
      y += st.rowH;
    });

    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 导出 ------------------------------ */
  function toCsv(nomo) {
    const lines = ['factor,level,points'];
    nomo.factors.forEach((f) => {
      f.ticks.forEach((v) => {
        lines.push([f.name, (f.isInt ? String(Math.round(v)) : v.toFixed(2)), f.scoreOf(v).toFixed(3)].join(','));
      });
    });
    lines.push('');
    lines.push('TotalPoints,' + nomo.maxTotal.toFixed(2));
    nomo.axes.forEach((ax) => {
      ax.marks.forEach((m) => lines.push([ax.name + '=' + m.label, m.T.toFixed(2)].join(',')));
    });
    lines.push('');
    lines.push('model,' + nomo.model);
    lines.push('n,' + nomo.n);
    lines.push('events,' + nomo.events);
    nomo.factors.forEach((f) => lines.push(['beta:' + f.name, f.beta.toFixed(5)].join(',')));
    return lines.join('\n');
  }

  root.NM = {
    DEFAULT_STYLE, DEFAULT_OPTS,
    parse, coxFit, logistFit, buildNomogram, render, toCsv, niceTicks, textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
