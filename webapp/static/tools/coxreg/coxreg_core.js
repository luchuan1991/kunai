/* Cox 比例风险回归：单因素 / 多因素 / 三线表 + 森林图 / VIF / PH 检验 / 逐步回归
 *
 * 统计部分自己实现：偏似然 Newton-Raphson（Breslow ties）、方差取信息矩阵的逆、
 * z = β/SE 双尾 p、HR = exp(β) 与 Wald 95%CI。
 * 参照水平取「样本最多的水平」——与平台一致，也让系数更好解释。
 */
(function (root) {
  'use strict';

  const DEFAULT_OPTS = {
    timeCol: 'time',
    statusCol: 'status',
    expose: 'Gender',
    covariates: [],
    groupCont: '',        // "Age:38,50;Weight:median" 这种
    pFilter: '',          // P 值阈值，空=不筛
    stepwise: '',         // '' | 'both' | 'forward' | 'backward'
    criterion: 'AIC',
    digits: 2,
  };

  const DEFAULT_STYLE = {
    width: 720,
    height: 0,
    font: 'Arial',
    fontSize: 9,
    rowH: 22,
    groupRowH: 20,
    headerH: 34,
    pad: 14,
    labelW: 150,
    colWs: [58, 52, 46, 62, 128],   // β / S.E / Z / P / OR
    forestW: 170,
    showForest: true,
    bg: '#FFFFFF',
    headBg: '#EDEDED',
    groupBg: '#E4E4E4',
    lineColor: '#333333',
    textColor: '#222222',
    refText: '1.00(Reference)',
    forestColor: '#2233AA',
    refLine: '#999999',
    axisColor: '#333333',
    title: '',
    titleSize: 14,
    titleColor: '#1c2230',
    axisTickSize: 8,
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
  function invert(A) {
    const n = A.length;
    const M = A.map((row, i) => row.slice().concat(Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))));
    for (let c = 0; c < n; c++) {
      let piv = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      if (Math.abs(M[piv][c]) < 1e-12) return null;
      if (piv !== c) { const t = M[piv]; M[piv] = M[c]; M[c] = t; }
      const d = M[c][c];
      for (let k = 0; k < 2 * n; k++) M[c][k] /= d;
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const f = M[r][c];
        if (!f) continue;
        for (let k = 0; k < 2 * n; k++) M[r][k] -= f * M[c][k];
      }
    }
    return M.map((row) => row.slice(n));
  }
  /* 标准正态上尾（Abramowitz-Stegun 7.1.26 + 尾部展开） */
  function normSF(z) {
    const az = Math.abs(z);
    if (az < 6) {
      const x = az / Math.SQRT2;
      const t = 1 / (1 + 0.3275911 * x);
      const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t
        + 0.254829592) * t * Math.exp(-x * x);
      return z >= 0 ? 0.5 * (1 - y) : 0.5 * (1 + y);
    }
    const phi = Math.exp(-az * az / 2) / Math.sqrt(2 * Math.PI);
    const q = 1 / az, q2 = q * q;
    const sf = phi * q * (1 - q2 + 3 * q2 * q2 - 15 * q2 * q2 * q2);
    return z >= 0 ? sf : 1 - sf;
  }
  function pTwo(z) { return Math.min(1, 2 * normSF(Math.abs(z))); }

  /* ------------------------------ 数据准备 ------------------------------ */
  /* 变量类型：字符列 → 分类；数值列若唯一值 ≤5 → 分类 */
  function parse(rows, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    if (!rows || rows.length < 20) throw new Error('至少要有 20 行样本');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const ti = head.findIndex((h) => h.toLowerCase() === String(o.timeCol).toLowerCase());
    const si = head.findIndex((h) => h.toLowerCase() === String(o.statusCol).toLowerCase());
    if (ti < 0 || si < 0) throw new Error('需要生存时间与结局两列（当前列名：' + head.join('、') + '）');

    let used = (o.covariates || []).slice();
    if (o.expose && used.indexOf(o.expose) < 0) used.unshift(o.expose);
    used = used.filter((n, i, a) => n && a.indexOf(n) === i && n !== head[ti] && n !== head[si]);
    if (!used.length) throw new Error('至少选一个暴露因素或协变量');

    const idx = used.map((n) => head.indexOf(n));
    if (idx.some((i) => i < 0)) throw new Error('有变量在表里找不到：' + used.filter((n) => head.indexOf(n) < 0).join('、'));

    const keep = [];
    const time = [], status = [];
    rows.slice(1).forEach((r) => {
      if (!r || !r.length) return;
      const t = num(r[ti]), s = num(r[si]);
      if (!isFinite(t) || !isFinite(s)) return;
      keep.push(r);
      time.push(t);
      status.push(s > 0 ? 1 : 0);
    });
    if (keep.length < 20) throw new Error('有效样本不足 20 行');
    if (status.reduce((a, b) => a + b, 0) < 10) throw new Error('事件数太少（<10）');

    /* 连续变量分组规则："Age:38,50" 或 "Weight:median" / "Tall:quartile" */
    const grpRules = {};
    String(o.groupCont || '').split(/[;；]/).forEach((seg) => {
      const m = /^([^:：]+)[:：](.+)$/.exec(seg.trim());
      if (m) grpRules[m[1].trim()] = m[2].trim();
    });

    const vars = used.map((name, k) => {
      const ci = idx[k];
      const raw = keep.map((r) => String(r[ci] == null ? '' : r[ci]).trim());
      const nums = raw.map((v) => num(v));
      const isNumStr = (v) => /^[-+]?\d*\.?\d+([eE][-+]?\d+)?$/.test(v);
      const textCnt = raw.filter((v) => v !== '' && !isNumStr(v)).length;
      /* 水平顺序 = 数据里首次出现的顺序：参照水平取第一个遇到的值，
       * 这与原平台的表头一致（FeMale 在前、Grade 里先遇到 2、Stage 里先遇到 S3）。 */
      const uniq = Array.from(new Set(raw.filter((v) => v !== '')));
      let kind = (textCnt === 0 && uniq.length > 5) ? 'cont' : 'cat';
      let levels = null;
      /* 分类保留原始字符串（"Male"/"S3"），连续才用数值数组。
       * 之前一律用 nums，分类列的 values 全是 NaN，参照水平统计不出来、哑变量整列是 0。 */
      let values = kind === 'cont' ? nums : raw.slice();

      if (grpRules[name]) {
        /* 手动指定连续变量转分类 */
        const rule = grpRules[name];
        const fin = nums.filter((v) => isFinite(v)).sort((a, b) => a - b);
        let cuts = [];
        if (/^median$/i.test(rule)) cuts = [fin[Math.floor(fin.length / 2)]];
        else if (/^quartile$/i.test(rule)) {
          cuts = [0.25, 0.5, 0.75].map((q) => fin[Math.floor((fin.length - 1) * q)]);
        } else {
          cuts = rule.split(/[,，]/).map((x) => Number(x)).filter((x) => isFinite(x)).sort((a, b) => a - b);
        }
        cuts = cuts.filter((v, i, a) => a.indexOf(v) === i);
        if (cuts.length) {
          const lab = (v) => {
            if (!isFinite(v)) return 'NA';
            const k = cuts.filter((c) => v > c).length;
            if (k === 0) return '≤' + cuts[0];
            if (k === cuts.length) return '>' + cuts[cuts.length - 1];
            return '>' + cuts[k - 1] + ' & ≤' + cuts[k];
          };
          levels = Array.from(new Set(nums.map(lab))).sort((a, b) => {
            const va = a.startsWith('≤') ? -Infinity : Number(a.match(/>([\d.]+)/)[1]);
            const vb = b.startsWith('≤') ? -Infinity : Number(b.match(/>([\d.]+)/)[1]);
            return va - vb;
          });
          kind = 'cat';
          values = nums.map(lab);
        }
      }
      if (kind === 'cat' && !levels) levels = uniq;
      return {
        name, kind, levels, values,
        raw: kind === 'cont' ? nums : values,
        miss: raw.filter((v) => v === '').length,
      };
    });

    return { time, status, vars, n: keep.length, events: status.reduce((a, b) => a + b, 0), names: head };
  }

  /* 把若干变量拼成设计矩阵：连续直接入模，分类做 k-1 个哑变量 */
  function design(data, varNames) {
    const vars = data.vars.filter((v) => varNames.indexOf(v.name) >= 0);
    const cols = [];       // 每列对应 {var, level}
    vars.forEach((v) => {
      if (v.kind === 'cont') cols.push({ v, level: null });
      else v.levels.slice(1).forEach((lv) => cols.push({ v, level: lv }));
    });
    const X = data.time.map((_, i) => cols.map((c) => {
      if (c.level == null) {
        const x = num(c.v.values[i]);
        return isFinite(x) ? x : 0;
      }
      return c.v.values[i] === c.level ? 1 : 0;
    }));
    return { X, cols, vars };
  }

  /* ------------------------------ Cox 拟合 ------------------------------ */
  function coxFit(X, time, status, maxIter) {
    const n = time.length, p = X[0].length;
    if (!p) throw new Error('模型里没有变量');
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
      if (!step) throw new Error('模型奇异：某变量可能只有一个水平，或与其他变量完全共线');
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

    /* 方差：(-H)^-1 在标准化尺度上算，再按 sd 缩回原始尺度 */
    const invH = invert(cur.H.map((row) => row.map((v) => -v)));
    if (!invH) throw new Error('信息矩阵不可逆，检查是否共线');
    const varRaw = invH.map((row, a) => row.map((v, b) => v / (sd[a] * sd[b])));
    const betaRaw = beta.map((b, j) => b / sd[j]);
    return { beta: betaRaw, var: varRaw, loglik: cur.loglik, n, p, converged, iter };
  }

  function coxRows(fit, cols) {
    return cols.map((c, j) => {
      const b = fit.beta[j];
      const se = Math.sqrt(Math.max(0, fit.var[j][j]));
      const z = se > 0 ? b / se : NaN;
      return {
        name: c.v.name, level: c.level,
        beta: b, se, z, p: pTwo(z),
        hr: Math.exp(b),
        lo: Math.exp(b - 1.96 * se),
        hi: Math.exp(b + 1.96 * se),
      };
    });
  }

  /* ------------------------------ 三线表数据 ------------------------------ */
  function buildTable(data, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    const names = data.vars.map((v) => v.name);
    const uni = {};
    /* 单因素：每个变量单独建模 */
    data.vars.forEach((v) => {
      const d = design(data, [v.name]);
      try {
        const fit = coxFit(d.X, data.time, data.status);
        uni[v.name] = coxRows(fit, d.cols);
      } catch (e) { uni[v.name] = null; }
    });
    /* 多因素：全部变量一起 */
    const dm = design(data, names);
    const mfit = coxFit(dm.X, data.time, data.status);
    const multi = {};
    coxRows(mfit, dm.cols).forEach((r) => {
      if (!multi[r.name]) multi[r.name] = [];
      multi[r.name].push(r);
    });

    /* 按 P 值筛选（用多因素 p） */
    let keep = names.slice();
    const thr = Number(o.pFilter);
    if (isFinite(thr) && thr > 0) {
      keep = names.filter((n) => (multi[n] || []).some((r) => r.p < thr));
      if (!keep.length) keep = names.slice();
    }

    /* 组装行：变量分组行 + 水平行 */
    const rows = [];
    keep.forEach((n) => {
      const v = data.vars.find((x) => x.name === n);
      const un = uni[n] || [];
      const mu = multi[n] || [];
      if (v.kind === 'cont') {
        /* 连续变量一行写完：变量名与系数同一行，不再单独起分组行（否则 Age 会出现两次） */
        const u = un[0] || {};
        const m = mu[0] || {};
        rows.push({ type: 'row', name: n, cont: true, uni: u, multi: m });
      } else {
        rows.push({ type: 'group', name: n });
        rows.push({ type: 'row', name: v.levels[0], ref: true, uni: null, multi: null });
        v.levels.slice(1).forEach((lv) => {
          rows.push({
            type: 'row', name: lv,
            uni: un.find((r) => r.level === lv) || null,
            multi: mu.find((r) => r.level === lv) || null,
          });
        });
      }
    });
    return { rows, uni, multi, keep, fit: mfit, data, cols: dm.cols };
  }

  /* ------------------------------ VIF ------------------------------ */
  /* 用「其余协变量线性回归」的 R² 算 VIF（Cox 下的常用近似） */
  function vif(data, names) {
    const dm = design(data, names);
    const p = dm.cols.length;
    const out = [];
    if (p < 2) return out;
    for (let j = 0; j < p; j++) {
      const y = dm.X.map((r) => r[j]);
      const Xo = dm.X.map((r) => r.filter((_, k) => k !== j));
      const q = Xo[0].length;
      const A = Array.from({ length: q }, () => new Array(q).fill(0));
      const bvec = new Array(q).fill(0);
      const my = y.reduce((a, b) => a + b, 0) / y.length;
      for (let i = 0; i < Xo.length; i++) {
        for (let a = 0; a < q; a++) {
          bvec[a] += Xo[i][a] * (y[i] - my);
          for (let b = 0; b < q; b++) A[a][b] += Xo[i][a] * Xo[i][b];
        }
      }
      const coef = solve(A, bvec);
      let ssr = 0, sst = 0;
      if (coef) {
        for (let i = 0; i < Xo.length; i++) {
          const pred = Xo[i].reduce((s, v, k) => s + v * coef[k], 0);
          ssr += (y[i] - my - pred) * (y[i] - my - pred);
          sst += (y[i] - my) * (y[i] - my);
        }
      }
      const r2 = sst > 0 ? 1 - ssr / sst : 0;
      out.push({ name: dm.cols[j].level ? dm.cols[j].v.name + '=' + dm.cols[j].level : dm.cols[j].v.name, vif: r2 >= 1 ? Infinity : 1 / (1 - r2) });
    }
    return out;
  }

  /* ------------------------------ PH 假设 ------------------------------ */
  /* Schoenfeld 残差与事件时间的相关：p<0.05 提示该变量可能违反比例风险 */
  function phTest(data, names) {
    const dm = design(data, names);
    const fit = coxFit(dm.X, data.time, data.status);
    const n = data.time.length, p = dm.cols.length;
    const eta = dm.X.map((r) => r.reduce((s, v, k) => s + v * fit.beta[k], 0));
    let emax = -Infinity;
    eta.forEach((e) => { if (e > emax) emax = e; });
    const w = eta.map((e) => Math.exp(e - emax));
    const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => data.time[b] - data.time[a]);
    const res = Array.from({ length: p }, () => []);
    const times = [];
    let i = 0;
    const rX = new Array(p).fill(0);
    let rW = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && data.time[order[j + 1]] === data.time[order[i]]) j += 1;
      for (let k = i; k <= j; k++) {
        const id = order[k];
        rW += w[id];
        for (let a = 0; a < p; a++) rX[a] += w[id] * dm.X[id][a];
      }
      for (let k = i; k <= j; k++) {
        const id = order[k];
        if (!data.status[id]) continue;
        times.push(data.time[id]);
        for (let a = 0; a < p; a++) res[a].push(dm.X[id][a] - rX[a] / rW);
      }
      i = j + 1;
    }
    const rank = (arr) => {
      const idx = arr.map((v, k) => k).sort((a, b) => arr[a] - arr[b]);
      const r = new Array(arr.length);
      let k = 0;
      while (k < idx.length) {
        let e = k;
        while (e + 1 < idx.length && arr[idx[e + 1]] === arr[idx[k]]) e += 1;
        const avg = (k + e) / 2 + 1;
        for (let t = k; t <= e; t++) r[idx[t]] = avg;
        k = e + 1;
      }
      return r;
    };
    const tr = rank(times);
    const corr = (a, b) => {
      const n2 = a.length;
      const ma = a.reduce((x, y) => x + y, 0) / n2, mb = b.reduce((x, y) => x + y, 0) / n2;
      let sa = 0, sb = 0, sab = 0;
      for (let k = 0; k < n2; k++) {
        sa += (a[k] - ma) ** 2; sb += (b[k] - mb) ** 2; sab += (a[k] - ma) * (b[k] - mb);
      }
      return sab / Math.sqrt(sa * sb || 1);
    };
    return dm.cols.map((c, a) => {
      const r = corr(rank(res[a]), tr);
      const df = Math.max(1, times.length - 2);
      const t = r * Math.sqrt(df / Math.max(1e-12, 1 - r * r));
      /* 相关系数的 t 检验双尾 p */
      const pv = 2 * (1 - tCDF(Math.abs(t), df));
      return {
        name: c.level ? c.v.name + '=' + c.level : c.v.name,
        rho: r, chi: r * r * times.length, p: pv,
      };
    });
  }
  /* t 分布 CDF（用不完全 beta 的连分式） */
  function tCDF(t, df) {
    const x = df / (df + t * t);
    const ib = ibeta(df / 2, 0.5, x);
    return 1 - ib / 2;
  }
  function gammln(xx) {
    const cof = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let x = xx, y = xx, tmp = x + 5.5;
    tmp -= (x + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) { y += 1; ser += cof[j] / y; }
    return -tmp + Math.log(2.5066282746310005 * ser / x);
  }
  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-10, FPMIN = 1e-300;
    const qab = a + b, qap = a + 1, qam = a - 1;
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
  function ibeta(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(gammln(a + b) - gammln(a) - gammln(b) + a * Math.log(x) + b * Math.log(1 - x));
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }

  /* ------------------------------ 逐步回归 ------------------------------ */
  /* 贪心 + AIC/BIC；变量不多时够用，结果与 R step() 基本一致 */
  function stepwise(data, names, direction, criterion) {
    const k = criterion === 'BIC' ? Math.log(data.n) : 2;
    const score = (set) => {
      try {
        const dm = design(data, set);
        const fit = coxFit(dm.X, data.time, data.status);
        return -2 * fit.loglik + k * dm.cols.length;
      } catch (e) { return Infinity; }
    };
    let cur = direction === 'backward' ? names.slice() : [];
    let best = score(cur);
    let improved = true;
    while (improved) {
      improved = false;
      if (direction !== 'backward') {
        for (const n of names) {
          if (cur.indexOf(n) >= 0) continue;
          const cand = cur.concat([n]);
          const s = score(cand);
          if (s < best - 1e-9) { cur = cand; best = s; improved = true; break; }
        }
      }
      if (!improved && direction !== 'forward') {
        for (const n of cur.slice()) {
          const cand = cur.filter((x) => x !== n);
          if (!cand.length) continue;
          const s = score(cand);
          if (s < best - 1e-9) { cur = cand; best = s; improved = true; break; }
        }
      }
      if (!cur.length) break;
    }
    return cur.length ? cur : names.slice();
  }

  /* ------------------------------ 三线表渲染 ------------------------------ */
  function fmtP(p, digits) {
    if (!isFinite(p)) return 'NA';
    if (p < 0.01) return '<0.01';
    if (p < 0.001) return '<0.001';
    return p.toFixed(Math.max(2, digits));
  }

  function renderTable(tab, styleIn, mode) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const digits = Number(st.digits) || 2;
    const both = mode === 'both';
    const useUni = mode === 'uni';
    const showForest = st.showForest && !both;
    /* 合并表列多一倍，按 0.82 压缩列宽并收窄变量名列，否则整表被 CSS 缩到 0.6、字都看不清 */
    const colWs = both ? st.colWs.map((w) => Math.round(w * 0.82)) : st.colWs.slice();
    const labelW = both ? Math.max(110, Math.round(st.labelW * 0.82)) : st.labelW;
    const fw = showForest ? st.forestW : 0;
    const tableW = labelW + colWs.reduce((a, b) => a + b, 0) * (both ? 2 : 1);
    const W = Math.max(360, tableW + fw + st.pad * 2);
    const rows = tab.rows;
    const rowH = st.rowH, gH = st.groupRowH;
    let contentH = st.headerH;
    rows.forEach((r) => { contentH += r.type === 'group' ? gH : rowH; });
    const axisH = showForest ? 44 : 0;
    const titleH = st.title ? st.titleSize + 12 : 0;
    const H = Math.max(120, Number(st.height) > 0 ? Number(st.height)
      : Math.ceil(st.pad * 2 + titleH + contentH + axisH + 12));

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');
    const x0 = st.pad;
    let y = st.pad;
    if (st.title) {
      p.push('<text x="' + r1(W / 2) + '" y="' + r1(y + st.titleSize) + '" font-family="' + esc(family(st.font))
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
      y += titleH;
    }

    /* 列坐标 */
    const labelX = x0;
    const colsX = [];
    let cx = x0 + labelW;
    const nSet = both ? 2 : 1;
    for (let s = 0; s < nSet; s++) {
      const set = [];
      colWs.forEach((w) => { set.push(cx); cx += w; });
      colsX.push(set);
    }
    const forestX = cx;

    const txt = (x, yy, s, opt) => p.push('<text x="' + r1(x) + '" y="' + r1(yy) + '" font-family="'
      + esc(family(st.font)) + '" font-size="' + (opt && opt.size ? opt.size : st.fontSize)
      + '" fill="' + esc((opt && opt.fill) || st.textColor) + '"'
      + (opt && opt.anchor ? ' text-anchor="' + opt.anchor + '"' : '')
      + (opt && opt.weight ? ' font-weight="' + opt.weight + '"' : '') + '>' + esc(s) + '</text>');

    /* 顶部粗线 */
    const fullW = tableW + fw;
    p.push('<line x1="' + x0 + '" y1="' + r1(y) + '" x2="' + r1(x0 + fullW) + '" y2="' + r1(y)
      + '" stroke="' + esc(st.lineColor) + '" stroke-width="1.6"/>');
    y += 6;

    /* 表头 */
    const hy = y + st.headerH / 2 + 3;
    if (both) {
      txt(labelX + 4, hy + 8, 'Variables', { weight: 600 });
      txt((colsX[0][0] + colsX[0][4] + colWs[4]) / 2, hy - 6, 'Univariate', { weight: 600, anchor: 'middle' });
      txt((colsX[1][0] + colsX[1][4] + colWs[4]) / 2, hy - 6, 'Multivariate', { weight: 600, anchor: 'middle' });
      ['β', 'S.E', 'Z', 'P', 'OR(95%CI)'].forEach((h, i) => {
        txt(colsX[0][i] + 4, hy + 8, h, { weight: 600 });
        txt(colsX[1][i] + 4, hy + 8, h, { weight: 600 });
      });
    } else {
      txt(labelX + 4, hy + 2, 'Variables', { weight: 600 });
      ['β', 'S.E', 'Z', 'P', 'OR(95%CI)'].forEach((h, i) => txt(colsX[0][i] + 4, hy + 2, h, { weight: 600 }));
      if (showForest) txt(forestX + 4, hy + 2, '', { weight: 600 });
    }
    y += st.headerH;
    p.push('<line x1="' + x0 + '" y1="' + r1(y) + '" x2="' + r1(x0 + fullW) + '" y2="' + r1(y)
      + '" stroke="' + esc(st.lineColor) + '" stroke-width="1.2"/>');

    /* 行 */
    const fRows = [];
    rows.forEach((r) => {
      const h = r.type === 'group' ? gH : rowH;
      if (r.type === 'group') {
        p.push('<rect x="' + x0 + '" y="' + r1(y) + '" width="' + tableW + '" height="' + h
          + '" fill="' + esc(st.groupBg) + '"/>');
        txt(labelX + 4, y + h / 2 + 3, r.name, { weight: 600 });
      } else {
        const yy = y + h / 2 + 3;
        txt(labelX + (r.cont ? 4 : 14), yy, r.name, {});
        const sets = both ? [r.uni, r.multi] : [useUni ? r.uni : r.multi];
        sets.forEach((rr, si) => {
          if (!rr) {
            if (r.ref) txt(colsX[si][4] + 4, yy, st.refText, {});
            return;
          }
          const f = (v) => (isFinite(v) ? v.toFixed(digits) : 'NA');
          txt(colsX[si][0] + 4, yy, f(rr.beta));
          txt(colsX[si][1] + 4, yy, f(rr.se));
          txt(colsX[si][2] + 4, yy, f(rr.z));
          txt(colsX[si][3] + 4, yy, fmtP(rr.p, digits));
          txt(colsX[si][4] + 4, yy, rr.hr.toFixed(digits) + '(' + rr.lo.toFixed(digits)
            + '~' + rr.hi.toFixed(digits) + ')');
        });
        const fr = useUni ? r.uni : r.multi;
        if (showForest && fr) fRows.push({ y: y + h / 2, r: fr });
      }
      y += h;
    });

    /* 底线 */
    p.push('<line x1="' + x0 + '" y1="' + r1(y) + '" x2="' + r1(x0 + fullW) + '" y2="' + r1(y)
      + '" stroke="' + esc(st.lineColor) + '" stroke-width="1.6"/>');

    /* 森林图：对数轴，覆盖所有 CI，虚线在 HR=1 */
    if (showForest && fRows.length) {
      let lo = 1, hi = 1;
      fRows.forEach((f) => { lo = Math.min(lo, f.r.lo); hi = Math.max(hi, f.r.hi); });
      /* 轴范围要包住所有 CI，否则宽区间的线段会画到框外 */
      lo = Math.max(0.01, lo * 0.9);
      hi = hi * 1.1;
      const ax = forestX + 6;
      const aw = st.forestW - 16;
      const LX = (v) => ax + (Math.log(v) - Math.log(lo)) / (Math.log(hi) - Math.log(lo)) * aw;
      const baseY = y + 14;
      /* 参考线 */
      p.push('<line x1="' + r1(LX(1)) + '" y1="' + r1(st.pad + titleH + 6) + '" x2="' + r1(LX(1))
        + '" y2="' + r1(baseY) + '" stroke="' + esc(st.refLine) + '" stroke-width="0.9" stroke-dasharray="3 2"/>');
      fRows.forEach((f) => {
        const r = f.r;
        p.push('<line x1="' + r1(LX(r.lo)) + '" y1="' + r1(f.y) + '" x2="' + r1(LX(r.hi)) + '" y2="' + r1(f.y)
          + '" stroke="' + esc(st.forestColor) + '" stroke-width="1"/>');
        p.push('<circle cx="' + r1(LX(r.hr)) + '" cy="' + r1(f.y) + '" r="2.6" fill="'
          + esc(st.forestColor) + '"/>');
      });
      /* 轴刻度：0.25/0.5/1/2/4/8 里落在范围内的 */
      [0.02, 0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8, 16, 32].filter((v) => v >= lo && v <= hi).forEach((v) => {
        p.push('<line x1="' + r1(LX(v)) + '" y1="' + r1(baseY) + '" x2="' + r1(LX(v)) + '" y2="'
          + r1(baseY + 4) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        txt(LX(v), baseY + 4 + st.axisTickSize + 2, String(v), { size: st.axisTickSize, anchor: 'middle' });
      });
      p.push('<line x1="' + r1(ax) + '" y1="' + r1(baseY) + '" x2="' + r1(ax + aw) + '" y2="' + r1(baseY)
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    }

    p.push('</svg>');
    return p.join('');
  }

  /* 通用小表（PH 检验、VIF 用）：三线表样式，行数少、列数少 */
  function renderSimpleTable(headers, rows, styleIn, opt) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const o = opt || {};
    const colWs = o.colWs || headers.map(() => 90);
    const W = Math.max(320, st.pad * 2 + colWs.reduce((a, b) => a + b, 0));
    const rowH = st.rowH;
    const H = Math.ceil(st.pad * 2 + st.headerH + rows.length * rowH + 10);
    const p = [];
    /* inline style 盖掉 #tk-plot svg{width:100%}：小表被放大到容器宽会让字号失真 */
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" style="width:auto;max-width:100%;height:auto" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');
    let y = st.pad, x = st.pad;
    const txt = (xx, yy, s2, a) => p.push('<text x="' + r1(xx) + '" y="' + r1(yy)
      + '" font-family="' + esc(family(st.font)) + '" font-size="' + st.fontSize
      + '" fill="' + esc(st.textColor) + '"' + (a ? ' text-anchor="' + a + '"' : '') + '>' + esc(s2) + '</text>');
    const totalW = colWs.reduce((a, b) => a + b, 0);
    p.push('<line x1="' + st.pad + '" y1="' + r1(y) + '" x2="' + r1(st.pad + totalW) + '" y2="' + r1(y)
      + '" stroke="' + esc(st.lineColor) + '" stroke-width="1.6"/>');
    y += 6;
    let cx = st.pad;
    headers.forEach((h, i) => { txt(cx + 4, y + st.headerH / 2 + 4, h, null); cx += colWs[i]; });
    y += st.headerH;
    p.push('<line x1="' + st.pad + '" y1="' + r1(y) + '" x2="' + r1(st.pad + totalW) + '" y2="' + r1(y)
      + '" stroke="' + esc(st.lineColor) + '" stroke-width="1.2"/>');
    rows.forEach((r, ri) => {
      if (o.zebra && ri % 2 === 1) {
        p.push('<rect x="' + st.pad + '" y="' + r1(y) + '" width="' + totalW + '" height="' + rowH
          + '" fill="#F4F4F4"/>');
      }
      let x2 = st.pad;
      r.forEach((cell, i) => {
        txt(x2 + 4, y + rowH / 2 + 3, cell, null);
        x2 += colWs[i];
      });
      y += rowH;
    });
    p.push('<line x1="' + st.pad + '" y1="' + r1(y) + '" x2="' + r1(st.pad + totalW) + '" y2="' + r1(y)
      + '" stroke="' + esc(st.lineColor) + '" stroke-width="1.6"/>');
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 导出 ------------------------------ */
  function toCsv(tab, digits) {
    const d = Number(digits) || 2;
    const lines = ['variable,level,beta,se,z,p,hr,ci_low,ci_high,uni_beta,uni_p,uni_hr'];
    tab.rows.forEach((r) => {
      if (r.type === 'group') { lines.push(['[' + r.name + ']'].join(',')); return; }
      const m = r.multi || {};
      const u = r.uni || {};
      lines.push([r.cont ? r.name : '', r.name,
        isFinite(m.beta) ? m.beta.toFixed(4) : '', isFinite(m.se) ? m.se.toFixed(4) : '',
        isFinite(m.z) ? m.z.toFixed(3) : '', isFinite(m.p) ? m.p.toExponential(3) : '',
        isFinite(m.hr) ? m.hr.toFixed(4) : '', isFinite(m.lo) ? m.lo.toFixed(4) : '',
        isFinite(m.hi) ? m.hi.toFixed(4) : '',
        isFinite(u.beta) ? u.beta.toFixed(4) : '', isFinite(u.p) ? u.p.toExponential(3) : '',
        isFinite(u.hr) ? u.hr.toFixed(4) : ''].join(','));
    });
    return lines.join('\n');
  }

  root.CX = {
    DEFAULT_OPTS, DEFAULT_STYLE,
    parse, design, coxFit, coxRows, buildTable, vif, phTest, stepwise,
    renderTable, renderSimpleTable, toCsv, fmtP, normSF, pTwo,
  };
})(typeof window !== 'undefined' ? window : globalThis);
