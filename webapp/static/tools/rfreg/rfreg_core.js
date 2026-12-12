/* 随机森林（回归）内核
 *
 * 结局是连续变量时的随机森林：
 *   - 每棵树 bootstrap 抽样本、每个节点随机抽 mtry 个特征（回归默认 p/3）；
 *   - 节点按「加权方差的下降」挑切点，叶子取均值；
 *   - 预测取所有树的平均。
 *
 * 重要性用**折外置换**：在留出折上把某个特征打乱，看 R²/MSE 掉多少，
 * 归一化成「MSE 上升百分比」（randomForest 包的 %IncMSE）。折与折之间给出均值 ± SD，
 * 显著性用各折的 t 检验（H0：平均重要性 ≤ 0）。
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

  function mulberry32(a) {
    let t = a >>> 0;
    return function () {
      t = (t + 0x6D2B79F5) >>> 0;
      let x = Math.imul(t ^ (t >>> 15), 1 | t);
      x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
      return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ============================ 解析 ============================ */
  /* 首列结局（连续），其余列特征。全是数字才行——文本列意味着这是分类问题，
   * 直接提示去用分类版卡片，而不是悄悄给它做标签编码。 */
  function parse(rows) {
    if (!rows || rows.length < 15) throw new Error('至少要有表头 + 14 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (body.length < 15) throw new Error('有效数据不足 15 行');

    const p0 = head.length - 1;
    if (p0 < 1) throw new Error('除结局列外至少要 1 列特征');

    const y = [];
    const names = [];
    const keepJ = [];
    const skipped = [];
    for (let j = 1; j < head.length; j++) {
      let num = 0, tot = 0;
      for (const r of body) {
        const s = String(r[j] == null ? '' : r[j]).trim();
        if (!s) continue;
        tot++;
        if (isFinite(toNum(r[j]))) num++;
      }
      if (tot && num / tot >= 0.99) { names.push(head[j] || ('V' + j)); keepJ.push(j); }
      else skipped.push(head[j] || ('V' + j));
    }
    if (!names.length) throw new Error('没有可用的数值特征列');

    /* 结局列：非数字 → 明确拦下 */
    const yText = [];
    for (const r of body) {
      const raw = r[0];
      const v = toNum(raw);
      const s = String(raw == null ? '' : raw).trim();
      if (!s) { y.push(NaN); continue; }
      if (!isFinite(v)) yText.push(s);
      y.push(v);
    }
    if (yText.length > body.length * 0.2) {
      throw new Error('首列看起来是分类结局（如 ' + yText[0] + '），这张卡只做连续结局；'
        + '分类请用「随机森林」分类版卡片');
    }

    const X = [];
    const yKeep = [];
    let dropped = 0;
    for (let i = 0; i < body.length; i++) {
      if (!isFinite(y[i])) { dropped++; continue; }
      const row = new Float64Array(names.length);
      let bad = false;
      for (let j = 0; j < names.length; j++) {
        const v = toNum(body[i][keepJ[j]]);
        if (!isFinite(v)) { bad = true; break; }
        row[j] = v;
      }
      if (bad) { dropped++; continue; }
      yKeep.push(y[i]);
      X.push(row);
    }
    if (yKeep.length < 15) throw new Error('剔除缺失后只剩 ' + yKeep.length + ' 行');

    const n = yKeep.length, p = names.length;
    const flat = new Float64Array(n * p);
    for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) flat[i * p + j] = X[i][j];
    let yMin = Infinity, yMax = -Infinity;
    for (const v of yKeep) { yMin = Math.min(yMin, v); yMax = Math.max(yMax, v); }

    return {
      n, p, names, y: Float64Array.from(yKeep), X: flat,
      yName: head[0] || 'y', yMin, yMax, dropped, skipped,
    };
  }

  /* ============================ 单棵树 ============================ */
  /* 回归树：叶子是均值，切点按加权方差下降选。用 (sum, sumsq) 前缀扫描，
   * 换切点不用重扫样本。 */
  function buildTree(data, idx, cfg, rnd, depth) {
    const n = idx.length, p = data.p, X = data.X, y = data.y;
    let sy = 0, sy2 = 0;
    for (const i of idx) { const v = y[i]; sy += v; sy2 += v * v; }
    const mean = sy / n;
    const leaf = { v: mean };
    if (n < 2 * cfg.minLeaf || depth >= cfg.maxDepth) return leaf;
    const varP = sy2 / n - mean * mean;
    if (!(varP > 1e-12)) return leaf;

    const feat = cfg.mtry >= p ? Array.from({ length: p }, (_, j) => j) : (() => {
      const pool = Array.from({ length: p }, (_, j) => j);
      const out = [];
      for (let k = 0; k < cfg.mtry; k++) {
        const r = k + Math.floor(rnd() * (p - k));
        const t = pool[k]; pool[k] = pool[r]; pool[r] = t;
        out.push(pool[k]);
      }
      return out;
    })();

    let best = null;
    for (const f of feat) {
      const order = idx.slice().sort((a, b) => X[a * p + f] - X[b * p + f]);
      let ls = 0, lq = 0;
      for (let k = 0; k < order.length - 1; k++) {
        const i = order[k];
        ls += y[i]; lq += y[i] * y[i];
        const nL = k + 1, nR = n - nL;
        if (nL < cfg.minLeaf || nR < cfg.minLeaf) continue;
        const vL = X[order[k] * p + f], vR = X[order[k + 1] * p + f];
        if (vL === vR) continue;
        const sL = lq / nL - (ls / nL) * (ls / nL);
        const sR = (sy2 - lq) / nR - ((sy - ls) / nR) * ((sy - ls) / nR);
        const gain = varP - (nL / n) * Math.max(0, sL) - (nR / n) * Math.max(0, sR);
        if (gain > 1e-12 && (!best || gain > best.gain)) {
          best = { f, thr: (vL + vR) / 2, gain };
        }
      }
    }
    if (!best) return leaf;
    const L = [], R = [];
    for (const i of idx) (X[i * p + best.f] <= best.thr ? L : R).push(i);
    if (!L.length || !R.length) return leaf;
    return {
      f: best.f, thr: best.thr, cover: n, gain: best.gain,
      l: buildTree(data, L, cfg, rnd, depth + 1),
      r: buildTree(data, R, cfg, rnd, depth + 1),
      v: mean,
    };
  }

  function treePredict(nd, X, i, p) {
    let cur = nd;
    while (cur.f != null) cur = X[i * p + cur.f] <= cur.thr ? cur.l : cur.r;
    return cur.v;
  }

  function trainForest(data, idx, cfg, rnd) {
    const trees = [];
    const n = idx.length;
    /* inBag[t][i]：第 t 棵树是否见过样本 i。置换重要性必须在「没见过这些样本」的
     * 那部分树上算，否则模型已经记住了特征与结局的对应关系，打乱也看不出下降。 */
    const inBag = [];
    for (let t = 0; t < cfg.ntree; t++) {
      const boot = new Array(n);
      const mark = new Uint8Array(data.n);
      for (let i = 0; i < n; i++) {
        const pick = idx[Math.floor(rnd() * n)];
        boot[i] = pick;
        mark[pick] = 1;
      }
      trees.push(buildTree(data, boot, cfg, rnd, 0));
      inBag.push(mark);
    }
    return { trees, inBag };
  }

  /* 单棵树预测，可把某个特征替换成指定值（置换重要性用） */
  function treePredict2(nd, X, i, p, j, ov) {
    let cur = nd;
    while (cur.f != null) {
      const xv = cur.f === j ? ov : X[i * p + cur.f];
      cur = xv <= cur.thr ? cur.l : cur.r;
    }
    return cur.v;
  }

  function predict(forest, data, idx) {
    const trees = forest.trees || forest;
    const out = new Float64Array(idx.length);
    for (let a = 0; a < idx.length; a++) {
      let s = 0;
      for (const tr of trees) s += treePredict(tr, data.X, idx[a], data.p);
      out[a] = s / trees.length;
    }
    return out;
  }

  function r2Of(y, pv) {
    let my = 0;
    for (const v of y) my += v;
    my /= y.length;
    let ss = 0, st = 0;
    for (let i = 0; i < y.length; i++) {
      const d = y[i] - pv[i];
      ss += d * d;
      st += (y[i] - my) * (y[i] - my);
    }
    return st > 0 ? 1 - ss / st : 0;
  }

  function mseOf(y, pv) {
    let s = 0;
    for (let i = 0; i < y.length; i++) s += (y[i] - pv[i]) * (y[i] - pv[i]);
    return s / y.length;
  }

  /* ============================ 交叉验证 + 置换重要性 ============================ */
  /* 每折：
   *   1) 用训练折建森林（记录每棵树的袋内标记）；
   *   2) 只用「该折训练集里、对这棵树是袋外」的样本算基准 MSE —— 相当于 OOB 口径，
   *      比只拿留出折那十来个样本稳定得多（留出折太小会让 %IncMSE 飙到几千）；
   *   3) 对每个特征，重复 nperm 次把该列在这些 OOB 样本间打乱，重算 MSE，
   *      重要性 = (MSE_perm − MSE_base)/MSE_base × 100；
   *   4) 折间给均值 ± SD，并用单样本 t 检验（H0：均值 ≤ 0）定星号。
   * 留出折本身的预测单独收着，用来画「预测 vs 实际」的 R² 散点。 */
  function fit(data, opt) {
    const o = opt || {};
    const n = data.n, p = data.p;
    const cfg = {
      ntree: Math.max(20, Math.min(1000, +o.ntree || 100)),
      mtry: Math.max(1, Math.min(p, +o.mtry || Math.max(1, Math.round(p / 3)))),
      minLeaf: Math.max(1, +o.minLeaf || 5),
      maxDepth: Math.max(2, Math.min(60, +o.maxDepth || 40)),
      folds: Math.max(2, Math.min(20, +o.folds || 10)),
      nperm: Math.max(1, Math.min(50, +o.nperm || 5)),
      seed: +o.seed || 1234,
    };
    const rnd = mulberry32(cfg.seed);

    const order = Array.from({ length: n }, (_, i) => i);
    for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = order[i]; order[i] = order[j]; order[j] = t; }
    const fold = new Int32Array(n).fill(-1);
    order.forEach((v, i) => { fold[v] = i % cfg.folds; });

    const impFolds = [];
    const oof = new Float64Array(n).fill(NaN);
    const foldR2 = [];
    const permVal = new Float64Array(n);

    for (let f = 0; f < cfg.folds; f++) {
      const tr = [], te = [];
      for (let i = 0; i < n; i++) (fold[i] === f ? te : tr).push(i);
      if (tr.length < 12 || te.length < 2) continue;

      const forest = trainForest(data, tr, cfg, rnd);
      /* 留出折预测（每折只出这一份，最后拼成折外序列） */
      const tePred = predict(forest, data, te);
      for (let a = 0; a < te.length; a++) oof[te[a]] = tePred[a];
      foldR2.push(r2Of(te.map((i) => data.y[i]), tePred));

      /* OOB 样本集合：在训练折里，至少有一棵树没见过它。
       * 注意判据是「至少一棵树漏掉」，不是「所有树都漏掉」——
       * 后者在 100 棵树时几乎为空（0.63^100 ≈ 0），整段重要性会全变成 0。 */
      const oobIdx = [];
      for (const i of tr) {
        let missed = false;
        for (const mark of forest.inBag) if (!mark[i]) { missed = true; break; }
        if (missed) oobIdx.push(i);
      }
      if (oobIdx.length < 8) { impFolds.push(new Float64Array(p)); continue; }

      const oobBase = (j, ovs) => {
        let s = 0, cnt = 0;
        for (let a = 0; a < oobIdx.length; a++) {
          const i = oobIdx[a];
          let v = 0, k = 0;
          for (let t = 0; t < forest.trees.length; t++) {
            if (forest.inBag[t][i]) continue;   // 见过这行的树不参与
            v += j < 0 ? treePredict(forest.trees[t], data.X, i, p)
              : treePredict2(forest.trees[t], data.X, i, p, j, ovs[a]);
            k++;
          }
          if (!k) continue;
          const d = data.y[i] - v / k;
          s += d * d;
          cnt++;
        }
        return cnt ? s / cnt : 0;
      };

      const baseMse = oobBase(-1, null);
      const impF = new Float64Array(p);
      for (let j = 0; j < p; j++) {
        let acc = 0;
        for (let r = 0; r < cfg.nperm; r++) {
          for (let a = 0; a < oobIdx.length; a++) permVal[a] = data.X[oobIdx[a] * p + j];
          for (let a = oobIdx.length - 1; a > 0; a--) {
            const b = Math.floor(rnd() * (a + 1));
            const t = permVal[a]; permVal[a] = permVal[b]; permVal[b] = t;
          }
          const mse = oobBase(j, permVal);
          acc += baseMse > 1e-12 ? ((mse - baseMse) / baseMse) * 100 : 0;
        }
        impF[j] = acc / cfg.nperm;
      }
      impFolds.push(impF);
    }

    const F = Math.max(1, impFolds.length);
    const stats = [];
    for (let j = 0; j < p; j++) {
      let m = 0;
      for (const f of impFolds) m += f[j];
      m /= F;
      let sd = 0;
      for (const f of impFolds) sd += (f[j] - m) * (f[j] - m);
      sd = F > 1 ? Math.sqrt(sd / (F - 1)) : 0;
      const se = sd / Math.sqrt(F);
      const t = se > 1e-12 ? m / se : (m > 0 ? 99 : 0);
      const pv = studentUpperTail(t, Math.max(1, F - 1));
      stats.push({ j, name: data.names[j], mean: m, sd, se, t, p: pv, star: starOf(pv) });
    }
    stats.sort((a, b) => b.mean - a.mean);

    const yAll = [], pAll = [];
    for (let i = 0; i < n; i++) if (isFinite(oof[i])) { yAll.push(data.y[i]); pAll.push(oof[i]); }
    const r2 = r2Of(yAll, pAll);
    const rmse = Math.sqrt(mseOf(yAll, pAll));

    const fullForest = trainForest(data, Array.from({ length: n }, (_, i) => i), cfg, rnd);
    const inSample = predict(fullForest, data, Array.from({ length: n }, (_, i) => i));

    return {
      data, cfg, stats, r2, rmse, nOof: yAll.length,
      yTrue: Float64Array.from(yAll), yPred: Float64Array.from(pAll),
      foldR2, foldsUsed: F,
      inSampleR2: r2Of(data.y, inSample),
      used: stats.filter((s) => s.mean > 0 && s.p < 0.05).length,
    };
  }

  /* 学生 t 的上尾概率 P(T > t)：正规化不完全 beta 的连分式（Numerical Recipes 口径）。
   * 只用来定星号，精度到 1e-6 就够，但要保证 t=2.262/df=9 时给出 0.025 这种已知值。 */
  function betai(a, b, x) {
    if (!(x > 0)) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b)
      + a * Math.log(x) + b * Math.log(1 - x));
    if (x < (a + 1) / (a + b + 2)) return (bt * betacf(a, b, x)) / a;
    return 1 - (bt * betacf(b, a, 1 - x)) / b;
  }

  function studentUpperTail(t, df) {
    if (!(t > 0)) return 0.5;
    return 0.5 * betai(df / 2, 0.5, df / (df + t * t));
  }

  function studentCdf(t, df) {
    return 1 - studentUpperTail(t, df);
  }

  function gammaln(x) {
    const c = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let xx = x, y = x;
    let tmp = xx + 5.5;
    tmp -= (xx + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += c[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / xx);
  }

  function betacf(a, b, x) {
    const MAXIT = 300, EPS = 3e-12, FPMIN = 1e-300;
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

  function starOf(p) {
    if (!isFinite(p)) return '';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }

  function csvOf(res) {
    const lines = ['feature,mean_importance_pct,sd,se,t,p,star'];
    res.stats.forEach((s) => {
      lines.push([s.name, s.mean.toFixed(4), s.sd.toFixed(4), s.se.toFixed(4),
        s.t.toFixed(3), s.p.toFixed(5), s.star].join(','));
    });
    return lines.join('\n');
  }

  root.RFREG = { parse, fit, predict, r2Of, mseOf, starOf, studentCdf, studentUpperTail, csvOf, mulberry32, toNum };
}(typeof window !== 'undefined' ? window : globalThis));
