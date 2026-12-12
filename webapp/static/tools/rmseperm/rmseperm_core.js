/* RMSE 置换法：把「这个变量对模型有没有用」变成一个可比较的分布
 *
 * 为什么不是简单看模型系数或重要性打分
 * ------------------------------------
 * 树模型的特征重要性（impurity / gain）是在训练集上算的，连续变量、类别多的变量
 * 天然占便宜；线性模型的系数又受量纲与共线性影响。换一批样本，排序就变了。
 * 置换检验问的是另一个问题：**把这个变量的信息打散之后，模型在没见过的样本上
 * 会差多少**。差得多 → 这个变量真的在撑着预测；几乎不变 → 它只是陪跑。
 *
 * 做法（与截图那张卡片同一口径，但把统计部分做严谨）
 * ------------------------------------------------
 * 1. 先把样本按结局分层切成训练集/测试集，**划分固定**（同一 seed 下每次一样）；
 * 2. 在训练集上训练模型 -> 在测试集上算 RMSE，这是基线；
 * 3. 对第 j 个变量：只在**训练集内**打乱这一列（行与行之间交换），重训，仍用同一个
 *    测试集算 RMSE；重复 K 次，得到该变量的置换分布；
 * 4. ΔRMSE = 置换均值 − 基线。大于 0 说明打散它会让模型变差，即该变量有贡献；
 * 5. 单侧经验 p = (1 + #{置换 RMSE ≤ 基线}) / (K + 1)。
 *    这里的原假设是「打散该变量不会降低模型性能」，也就是「该变量没有预测价值」。
 *    p 小 = 几乎每次打散都让 RMSE 升高 = 变量有用。
 *
 * 为什么固定测试集而不是重算训练集 RMSE
 * ----------------------------------
 * 训练集 RMSE 会随模型容量单调下降，随机森林在训练集上几乎能拟合任何噪声，
 * 置换后 RMSE 的差异会被"过拟合能力"抹平。固定 hold-out 才能反映泛化。
 *
 * 纯前端实现（数据不出浏览器），因此对算力有约束：
 * - 树用等宽分箱找切点（O(m) 而不是排序 O(m log m)），单棵树快一个量级；
 * - 置换任务可以按变量拆给多个 Web Worker（见 rmseperm_worker.js）；
 * - 页面会先测一次训练耗时，再据此决定树数与置换次数的上限，并如实告知。
 */
(function (root) {
  'use strict';

  /* ============================ 随机数 ============================ */
  /* 固定种子的 mulberry32：可复现比"随机得更随机"重要——审稿人要求同一份数据
   * 重跑得到同一张图，Math.random 做不到。 */
  function mulberry32(a) {
    let s = a >>> 0;
    return function () {
      s = (s + 0x6D2B79F5) >>> 0;
      let t = s;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function shuffleInPlace(arr, rnd) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      const t = arr[i]; arr[i] = arr[j]; arr[j] = t;
    }
    return arr;
  }

  /* ============================ 数值解析 ============================ */
  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const x = Number(s.replace(/,/g, ''));
    return isFinite(x) ? x : NaN;
  }

  function isNumericish(v) {
    if (v == null || String(v).trim() === '') return true;   // 空值不算"非数值"
    return isFinite(toNum(v));
  }

  /* 一张表 -> { names, cols(列数组), cat, levels, y, yKind, n }
   * 判定数值/分类列的口径：非空值里 ≥95% 能转成数字就当数值列。
   * 留 5% 的余量是给 "12.5%"、"<0.01" 这类脏值兜底——真按分类处理会把它们
   * 变成几百个水平，图画出来全是噪声。 */
  function parseTable(rows) {
    if (!rows || rows.length < 3) throw new Error('表一至少要有表头 + 2 行数据');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const names = head.slice(1).map((v, i) => v || ('变量' + (i + 1)));
    if (!names.length) throw new Error('表一除首列外没有自变量列');
    const nCol = names.length;

    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (!body.length) throw new Error('表一没有数据行');

    // ---- 因变量 ----
    const yRaw = body.map((r) => r[0]);
    const yNum = yRaw.map(toNum);
    const yValid = yNum.filter((v) => isFinite(v));
    const yMissing = yNum.length - yValid.length;
    if (yValid.length < 10) throw new Error('因变量（首列）有效值不足 10 行');
    const yUniq = Array.from(new Set(yValid));
    let yKind = 'reg';
    let yLevels = null;
    if (yUniq.length === 2) {
      yKind = 'bin';
      /* 正类取较大的那个值：0/1 编码时自然是 1，Yes/No 这类字母列也能对上习惯 */
      yLevels = yUniq.slice().sort((a, b) => a - b);
    } else if (yUniq.length === 1) {
      throw new Error('因变量只有一个取值，无法建模');
    }
    if (yKind === 'reg' && yUniq.length <= 8) {
      /* 3–8 个整数水平：既不是二分类也不是连续。允许跑，但 RMSE 会变成"编码距离"，
       * 必须在页面上说清楚，否则有人会拿去当多分类精度报。 */
      yKind = 'multi';
    }

    // ---- 自变量 ----
    const cols = [];
    const cat = [];
    const levels = [];
    const imputed = [];
    const catBad = [];
    for (let j = 0; j < nCol; j++) {
      const raw = body.map((r) => r[j + 1]);
      let filled = 0, numeric = 0;
      raw.forEach((v) => {
        if (String(v == null ? '' : v).trim() === '') { filled++; return; }
        if (isNumericish(v)) numeric++;
      });
      const nonEmpty = raw.length - filled;
      const isNum = nonEmpty > 0 && numeric / nonEmpty >= 0.95;
      const arr = new Float64Array(raw.length);
      if (isNum) {
        let miss = 0;
        const tmp = raw.map((v) => {
          const x = toNum(v);
          if (!isFinite(x)) { miss++; return NaN; }
          return x;
        });
        const ok = tmp.filter((x) => isFinite(x)).sort((a, b) => a - b);
        const med = ok.length ? ok[Math.floor(ok.length / 2)] : 0;
        for (let i = 0; i < tmp.length; i++) arr[i] = isFinite(tmp[i]) ? tmp[i] : med;
        if (miss) imputed.push(names[j] + '（中位数补 ' + miss + ' 个）');
        if (miss / raw.length > 0.3) {
          /* 缺太多就不该硬补：补完这一列基本等于常数，置换它当然没差别 */
          catBad.push(names[j] + ' 缺失 ' + Math.round((miss / raw.length) * 100) + '%');
        }
        cat.push(false);
        levels.push(null);
      } else {
        const lv = [];
        const seen = Object.create(null);
        const tmp = new Array(raw.length);
        for (let i = 0; i < raw.length; i++) {
          let s = String(raw[i] == null ? '' : raw[i]).trim();
          if (!s || NA_RE.test(s)) s = '(缺失)';
          if (seen[s] == null) { seen[s] = lv.length; lv.push(s); }
          tmp[i] = seen[s];
        }
        for (let i = 0; i < tmp.length; i++) arr[i] = tmp[i];
        cat.push(true);
        levels.push(lv);
        if (lv.length > 30) catBad.push(names[j] + ' 有 ' + lv.length + ' 个水平');
      }
      cols.push(arr);
    }

    // ---- 组装有效行（因变量缺失的行整行丢掉）----
    const keep = [];
    for (let i = 0; i < body.length; i++) if (isFinite(yNum[i])) keep.push(i);
    const y = new Float64Array(keep.length);
    for (let i = 0; i < keep.length; i++) {
      const v = yNum[keep[i]];
      y[i] = yKind === 'bin' ? (v === yLevels[1] ? 1 : 0) : v;
    }
    const colsK = cols.map((c) => {
      const a = new Float64Array(keep.length);
      for (let i = 0; i < keep.length; i++) a[i] = c[keep[i]];
      return a;
    });

    return {
      yName: head[0] || 'target',
      names, cols: colsK, cat, levels,
      y, yKind, yLevels,
      n: keep.length, p: nCol,
      droppedY: yMissing,
      imputed, catBad,
    };
  }

  /* 分组表：variable / group 两列。缺行不报错，落到「未分组」——
   * 分组只是为了上色，不该因为它挡住出图。 */
  function parseGroups(rows, names) {
    const map = Object.create(null);
    const groups = [];
    if (!rows || rows.length < 2) return { map, groups, missing: names.slice() };
    const head = rows[0].map((v) => String(v == null ? '' : v).trim().toLowerCase());
    let iv = 0, ig = 1;
    const jv = head.findIndex((h) => /^(variable|var|变量|特征|feature|name)$/.test(h));
    const jg = head.findIndex((h) => /^(group|分组|类别|class|category)$/.test(h));
    if (jv >= 0) iv = jv;
    if (jg >= 0) ig = jg;
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const v = String(r[iv] == null ? '' : r[iv]).trim();
      const g = String(r[ig] == null ? '' : r[ig]).trim();
      if (!v) continue;
      map[v] = g || '未分组';
      if (groups.indexOf(map[v]) < 0) groups.push(map[v]);
    }
    const missing = names.filter((x) => map[x] == null);
    return { map, groups, missing };
  }

  /* ============================ 分层切分 ============================ */
  /* 按结局分层：少数类全被切到训练集，测试集就没有事件，RMSE/AUC 都失去意义。
   * 但只有"类别"才谈得上分层——连续结局每个值几乎都不同，按它分层等于每类只切
   * 1 个样本进测试集，结果训练 166 / 测试 14，评估全废。所以先看水平数：
   * ≤10 个水平按分层切，否则整表随机切。 */
  function splitIdx(y, testFrac, seed, yKind) {
    const n = y.length;
    const rnd = mulberry32(seed);
    const nTest = Math.max(4, Math.round(n * testFrac));
    const idx = Array.from({ length: n }, (_, i) => i);
    const labels = Array.from(new Set(Array.from(y)));
    const stratified = yKind ? yKind === 'bin' : labels.length <= 10;
    if (!stratified || labels.length > 10) {
      const all = shuffleInPlace(idx.slice(), rnd);
      return { train: all.slice(nTest), test: all.slice(0, nTest) };
    }
    const byCls = Object.create(null);
    labels.forEach((l) => { byCls[l] = []; });
    idx.forEach((i) => byCls[y[i]].push(i));
    const test = [], train = [];
    Object.keys(byCls).forEach((k) => {
      const arr = shuffleInPlace(byCls[k].slice(), rnd);
      const kTest = Math.max(1, Math.round(arr.length * testFrac));
      const cut = Math.min(kTest, arr.length - 1);
      test.push.apply(test, arr.slice(0, cut));
      train.push.apply(train, arr.slice(cut));
    });
    if (test.length < 4 || train.length < 8) {
      const all = shuffleInPlace(idx.slice(), rnd);
      return { train: all.slice(nTest), test: all.slice(0, nTest) };
    }
    return { train, test };
  }

  /* ============================ 设计矩阵（逻辑回归用） ============================ */
  /* 分类列必须 one-hot：把 A/B/C 编成 0/1/2 再当连续变量喂给线性模型，
   * 等于强行规定 C 比 B 大、差值和 A→B 一样，这在临床上没有依据。
   * 取值 k 个水平时做 k−1 列，多余的水平就是参照组。 */
  function buildDesign(tab, idxTrain) {
    const cols = [];
    const names = [];
    const isCatCol = [];
    for (let j = 0; j < tab.p; j++) {
      if (tab.cat[j]) {
        const lv = tab.levels[j] || [];
        const k = Math.max(1, lv.length - 1);
        for (let c = 1; c < lv.length; c++) {
          const a = new Float64Array(tab.n);
          for (let i = 0; i < tab.n; i++) a[i] = tab.cols[j][i] === c ? 1 : 0;
          cols.push(a);
          names.push(tab.names[j] + '=' + lv[c]);
          isCatCol.push(true);
        }
        if (!k) {   // 该列只有 1 个水平：补一列常数，避免维度对不上
          cols.push(new Float64Array(tab.n));
          names.push(tab.names[j] + '=(常数)');
          isCatCol.push(true);
        }
      } else {
        cols.push(tab.cols[j]);
        names.push(tab.names[j]);
        isCatCol.push(false);
      }
    }
    /* 数值列按训练集均值/标准差标准化：量纲差 3 个数量级时，IRLS 的 Hessian
     * 条件数会烂到不收敛。标准化参数只取训练集，避免把测试集信息漏进模型。 */
    for (let j = 0; j < cols.length; j++) {
      if (isCatCol[j]) continue;
      let s = 0, ss = 0;
      for (const i of idxTrain) { const v = cols[j][i]; s += v; ss += v * v; }
      const m = s / idxTrain.length;
      const sd = Math.sqrt(Math.max(1e-12, ss / idxTrain.length - m * m)) || 1;
      const a = new Float64Array(tab.n);
      const src = cols[j];
      for (let i = 0; i < tab.n; i++) a[i] = (src[i] - m) / sd;
      cols[j] = a;
    }
    return { cols, names, isCat: isCatCol };
  }

  /* ============================ 逻辑回归 ============================ */
  /* IRLS（牛顿法）+ L2 惩罚。惩罚不是可选项：完全分离（某个变量能把两组切干净）
   * 时极大似然解在无穷远处，不加惩罚权重会飙到 1e6，置换一次结果就变一次。 */
  function fitLogit(cols, y, idxTrain) {
    const q = cols.length;
    const m = idxTrain.length;
    const lambda = 1.0;
    const w = new Float64Array(q + 1);          // 最后一位是截距
    const eta = new Float64Array(m);
    const p = new Float64Array(m);
    const wts = new Float64Array(m);

    for (let it = 0; it < 30; it++) {
      // 1) 线性预测 + sigmoid
      let maxAbs = 0;
      for (let a = 0; a < m; a++) {
        const i = idxTrain[a];
        let e = w[q];
        for (let j = 0; j < q; j++) e += w[j] * cols[j][i];
        eta[a] = e;
        if (Math.abs(e) > maxAbs) maxAbs = Math.abs(e);
      }
      /* 溢出保护：exp(±40) 已经到 4e17，再大只会在 NaN 上打转 */
      const clip = Math.min(40, Math.max(12, maxAbs));
      for (let a = 0; a < m; a++) {
        const e = Math.max(-clip, Math.min(clip, eta[a]));
        p[a] = 1 / (1 + Math.exp(-e));
        wts[a] = Math.max(1e-6, p[a] * (1 - p[a]));
      }

      // 2) 梯度与 Hessian（(q+1)×(q+1)，q 通常 < 40，直接解方程比迭代快）
      const g = new Float64Array(q + 1);
      const H = [];
      for (let r = 0; r <= q; r++) H.push(new Float64Array(q + 1));
      for (let a = 0; a < m; a++) {
        const i = idxTrain[a];
        const res = p[a] - y[i];
        g[q] += res;
        H[q][q] += wts[a];
        for (let j = 0; j < q; j++) {
          const xj = cols[j][i];
          g[j] += res * xj;
          H[q][j] += wts[a] * xj;
          H[j][q] += wts[a] * xj;
          for (let k = 0; k <= j; k++) {
            const v = wts[a] * xj * cols[k][i];
            H[j][k] += v;
            if (k !== j) H[k][j] += v;
          }
        }
      }
      for (let j = 0; j < q; j++) { g[j] -= lambda * w[j]; H[j][j] += lambda; }

      // 3) 解 H·d = g（高斯消元，带主元），牛顿步取负方向：w ← w − H⁻¹g
      const d = solve(H, g, q + 1);
      if (!d) break;
      let step = 0;
      for (let j = 0; j <= q; j++) { w[j] -= d[j]; step += Math.abs(d[j]); }
      if (step < 1e-7) break;
    }

    return function predict(i) {
      let e = w[q];
      for (let j = 0; j < q; j++) e += w[j] * cols[j][i];
      const c = Math.max(-40, Math.min(40, e));
      return 1 / (1 + Math.exp(-c));
    };
  }

  function solve(A, b, k) {
    const M = [];
    for (let i = 0; i < k; i++) {
      const row = new Float64Array(k + 1);
      for (let j = 0; j < k; j++) row[j] = A[i][j];
      row[k] = b[i];
      M.push(row);
    }
    for (let c = 0; c < k; c++) {
      let piv = c;
      for (let r = c + 1; r < k; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      if (Math.abs(M[piv][c]) < 1e-12) return null;
      if (piv !== c) { const t = M[c]; M[c] = M[piv]; M[piv] = t; }
      const dv = M[c][c];
      for (let r = c + 1; r < k; r++) {
        const f = M[r][c] / dv;
        if (!f) continue;
        for (let j = c; j <= k; j++) M[r][j] -= f * M[c][j];
      }
    }
    const x = new Float64Array(k);
    for (let i = k - 1; i >= 0; i--) {
      let s = M[i][k];
      for (let j = i + 1; j < k; j++) s -= M[i][j] * x[j];
      x[i] = s / M[i][i];
    }
    return x;
  }

  /* ============================ 回归树 ============================ */
  /* 单一回归树：连续目标直接用；0/1 二分类也当成回归（叶子值就是该叶的事件率），
   * 这样一棵树的实现能同时服务两种结局，RMSE 口径也统一。 */
  const BINS = 8;   // 每个特征在节点内的等宽候选切点数

  function buildTree(cols, y, idx, cfg, rnd, depth) {
    const m = idx.length;
    let sy = 0;
    for (let a = 0; a < m; a++) sy += y[idx[a]];
    const mean = sy / m;
    if (m < cfg.minLeaf * 2 || depth >= cfg.maxDepth) return { v: mean, n: m };

    let sseP = 0, sy2 = 0;
    for (let a = 0; a < m; a++) {
      const yi = y[idx[a]];
      const d = yi - mean;
      sseP += d * d;
      sy2 += yi * yi;
    }
    if (sseP < 1e-12) return { v: mean, n: m };

    const p = cols.length;
    const nTry = Math.min(p, Math.max(1, cfg.mtry));
    let feats;
    if (nTry >= p) {
      feats = new Array(p);
      for (let j = 0; j < p; j++) feats[j] = j;
    } else {
      const pool = new Array(p);
      for (let j = 0; j < p; j++) pool[j] = j;
      feats = new Array(nTry);
      for (let j = 0; j < nTry; j++) {
        const k = j + Math.floor(rnd() * (p - j));
        const t = pool[j]; pool[j] = pool[k]; pool[k] = t;
        feats[j] = pool[j];
      }
    }

    let best = null;
    const cnt = new Float64Array(BINS);
    const s1 = new Float64Array(BINS);
    const s2 = new Float64Array(BINS);

    for (let fi = 0; fi < feats.length; fi++) {
      const f = feats[fi];
      const col = cols[f];
      let lo = Infinity, hi = -Infinity;
      for (let a = 0; a < m; a++) {
        const v = col[idx[a]];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
      if (!(hi > lo)) continue;             // 常数特征，切不出东西
      const step = (hi - lo) / BINS;
      cnt.fill(0); s1.fill(0); s2.fill(0);
      for (let a = 0; a < m; a++) {
        const i = idx[a];
        let b = Math.floor((col[i] - lo) / step);
        if (b < 0) b = 0; else if (b >= BINS) b = BINS - 1;
        const yi = y[i];
        cnt[b]++; s1[b] += yi; s2[b] += yi * yi;
      }
      /* 前缀累加：切在第 b 个箱之后 = 左 {0..b}、右 {b+1..BINS-1}
       * 右侧用「总和 − 左侧」得到，避免在每个候选切点上再扫一遍箱 */
      let lc = 0, ls = 0, lq = 0;
      for (let b = 0; b < BINS - 1; b++) {
        lc += cnt[b]; ls += s1[b]; lq += s2[b];
        const rc = m - lc;
        if (lc < cfg.minLeaf || rc < cfg.minLeaf) continue;
        const sseL = lq - (ls * ls) / lc;
        const rs1 = sy - ls, rq2 = sy2 - lq;
        const sseR = rq2 - (rs1 * rs1) / rc;
        const gain = sseP - sseL - sseR;
        if (!best || gain > best.gain) {
          best = { gain, f, thr: lo + step * (b + 1) };
        }
      }
    }

    if (!best || best.gain <= 1e-10) return { v: mean, n: m };
    const L = [], R = [];
    for (let a = 0; a < m; a++) {
      const i = idx[a];
      (cols[best.f][i] <= best.thr ? L : R).push(i);
    }
    if (!L.length || !R.length) return { v: mean, n: m };
    return {
      f: best.f, thr: best.thr,
      l: buildTree(cols, y, L, cfg, rnd, depth + 1),
      r: buildTree(cols, y, R, cfg, rnd, depth + 1),
      n: m,
    };
  }

  function predictTree(node, cols, i) {
    let nd = node;
    while (nd.f != null) nd = cols[nd.f][i] <= nd.thr ? nd.l : nd.r;
    return nd.v;
  }

  function fitForest(cols, y, idxTrain, cfg, seed) {
    const rnd = mulberry32(seed);
    const n = idxTrain.length;
    const trees = new Array(cfg.trees);
    for (let t = 0; t < cfg.trees; t++) {
      const boot = new Array(n);
      for (let a = 0; a < n; a++) boot[a] = idxTrain[Math.floor(rnd() * n)];
      trees[t] = buildTree(cols, y, boot, cfg, rnd, 0);
    }
    return function predict(i) {
      let s = 0;
      for (let t = 0; t < trees.length; t++) s += predictTree(trees[t], cols, i);
      return s / trees.length;
    };
  }

  /* ============================ 拟合与评估 ============================ */
  function rmseOf(predict, y, idx) {
    let s = 0;
    for (const i of idx) { const d = predict(i) - y[i]; s += d * d; }
    return Math.sqrt(s / idx.length);
  }

  function makeModel(tab, S, swap) {
    /* swap = {j, values} 时把第 j 列换成打乱后的值（只在训练/预测时读它） */
    const cols = tab.cols.map((c, j) => (swap && swap.j === j ? swap.values : c));
    const view = { n: tab.n, p: tab.p, cat: tab.cat, levels: tab.levels, cols, names: tab.names };
    if (S.model === 'logit') {
      const Z = buildDesign(view, S.trainIdx);
      const pred = fitLogit(Z.cols, tab.y, S.trainIdx);
      return { predict: (i) => pred(i), Z };
    }
    const cfg = {
      trees: S.trees, mtry: Math.max(1, Math.round(Math.sqrt(tab.p))),
      /* 叶子最小样本数跟着样本量走：n=100 时 5 个/叶已经能拟合噪声，
       * 再小只会让每棵树长到上千节点（置换要重训几百次，这里省的是总时长）。 */
      minLeaf: Math.max(5, Math.min(15, Math.round(tab.n / 40))),
      maxDepth: 8,
    };
    const pred = fitForest(cols, tab.y, S.trainIdx, cfg, S.seed + (swap ? swap.j * 131 + (swap.k || 0) : 0));
    return { predict: pred, cfg };
  }

  /* 训练耗时基准：用来在真正开跑前判断这台机器扛不扛得住当前配置 */
  function timeOnce(tab, S) {
    const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    const m = makeModel(tab, S, null);
    void m;
    return (typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0;
  }

  /* 单个变量的置换分布。返回数组（长度 K），主线程/Worker 都调这一个。 */
  function permVar(tab, S, j, K, seedBase) {
    const rnd = mulberry32(seedBase);
    const src = tab.cols[j];
    const work = new Float64Array(tab.n);
    const out = new Float64Array(K);
    for (let k = 0; k < K; k++) {
      /* 只在训练集内打乱：测试集保持原样，否则训练集与测试集被同一套置换污染，
       * 评估出来的 RMSE 会偏乐观 */
      work.set(src);
      const idx = S.trainIdx;
      for (let a = idx.length - 1; a > 0; a--) {
        const b = Math.floor(rnd() * (a + 1));
        const ia = idx[a], ib = idx[b];
        const t = work[ia]; work[ia] = work[ib]; work[ib] = t;
      }
      const model = makeModel(tab, S, { j, values: work, k });
      out[k] = rmseOf(model.predict, tab.y, S.testIdx);
    }
    return out;
  }

  function quantile(sorted, q) {
    if (!sorted.length) return NaN;
    const pos = (sorted.length - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  /* 汇总一个变量：均值、标准差、2.5%/97.5% 分位、Δ、单侧 p */
  function summarize(dist, base) {
    let s = 0;
    for (let i = 0; i < dist.length; i++) s += dist[i];
    const mean = s / dist.length;
    let v = 0;
    for (let i = 0; i < dist.length; i++) v += (dist[i] - mean) * (dist[i] - mean);
    const sd = Math.sqrt(v / Math.max(1, dist.length - 1));
    const sorted = Array.from(dist).sort((a, b) => a - b);
    let nLE = 0;
    for (let i = 0; i < dist.length; i++) if (dist[i] <= base) nLE++;
    return {
      mean, sd,
      q025: quantile(sorted, 0.025),
      q975: quantile(sorted, 0.975),
      q50: quantile(sorted, 0.5),
      min: sorted[0], max: sorted[sorted.length - 1],
      delta: mean - base,
      p: (1 + nLE) / (dist.length + 1),
      dist,
    };
  }

  function starOf(p) {
    if (!(p >= 0)) return '';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }

  /* ============================ 绘图 ============================ */
  const GROUP_PAL = ['#2C8C7C', '#E08A3C', '#D8B44A', '#6C8EBF', '#9B6BA8',
    '#7FA05B', '#C46A6A', '#4F9AA8', '#B58B5A', '#8C8C8C'];

  function famOf(f) {
    const m = {
      Arial: 'Arial, Helvetica, sans-serif',
      Times: "'Times New Roman', Times, serif",
      Georgia: 'Georgia, serif',
      SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
      'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
    };
    return m[f] || m.Arial;
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function textW(s, size) {
    let w = 0;
    const str = String(s == null ? '' : s);
    for (let i = 0; i < str.length; i++) {
      w += str.charCodeAt(i) > 0x2e80 ? size * 1.0 : size * 0.55;
    }
    return w;
  }

  function niceStep(span, count) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(2, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    /* 只用 1/2/5 三档：2.5 档在两位小数下会显示成 -0.03、0.03 这种
     * "看起来等距、其实不等距"的刻度，读图时会误判比例。 */
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
  }

  /* 一段区间内等步长的刻度。之前负区间和正区间各算一套再拼，会出现
   * -0.10 与 0.20 相邻这种不均匀刻度，读图时会误判条长的比例。 */
  function ticksIn(lo, hi, count) {
    const step = niceStep(hi - lo, count || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) {
      out.push(+v.toFixed(10));
    }
    if (!out.length) out.push(lo, hi);
    return out;
  }

  function niceTicks(max, count) {
    return ticksIn(0, max, count);
  }

  function fmt(v, d) {
    if (!isFinite(v)) return '—';
    const s = Math.abs(v) >= 100 ? v.toFixed(0) : (+v).toFixed(d == null ? 2 : d);
    /* 去尾零后再去孤立的小数点："0.50"->"0.5"、"1.00"->"1"。 */
    return s.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  /* res = { vars:[{name,group,stat}], base, mode, model, n, K, groups, ... }
   * st  = 样式（标题、字体、颜色、宽高…） */
  function fig(res, st) {
    st = st || {};
    const W = Math.max(420, Math.round(+st.width || 900));
    const H = Math.max(300, Math.round(+st.height || 560));
    const font = famOf(st.font);
    const size = +st.fontSize || 11;
    const rowSize = +st.rowSize || 10.5;
    const axisSize = +st.axisSize || 10;
    const titleSize = +st.titleSize || 15;
    const subSize = +st.subSize || 10.5;
    const legSize = +st.legSize || 9;
    const bg = st.bg || '#ffffff';
    const mode = res.mode === 'raw' ? 'raw' : 'delta';
    const rows = res.vars;
    const k = rows.length;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(font) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(bg) + '"/>');

    function T(x, y, s, o) {
      o = o || {};
      return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + (o.size || size)
        + '" fill="' + esc(o.fill || '#26303f') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
        + (o.weight ? ' font-weight="' + o.weight + '"' : '')
        + (o.family ? ' font-family="' + esc(o.family) + '"' : '')
        + (o.opacity ? ' opacity="' + o.opacity + '"' : '') + '>' + esc(s) + '</text>';
    }

    // ---- 标题 ----
    let top = 10;
    if (st.title) {
      out.push(T(W / 2, top + titleSize, st.title, {
        size: titleSize, anchor: 'middle', weight: st.titleBold === false ? '' : '700',
        fill: st.titleColor || '#1c2230',
      }));
      top += titleSize + 8;
    }
    if (st.subtitle) {
      out.push(T(W / 2, top + subSize, st.subtitle, { size: subSize, anchor: 'middle', fill: st.subColor || '#6b7484' }));
      top += subSize + 6;
    }

    // ---- 各行的取值区间 ----
    const values = [];
    rows.forEach((r) => {
      if (mode === 'raw') {
        values.push(r.stat.q025, r.stat.q975, res.base, r.stat.mean);
      } else {
        values.push(r.stat.q025 - res.base, r.stat.q975 - res.base, 0, r.stat.delta);
      }
    });
    let lo = Math.min.apply(null, values);
    let hi = Math.max.apply(null, values);
    if (!(hi > lo)) { hi = lo + 1; }
    if (mode === 'raw') lo = Math.min(0, lo);
    const pad = (hi - lo) * 0.06;
    hi += pad; lo -= (mode === 'delta' ? pad : 0);

    // ---- 版式 ----
    let maxLab = 0;
    rows.forEach((r) => {
      maxLab = Math.max(maxLab, textW(r.name, rowSize) + (st.showSig === false ? 0 : rowSize * 2.1));
    });
    const leftW = Math.min(W * 0.36, maxLab + 14);
    const legendW = st.showLegend === false ? 10 : Math.min(160, W * 0.22);
    const rightW = legendW + (st.showValue ? 46 : 10);
    const bottom = axisSize * 2 + 38;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    if (plotW < 60 || plotH < 40) {
      return '<div style="padding:16px;color:#8b94a5">画布太小，放不下坐标轴。把宽/高调大一些。</div>';
    }
    const x0 = leftW, y0 = top;
    const rowH = plotH / Math.max(1, k);
    /* 行少时 rowH 会到上百像素，条跟着变成大色块；封顶 44px，让"条"看起来还是条。 */
    const barH = Math.max(4, Math.min(44, rowH * Math.min(0.85, st.barRatio || 0.62)));
    const sx = (v) => x0 + ((v - lo) / (hi - lo)) * plotW;

    // ---- 网格与刻度 ----
    const tickSet = ticksIn(lo, hi, 6).filter((v) => v >= lo - 1e-9 && v <= hi + 1e-9);
    /* 刻度的小数位统一按步长决定：同一根轴上出现 0、0.50、1、1.50 会让人以为
     * 中间那个刻度是另一个量级。 */
    const tickStep = tickSet.length > 1 ? (tickSet[1] - tickSet[0]) : 1;
    const tickDec = Math.max(0, Math.min(3, -Math.floor(Math.log10(tickStep) + 1e-9)));
    tickSet.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1)
        + '" y2="' + (y0 + plotH) + '" stroke="' + (Math.abs(v) < 1e-9 ? '#9aa4b2' : '#e6e9f0') + '"'
        + (Math.abs(v) < 1e-9 ? ' stroke-dasharray="4 3"' : '') + '/>');
      out.push(T(sx(v), y0 + plotH + axisSize + 4, v.toFixed(tickDec), {
        size: axisSize, anchor: 'middle', fill: '#6b7484',
      }));
    });

    // ---- 基线参考线（raw 模式）----
    if (mode === 'raw') {
      out.push('<line x1="' + sx(res.base).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(res.base).toFixed(1)
        + '" y2="' + (y0 + plotH) + '" stroke="#4A32B0" stroke-width="1.2" stroke-dasharray="5 3" opacity="0.75"/>');
    }

    // ---- 行 ----
    rows.forEach((r, idx) => {
      const cy = y0 + rowH * idx + rowH / 2;
      const color = r.color || GROUP_PAL[idx % GROUP_PAL.length];
      const stt = r.stat;
      const yBar = cy - barH / 2;

      if (mode === 'raw') {
        const b = res.base;
        const m = stt.mean;
        const loSeg = Math.min(b, m), hiSeg = Math.max(b, m);
        out.push('<rect x="' + sx(loSeg).toFixed(1) + '" y="' + yBar.toFixed(1)
          + '" width="' + Math.max(0.6, sx(hiSeg) - sx(loSeg)).toFixed(1) + '" height="' + barH.toFixed(1)
          + '" fill="' + esc(color) + '" opacity="0.85"><title>' + esc(r.name + ' 置换均值 RMSE '
          + stt.mean.toFixed(3) + ' / 基线 ' + b.toFixed(3)) + '</title></rect>');
        /* 双段：从 0 到基线段用分组色（这就是"原模型水平"），基线到置换均值那段用深紫，
         * 与截图里的两截条一致，但两段的含义在说明页写清楚了 */
        out.push('<rect x="' + sx(0).toFixed(1) + '" y="' + yBar.toFixed(1)
          + '" width="' + Math.max(0.6, sx(b) - sx(0)).toFixed(1) + '" height="' + barH.toFixed(1)
          + '" fill="' + esc(color) + '" opacity="0.35"/>');
      } else {
        const d = stt.delta;
        const xA = sx(Math.min(0, d)), xB = sx(Math.max(0, d));
        out.push('<rect x="' + xA.toFixed(1) + '" y="' + yBar.toFixed(1)
          + '" width="' + Math.max(0.8, xB - xA).toFixed(1) + '" height="' + barH.toFixed(1)
          + '" fill="' + esc(color) + '" opacity="0.82"><title>' + esc(r.name + '：ΔRMSE '
          + d.toFixed(3) + '，p=' + stt.p.toFixed(3)) + '</title></rect>');
      }

      // 误差线（95% 区间）
      const wLo = mode === 'raw' ? stt.q025 : stt.q025 - res.base;
      const wHi = mode === 'raw' ? stt.q975 : stt.q975 - res.base;
      const wcy = cy + (mode === 'raw' ? 0 : 0);
      out.push('<line x1="' + sx(wLo).toFixed(1) + '" y1="' + wcy.toFixed(1) + '" x2="' + sx(wHi).toFixed(1)
        + '" y2="' + wcy.toFixed(1) + '" stroke="#4A32B0" stroke-width="1.1"/>');
      [wLo, wHi].forEach((v) => {
        out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + (wcy - barH * 0.32).toFixed(1) + '" x2="'
          + sx(v).toFixed(1) + '" y2="' + (wcy + barH * 0.32).toFixed(1)
          + '" stroke="#4A32B0" stroke-width="1.1"/>');
      });

      // 行标签 + 显著性：整体右对齐到绘图区左侧，星号放在名字与轴之间，
      // 不侵入绘图区（否则会压在条形的起点上，看着像条被截断）
      const star = st.showSig === false ? '' : starOf(stt.p);
      const starW = star ? textW(star, rowSize * 0.85) + 3 : 0;
      if (star) {
        out.push(T(x0 - 8, cy + rowSize * 0.35, star, {
          size: rowSize * 0.85, anchor: 'end', fill: star === 'ns' ? '#a8b0bd' : '#C0392B',
          weight: star === 'ns' ? '' : '700',
        }));
      }
      out.push(T(x0 - 8 - starW, cy + rowSize * 0.35, r.name, {
        size: rowSize, anchor: 'end', fill: st.labelColor || '#26303f',
      }));

      // 数值标注
      if (st.showValue) {
        const v = mode === 'raw' ? stt.mean : stt.delta;
        const px = mode === 'raw' ? Math.max(sx(wHi), sx(0)) + 5 : (v >= 0 ? sx(v) + 5 : sx(v) - 5);
        out.push(T(px, cy + 3.5, (mode === 'raw' ? '' : (v > 0 ? '+' : '')) + fmt(v, 3), {
          size: Math.max(7, axisSize - 1.5), anchor: v >= 0 ? 'start' : 'end', fill: '#6b7484',
        }));
      }
    });

    // ---- 坐标轴 ----
    out.push('<line x1="' + x0 + '" y1="' + (y0 + plotH) + '" x2="' + (x0 + plotW) + '" y2="'
      + (y0 + plotH) + '" stroke="#c9d0dd"/>');
    out.push(T(x0 + plotW / 2, H - 24, st.xLabel || (mode === 'raw' ? 'RMSE（固定测试集）' : 'ΔRMSE（置换后 − 基线）'), {
      size: axisSize + 0.5, anchor: 'middle', fill: '#4b5563',
    }));

    // ---- 图例 ----
    if (st.showLegend !== false) {
      const gx = W - legendW + 10;
      let gy = y0 + 8;
      const groups = res.groups || [];
      groups.forEach((g, i) => {
        const c = res.groupColor && res.groupColor[g] ? res.groupColor[g] : GROUP_PAL[i % GROUP_PAL.length];
        out.push('<circle cx="' + (gx + 4).toFixed(1) + '" cy="' + (gy + legSize * 0.35).toFixed(1)
          + '" r="4.2" fill="' + esc(c) + '"/>');
        out.push(T(gx + 14, gy + legSize * 0.85, g, { size: legSize, fill: st.legendColor || '#26303f' }));
        gy += legSize + 8;
      });
      if (mode === 'raw') {
        out.push('<line x1="' + (gx - 4) + '" y1="' + (gy + 6) + '" x2="' + (gx + 14) + '" y2="' + (gy + 6)
          + '" stroke="#4A32B0" stroke-width="1.4" stroke-dasharray="5 3"/>');
        out.push(T(gx + 18, gy + 9.5, '基线', { size: legSize - 0.5, fill: '#6b7484' }));
        gy += legSize + 8;
      }
    }

    // ---- 脚注：样本量与置换次数 ----
    if (st.showNote !== false) {
      out.push(T(10, H - 6, 'n=' + res.n + '（训练 ' + res.nTrain + ' / 测试 ' + res.nTest + '）· '
        + res.modelLabel + ' · 置换 ' + res.K + ' 次' + (res.reduced ? '（自动降配）' : ''),
      { size: Math.max(7, axisSize - 1.5), fill: '#9aa4b2' }));
    }

    out.push('</svg>');
    return out.join('');
  }

  /* ============================ 导出表 ============================ */
  const CSV_HEAD = ['变量', '分组', '基线RMSE', '置换均值', '置换标准差', '2.5%分位', '97.5%分位',
    'ΔRMSE', '相对变化', 'p值(单侧)', '显著性', '置换次数'];

  function csvOf(res) {
    const lines = [CSV_HEAD.join(',')];
    res.vars.forEach((r) => {
      const s = r.stat;
      lines.push([r.name, r.group, res.base.toFixed(5), s.mean.toFixed(5), s.sd.toFixed(5),
        s.q025.toFixed(5), s.q975.toFixed(5), s.delta.toFixed(5),
        (res.base ? (s.delta / res.base * 100).toFixed(2) + '%' : '—'),
        s.p.toFixed(4), starOf(s.p), res.K].join(','));
    });
    return lines.join('\n');
  }

  root.RMSEP = {
    parseTable, parseGroups, splitIdx, timeOnce, permVar, summarize, starOf,
    makeModel, buildDesign, fitLogit, fitForest, rmseOf,
    fig, csvOf, GROUP_PAL, famOf, mulberry32, shuffleInPlace, fmt,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
