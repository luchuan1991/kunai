/* 风险评估三联图（risk assessment triple plot）
 *
 * 一条数据链：样本 / 生存时间 / 生存状态 / 基因表达
 *   → 多因素 Cox 求系数 β（原平台口径：直接用原始表达值，不做 log 变换）
 *   → 风险得分 riskScore = Σ β_j × expr_j（线性预测值 LP）
 *   → 按 median / roc / cutoff 切点分 High / Low
 *   → 四段式图：风险得分、生存状态散点、风险分组色条、表达热图
 *
 * 图注一句话：这是「模型排序 + 结局 + 表达」三件事对齐到同一批样本上的可视化，
 * 本身不做检验；分组差异的 p 值与 HR 只在状态栏/导出表里给出参考。
 */
(function (root) {
  'use strict';

  /* ------------------------------ 工具函数 ------------------------------ */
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
  function dot(a, b) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }

  /* 文字宽度估算（Arial 口径），只用于留白，不需要精确 */
  function textW(s, size) {
    const str = String(s == null ? '' : s);
    let w = 0;
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!\[\]]/.test(ch)) w += size * 0.30;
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
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
    }
    return out;
  }

  /* 正态上尾：|z|>6 时 1−Φ 被浮点吃掉，走渐近展开 */
  function normCDF(z) {
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989422804014327 * Math.exp(-z * z / 2);
    const p = d * t * (0.319381530 + t * (-0.356563782 + t * (1.781477937
      + t * (-1.821255978 + t * 1.330274429))));
    return z >= 0 ? 1 - p : p;
  }
  function normSF(z) {
    if (z <= 0) return 1;
    if (z < 6) return 1 - normCDF(z);
    const phi = Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);
    const x = 1 / z, x2 = x * x;
    return phi * x * (1 - x2 + 3 * x2 * x2 - 15 * x2 * x2 * x2);
  }
  /* 卡方 df=1 的上尾 = 2×正态上尾(√x) */
  function chi2SF1(x) { return x <= 0 ? 1 : Math.min(1, 2 * normSF(Math.sqrt(x))); }

  function median(arr) {
    const a = arr.slice().sort((x, y) => x - y);
    const n = a.length;
    if (!n) return NaN;
    return n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2;
  }

  /* 解线性方程组（列主元高斯-约当） */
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

  /* ------------------------------ 解析 ------------------------------ */
  const DEFAULT_OPTS = {
    timeCol: '', statusCol: '', geneCols: null, dropCols: 'sample,sampleid,id',
    timeUnit: 'year', clip: 0,
  };

  function parse(rows, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    if (!rows || rows.length < 3) throw new Error('数据太少：至少需要 3 行（含表头）');
    /* 表头判定：第 1 行的时间列不是数字 → 有表头 */
    const timeIdxGuess = 1;
    const hasHead = !isNumStr(rows[0][timeIdxGuess]) || !isNumStr(rows[0][2]);
    const head = hasHead ? rows[0].map((s) => String(s == null ? '' : s).trim())
      : rows[0].map((_, i) => 'col' + (i + 1));
    const body = hasHead ? rows.slice(1) : rows;
    const nCol = head.length;

    const findCol = (name, fallback) => {
      if (name) {
        const k = head.findIndex((h) => h.toLowerCase() === String(name).toLowerCase());
        if (k >= 0) return k;
        throw new Error('找不到列「' + name + '」，当前列名：' + head.join('、'));
      }
      return fallback;
    };
    const lower = head.map((h) => h.toLowerCase());
    const ti = findCol(o.timeCol,
      lower.findIndex((h) => /^(time|os_time|survival_time|month|days?|monthstodeath)$/.test(h)) >= 0
        ? lower.findIndex((h) => /^(time|os_time|survival_time|month|days?|monthstodeath)$/.test(h)) : 1);
    const si = findCol(o.statusCol,
      lower.findIndex((h) => /^(status|os|event|dead|death|vital_status|censor)$/.test(h)) >= 0
        ? lower.findIndex((h) => /^(status|os|event|dead|death|vital_status|censor)$/.test(h)) : 2);
    let sampleIdx = lower.findIndex((h) => /^(sample|sampleid|sample_id|id|name)$/.test(h));
    if (sampleIdx < 0) sampleIdx = 0;

    const dropSet = new Set(String(o.dropCols || '').split(/[,，;]/).map((s) => s.trim().toLowerCase()).filter(Boolean));
    let geneIdx = [];
    if (Array.isArray(o.geneCols) && o.geneCols.length) {
      geneIdx = o.geneCols.map((g) => {
        const k = head.indexOf(g);
        if (k < 0) throw new Error('找不到基因列「' + g + '」');
        return k;
      });
    } else {
      for (let c = 0; c < nCol; c++) {
        if (c === ti || c === si || c === sampleIdx) continue;
        if (dropSet.has(lower[c]) || dropSet.has('col' + (c + 1))) continue;
        geneIdx.push(c);
      }
    }
    if (!geneIdx.length) throw new Error('没有可用的基因列（除样本/时间/状态之外的数值列）');

    const genes = geneIdx.map((c) => head[c]);
    const samples = [], time = [], status = [], X = [];
    const dropped = [];
    let zeroFilled = 0;

    body.forEach((r, ri) => {
      if (!r || r.every((v) => String(v == null ? '' : v).trim() === '')) return;
      const t = num(r[ti]);
      let s = r[si];
      s = String(s == null ? '' : s).trim();
      let sv;
      if (/^(dead|death|1|yes|true|event|deceased)$/i.test(s)) sv = 1;
      else if (/^(alive|0|no|false|censor|censored|living)$/i.test(s)) sv = 0;
      else sv = num(s) > 0 ? 1 : 0;
      const vals = geneIdx.map((c) => num(r[c]));
      if (!isFinite(t) || t <= 0) { dropped.push({ row: ri + (hasHead ? 2 : 1), why: '时间缺失或 ≤0' }); return; }
      if (!isFinite(sv)) { dropped.push({ row: ri + (hasHead ? 2 : 1), why: '状态无法识别' }); return; }
      const miss = vals.filter((v) => !isFinite(v)).length;
      if (miss) zeroFilled += miss;
      /* 缺失按 0 补（平台口径），并统计补了几格 */
      const filled = vals.map((v) => (isFinite(v) ? v : 0));
      samples.push(String(r[sampleIdx] == null ? 'S' + (ri + 1) : r[sampleIdx]).trim());
      time.push(t);
      status.push(sv);
      X.push(filled);
    });

    if (time.length < 10) throw new Error('有效样本只有 ' + time.length + ' 例，做不了 Cox 模型');
    const events = status.reduce((a, b) => a + b, 0);
    if (events < 5) throw new Error('事件数只有 ' + events + ' 例，Cox 模型无法稳定估计');
    if (events === time.length) {
      /* 全事件也能拟合，只是没有删失，提示一下即可 */
    }
    if (X[0].length >= time.length) throw new Error('变量数（' + X[0].length + '）不少于样本数，模型无法拟合');

    return {
      head, genes, samples, time, status, X,
      n: time.length, events, p: genes.length,
      dropped, zeroFilled, hasHead, timeUnit: o.timeUnit || 'year',
    };
  }

  /* ------------------------------ Cox 模型 ------------------------------ */
  /* Newton–Raphson 最大化 Breslow 偏似然。
   * 两个必要稳健化（与平台其它卡片刻度一致）：
   *   1) 先 z-score：基因表达量级差 3 个数量级（BCO2 到 48、GPR182 到 2.7），
   *      不标准化时 Hessian 条件数过大，第一步就跳飞；
   *   2) 步长折半：偏似然不是全局凹的，整步走会让对数似然反降。
   * 最后 β 除回标准差，风险得分仍在原始表达尺度上，与平台图对得上。 */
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
    for (iter = 0; iter < (maxIter || 60); iter++) {
      const negH = cur.H.map((row) => row.map((v) => -v));
      const step = solve(negH, cur.U);
      if (!step) throw new Error('Hessian 奇异：某列在所有样本上取值相同，或与其他列完全共线（可先删掉这一列）');
      let s = 1, ok = false;
      for (let t = 0; t < 14; t++) {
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
    /* 方差：info = −H（标准化尺度）→ 求逆 → 除回 sd^2 */
    const info = cur.H.map((row) => row.map((v) => -v));
    const inv = new Array(p);
    for (let c = 0; c < p; c++) {
      const e = new Array(p).fill(0); e[c] = 1;
      const colv = solve(info, e);
      if (!colv) throw new Error('信息矩阵奇异，无法计算标准误');
      inv[c] = colv;
    }
    const betaRaw = beta.map((b, j) => b / sd[j]);
    const seRaw = beta.map((b, j) => Math.sqrt(Math.max(0, inv[j][j])) / sd[j]);
    return {
      beta: betaRaw, se: seRaw, loglik: cur.loglik, n, p,
      converged, iter, mu, sd,
    };
  }

  /* ------------------------------ 切点 ------------------------------ */
  /* ROC 切点：把 status 当二分类结局，在风险得分上扫阈值，取 Youden 指数最大处。
   * 注意这不是「时间依赖 ROC」，忽略了删失时间；平台叫 roc 的也是这个口径。 */
  function rocCut(score, status) {
    const uniq = Array.from(new Set(score)).sort((a, b) => b - a);
    const P = status.reduce((a, b) => a + b, 0);
    const N = status.length - P;
    let best = { cut: median(score), youden: -Infinity, sens: 0, spec: 0 };
    uniq.forEach((t) => {
      let tp = 0, fp = 0;
      for (let i = 0; i < score.length; i++) {
        if (score[i] >= t) {
          if (status[i] === 1) tp += 1; else fp += 1;
        }
      }
      const sens = P ? tp / P : 0;
      const spec = N ? (N - fp) / N : 0;
      const youden = sens + spec - 1;
      if (youden > best.youden + 1e-12) best = { cut: t, youden, sens, spec };
    });
    return best;
  }

  /* log-rank（两组） */
  function logRank(time, status, group) {
    const n = time.length;
    const times = Array.from(new Set(time.filter((_, i) => status[i] === 1))).sort((a, b) => a - b);
    let O1 = 0, E1 = 0, V = 0;
    times.forEach((t) => {
      let n1 = 0, n2 = 0, d1 = 0, d2 = 0;
      for (let i = 0; i < n; i++) {
        if (time[i] >= t) { if (group[i]) n1 += 1; else n2 += 1; }
        if (time[i] === t && status[i] === 1) { if (group[i]) d1 += 1; else d2 += 1; }
      }
      const nn = n1 + n2, d = d1 + d2;
      if (!nn || d === 0) return;
      O1 += d1;
      E1 += d * n1 / nn;
      if (nn > 1) V += (n1 * n2 * d * (nn - d)) / (nn * nn * (nn - 1));
    });
    const chi2 = V > 0 ? Math.pow(O1 - E1, 2) / V : 0;
    return { chi2, p: V > 0 ? chi2SF1(chi2) : 1, O1, E1, V };
  }

  /* ------------------------------ 风险得分与分组 ------------------------------ */
  function build(rows, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    const d = parse(rows, o);
    const fit = coxFit(d.X, d.time, d.status);
    const score = d.X.map((row) => dot(fit.beta, row));
    const method = o.method || 'median';
    let cut, cutInfo = '';
    if (method === 'median') {
      cut = median(score);
      cutInfo = 'median';
    } else if (method === 'roc') {
      const r = rocCut(score, d.status);
      cut = r.cut;
      cutInfo = 'roc（Youden ' + r.youden.toFixed(3) + '，敏感度 ' + (r.sens * 100).toFixed(0)
        + '%，特异度 ' + (r.spec * 100).toFixed(0) + '%）';
    } else {
      cut = isFinite(Number(o.cutoff)) ? Number(o.cutoff) : 0;
      cutInfo = '自定义';
    }
    const group = score.map((v) => (v > cut ? 1 : 0));   /* 1 = High */
    const order = score.map((v, i) => i).sort((a, b) => score[a] - score[b]);
    const nHigh = group.reduce((a, b) => a + b, 0);

    /* 分组效应：单因素 Cox + log-rank，只作参考写在状态栏/表里 */
    let hr = null, lr = null, uni = null;
    if (nHigh >= 3 && d.n - nHigh >= 3) {
      uni = coxFit(group.map((g) => [g]), d.time, d.status);
      hr = { beta: uni.beta[0], se: uni.se[0], est: Math.exp(uni.beta[0]), lo: Math.exp(uni.beta[0] - 1.96 * uni.se[0]), hi: Math.exp(uni.beta[0] + 1.96 * uni.se[0]) };
      lr = logRank(d.time, d.status, group);
    }
    return {
      data: d, fit, score, cut, cutInfo, method, group, order, nHigh,
      hr, lr, uni,
      timeUnit: o.timeUnit || 'year',
    };
  }

  /* ------------------------------ 配色 ------------------------------ */
  /* 平台同款表达色标：淡紫 → 白 → 红（从原图色标条逐点采样） */
  const RAMPS = {
    plat: [[0, 238, 226, 254], [0.167, 254, 246, 244], [0.333, 254, 208, 193],
      [0.5, 254, 173, 148], [0.667, 255, 137, 105], [0.833, 255, 96, 63], [1, 255, 20, 0]],
    bwr: [[0, 36, 76, 168], [0.5, 255, 255, 255], [1, 178, 24, 43]],
    wr: [[0, 255, 255, 255], [1, 178, 24, 43]],
    grey: [[0, 245, 245, 245], [1, 40, 40, 40]],
  };
  function rampColor(t, name) {
    const stops = RAMPS[name] || RAMPS.plat;
    const x = Math.max(0, Math.min(1, isFinite(t) ? t : 0));
    for (let i = 0; i < stops.length - 1; i++) {
      const a = stops[i], b = stops[i + 1];
      if (x >= a[0] && x <= b[0]) {
        const f = (b[0] - a[0]) < 1e-12 ? 0 : (x - a[0]) / (b[0] - a[0]);
        const r = Math.round(a[1] + f * (b[1] - a[1]));
        const g = Math.round(a[2] + f * (b[2] - a[2]));
        const bl = Math.round(a[3] + f * (b[3] - a[3]));
        return 'rgb(' + r + ',' + g + ',' + bl + ')';
      }
    }
    const last = stops[stops.length - 1];
    return 'rgb(' + last[1] + ',' + last[2] + ',' + last[3] + ')';
  }

  const DEFAULT_STYLE = {
    width: 0,               // 0 = 按容器宽度自适应
    pad: 14,
    title: '',
    titleSize: 13,
    labelSize: 11,          // 轴标题（Risk Score / Survival Time）
    axisSize: 9.5,          // 刻度数字
    legendSize: 9.5,
    legendTitleSize: 10,
    geneSize: 10,
    font: 'Arial',
    rsH: 96,                // 风险得分面板高
    svH: 96,                // 生存状态面板高
    barH: 12,               // 风险分组色条高
    rowH: 28,               // 热图每行高
    gap1: 18, gap2: 12, gap3: 5,
    pointR: 2.3,
    colorHigh: '#FF0000',
    colorLow: '#0000FF',
    colorAlive: '#0000FF',
    colorDead: '#FF0000',
    heatMin: 0,             // 0 表示按数据自动
    heatMax: 0,
    heatRamp: 'plat',
    showCutLine: true,
    cutColor: '#000000',
    showLegend: true,
    gridY: true,
    bg: '#FFFFFF',
    axisColor: '#333333',
    timeLabel: '',          // 空 = 自动 Survival Time (year)
  };

  /* ------------------------------ 出图 ------------------------------ */
  function render(built, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const d = built.data;
    const n = d.n;
    const score = built.score, group = built.group, order = built.order;

    /* 热图取值范围 */
    let hMin = Number(st.heatMin), hMax = Number(st.heatMax);
    const allVals = [];
    for (let i = 0; i < n; i++) for (let j = 0; j < d.p; j++) allVals.push(d.X[i][j]);
    const dataMax = Math.max.apply(null, allVals);
    if (!(hMax > 0)) hMax = 6;
    if (!isFinite(hMin)) hMin = 0;
    if (hMax <= hMin) hMax = hMin + 1;
    let over = 0;
    allVals.forEach((v) => { if (v > hMax) over += 1; });

    /* 布局 */
    const pad = st.pad;
    const font = st.font;
    const fam = esc(font);
    const titleH = st.title ? st.titleSize + 12 : 0;
    const maxGeneW = Math.max.apply(null, d.genes.map((g) => textW(g, st.geneSize)));
    const geneLabW = Math.ceil(maxGeneW + 8);
    const legendW = st.showLegend ? 96 : 0;
    const W = Math.max(320, Math.round(Number(st.width) > 0 ? Number(st.width) : 520));
    const x0 = pad + geneLabW;
    const plotW = Math.max(120, W - x0 - legendW - pad);

    const yRS = pad + titleH;
    const ySV = yRS + st.rsH + st.gap1;
    const yBar = ySV + st.svH + st.gap2;
    const yHM = yBar + st.barH + st.gap3;
    const hmH = st.rowH * d.p;
    /* 右侧图例是竖排堆叠：Expression 色标从「分组色条图例」下方开始，
     * 因此画布高度要取「热图底部」和「色标底部」的较大者，否则色标会被裁掉。 */
    const exprTop = yHM + 34;
    const exprH = Math.min(100, hmH + 24);
    const H = Math.ceil(Math.max(yHM + hmH, exprTop + exprH) + pad + 14);

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + fam + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');

    if (st.title) {
      p.push('<text x="' + r1(pad) + '" y="' + r1(pad + st.titleSize) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="#222222">' + esc(st.title) + '</text>');
    }

    const cellW = plotW / n;
    const cx = (k) => x0 + (k + 0.5) * cellW;   /* 第 k 个样本（按得分排序后）的中心 x */

    const txt = (x, y, s, opt) => {
      const o = opt || {};
      p.push('<text x="' + r1(x) + '" y="' + r1(y) + '" font-size="' + (o.size || st.axisSize)
        + '" fill="' + esc(o.color || st.axisColor) + '"'
        + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
        + (o.weight ? ' font-weight="' + o.weight + '"' : '')
        + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + r1(x) + ' ' + r1(y) + ')"' : '')
        + '>' + esc(s) + '</text>');
    };

    /* ---------- 1. 风险得分 ---------- */
    const sMin = Math.min.apply(null, score), sMax = Math.max.apply(null, score);
    const rsTicks = niceTicks(sMin, sMax, 4);
    const rsY = (v) => yRS + st.rsH - ((v - sMin) / (sMax - sMin || 1)) * st.rsH;
    /* 轴 */
    p.push('<line x1="' + r1(x0) + '" y1="' + r1(yRS) + '" x2="' + r1(x0) + '" y2="' + r1(yRS + st.rsH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    rsTicks.forEach((v) => {
      const yy = rsY(v);
      p.push('<line x1="' + r1(x0 - 3) + '" y1="' + r1(yy) + '" x2="' + r1(x0) + '" y2="' + r1(yy)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      txt(x0 - 5, yy + st.axisSize * 0.35, fmtNum(v), { anchor: 'end' });
    });
    /* 点 */
    order.forEach((i, k) => {
      p.push('<circle cx="' + r2(cx(k)) + '" cy="' + r2(rsY(score[i]))
        + '" r="' + st.pointR + '" fill="' + (group[i] ? esc(st.colorHigh) : esc(st.colorLow)) + '"/>');
    });
    /* 轴标题 */
    const axisTitleX = Math.max(pad + st.labelSize, x0 - 26);
    txt(axisTitleX, yRS + st.rsH / 2, 'Risk Score',
      { size: st.labelSize, anchor: 'middle', rotate: -90 });
    /* 切点虚线：贯穿风险得分与生存状态两块 */
    if (st.showCutLine) {
      const kHigh = (() => {
        let k = 0;
        while (k < n && score[order[k]] <= built.cut) k += 1;
        return k;   /* 第一个 High 的位置 */
      })();
      const xc = x0 + Math.max(0, Math.min(n, kHigh)) * cellW;
      p.push('<line x1="' + r1(xc) + '" y1="' + r1(yRS - 4) + '" x2="' + r1(xc) + '" y2="' + r1(ySV + st.svH + 4)
        + '" stroke="' + esc(st.cutColor) + '" stroke-width="1" stroke-dasharray="2 3"/>');
    }

    /* ---------- 2. 生存状态 ---------- */
    const tMax = Math.max.apply(null, d.time);
    const svTicks = niceTicks(0, tMax, 4);
    const svY = (v) => ySV + st.svH - (v / (tMax || 1)) * st.svH;
    p.push('<line x1="' + r1(x0) + '" y1="' + r1(ySV) + '" x2="' + r1(x0) + '" y2="' + r1(ySV + st.svH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    svTicks.forEach((v) => {
      const yy = svY(v);
      if (st.gridY) {
        p.push('<line x1="' + r1(x0) + '" y1="' + r1(yy) + '" x2="' + r1(x0 + plotW) + '" y2="' + r1(yy)
          + '" stroke="#EDEDED" stroke-width="0.8"/>');
      }
      p.push('<line x1="' + r1(x0 - 3) + '" y1="' + r1(yy) + '" x2="' + r1(x0) + '" y2="' + r1(yy)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      txt(x0 - 5, yy + st.axisSize * 0.35, fmtNum(v), { anchor: 'end' });
    });
    order.forEach((i, k) => {
      p.push('<circle cx="' + r2(cx(k)) + '" cy="' + r2(svY(d.time[i])) + '" r="' + st.pointR
        + '" fill="' + (d.status[i] ? esc(st.colorDead) : esc(st.colorAlive)) + '"/>');
    });
    const unitLabel = st.timeLabel || ('Survival Time (' + (built.timeUnit === 'month' ? 'month'
      : built.timeUnit === 'day' ? 'day' : 'year') + ')');
    txt(axisTitleX, ySV + st.svH / 2, unitLabel,
      { size: st.labelSize, anchor: 'middle', rotate: -90 });

    /* ---------- 3. 风险分组色条 ---------- */
    const kHighBar = (() => {
      let k = 0;
      while (k < n && !group[order[k]]) k += 1;
      return k;
    })();
    if (kHighBar > 0) {
      p.push('<rect x="' + r1(x0) + '" y="' + r1(yBar) + '" width="' + r2(kHighBar * cellW)
        + '" height="' + st.barH + '" fill="' + esc(st.colorLow) + '"/>');
    }
    if (kHighBar < n) {
      p.push('<rect x="' + r2(x0 + kHighBar * cellW) + '" y="' + r1(yBar) + '" width="'
        + r2((n - kHighBar) * cellW) + '" height="' + st.barH + '" fill="' + esc(st.colorHigh) + '"/>');
    }

    /* ---------- 4. 热图 ---------- */
    /* 行序：数据第 1 个基因画在最下面（与 R heatmap 默认一致，也和平台图一致） */
    const rows = d.genes.map((g, j) => j).reverse();
    rows.forEach((j, ri) => {
      const yy = yHM + ri * st.rowH;
      const gname = d.genes[j];
      txt(x0 - 6, yy + st.rowH / 2 + st.geneSize * 0.35, gname,
        { size: st.geneSize, anchor: 'end', color: st.axisColor });
      for (let k = 0; k < n; k++) {
        const i = order[k];
        const v = d.X[i][j];
        const t = (v - hMin) / (hMax - hMin);
        p.push('<rect x="' + r2(x0 + k * cellW) + '" y="' + r1(yy) + '" width="'
          + r2(cellW + 0.4) + '" height="' + r1(st.rowH + 0.4) + '" fill="' + rampColor(t, st.heatRamp) + '"/>');
      }
    });

    /* ---------- 图例 ---------- */
    if (st.showLegend) {
      const lx = x0 + plotW + 8;
      const dotLegend = (yy, title, items) => {
        txt(lx, yy, title, { size: st.legendTitleSize, color: '#222222' });
        let y2 = yy + st.legendSize + 5;
        items.forEach((it) => {
          p.push('<circle cx="' + r1(lx + 3) + '" cy="' + r1(y2 - st.legendSize * 0.32) + '" r="' + (st.pointR + 0.3)
            + '" fill="' + esc(it.color) + '"/>');
          txt(lx + 10, y2, it.label, { size: st.legendSize });
          y2 += st.legendSize + 4;
        });
      };
      dotLegend(yRS + 12, 'Risk Group', [
        { label: 'High', color: st.colorHigh }, { label: 'Low', color: st.colorLow },
      ]);
      dotLegend(ySV + 12, 'Status', [
        { label: 'Alive', color: st.colorAlive }, { label: 'Dead', color: st.colorDead },
      ]);
      /* 分组色条图例：方块，标题与色条齐平 */
      let yb = yBar + st.legendSize * 0.8;
      txt(lx, yb, 'Risk Group', { size: st.legendTitleSize, color: '#222222' });
      yb += st.legendSize + 7;
      [['High', st.colorHigh], ['Low', st.colorLow]].forEach((it) => {
        p.push('<rect x="' + r1(lx) + '" y="' + r1(yb - 8) + '" width="11" height="9" fill="' + esc(it[1]) + '"/>');
        txt(lx + 14, yb, it[0], { size: st.legendSize });
        yb += st.legendSize + 5;
      });
      /* 热图色标：接在分组图例下方，不与它抢位置 */
      const lw = 10;
      const ly = Math.max(yHM + 2, yb + 2);
      const lh = Math.min(exprH, H - ly - pad - 22);
      txt(lx, ly + st.legendTitleSize, 'Expression', { size: st.legendTitleSize, color: '#222222' });
      const gradId = 'gh' + Math.random().toString(36).slice(2, 7);
      const gs = (RAMPS[st.heatRamp] || RAMPS.plat).slice().sort((a, b) => a[0] - b[0]);
      p.push('<defs><linearGradient id="' + gradId + '" x1="0" y1="1" x2="0" y2="0">'
        + gs.map((s) => '<stop offset="' + (s[0] * 100).toFixed(0) + '%" stop-color="rgb('
          + s[1] + ',' + s[2] + ',' + s[3] + ')"/>').join('') + '</linearGradient></defs>');
      const barTop = ly + st.legendTitleSize + 5;
      p.push('<rect x="' + r1(lx) + '" y="' + r1(barTop) + '" width="' + lw + '" height="' + r1(lh)
        + '" fill="url(#' + gradId + ')"/>');
      const nTick = (hMax - hMin) <= 8 ? 3 : 4;
      for (let i = 0; i <= nTick; i++) {
        const f = i / nTick;
        const v = hMin + f * (hMax - hMin);
        const yy = barTop + lh - f * lh;
        /* 只留数字不留刻度线：色条底部的刻度线会和「0」连成「-0」 */
        txt(lx + lw + 4, yy + st.legendSize * 0.35, fmtNum(Math.abs(v - Math.round(v)) < 1e-9 ? Math.round(v) : v),
          { size: st.legendSize - 0.5 });
      }
    }

    p.push('</svg>');
    return { svg: p.join(''), width: W, height: H, over: over, hMin: hMin, hMax: hMax };
  }

  function fmtNum(v) {
    if (!isFinite(v)) return 'NA';
    const a = Math.abs(v);
    if (a >= 1000) return String(Math.round(v));
    if (a >= 10) return v.toFixed(0);
    if (a >= 1) return (Math.round(v * 10) / 10).toString();
    return (Math.round(v * 100) / 100).toString();
  }

  /* ------------------------------ 导出 ------------------------------ */
  const toCsv = (built) => {
    const d = built.data;
    const head = ['Sample', 'Time', 'Status', 'RiskScore', 'RiskGroup'].concat(d.genes);
    const lines = [head.join(',')];
    d.samples.forEach((s, i) => {
      lines.push([s, d.time[i], d.status[i], built.score[i].toFixed(5),
        built.group[i] ? 'High' : 'Low'].concat(d.X[i].map((v) => v))
        .join(','));
    });
    return lines.join('\n');
  };

  const coefCsv = (built) => {
    const d = built.data;
    const lines = ['Variable,beta,SE,HR,HR_low,HR_high'];
    d.genes.forEach((g, j) => {
      const b = built.fit.beta[j], se = built.fit.se[j];
      lines.push([g, b.toFixed(5), se.toFixed(5), Math.exp(b).toFixed(4),
        Math.exp(b - 1.96 * se).toFixed(4), Math.exp(b + 1.96 * se).toFixed(4)].join(','));
    });
    if (built.hr) {
      lines.push('');
      lines.push('RiskGroup(High vs Low),' + built.hr.beta.toFixed(5) + ',' + built.hr.se.toFixed(5) + ','
        + built.hr.est.toFixed(4) + ',' + built.hr.lo.toFixed(4) + ',' + built.hr.hi.toFixed(4));
      if (built.lr) lines.push('log-rank,chi2=' + built.lr.chi2.toFixed(4) + ',p=' + built.lr.p.toExponential(3));
    }
    return lines.join('\n');
  };

  root.RISK3 = {
    DEFAULT_OPTS, DEFAULT_STYLE, RAMPS,
    parse, coxFit, build, render, toCsv, coefCsv,
    rocCut, logRank, rampColor, textW, fmtNum, median, chi2SF1, normSF,
  };
}(typeof window !== 'undefined' ? window : globalThis));
