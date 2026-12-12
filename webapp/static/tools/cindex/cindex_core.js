/* C-index 曲线（时间依赖的一致性指数）
 *
 * 输入：样本 / 生存时间 / 生存状态 / 若干自变量（含一个现成的 riskScore）
 *   → 拟合 Cox，得到每个样本的线性预测值 LP
 *   → 在月网格上算「只含事件时间 ≤ t 的那些可比对」的 Harrell C-index → 曲线
 *   → bootstrap 估乐观度 → 校正曲线 = 原曲线 − 乐观度
 *   → 第二页给 rms::validate 风格的表（Dxy / C-index / R2 / Slope）
 *
 * 口径说明：
 *   时间统一换算成「月」作图（年 ×12、天 ÷30），与平台一致；
 *   C-index 用 Harrell 定义（可比对 = 早发生事件者 vs 更晚者；同时间的一对里，
 *   死亡者视为更早），平局记 0.5。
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

  const DEFAULT_OPTS = {
    timeUnit: 'year',
    sampleCol: '', timeCol: '', statusCol: '', dropCols: 'sample',
    boot: 200,
    seed: 42,
    digits: 6,
  };

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    if (!rows || rows.length < 20) throw new Error('数据太少：至少 20 例');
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
    const ti = pick(o.timeCol, [/^(time|os\.time|os_time|survival_time|month|days?)$/], 1);
    const si = pick(o.statusCol, [/^(status|os|event|dead|death)$/], 2);

    const dropSet = new Set(String(o.dropCols || '').split(/[,，;]/).map((s) => s.trim().toLowerCase()).filter(Boolean));
    const covIdx = [];
    for (let c = 0; c < head.length; c++) {
      if (c === pi || c === ti || c === si) continue;
      if (!head[c]) continue;
      if (dropSet.has(lower[c])) continue;
      covIdx.push(c);
    }
    if (!covIdx.length) throw new Error('没有可用的自变量列');

    const unitMul = o.timeUnit === 'year' ? 12 : o.timeUnit === 'day' ? 1 / 30 : 1;
    const samples = [], time = [], status = [], X = [];
    let dropped = 0;
    body.forEach((r) => {
      if (!r || r.every((v) => String(v == null ? '' : v).trim() === '')) return;
      const t = num(r[ti]);
      const s = num(r[si]);
      if (!isFinite(t) || t < 0 || !isFinite(s)) { dropped += 1; return; }
      const vals = covIdx.map((c) => num(r[c]));
      if (vals.some((v) => !isFinite(v))) { dropped += 1; return; }
      samples.push(String(r[pi] == null ? '' : r[pi]).trim());
      time.push(t * unitMul);            /* 统一换成「月」 */
      status.push(s > 0 ? 1 : 0);
      X.push(vals);
    });
    if (time.length < 20) throw new Error('有效样本只有 ' + time.length + ' 例，C-index 不稳定');
    const events = status.reduce((a, b) => a + b, 0);
    if (events < 10) throw new Error('事件数只有 ' + events + ' 例，无法评估一致性');
    if (X[0].length >= time.length) throw new Error('变量数不少于样本数，模型无法拟合');

    return {
      head, samples, time, status, X,
      covs: covIdx.map((c) => head[c]),
      n: time.length, events, dropped, hasHead, timeUnit: o.timeUnit,
      tMax: Math.max.apply(null, time),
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
    const loglik0 = cur.loglik;
    let converged = false, iter = 0;
    for (iter = 0; iter < (maxIter || 60); iter++) {
      const negH = cur.H.map((row) => row.map((v) => -v));
      const step = solve(negH, cur.U);
      if (!step) throw new Error('Hessian 奇异：可能有自变量在所有样本上取值相同，或与其他列完全共线');
      let s = 1, ok = false;
      for (let t = 0; t < 16; t++) {
        const cand = beta.map((v, k) => v + s * step[k]);
        const ev = evaluate(cand);
        if (!(ev.loglik !== ev.loglik) && ev.loglik >= cur.loglik - 1e-9) {
          beta = cand; cur = ev; ok = true; break;
        }
        s /= 2;
      }
      if (!ok) { converged = true; break; }
      if (Math.max.apply(null, step.map(Math.abs)) * s < 1e-10) { converged = true; break; }
    }
    const betaRaw = beta.map((b, j) => b / sd[j]);
    return { beta: betaRaw, loglik: cur.loglik, loglik0, n, p, converged, iter, mu, sd };
  }

  function lpOf(X, beta) { return X.map((row) => dot(beta, row)); }

  /* 给定系数，在**另一套数据**上算 Breslow 偏对数似然（bootstrap 的 test 列要用） */
  function coxLoglik(beta, X, time, status) {
    const n = time.length;
    const eta = X.map((row) => dot(beta, row));
    let emax = -Infinity;
    for (let i = 0; i < n; i++) if (eta[i] > emax) emax = eta[i];
    const w = eta.map((e) => Math.exp(e - emax));
    const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => time[b] - time[a]);
    let ll = 0, rW = 0, i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && time[order[j + 1]] === time[order[i]]) j += 1;
      for (let k = i; k <= j; k++) rW += w[order[k]];
      for (let k = i; k <= j; k++) {
        const id = order[k];
        if (status[id]) ll += eta[id] - (emax + Math.log(rW));
      }
      i = j + 1;
    }
    return ll;
  }

  /* ------------------------------ C-index ------------------------------ */
  /* 按事件时间累计「可比对」与「一致对」，返回按事件时间排序的前缀和，
   * 之后任意 t 的 C-index 用二分查找即可 O(log n)。 */
  function buildPairs(lp, time, status) {
    const n = time.length;
    const byTime = new Map();   /* eventTime -> {num, den} */
    for (let i = 0; i < n; i++) {
      if (status[i] !== 1) continue;
      let num = 0, den = 0;
      for (let j = 0; j < n; j++) {
        if (j === i) continue;
        const comparable = time[j] > time[i] || (time[j] === time[i] && status[j] === 0);
        if (!comparable) continue;
        den += 1;
        if (lp[i] > lp[j]) num += 1;
        else if (lp[i] === lp[j]) num += 0.5;
      }
      if (!den) continue;
      const cur = byTime.get(time[i]) || { num: 0, den: 0 };
      cur.num += num; cur.den += den;
      byTime.set(time[i], cur);
    }
    const times = Array.from(byTime.keys()).sort((a, b) => a - b);
    const cumNum = [], cumDen = [];
    let a = 0, b = 0;
    times.forEach((t) => {
      const v = byTime.get(t);
      a += v.num; b += v.den;
      cumNum.push(a); cumDen.push(b);
    });
    return { times, cumNum, cumDen, totalNum: a, totalDen: b };
  }

  function cindexAt(pairs, t) {
    /* 二分：找最后一个 <= t 的位置 */
    const times = pairs.times;
    if (!times.length) return NaN;
    let lo = 0, hi = times.length - 1, pos = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (times[mid] <= t + 1e-12) { pos = mid; lo = mid + 1; } else hi = mid - 1;
    }
    if (pos < 0) return NaN;
    return pairs.cumDen[pos] ? pairs.cumNum[pos] / pairs.cumDen[pos] : NaN;
  }

  function cindex(lp, time, status) {
    const pr = buildPairs(lp, time, status);
    return pr.totalDen ? pr.totalNum / pr.totalDen : NaN;
  }

  /* Nagelkerke R²（Cox 偏似然版） */
  function nagelkerke(ll, ll0, n) {
    const cs = 1 - Math.exp(2 * (ll0 - ll) / n);
    const mx = 1 - Math.exp(2 * ll0 / n);
    return mx > 0 ? cs / mx : NaN;
  }

  /* ------------------------------ 主流程 ------------------------------ */
  function build(rows, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    const d = parse(rows, o);
    const fit = coxFit(d.X, d.time, d.status);
    const lp = lpOf(d.X, fit.beta);
    const pairs = buildPairs(lp, d.time, d.status);
    const cApp = pairs.totalDen ? pairs.totalNum / pairs.totalDen : NaN;

    /* 时间网格 = 事件时间本身：C(t) 只在这些点上跳变，取别的点等于插值。
     * 这样曲线和「每个事件时点上的 C-index」完全对应，也和原平台一致
     * （原图最左端从 1.0 起步，就是最早那几个事件时点上只有一两个可比对）。 */
    const grid = [];
    pairs.times.forEach((t) => {
      const c = cindexAt(pairs, t);
      if (isFinite(c)) grid.push({ t, c });
    });
    if (grid.length < 3) throw new Error('可用的事件时间太少，画不出曲线');

    /* bootstrap 估乐观度 */
    const B = Math.max(0, Math.min(1000, Math.round(Number(o.boot) || 0)));
    let optimism = 0, slopeTest = 1, r2Train = NaN, r2Test = NaN;
    let dxyTrain = 0, dxyTest = 0;
    if (B > 0) {
      let seed = Number(o.seed) || 42;
      const rnd = () => {
        seed = (seed * 1103515245 + 12345) & 0x7fffffff;
        return seed / 0x7fffffff;
      };
      let accTrain = 0, accTest = 0, accSlope = 0, ok = 0;
      let accR2Tr = 0, accR2Te = 0;
      for (let b = 0; b < B; b++) {
        const idx = [];
        for (let i = 0; i < d.n; i++) idx.push(Math.floor(rnd() * d.n));
        const Xb = idx.map((i) => d.X[i]);
        const tb = idx.map((i) => d.time[i]);
        const sb = idx.map((i) => d.status[i]);
        let fb;
        try { fb = coxFit(Xb, tb, sb); } catch (e) { continue; }
        const lpB = lpOf(Xb, fb.beta);          /* 在 bootstrap 样本上的 LP */
        const cTrain = cindex(lpB, tb, sb);
        /* 同一组系数用到原始样本上 */
        const lpOrig = lpOf(d.X, fb.beta);
        const cTest = cindex(lpOrig, d.time, d.status);
        if (!isFinite(cTrain) || !isFinite(cTest)) continue;
        accTrain += cTrain; accTest += cTest;
        /* 收缩系数：把 bootstrap 的 LP 对原模型的 LP 做（过原点）回归 */
        let sxy = 0, sxx = 0;
        for (let i = 0; i < d.n; i++) { sxy += lpOrig[i] * lp[i]; sxx += lp[i] * lp[i]; }
        if (sxx > 0) accSlope += sxy / sxx;
        /* R2 的 training / test：同一套系数，分别在本批数据与原始数据上算偏似然 */
        accR2Tr += nagelkerke(fb.loglik, fb.loglik0, d.n);
        accR2Te += nagelkerke(coxLoglik(fb.beta, d.X, d.time, d.status), fit.loglik0, d.n);
        ok += 1;
        if (typeof o.onProgress === 'function' && (b % 20 === 0 || b === B - 1)) o.onProgress(b + 1, B);
      }
      if (ok) {
        dxyTrain = 2 * (accTrain / ok) - 1;
        dxyTest = 2 * (accTest / ok) - 1;
        optimism = dxyTrain - dxyTest;
        slopeTest = accSlope / ok;
        r2Train = accR2Tr / ok;
        r2Test = accR2Te / ok;
      }
    }
    const dxyApp = 2 * cApp - 1;
    const dxyCorrected = dxyApp - optimism;
    const cAdj = 0.5 + dxyCorrected / 2;
    const adjOffset = cApp - cAdj;   /* 整条曲线平移这么多 */

    const curve = grid.map((g) => ({ t: g.t, c: g.c, adj: g.c - adjOffset }));

    return {
      data: d, fit, lp, pairs, curve,
      cApp, cAdj, dxyApp, dxyCorrected, optimism, slopeTest,
      dxyTrain, dxyTest, B,
      r2: nagelkerke(fit.loglik, fit.loglik0, d.n),
      r2Train, r2Test,
    };
  }

  /* ------------------------------ 出图 ------------------------------ */
  const DEFAULT_STYLE = {
    width: 660, height: 420,
    pad: 16,
    font: 'Arial',
    title: '',
    titleSize: 13,
    axisLabelSize: 11.5,
    axisSize: 10,
    legendSize: 10,
    xLabel: '',
    yLabel: 'C-index',
    xMax: 0, yMax: 0, yMin: 0,
    lineWidth: 1.6,
    showRef: true,
    refValue: 0.5,
    refColor: '#666666',
    colors: ['#E23B3B', '#3B4CE2'],
    bg: '#FFFFFF',
    axisColor: '#333333',
    grid: false,
    legendPos: 'mr',
    showValues: true,     /* 图例里带数字，与原平台一致 */
    digits: 6,
    highLabel: 'C-index',
    adjLabel: 'Adjusted C-index',
  };

  function render(b, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Math.max(320, Math.round(Number(st.width) > 0 ? Number(st.width) : 660));
    const H = Math.max(240, Math.round(Number(st.height) > 0 ? Number(st.height) : 420));
    const titleH = st.title ? st.titleSize + 12 : 0;
    const cv = b.curve;
    if (!cv.length) throw new Error('曲线为空');

    let cLo = Infinity, cHi = -Infinity;
    cv.forEach((q) => {
      cLo = Math.min(cLo, q.c, q.adj);
      cHi = Math.max(cHi, q.c, q.adj);
    });
    const yMin = Number(st.yMin) > 0 ? Number(st.yMin) : Math.min(0.4, Math.floor(cLo * 10) / 10);
    const yMax = Number(st.yMax) > 0 ? Number(st.yMax) : Math.min(1, Math.ceil(cHi * 10) / 10);
    const xMax = Number(st.xMax) > 0 ? Number(st.xMax) : cv[cv.length - 1].t;

    const xTicks = niceTicks(0, xMax, 4);
    const yTicks = niceTicks(yMin, yMax, 6);

    const legW = st.legendPos
      ? Math.max(textW(st.highLabel + ' = ' + b.cApp.toFixed(st.digits), st.legendSize),
        textW(st.adjLabel + ' = ' + b.cAdj.toFixed(st.digits), st.legendSize)) + 44 : 0;
    const padL = st.pad + 8 + Math.max.apply(null, yTicks.map((v) => textW(v.toFixed(1), st.axisSize))) + 8;
    const padB = st.pad + st.axisSize + 8 + st.axisLabelSize + 10;
    const padT = st.pad + titleH + 8;
    const padR = st.pad + 10 + legW;
    const plotW = Math.max(90, W - padL - padR);
    const plotH = Math.max(90, H - padT - padB);
    const X = (t) => padL + (t / (xMax || 1)) * plotW;
    const Y = (v) => padT + plotH - ((v - yMin) / ((yMax - yMin) || 1)) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(st.font) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');
    if (st.title) {
      p.push('<text x="' + r1(W / 2) + '" y="' + r1(st.pad + st.titleSize) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="#222222" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* 左、下轴（theme_classic 风格，与原图一致：只有两条轴线） */
    p.push('<line x1="' + r1(padL) + '" y1="' + r1(padT) + '" x2="' + r1(padL) + '" y2="' + r1(padT + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + r1(padL) + '" y1="' + r1(padT + plotH) + '" x2="' + r1(padL + plotW) + '" y2="'
      + r1(padT + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    if (st.grid) {
      xTicks.forEach((t) => p.push('<line x1="' + r1(X(t)) + '" y1="' + r1(padT) + '" x2="' + r1(X(t))
        + '" y2="' + r1(padT + plotH) + '" stroke="#F0F0F0" stroke-width="0.8"/>'));
      yTicks.forEach((v) => p.push('<line x1="' + r1(padL) + '" y1="' + r1(Y(v)) + '" x2="' + r1(padL + plotW)
        + '" y2="' + r1(Y(v)) + '" stroke="#F0F0F0" stroke-width="0.8"/>'));
    }
    yTicks.forEach((v) => {
      p.push('<line x1="' + r1(padL - 4) + '" y1="' + r1(Y(v)) + '" x2="' + r1(padL) + '" y2="' + r1(Y(v))
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      p.push('<text x="' + r1(padL - 6) + '" y="' + r1(Y(v) + st.axisSize * 0.35) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="end">' + v.toFixed(1) + '</text>');
    });
    xTicks.forEach((t) => {
      p.push('<line x1="' + r1(X(t)) + '" y1="' + r1(padT + plotH) + '" x2="' + r1(X(t)) + '" y2="'
        + r1(padT + plotH + 4) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      p.push('<text x="' + r1(X(t)) + '" y="' + r1(padT + plotH + 6 + st.axisSize) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + fmtInt(t) + '</text>');
    });
    const xLab = st.xLabel || 'Time(month)';
    p.push('<text x="' + r1(padL + plotW / 2) + '" y="' + r1(H - st.pad + 2) + '" font-size="' + st.axisLabelSize
      + '" fill="#222222" text-anchor="middle">' + esc(xLab) + '</text>');
    const ylX = st.pad + st.axisLabelSize * 0.15;
    p.push('<text x="' + r1(ylX) + '" y="' + r1(padT + plotH / 2) + '" font-size="' + st.axisLabelSize
      + '" fill="#222222" text-anchor="middle" transform="rotate(-90 ' + r1(ylX) + ' '
      + r1(padT + plotH / 2) + ')">' + esc(st.yLabel) + '</text>');

    /* 0.5 参考线 */
    if (st.showRef && st.refValue >= yMin && st.refValue <= yMax) {
      p.push('<line x1="' + r1(padL) + '" y1="' + r1(Y(st.refValue)) + '" x2="' + r1(padL + plotW) + '" y2="'
        + r1(Y(st.refValue)) + '" stroke="' + esc(st.refColor) + '" stroke-width="0.9" stroke-dasharray="2 3"/>');
    }

    /* 两条曲线 */
    const mkPath = (key, col) => cv.map((q, i) => (i ? 'L' : 'M') + r2(X(q.t)) + ' ' + r2(Y(q[key]))).join('');
    const hasAdj = b.B > 0;
    p.push('<path d="' + mkPath('c', 0) + '" fill="none" stroke="' + esc(st.colors[0]) + '" stroke-width="'
      + st.lineWidth + '" stroke-linejoin="round"/>');
    /* 没做 bootstrap 时校正曲线与原始曲线完全重合，画上去只会遮住红线 */
    if (hasAdj) {
      p.push('<path d="' + mkPath('adj', 1) + '" fill="none" stroke="' + esc(st.colors[1 % st.colors.length])
        + '" stroke-width="' + st.lineWidth + '" stroke-linejoin="round"/>');
    }

    /* 图例（右侧，线段 + 数值） */
    if (st.legendPos) {
      const items = [
        { label: st.highLabel + (st.showValues ? ' = ' + b.cApp.toFixed(st.digits) : ''), col: st.colors[0] },
      ];
      if (hasAdj) {
        items.push({ label: st.adjLabel + (st.showValues ? ' = ' + b.cAdj.toFixed(st.digits) : ''),
          col: st.colors[1 % st.colors.length] });
      }
      const totalH = items.length * (st.legendSize + 8);
      let ly = padT + plotH / 2 - totalH / 2 + st.legendSize;
      const lx = padL + plotW + 12;
      items.forEach((it) => {
        p.push('<line x1="' + r1(lx) + '" y1="' + r1(ly - 3) + '" x2="' + r1(lx + 14) + '" y2="' + r1(ly - 3)
          + '" stroke="' + esc(it.col) + '" stroke-width="' + Math.max(1.4, st.lineWidth) + '"/>');
        p.push('<text x="' + r1(lx + 18) + '" y="' + r1(ly) + '" font-size="' + st.legendSize
          + '" fill="#333333">' + esc(it.label) + '</text>');
        ly += st.legendSize + 8;
      });
    }

    p.push('</svg>');
    return { svg: p.join(''), width: W, height: H, yMin, yMax, xMax };
  }

  function fmtInt(v) {
    if (!isFinite(v)) return 'NA';
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : (Math.round(v * 10) / 10).toString();
  }

  /* ------------------------------ 验证结果表 ------------------------------ */
  /* 只给能严格算出来的四项；U/Q/g 属于预测误差曲线的指标，
   * 需要 rms::validate 的内部实现，这里不给，避免给出看起来像样的错数。 */
  function tableRows(b) {
    const dxyApp = b.dxyApp;
    const rows = [
      { name: 'Dxy', orig: dxyApp, train: b.dxyTrain, test: b.dxyTest,
        optimism: b.optimism, corrected: b.dxyCorrected },
      { name: 'C-index', orig: b.cApp, train: 0.5 + b.dxyTrain / 2, test: 0.5 + b.dxyTest / 2,
        optimism: b.optimism / 2, corrected: b.cAdj },
      { name: 'R2', orig: b.r2, train: b.r2Train, test: b.r2Test,
        optimism: b.r2Train - b.r2Test, corrected: b.r2 - (b.r2Train - b.r2Test) },
      { name: 'Slope', orig: 1, train: 1, test: b.slopeTest, optimism: 1 - b.slopeTest,
        corrected: b.slopeTest },
    ];
    return rows;
  }

  function renderTable(b, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const rows = tableRows(b);
    const cols = [
      { k: 'name', t: 'metric' },
      { k: 'orig', t: 'index.orig' },
      { k: 'train', t: 'training' },
      { k: 'test', t: 'test' },
      { k: 'optimism', t: 'optimism' },
      { k: 'corrected', t: 'index.corrected' },
    ];
    /* 列宽按「570px 容器里 1:1 显示」定，别让整表被 CSS 缩到 0.75 把字压小 */
    const fs = 10.5;
    const rowH = 26;
    const pad = 10;
    const colW = [78, 98, 94, 94, 86, 108];
    const W = pad * 2 + colW.reduce((a, b2) => a + b2, 0) + 44;
    const H = pad * 2 + rowH * (rows.length + 2) + 14;
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" style="width:auto;max-width:100%;height:auto" viewBox="0 0 ' + W + ' ' + H + '" font-family="'
      + esc(st.font) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');
    let x = pad, y = pad;
    /* 表头 */
    cols.forEach((c, i) => {
      p.push('<text x="' + r1(x + 4) + '" y="' + r1(y + rowH / 2 + fs * 0.35) + '" font-size="' + fs
        + '" font-weight="600" fill="#3A4252">' + esc(c.t) + '</text>');
      x += colW[i];
    });
    p.push('<text x="' + r1(x + 4) + '" y="' + r1(y + rowH / 2 + fs * 0.35) + '" font-size="' + fs
      + '" font-weight="600" fill="#3A4252">n</text>');
    y += rowH;
    p.push('<line x1="' + pad + '" y1="' + r1(y) + '" x2="' + r1(W - pad) + '" y2="' + r1(y)
      + '" stroke="#9AA4B5" stroke-width="1"/>');
    rows.forEach((row) => {
      let cx = pad;
      const vals = [row.name, fmt6(row.orig), fmt6(row.train), fmt6(row.test),
        fmt6(row.optimism), fmt6(row.corrected)];
      vals.forEach((v, i) => {
        p.push('<text x="' + r1(cx + 4) + '" y="' + r1(y + rowH / 2 + fs * 0.35) + '" font-size="' + fs
          + '" fill="' + (i === 0 ? '#222222' : '#333333') + '">' + esc(v) + '</text>');
        cx += colW[i];
      });
      p.push('<text x="' + r1(cx + 4) + '" y="' + r1(y + rowH / 2 + fs * 0.35) + '" font-size="' + fs
        + '" fill="#333333">' + b.data.n + '</text>');
      y += rowH;
      p.push('<line x1="' + pad + '" y1="' + r1(y) + '" x2="' + r1(W - pad) + '" y2="' + r1(y)
        + '" stroke="#EDF0F5" stroke-width="0.8"/>');
    });
    /* 表尾说明 */
    p.push('<line x1="' + pad + '" y1="' + r1(y) + '" x2="' + r1(W - pad) + '" y2="' + r1(y)
      + '" stroke="#9AA4B5" stroke-width="1"/>');
    p.push('<text x="' + pad + '" y="' + r1(y + 18) + '" font-size="9.8" fill="#6B7484">'
      + esc('bootstrap B=' + b.B + '；metric 按 rms::validate 口径；Slope 的 training 按定义等于 1') + '</text>');
    p.push('</svg>');
    return { svg: p.join(''), width: W, height: H };
  }

  function fmt6(v) {
    if (v == null || !isFinite(v)) return 'NA';
    return v.toFixed(6);
  }

  /* ------------------------------ 导出 ------------------------------ */
  const toCsv = (b) => {
    const lines = ['Time_month,C_index,Adjusted_C_index'];
    b.curve.forEach((q) => lines.push([q.t.toFixed(2), q.c.toFixed(6), q.adj.toFixed(6)].join(',')));
    return lines.join('\n');
  };

  const tableCsv = (b) => {
    const lines = ['metric,index.orig,training,test,optimism,index.corrected,n'];
    tableRows(b).forEach((r) => {
      lines.push([r.name, fmt6(r.orig), fmt6(r.train), fmt6(r.test), fmt6(r.optimism),
        fmt6(r.corrected), b.data.n].join(','));
    });
    lines.push('');
    lines.push('covariates,' + b.data.covs.join(' '));
    lines.push('boot,' + b.B);
    return lines.join('\n');
  };

  root.CIDX = {
    DEFAULT_OPTS, DEFAULT_STYLE,
    parse, coxFit, coxLoglik, buildPairs, cindexAt, cindex, build, render, renderTable,
    tableRows, toCsv, tableCsv, nagelkerke, textW, niceTicks,
  };
}(typeof window !== 'undefined' ? window : globalThis));
