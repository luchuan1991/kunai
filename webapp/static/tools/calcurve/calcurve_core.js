/* 校准曲线（Calibration curve）
 *
 * 两种模型：
 *   cox      → 生存概率校准（x=预测 t 时点生存概率，y=该分箱内 KM 观测生存概率）
 *   logistic → 事件概率校准（x=预测概率，y=该分箱内实际事件率）
 *
 * 做法对应 R rms::calibrate 的「apparent」曲线：模型在训练集上拟合，再按预测值分箱，
 * 每箱比较「平均预测」与「观测」，并给观测值的 95% 置信区间。
 * 额外的 bootstrap 曲线是「用重采样模型给原样本打分、按原样本观测」的 B 次平均，
 * 与 rms 的 optimism 校正不完全等价，说明页写清了差别。
 */
(function (root) {
  'use strict';

  /* ------------------------------ 工具 ------------------------------ */
  function num(v) {
    if (v == null) return NaN;
    const s = String(v).trim();
    if (s === '' || /^(na|nan|null|none|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function isNumStr(v) {
    const s = String(v == null ? '' : v).trim();
    return s !== '' && /^[-+]?\d*\.?\d+([eE][-+]?\d+)?$/.test(s);
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function r1(v) { return Math.round(v * 10) / 10; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function r3(v) { return Math.round(v * 1000) / 1000; }
  function textW(s, size) {
    const str = String(s == null ? '' : s);
    let w = 0;
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!\[\]()]/.test(ch)) w += size * 0.30;
      else if (/[A-Z0-9mwMW]/.test(ch)) w += size * 0.66;
      else w += size * 0.53;
    }
    return w;
  }
  function niceTicks(lo, hi, n) {
    if (!(isFinite(lo) && isFinite(hi)) || hi <= lo) return [lo];
    const raw = (hi - lo) / Math.max(1, n);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    /* norm 略大于 1（如 1.07）时仍取 1 而不是跳到 2，否则 0–0.75 这种范围
     * 会退化成 0.2 的步长、刻度只剩 4 个，与原图（0.0–0.7 每 0.1 一格）对不上。 */
    const step = (norm <= 1.2 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 3 ? 3
      : norm <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Math.abs(v) < step * 1e-6 ? 0 : Math.round(v * 1e6) / 1e6);
    }
    return out;
  }
  function solve(A, b) {
    const n = b.length;
    const M = A.map((row, i) => row.slice().concat([b[i]]));
    for (let c = 0; c < n; c++) {
      let piv = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      if (Math.abs(M[piv][c]) < 1e-14) return null;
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
  function dot(a, b) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }

  /* Wilson 区间（比例） */
  function wilson(k, n, z) {
    const zz = z || 1.959964;
    if (!n) return [0, 0];
    const p = k / n;
    const d = 1 + zz * zz / n;
    const c = (p + zz * zz / (2 * n)) / d;
    const h = zz * Math.sqrt(p * (1 - p) / n + zz * zz / (4 * n * n)) / d;
    return [Math.max(0, c - h), Math.min(1, c + h)];
  }

  const DEFAULT_OPTS = {
    model: 'cox',
    timeUnit: 'year',
    horizon: 3,
    groupCol: '',        // 留空 = 不分曲线
    sampleCol: '', timeCol: '', statusCol: '',
    bins: 20,            // 每个区间的样本数
    boot: 0,             // 重采样次数（0 = 只画 apparent）
    seed: 42,
  };

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    if (!rows || rows.length < 8) throw new Error('数据太少：至少需要 8 行（含表头）');
    const hasHead = !isNumStr(rows[0][1]) || !isNumStr(rows[0][2]);
    const head = hasHead ? rows[0].map((s) => String(s == null ? '' : s).trim())
      : rows[0].map((_, i) => 'col' + (i + 1));
    const body = hasHead ? rows.slice(1) : rows;
    const lower = head.map((h) => h.toLowerCase());
    const pick = (name, patterns, fallback) => {
      if (name) {
        const k = head.findIndex((h) => h.toLowerCase() === String(name).toLowerCase());
        if (k >= 0) return k;
        throw new Error('找不到列「' + name + '」，当前列名：' + head.join('、'));
      }
      for (let i = 0; i < lower.length; i++) if (patterns.some((p) => p.test(lower[i]))) return i;
      return fallback;
    };
    const pi = pick(o.sampleCol, [/^(sample|sampleid|sample_id|id|name|patient)$/], 0);
    const si = pick(o.statusCol, [/^(status|os|event|dead|death|outcome|y)$/], 2);
    const ti = o.model === 'logistic' ? -1
      : pick(o.timeCol, [/^(time|os\.time|os_time|survival_time|month|days?)$/], 1);
    const gi = o.groupCol ? pick(o.groupCol, [], -1) : -1;

    /* 协变量：除样本/时间/状态/分组外的所有列 */
    const covIdx = [];
    for (let c = 0; c < head.length; c++) {
      if (c === pi || c === ti || c === si || c === gi) continue;
      if (!head[c]) continue;
      covIdx.push(c);
    }
    if (!covIdx.length) throw new Error('没有可用的自变量列（除样本/时间/状态/分组之外的列）');
    if (o.model === 'cox' && ti < 0) throw new Error('Cox 模型需要生存时间列');

    const unitDiv = o.timeUnit === 'year' ? 365.25 : o.timeUnit === 'month' ? 30.44 : 1;

    /* 协变量类型：有非数字内容 → 分类（做哑变量，参照水平取首次出现的值） */
    const vars = covIdx.map((c) => {
      const raw = body.map((r) => String(r[c] == null ? '' : r[c]).trim());
      const textCnt = raw.filter((v) => v !== '' && !isNumStr(v)).length;
      const uniq = [];
      raw.forEach((v) => { if (v !== '' && uniq.indexOf(v) < 0) uniq.push(v); });
      if (textCnt > 0 || uniq.length <= 2) {
        /* 只有两三个取值的数值列也当分类：0/1 编码的性别、1/2 编码的治疗组 */
        const lv = uniq.slice(0, 12);
        return { col: c, name: head[c], kind: 'cat', levels: lv };
      }
      return { col: c, name: head[c], kind: 'cont' };
    });
    /* 展开成设计矩阵列 */
    const designCols = [];
    vars.forEach((v, vi) => {
      if (v.kind === 'cont') designCols.push({ vi, level: null, name: v.name });
      else v.levels.slice(1).forEach((lv) => designCols.push({ vi, level: lv, name: v.name + '=' + lv }));
    });
    if (!designCols.length) throw new Error('所有自变量都是单水平，无法建模');

    const samples = [], time = [], status = [], grp = [], X = [];
    let dropped = 0;
    body.forEach((r) => {
      if (!r || r.every((v) => String(v == null ? '' : v).trim() === '')) return;
      const sv = num(r[si]);
      const tv = o.model === 'cox' ? num(r[ti]) : 0;
      if (!isFinite(sv)) { dropped += 1; return; }
      if (o.model === 'cox' && (!isFinite(tv) || tv < 0)) { dropped += 1; return; }
      const row = new Array(designCols.length).fill(0);
      let ok = true;
      vars.forEach((v, vi) => {
        const raw = String(r[v.col] == null ? '' : r[v.col]).trim();
        if (v.kind === 'cont') {
          const x = num(raw);
          if (!isFinite(x)) { ok = false; return; }
          const k = designCols.findIndex((d) => d.vi === vi && d.level === null);
          row[k] = x;
        } else {
          const k = designCols.findIndex((d) => d.vi === vi && d.level === raw);
          if (k >= 0) row[k] = 1;
        }
      });
      if (!ok) { dropped += 1; return; }
      samples.push(String(r[pi] == null ? '' : r[pi]).trim() || ('S' + (samples.length + 1)));
      time.push(o.model === 'cox' ? tv / unitDiv : 0);
      status.push(sv > 0 ? 1 : 0);
      grp.push(gi >= 0 ? String(r[gi] == null ? '' : r[gi]).trim() : 'All');
      X.push(row);
    });
    if (time.length < 15) throw new Error('有效样本只有 ' + time.length + ' 例，校准曲线至少要 15 例');
    const events = status.reduce((a, b) => a + b, 0);
    if (o.model === 'cox' && events < 5) throw new Error('事件数只有 ' + events + ' 例，Cox 模型不稳定');
    if (o.model === 'logistic' && (events < 5 || events === status.length)) {
      throw new Error('Logistic 需要两类都有（当前事件 ' + events + '/' + status.length + '）');
    }

    const groups = [];
    grp.forEach((g) => { if (groups.indexOf(g) < 0) groups.push(g); });

    return {
      head, samples, time, status, grp, X, n: time.length, events, dropped,
      vars, designCols, groups, groupName: gi >= 0 ? head[gi] : '',
      model: o.model, timeUnit: o.timeUnit, unitDiv,
      tMax: o.model === 'cox' ? Math.max.apply(null, time) : 0,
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
      for (let i = 0; i < n; i++) eta[i] = dot(beta, Z[i]);
      let emax = -Infinity;
      for (let i = 0; i < n; i++) if (eta[i] > emax) emax = eta[i];
      const w = new Array(n);
      for (let i = 0; i < n; i++) w[i] = Math.exp(eta[i] - emax);
      const U = new Array(p).fill(0);
      const H = Array.from({ length: p }, () => new Array(p).fill(0));
      const rX = new Array(p).fill(0);
      const rXX = Array.from({ length: p }, () => new Array(p).fill(0));
      let rW = 0, ll = 0, i = 0;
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
    for (let iter = 0; iter < (maxIter || 40); iter++) {
      const negH = cur.H.map((row) => row.map((v) => -v));
      const step = solve(negH, cur.U);
      if (!step) throw new Error('Hessian 奇异：可能有自变量在所有样本上取值相同，或与其他列完全共线');
      let s = 1, ok = false;
      for (let t = 0; t < 14; t++) {
        const cand = beta.map((v, k) => v + s * step[k]);
        const ev = evaluate(cand);
        if (!(ev.loglik !== ev.loglik) && ev.loglik >= cur.loglik - 1e-9) {
          beta = cand; cur = ev; ok = true; break;
        }
        s /= 2;
      }
      if (!ok) break;
      if (Math.max.apply(null, step.map(Math.abs)) * s < 1e-10) break;
    }
    const betaRaw = beta.map((b, j) => b / sd[j]);
    return { beta: betaRaw, mu, sd, p };
  }

  /* Breslow 基线累积风险 H0(t) */
  function baselineH0(X, time, status, beta, t) {
    const n = time.length;
    const eta = X.map((row) => dot(beta, row));
    let emax = -Infinity;
    for (let i = 0; i < n; i++) if (eta[i] > emax) emax = eta[i];
    const w = eta.map((e) => Math.exp(e - emax));
    const mk = Array.from(new Set(time.filter((_, i) => status[i] === 1))).sort((a, b) => a - b);
    let cum = 0;
    for (let k = 0; k < mk.length; k++) {
      const tk = mk[k];
      if (tk > t) break;
      let d = 0, rs = 0;
      for (let i = 0; i < n; i++) {
        if (time[i] >= tk) rs += w[i];
        if (time[i] === tk && status[i] === 1) d += 1;
      }
      if (rs > 0) cum += d / (rs * Math.exp(emax));
    }
    return cum;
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
        const w = Math.max(1e-8, muI * (1 - muI));
        const res = y[i] - muI;
        for (let a = 0; a < p; a++) {
          g[a] += res * Z[i][a];
          for (let c = 0; c < p; c++) H[a][c] += w * Z[i][a] * Z[i][c];
        }
      }
      const step = solve(H, g);
      if (!step) throw new Error('Logistic Hessian 奇异：可能存在完全分离（某变量一取某值就必发生/必不发生）');
      b = b.map((v, k) => v + step[k]);
      if (Math.max.apply(null, step.map(Math.abs)) < 1e-9) break;
    }
    const betaRaw = b.slice(1).map((v, j) => v / sd[j]);
    const intercept = b[0] - betaRaw.reduce((s, bj, j) => s + bj * mu[j], 0);
    return { beta: betaRaw, intercept, mu, sd };
  }

  /* ------------------------------ 预测 ------------------------------ */
  function predict(d, fit, t) {
    if (d.model === 'logistic') {
      return d.X.map((row) => {
        const eta = fit.intercept + dot(fit.beta, row);
        return 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, eta))));
      });
    }
    const h0 = baselineH0(d.X, d.time, d.status, fit.beta, t);
    return d.X.map((row) => Math.exp(-h0 * Math.exp(dot(fit.beta, row))));
  }

  /* 单组 KM 在 t 时点的 S 与 95%CI（log-log） */
  function kmAt(time, status, t) {
    const idx = time.map((v, i) => i).sort((a, b) => time[a] - time[b]);
    const n = time.length;
    let s = 1, cum = 0, i = 0;
    while (i < n) {
      const tt = time[idx[i]];
      if (tt > t) break;
      let j = i, dd = 0;
      while (j < n && time[idx[j]] === tt) { if (status[idx[j]]) dd += 1; j += 1; }
      const atRisk = n - i;
      if (dd > 0) {
        s *= (1 - dd / atRisk);
        if (atRisk - dd > 0) cum += dd / (atRisk * (atRisk - dd));
      }
      i = j;
    }
    const se = Math.sqrt(cum);
    let lo = 0, hi = 1;
    if (s > 0 && s < 1 && se > 0) {
      const w = 1.959964 * se / Math.abs(Math.log(s));
      lo = Math.max(0, Math.min(1, Math.pow(s, Math.exp(w))));
      hi = Math.max(0, Math.min(1, Math.pow(s, Math.exp(-w))));
    } else if (s <= 0) { lo = 0; hi = 0; } else { lo = 1; hi = 1; }
    return { s, lo, hi, n };
  }

  /* 把一组样本按预测值排序后切箱，返回每箱的 (预测均值, 观测值, CI) */
  function binCurve(pred, d, idx, t, perBin) {
    const sorted = idx.slice().sort((a, b) => pred[a] - pred[b]);
    /* 箱数 = 组内样本 / 每箱样本，但夹在 4–10 之间：
     * 少于 4 个点看不出形状，多于 10 个点每箱就剩几例、区间宽到没有信息量。 */
    const m = Math.max(5, Math.round(perBin));
    const nb = Math.max(4, Math.min(10, Math.round(sorted.length / m)));
    const size = Math.ceil(sorted.length / nb);
    const pts = [];
    for (let k = 0; k < sorted.length; k += size) {
      const chunk = sorted.slice(k, k + size);
      if (!chunk.length) continue;
      const px = chunk.reduce((s, i) => s + pred[i], 0) / chunk.length;
      if (d.model === 'logistic') {
        const ev = chunk.reduce((s, i) => s + d.status[i], 0);
        const ci = wilson(ev, chunk.length);
        pts.push({ x: px, y: ev / chunk.length, lo: ci[0], hi: ci[1], n: chunk.length, events: ev });
      } else {
        const tt = chunk.map((i) => d.time[i]);
        const ss = chunk.map((i) => d.status[i]);
        const km = kmAt(tt, ss, t);
        pts.push({ x: px, y: km.s, lo: km.lo, hi: km.hi, n: chunk.length,
          events: ss.reduce((a, b) => a + b, 0) });
      }
    }
    return pts;
  }

  /* ------------------------------ 主流程 ------------------------------ */
  function build(rows, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    const d = parse(rows, o);
    /* d.time 已经除过 unitDiv（换成 年/月/日），所以时点 t 也用同一尺度，不再乘回去。
     * 之前乘了 unitDiv，t=1 年变成 365 天去和「年」比，所有概率都塌到 0。 */
    const t = d.model === 'cox' ? Number(o.horizon) : 0;
    if (d.model === 'cox' && !(t > 0)) throw new Error('评估时点必须大于 0');

    const fit = d.model === 'logistic' ? logistFit(d.X, d.status) : coxFit(d.X, d.time, d.status);
    const pred = predict(d, fit, t);

    const perBin = Number(o.bins) > 0 ? Number(o.bins) : 20;
    const curves = [];
    const gset = d.groups.length ? d.groups : ['All'];
    gset.forEach((g) => {
      const idx = [];
      d.grp.forEach((v, i) => { if (v === g) idx.push(i); });
      if (idx.length < 10) return;
      curves.push({ name: g, n: idx.length, pts: binCurve(pred, d, idx, t, perBin) });
    });
    if (!curves.length) throw new Error('每组样本都少于 10 例，分不了箱');

    /* 可选 bootstrap：重采样 → 重新拟合 → 给原样本打分 → 原样本观测，B 次平均 */
    let boot = null;
    const B = Math.max(0, Math.min(1000, Math.round(Number(o.boot) || 0)));
    if (B > 0 && typeof o.onProgress === 'function') o.onProgress(0, B);
    if (B > 0) {
      let seed = Number(o.seed) || 42;
      const rnd = () => {
        seed = (seed * 1103515245 + 12345) & 0x7fffffff;
        return seed / 0x7fffffff;
      };
      const acc = curves.map((c) => c.pts.map(() => ({ x: 0, y: 0, k: 0 })));
      let done = 0;
      for (let b = 0; b < B; b++) {
        const pickIdx = [];
        for (let i = 0; i < d.n; i++) pickIdx.push(Math.floor(rnd() * d.n));
        const Xb = pickIdx.map((i) => d.X[i]);
        const tb = pickIdx.map((i) => d.time[i]);
        const sb = pickIdx.map((i) => d.status[i]);
        try {
          const fb = d.model === 'logistic' ? logistFit(Xb, sb) : coxFit(Xb, tb, sb);
          /* bootstrap 模型给**原样本**打分 */
          let predB;
          if (d.model === 'logistic') {
            predB = d.X.map((row) => {
              const eta = fb.intercept + dot(fb.beta, row);
              return 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, eta))));
            });
          } else {
            const h0 = baselineH0(Xb, tb, sb, fb.beta, t);
            predB = d.X.map((row) => Math.exp(-h0 * Math.exp(dot(fb.beta, row))));
          }
          /* 必须按「这次重采样模型自己的预测值」重新分箱。
           * 若沿用 apparent 的分箱，同一箱里的样本完全相同、观测值也相同，
           * bootstrap 曲线会和实线严丝合缝地重合，等于没算。 */
          curves.forEach((c, ci) => {
            const idx = [];
            d.grp.forEach((v, i) => { if (v === c.name) idx.push(i); });
            const sorted = idx.slice().sort((x, y) => predB[x] - predB[y]);
            const nb = c.pts.length;
            const size = Math.ceil(sorted.length / nb);
            for (let k = 0; k < nb; k++) {
              const chunk = sorted.slice(k * size, k * size + size);
              if (!chunk.length) continue;
              const px = chunk.reduce((sum, i) => sum + predB[i], 0) / chunk.length;
              let py;
              if (d.model === 'logistic') {
                py = chunk.reduce((sum, i) => sum + d.status[i], 0) / chunk.length;
              } else {
                py = kmAt(chunk.map((i) => d.time[i]), chunk.map((i) => d.status[i]), t).s;
              }
              acc[ci][k].y += py;
              acc[ci][k].x = (acc[ci][k].x || 0) + px;
              acc[ci][k].k += 1;
            }
          });
        } catch (e) { /* 个别重采样拟合失败就跳过，不影响整体 */ }
        done += 1;
        if (typeof o.onProgress === 'function' && (done % 20 === 0 || done === B)) o.onProgress(done, B);
      }
      boot = curves.map((c, ci) => c.pts.map((pt, k) => {
        const a = acc[ci][k];
        return { x: a.k ? a.x / a.k : pt.x, y: a.k ? a.y / a.k : NaN };
      }));
    }

    const meanPred = pred.reduce((a, c) => a + c, 0) / (pred.length || 1);
    return {
      data: d, fit, pred, meanPred, t, curves, boot, B, perBin,
      horizon: Number(o.horizon),
      tOutOfRange: d.model === 'cox' && t > d.tMax,
      coefs: d.designCols.map((c, j) => ({
        name: c.name, beta: d.model === 'logistic' ? fit.beta[j] : fit.beta[j],
        hr: d.model === 'logistic' ? Math.exp(fit.beta[j]) : Math.exp(fit.beta[j]),
      })),
      intercept: d.model === 'logistic' ? fit.intercept : 0,
    };
  }

  /* ------------------------------ 出图 ------------------------------ */
  const DEFAULT_STYLE = {
    width: 560, height: 430,
    pad: 16,
    font: 'Arial',
    title: '',
    titleSize: 13,
    axisLabelSize: 11.5,
    axisSize: 10,
    legendSize: 10,
    legendTitleSize: 11,
    xLabel: 'Predicted probability',
    yLabel: 'Observed probability',
    xMax: 0, yMax: 0,          // 0 = 自动
    lineWidth: 1.6,
    pointR: 3,
    errW: 1.2,
    showErr: true,
    showLine: true,
    showBoot: false,
    bootDash: '4 3',
    colors: ['#D19E63', '#9829AF', '#2E8B57', '#C0392B', '#3B6FB6', '#7A7A7A'],
    refColor: '#888888',
    bg: '#FFFFFF',
    axisColor: '#333333',
    grid: false,
    legendPos: 'mr',
  };

  function render(b, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Math.max(320, Math.round(Number(st.width) > 0 ? Number(st.width) : 560));
    const H = Math.max(260, Math.round(Number(st.height) > 0 ? Number(st.height) : 430));
    const titleH = st.title ? st.titleSize + 12 : 0;

    /* 轴范围：把预测值与观测值都包进去 */
    let lo = Infinity, hi = -Infinity;
    b.curves.forEach((c) => c.pts.forEach((q) => {
      lo = Math.min(lo, q.x, q.y, st.showErr ? q.lo : q.y);
      hi = Math.max(hi, q.x, q.y, st.showErr ? q.hi : q.y);
    }));
    if (!isFinite(lo)) { lo = 0; hi = 1; }
    /* 概率轴的起点固定为 0：校准图的对角线必须从原点出发，
     * 否则截掉下半段会让「贴线」看起来比实际更准（Logistic 尤其明显，它的点都挤在 0.8 以上）。 */
    const padV = Math.max(0.02, (hi - 0) * 0.06);
    const axisLo = 0;
    const axisHi = Math.min(1, Math.ceil((hi + padV) * 20) / 20);
    const xMax = Number(st.xMax) > 0 ? Number(st.xMax) : axisHi;
    const yMax = Number(st.yMax) > 0 ? Number(st.yMax) : axisHi;

    const xTicks = niceTicks(axisLo, xMax, 7);
    const yTicks = niceTicks(axisLo, yMax, 5);
    const padL = st.pad + 8 + Math.max.apply(null, yTicks.map((v) => textW(v.toFixed(1), st.axisSize))) + 8;
    const padB = st.pad + st.axisSize + 8 + st.axisLabelSize + 10;
    const padT = st.pad + titleH + 6;
    /* legendPos 既可能是开关（true/false）也可能是位置字符串，统一归一成布尔 */
    const showLeg = !(st.legendPos === false || st.legendPos === 'none');
    const legendW = showLeg && b.curves.length > 1
      ? Math.max.apply(null, b.curves.map((c) => textW(c.name, st.legendSize))) + 34 : 0;
    const padR = st.pad + 10 + legendW;
    const plotW = Math.max(90, W - padL - padR);
    const plotH = Math.max(90, H - padT - padB);
    const X = (v) => padL + ((v - axisLo) / ((xMax - axisLo) || 1)) * plotW;
    const Y = (v) => padT + plotH - ((v - axisLo) / ((yMax - axisLo) || 1)) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(st.font) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');
    if (st.title) {
      p.push('<text x="' + r1(W / 2) + '" y="' + r1(st.pad + st.titleSize) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="#222222" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* 边框（原平台是四边框，不是 theme_classic） */
    p.push('<rect x="' + r1(padL) + '" y="' + r1(padT) + '" width="' + r1(plotW) + '" height="'
      + r1(plotH) + '" fill="none" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    if (st.grid) {
      xTicks.forEach((v) => p.push('<line x1="' + r1(X(v)) + '" y1="' + r1(padT) + '" x2="' + r1(X(v))
        + '" y2="' + r1(padT + plotH) + '" stroke="#F0F0F0" stroke-width="0.8"/>'));
      yTicks.forEach((v) => p.push('<line x1="' + r1(padL) + '" y1="' + r1(Y(v)) + '" x2="' + r1(padL + plotW)
        + '" y2="' + r1(Y(v)) + '" stroke="#F0F0F0" stroke-width="0.8"/>'));
    }
    /* 刻度 */
    xTicks.forEach((v) => {
      p.push('<line x1="' + r1(X(v)) + '" y1="' + r1(padT + plotH) + '" x2="' + r1(X(v)) + '" y2="'
        + r1(padT + plotH + 4) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      p.push('<text x="' + r1(X(v)) + '" y="' + r1(padT + plotH + 6 + st.axisSize) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + fmtAxis(v) + '</text>');
    });
    yTicks.forEach((v) => {
      p.push('<line x1="' + r1(padL - 4) + '" y1="' + r1(Y(v)) + '" x2="' + r1(padL) + '" y2="' + r1(Y(v))
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      p.push('<text x="' + r1(padL - 6) + '" y="' + r1(Y(v) + st.axisSize * 0.35) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="end">' + fmtAxis(v) + '</text>');
    });
    /* 轴标题 */
    p.push('<text x="' + r1(padL + plotW / 2) + '" y="' + r1(H - st.pad + 2) + '" font-size="' + st.axisLabelSize
      + '" fill="#222222" text-anchor="middle">' + esc(st.xLabel) + '</text>');
    const ylX = st.pad + st.axisLabelSize * 0.15;
    p.push('<text x="' + r1(ylX) + '" y="' + r1(padT + plotH / 2) + '" font-size="' + st.axisLabelSize
      + '" fill="#222222" text-anchor="middle" transform="rotate(-90 ' + r1(ylX) + ' '
      + r1(padT + plotH / 2) + ')">' + esc(st.yLabel) + '</text>');

    /* 对角线（理想校准线） */
    const dMax = Math.min(xMax, yMax);
    p.push('<line x1="' + r2(X(axisLo)) + '" y1="' + r2(Y(axisLo)) + '" x2="' + r2(X(dMax)) + '" y2="'
      + r2(Y(dMax)) + '" stroke="' + esc(st.refColor) + '" stroke-width="0.9" stroke-dasharray="2 3"/>');

    /* 各曲线 */
    b.curves.forEach((c, k) => {
      const col = esc(st.colors[k % st.colors.length]);
      if (st.showErr) {
        c.pts.forEach((q) => {
          p.push('<line x1="' + r2(X(q.x)) + '" y1="' + r2(Y(Math.max(axisLo, q.lo))) + '" x2="'
            + r2(X(q.x)) + '" y2="' + r2(Y(Math.min(yMax, q.hi))) + '" stroke="' + col
            + '" stroke-width="' + st.errW + '" stroke-opacity="0.65"/>');
        });
      }
      if (st.showLine && c.pts.length > 1) {
        const dpath = c.pts.map((q, i) => (i ? 'L' : 'M') + r2(X(q.x)) + ' ' + r2(Y(q.y))).join('');
        p.push('<path d="' + dpath + '" fill="none" stroke="' + col + '" stroke-width="'
          + st.lineWidth + '" stroke-linejoin="round"/>');
      }
      c.pts.forEach((q) => {
        p.push('<circle cx="' + r2(X(q.x)) + '" cy="' + r2(Y(q.y)) + '" r="' + st.pointR
          + '" fill="' + col + '"/>');
      });
      if (st.showBoot && b.boot && b.boot[k]) {
        const dp = b.boot[k].filter((q) => isFinite(q.y))
          .map((q, i) => (i ? 'L' : 'M') + r2(X(q.x)) + ' ' + r2(Y(q.y))).join('');
        p.push('<path d="' + dp + '" fill="none" stroke="' + col + '" stroke-width="'
          + Math.max(1, st.lineWidth - 0.3) + '" stroke-dasharray="' + st.bootDash + '"/>');
      }
    });

    /* 图例（右侧，带小方块与圆点，与原平台一致） */
    if (b.curves.length > 1 && showLeg) {
      const items = b.curves.map((c, k) => ({ name: c.name, col: st.colors[k % st.colors.length] }));
      const lw = Math.max.apply(null, items.map((it) => textW(it.name, st.legendSize))) + 16;
      let lx = padL + plotW + 12;
      const totalH = items.length * (st.legendSize + 5);
      let ly = padT + plotH / 2 - totalH / 2;
      items.forEach((it) => {
        p.push('<rect x="' + r1(lx) + '" y="' + r1(ly - st.legendSize * 0.72) + '" width="5" height="5" fill="'
          + esc(it.col) + '"/>');
        p.push('<circle cx="' + r1(lx + 8) + '" cy="' + r1(ly - st.legendSize * 0.22) + '" r="2.4" fill="'
          + esc(it.col) + '"/>');
        p.push('<text x="' + r1(lx + 14) + '" y="' + r1(ly) + '" font-size="' + st.legendSize
          + '" fill="#333333">' + esc(it.name) + '</text>');
        ly += st.legendSize + 5;
      });
    }

    p.push('</svg>');
    return { svg: p.join(''), width: W, height: H, axisLo, xMax, yMax };
  }

  function fmtAxis(v) {
    if (!isFinite(v)) return 'NA';
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    return (Math.round(v * 100) / 100).toString();
  }

  /* ------------------------------ 导出 ------------------------------ */
  const toCsv = (b) => {
    const lines = ['Group,Bin,Predicted,Observed,CI_low,CI_high,N,Events'];
    b.curves.forEach((c) => {
      c.pts.forEach((q, i) => {
        lines.push([c.name, i + 1, q.x.toFixed(4), q.y.toFixed(4), q.lo.toFixed(4), q.hi.toFixed(4),
          q.n, q.events].join(','));
      });
    });
    return lines.join('\n');
  };

  const coefCsv = (b) => {
    const d = b.data;
    const lines = ['Variable,beta,' + (d.model === 'logistic' ? 'OR' : 'HR')];
    d.designCols.forEach((c, j) => {
      lines.push([c.name, b.fit.beta[j].toFixed(5), Math.exp(b.fit.beta[j]).toFixed(4)].join(','));
    });
    if (d.model === 'logistic') lines.push('Intercept,' + b.fit.intercept.toFixed(5) + ',');
    lines.push('');
    lines.push('N,' + d.n);
    lines.push('Events,' + d.events);
    lines.push('Horizon,' + b.horizon + ' ' + d.timeUnit);
    return lines.join('\n');
  };

  root.CAL = {
    DEFAULT_OPTS, DEFAULT_STYLE,
    parse, coxFit, logistFit, baselineH0, predict, kmAt, binCurve, build, render,
    toCsv, coefCsv, wilson, textW, niceTicks, fmtAxis,
  };
}(typeof window !== 'undefined' ? window : globalThis));
