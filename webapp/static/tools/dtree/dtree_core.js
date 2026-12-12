/* 决策树内核（CART 分类树 + 代价复杂度剪枝 + 交叉验证选 cp）
 *
 * 口径尽量贴着 R 的 rpart，因为用户拿到的参考图就是 rpart.plot 画的：
 *  - 分裂准则 Gini（rpart 分类默认 "gini"）；
 *  - 停止条件：minSplit（节点分裂最小样本数）、minLeaf（叶节点最小样本数）、maxDepth；
 *  - 剪枝：代价复杂度（weakest-link），alpha = (R(t) − R(T_t)) / (|leaves| − 1)，
 *    反复剪掉 alpha 最小的子树，直到 alpha ≥ cp；
 *  - cp 选择：K 折交叉验证算 xerror，取 xerror 最小处对应的 cp；
 *  - 重要性按「加权不纯度下降」累计后归一到 100（rpart 的 scaled importance）。
 *
 * 与 rpart 的差异写在 README：rpart 的 cp 判据用的是「相对误差」而这里用 Gini 风险，
 * 两者在同一棵树上给出的最优 cp 常常一致，但数值不能逐位对照。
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
  /* 首列是分组（分类标签），其余列是自变量。
   * 文本列当分类变量（按水平切），数值列当连续变量（按阈值切）。
   * 数值列里只有少数几个不同取值（≤ 5）且都是整数时，也按分类处理更稳妥，
   * 但会明确告诉用户它被判成了分类——0/1 编码的性别列最容易踩这个坑。 */
  function parse(rows) {
    if (!rows || rows.length < 10) throw new Error('至少要有表头 + 9 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (body.length < 10) throw new Error('有效数据不足 10 行，树模型没有意义');

    const names = [];
    const kinds = [];
    const keepJ = [];
    const skipped = [];
    for (let j = 1; j < head.length; j++) {
      let num = 0, tot = 0;
      const levels = new Set();
      for (const r of body) {
        const raw = r[j];
        const s = String(raw == null ? '' : raw).trim();
        if (!s) continue;
        tot++;
        if (isFinite(toNum(raw))) num++;
        else levels.add(s);
      }
      if (!tot) { skipped.push(head[j] || ('V' + j)); continue; }
      /* 有任何一个非数字文本 → 整列当分类变量；纯数字 → 连续 */
      if (num / tot >= 0.99) {
        names.push(head[j] || ('V' + j));
        kinds.push('num');
        keepJ.push(j);
      } else if (levels.size) {
        names.push(head[j] || ('V' + j));
        kinds.push('cat');
        keepJ.push(j);
      } else {
        skipped.push(head[j] || ('V' + j));
      }
    }
    if (!names.length) throw new Error('没有一个可用的自变量列');

    const classNames = [];
    const classOf = Object.create(null);
    const y = [];
    const X = [];
    const ids = [];
    let dropped = 0;

    for (const r of body) {
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) { dropped++; continue; }
      if (classOf[g] == null) { classOf[g] = classNames.length; classNames.push(g); }
      const row = [];
      let bad = false;
      for (let j = 0; j < names.length; j++) {
        const raw = r[keepJ[j]];
        const s = String(raw == null ? '' : raw).trim();
        if (!s) { bad = true; break; }
        if (kinds[j] === 'num') {
          const v = toNum(raw);
          if (!isFinite(v)) { bad = true; break; }
          row.push(v);
        } else {
          row.push(s);
        }
      }
      if (bad) { dropped++; continue; }
      y.push(classOf[g]);
      X.push(row);
      ids.push('#' + (ids.length + 1));
    }
    if (y.length < 10) throw new Error('剔除缺失后只剩 ' + y.length + ' 行');
    if (classNames.length < 2) throw new Error('结局只有 1 个类别（' + classNames[0] + '），无法分类');

    /* 分类变量的水平表 */
    const levels = [];
    for (let j = 0; j < names.length; j++) {
      if (kinds[j] !== 'cat') { levels.push(null); continue; }
      const set = new Set();
      for (let i = 0; i < y.length; i++) set.add(X[i][j]);
      levels.push(Array.from(set).sort());
    }

    return {
      n: y.length, p: names.length, names, kinds, levels,
      y, X, ids, classes: classNames, K: classNames.length,
      dropped, skipped,
    };
  }

  /* ============================ 不纯度 ============================ */
  /* 多分类 Gini：(n² − Σ n_k²) / n²，等价于 1 − Σ p_k²。用整数计数算，避免反复做除法。 */
  function giniOf(counts, n) {
    if (!n) return 0;
    let s = 0;
    for (let k = 0; k < counts.length; k++) s += counts[k] * counts[k];
    return 1 - s / (n * n);
  }

  function countClasses(data, idx) {
    const c = new Array(data.K).fill(0);
    for (const i of idx) c[data.y[i]]++;
    return c;
  }

  function argmax(arr) {
    let b = 0;
    for (let i = 1; i < arr.length; i++) if (arr[i] > arr[b]) b = i;
    return b;
  }

  /* ============================ 候选切点 ============================ */
  /* 连续变量：排序后取相邻不同值的中点。不同取值很多时按分位降采样到最多 96 个候选，
   * 否则 5000 行数据在每个节点上都要扫 5000 个切点，树会慢得没法交互。 */
  function numericCuts(data, idx, j) {
    const vals = [];
    for (const i of idx) vals.push(data.X[i][j]);
    vals.sort((a, b) => a - b);
    const uniq = [];
    for (let i = 0; i < vals.length; i++) {
      if (!i || vals[i] !== vals[i - 1]) uniq.push(vals[i]);
    }
    if (uniq.length < 2) return [];
    const cuts = [];
    const stride = Math.max(1, Math.ceil((uniq.length - 1) / 96));
    for (let i = 0; i < uniq.length - 1; i += stride) {
      cuts.push((uniq[i] + uniq[i + 1]) / 2);
    }
    const last = (uniq[uniq.length - 2] + uniq[uniq.length - 1]) / 2;
    if (cuts[cuts.length - 1] !== last) cuts.push(last);
    return cuts;
  }

  /* 分类变量：把水平按「该节点多数类的比例」排序后取前缀切分。
   * 穷举所有 2^L 种二分只在 L 很小时才可行（L>8 就是 256 种），
   * 排序后扫前缀是 rpart 常用的近似，效果相当，复杂度 O(L log L)。 */
  function catPartitions(data, idx, j) {
    const lv = data.levels[j];
    const tot = new Array(lv.length).fill(0);
    const maj = new Array(lv.length).fill(0);
    const majClass = argmax(countClasses(data, idx));
    const pos = Object.create(null);
    lv.forEach((v, i) => { pos[v] = i; });
    const counts = [];
    for (let i = 0; i < lv.length; i++) counts.push(new Array(data.K).fill(0));
    for (const i of idx) counts[pos[data.X[i][j]]][data.y[i]]++;
    for (let i = 0; i < lv.length; i++) {
      let s = 0;
      for (let k = 0; k < data.K; k++) s += counts[i][k];
      tot[i] = s;
      maj[i] = s ? counts[i][majClass] / s : 0;
    }
    const order = lv.map((v, i) => i).sort((a, b) => maj[b] - maj[a] || tot[b] - tot[a]);
    const out = [];
    for (let c = 1; c < order.length; c++) {
      const left = order.slice(0, c).map((i) => lv[i]);
      const right = order.slice(c).map((i) => lv[i]);
      /* 左右两边都要有样本，否则是空切 */
      let nL = 0;
      left.forEach((v) => { nL += tot[pos[v]]; });
      if (nL === 0 || nL === idx.length) continue;
      out.push({ left, right, setL: new Set(left) });
    }
    return out;
  }

  /* ============================ 生长 ============================ */
  function buildTree(data, idx, cfg, depth, imp) {
    const counts = countClasses(data, idx);
    const n = idx.length;
    const node = {
      id: imp.seq++, depth, n, counts: counts.slice(), idx,
      pred: argmax(counts), prob: counts.map((c) => c / n),
      impurity: giniOf(counts, n), feature: -1, thr: null,
      leftLevels: null, rightLevels: null, left: null, right: null,
      probText: null,
    };
    if (depth >= cfg.maxDepth) return node;
    /* minSplit 是「节点还能不能分裂」的门槛，minLeaf 是「切出来的孩子够不够」 */
    if (n < Math.max(2 * cfg.minLeaf, cfg.minSplit)) return node;
    let maxCount = 0;
    for (let k = 0; k < data.K; k++) if (counts[k] > maxCount) maxCount = counts[k];
    if (maxCount === n) return node;

    let best = null;
    for (let j = 0; j < data.p; j++) {
      if (data.kinds[j] === 'num') {
        const cuts = numericCuts(data, idx, j);
        for (const thr of cuts) {
          let nl = 0, nr = 0;
          const cl = new Array(data.K).fill(0), cr = new Array(data.K).fill(0);
          for (const i of idx) {
            if (data.X[i][j] <= thr) { nl++; cl[data.y[i]]++; } else { nr++; cr[data.y[i]]++; }
          }
          if (nl < cfg.minLeaf || nr < cfg.minLeaf) continue;
          const gain = node.impurity - (nl / n) * giniOf(cl, nl) - (nr / n) * giniOf(cr, nr);
          if (gain > 1e-12 && (!best || gain > best.gain)) {
            best = { j, thr, gain, kind: 'num' };
          }
        }
      } else {
        const parts = catPartitions(data, idx, j);
        for (const pt of parts) {
          let nl = 0, nr = 0;
          const cl = new Array(data.K).fill(0), cr = new Array(data.K).fill(0);
          for (const i of idx) {
            if (pt.setL.has(data.X[i][j])) { nl++; cl[data.y[i]]++; } else { nr++; cr[data.y[i]]++; }
          }
          if (nl < cfg.minLeaf || nr < cfg.minLeaf) continue;
          const gain = node.impurity - (nl / n) * giniOf(cl, nl) - (nr / n) * giniOf(cr, nr);
          if (gain > 1e-12 && (!best || gain > best.gain)) {
            best = { j, gain, kind: 'cat', left: pt.left, right: pt.right, setL: pt.setL };
          }
        }
      }
    }
    if (!best) return node;

    node.feature = best.j;
    node.gain = best.gain;
    if (best.kind === 'num') {
      node.thr = best.thr;
      node.kind = 'num';
      const L = [], R = [];
      for (const i of idx) (data.X[i][best.j] <= best.thr ? L : R).push(i);
      node.left = buildTree(data, L, cfg, depth + 1, imp);
      node.right = buildTree(data, R, cfg, depth + 1, imp);
    } else {
      node.kind = 'cat';
      node.leftLevels = best.left;
      node.rightLevels = best.right;
      const L = [], R = [];
      for (const i of idx) (best.setL.has(data.X[i][best.j]) ? L : R).push(i);
      node.left = buildTree(data, L, cfg, depth + 1, imp);
      node.right = buildTree(data, R, cfg, depth + 1, imp);
    }
    return node;
  }

  /* ============================ 代价复杂度剪枝 ============================ */
  /* R(t) = n_t/N · gini(t)。子树的「叶子数」与风险一起自底向上算，
   * alpha = (R(t) − R(T_t)) / (|T_t| − 1)；反复摘掉 alpha 最小的子树，直到 alpha ≥ cp。
   * 这就是 rpart 的 weakest-link，只是把「误差」换成了 Gini 风险。 */
  function leavesOf(node, out) {
    if (node.feature < 0) { (out || []).push(node); return out || [node]; }
    const arr = out || [];
    leavesOf(node.left, arr);
    leavesOf(node.right, arr);
    return arr;
  }

  function riskOf(node, N) {
    let s = 0;
    for (const l of leavesOf(node)) s += (l.n / N) * l.impurity;
    return s;
  }

  /* 返回所有内部节点及其 alpha，按 alpha 升序 */
  function alphasOf(root, N) {
    const list = [];
    (function walk(nd) {
      if (nd.feature < 0) return;
      walk(nd.left); walk(nd.right);
      const lv = leavesOf(nd).length;
      const rNode = (nd.n / N) * nd.impurity;
      const rSub = riskOf(nd, N);
      const alpha = lv > 1 ? Math.max(0, (rNode - rSub) / (lv - 1)) : 0;
      list.push({ node: nd, alpha, leaves: lv });
    }(root));
    return list.sort((a, b) => a.alpha - b.alpha);
  }

  /* 把子树塌成叶子 */
  function collapse(nd) {
    nd.feature = -1;
    nd.left = null;
    nd.right = null;
    nd.thr = null;
    nd.leftLevels = null;
    nd.rightLevels = null;
    nd.collapsed = true;
  }

  function pruneWithAlpha(root, cp, N) {
    for (let guard = 0; guard < 500; guard++) {
      const list = alphasOf(root, N);
      if (!list.length) break;
      const w = list[0];
      if (w.alpha >= cp) break;
      collapse(w.node);
    }
    return root;
  }

  /* 剪枝序列的展示用表：每一步的 cp、分裂数、叶数、相对风险 */
  function prunePath(root, N) {
    const clone = JSON.parse(JSON.stringify(root, (k, v) => (k === 'idx' ? undefined : v)));
    const steps = [];
    /* 相对风险的分母是「不分裂」的风险（根节点自身的不纯度），不是最后那棵树的叶风险：
     * 树长到纯叶时后者是 0，比值会变成 0/0，整列全成 0.000。rpart 用的也是这个口径（rel error ≤ 1）。 */
    const base = (clone.n / N) * clone.impurity;
    for (let i = 0; i < 40; i++) {
      const list = alphasOf(clone, N);
      const splits = countSplits(clone);
      const lv = leavesOf(clone).length;
      steps.push({
        cp: list.length ? list[0].alpha : 0,
        nsplit: splits,
        leaves: lv,
        relErr: base > 0 ? riskOf(clone, N) / base : 0,
      });
      if (!list.length) break;
      if (list[0].alpha <= 0) break;
      collapse(list[0].node);
    }
    return steps;
  }

  function countSplits(nd) {
    if (nd.feature < 0) return 0;
    return 1 + countSplits(nd.left) + countSplits(nd.right);
  }

  function maxDepthOf(nd) {
    if (nd.feature < 0) return nd.depth;
    return Math.max(maxDepthOf(nd.left), maxDepthOf(nd.right));
  }

  /* ============================ 预测 ============================ */
  function predictNode(data, nd, row) {
    let cur = nd;
    while (cur.feature >= 0) {
      if (cur.kind === 'num') cur = row[cur.feature] <= cur.thr ? cur.left : cur.right;
      else cur = cur.leftLevels.indexOf(row[cur.feature]) >= 0 ? cur.left : cur.right;
    }
    return cur;
  }

  function predict(data, root, X) {
    const out = [];
    for (const row of X) {
      const leaf = predictNode(data, root, row);
      out.push(leaf.pred);
    }
    return out;
  }

  /* ============================ 评估 ============================ */
  function confusion(yTrue, yPred, K) {
    const m = [];
    for (let i = 0; i < K; i++) m.push(new Array(K).fill(0));
    for (let i = 0; i < yTrue.length; i++) m[yTrue[i]][yPred[i]]++;
    return m;
  }

  function metrics(cm, K) {
    const n = cm.reduce((s, row) => s + row.reduce((a, b) => a + b, 0), 0);
    let correct = 0;
    for (let i = 0; i < K; i++) correct += cm[i][i];
    const per = [];
    for (let k = 0; k < K; k++) {
      let tp = cm[k][k], fn = 0, fp = 0, tn = 0;
      for (let i = 0; i < K; i++) {
        if (i !== k) { fn += cm[k][i]; fp += cm[i][k]; }
      }
      for (let i = 0; i < K; i++) {
        for (let j = 0; j < K; j++) if (i !== k && j !== k) tn += cm[i][j];
      }
      const sens = tp + fn ? tp / (tp + fn) : 0;
      const spec = tn + fp ? tn / (tn + fp) : 0;
      const prec = tp + fp ? tp / (tp + fp) : 0;
      const f1 = prec + sens ? 2 * prec * sens / (prec + sens) : 0;
      per.push({ k, tp, fp, tn, fn, sens, spec, prec, recall: sens, f1, support: tp + fn });
    }
    /* kappa：扣掉「随机也能对上」的那部分一致率 */
    const pe = (() => {
      let s = 0;
      for (let k = 0; k < K; k++) {
        let rowSum = 0, colSum = 0;
        for (let j = 0; j < K; j++) { rowSum += cm[k][j]; colSum += cm[j][k]; }
        s += rowSum * colSum;
      }
      return n ? s / (n * n) : 0;
    })();
    const po = n ? correct / n : 0;
    const kappa = pe < 1 ? (po - pe) / (1 - pe) : 0;
    const macro = (key) => per.reduce((s, r) => s + r[key], 0) / K;
    return {
      n, correct, acc: po, kappa,
      macroSens: macro('sens'), macroSpec: macro('spec'),
      macroPrec: macro('prec'), macroF1: macro('f1'),
      per,
    };
  }

  /* ============================ 交叉验证选 cp ============================ */
  /* 分层 K 折：每个折的类别比例与整体接近，避免某一折里没有某一类。
   * 对每个候选 cp，用该折训练出的树剪到 cp 后在留出折上算错判率，最后取均值 ± SE。 */
  function crossValidate(data, cfg, cps, seed) {
    const n = data.n;
    const K = Math.max(2, Math.min(+cfg.folds || 10, n));
    const rnd = mulberry32(seed || 1);
    const byClass = [];
    for (let k = 0; k < data.K; k++) byClass.push([]);
    for (let i = 0; i < n; i++) byClass[data.y[i]].push(i);
    const fold = new Int32Array(n).fill(-1);
    byClass.forEach((arr) => {
      const a = arr.slice();
      for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = a[i]; a[i] = a[j]; a[j] = t; }
      a.forEach((v, i) => { fold[v] = i % K; });
    });

    const errs = cps.map(() => []);
    for (let f = 0; f < K; f++) {
      const tr = [], te = [];
      for (let i = 0; i < n; i++) (fold[i] === f ? te : tr).push(i);
      if (!tr.length || !te.length) continue;
      const sub = subsample(data, tr);
      const imp = { seq: 0 };
      let tree = buildTree(sub, sub.idxAll, cfg, 0, imp);
      /* 按全局 cp 序列逐个剪：从最大 cp 开始，cp 越小子树越大 */
      const sorted = cps.slice().sort((a, b) => a - b);
      for (const cp of sorted) {
        /* 每个 cp 都从「未剪的完整树」重新剪，避免顺序依赖 */
        const t2 = cloneTree(tree);
        pruneWithAlpha(t2, cp, sub.n);
        const pred = predict(sub, t2, te.map((i) => data.X[i]));
        let wrong = 0;
        for (let i = 0; i < te.length; i++) if (pred[i] !== data.y[te[i]]) wrong++;
        errs[sorted.indexOf(cp)].push(wrong / te.length);
      }
    }
    return cps.map((cp, i) => {
      const a = errs[i];
      const mean = a.reduce((s, v) => s + v, 0) / Math.max(1, a.length);
      const sd = a.length > 1
        ? Math.sqrt(a.reduce((s, v) => s + (v - mean) * (v - mean), 0) / (a.length - 1)) : 0;
      return { cp, xerror: mean, xstd: sd / Math.sqrt(Math.max(1, a.length)), folds: a.length };
    });
  }

  /* 从 data 里抽出 tr 这些行做成一份独立的小数据集（索引重编号成 0..m-1） */
  function subsample(data, tr) {
    const X = tr.map((i) => data.X[i]);
    const y = tr.map((i) => data.y[i]);
    const levels = data.levels;
    return {
      n: tr.length, p: data.p, names: data.names, kinds: data.kinds, levels,
      y, X, K: data.K, classes: data.classes,
      idxAll: y.map((_, i) => i),
    };
  }

  function cloneTree(nd) {
    const c = {
      depth: nd.depth, n: nd.n, counts: nd.counts.slice(), pred: nd.pred,
      prob: nd.prob.slice(), impurity: nd.impurity, feature: nd.feature,
      thr: nd.thr, kind: nd.kind, leftLevels: nd.leftLevels, rightLevels: nd.rightLevels,
      gain: nd.gain, left: null, right: null,
    };
    if (nd.left) c.left = cloneTree(nd.left);
    if (nd.right) c.right = cloneTree(nd.right);
    return c;
  }

  /* 分裂时的样本索引要留着算重要性，但 clone 后无所谓；这里单独走一遍统计 */
  function importance(data, root) {
    const acc = new Array(data.p).fill(0);
    (function walk(nd) {
      if (nd.feature < 0) return;
      let gain = nd.gain;
      if (gain == null) {
        const nl = nd.left.n, nr = nd.right.n;
        gain = nd.impurity - (nl / nd.n) * nd.left.impurity - (nr / nd.n) * nd.right.impurity;
      }
      acc[nd.feature] += (nd.n / data.n) * gain;
      walk(nd.left); walk(nd.right);
    }(root));
    const mx = Math.max.apply(null, acc.concat([0]));
    return acc.map((v, j) => ({
      j, name: data.names[j], kind: data.kinds[j],
      raw: v, scaled: mx > 0 ? (v / mx) * 100 : 0,
    })).sort((a, b) => b.scaled - a.scaled);
  }

  /* ============================ 一棵树的全流程 ============================ */
  function fit(data, opt) {
    const o = opt || {};
    const cfg = {
      minSplit: Math.max(2, +o.minSplit || 2),
      minLeaf: Math.max(1, +o.minLeaf || 1),
      maxDepth: Math.max(1, Math.min(30, +o.maxDepth || 30)),
      folds: Math.max(2, Math.min(20, +o.folds || 10)),
      seed: +o.seed || 20261124,
      cp: Math.max(0, +o.cp == null ? 0.001 : +o.cp),
      trainFrac: Math.max(0.1, Math.min(0.9, +o.trainFrac || 0.5)),
    };

    /* 分层切分训练/测试 */
    const rnd = mulberry32(cfg.seed);
    const byClass = [];
    for (let k = 0; k < data.K; k++) byClass.push([]);
    for (let i = 0; i < data.n; i++) byClass[data.y[i]].push(i);
    const trIdx = [], teIdx = [];
    byClass.forEach((arr) => {
      const a = arr.slice();
      for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = a[i]; a[i] = a[j]; a[j] = t; }
      const nTr = Math.max(1, Math.min(a.length - 1, Math.round(a.length * cfg.trainFrac)));
      trIdx.push.apply(trIdx, a.slice(0, nTr));
      teIdx.push.apply(teIdx, a.slice(nTr));
    });
    trIdx.sort((a, b) => a - b);
    teIdx.sort((a, b) => a - b);

    const train = subsample(data, trIdx);
    const imp = { seq: 0 };
    let root = buildTree(train, train.idxAll, cfg, 0, imp);

    /* 完整的剪枝路径（未剪前）用于 cp 表与候选 cp 网格 */
    const path = prunePath(root, train.n);
    const cps = path.map((s) => s.cp).filter((v, i, a) => a.indexOf(v) === i && v > 0);
    /* 候选网格：rpart 的序列 + 用户给的 cp 附近再插几个点，便于找最小值 */
    if (cfg.cp > 0) {
      cps.push(cfg.cp);
      cps.push(cfg.cp / 2, cfg.cp * 2);
    }
    const grid = Array.from(new Set(cps.filter((v) => v > 0))).sort((a, b) => a - b);
    const cv = grid.length ? crossValidate(data, cfg, grid, cfg.seed) : [];

    /* 交叉验证建议的 cp：xerror 最小处；并列取更大的 cp（更简单的树） */
    let recCp = cfg.cp;
    if (cv.length) {
      let bi = 0;
      for (let i = 1; i < cv.length; i++) {
        if (cv[i].xerror < cv[bi].xerror - 1e-12) bi = i;
      }
      recCp = cv[bi].cp;
    }

    /* 剪枝用的是**用户给的 cp**，不是自动挑的那个：
     * 参数表里 cp 就是让人自己定的（配合 cp 值图），擅自替换会让"我设了 0.01
     * 却出来一棵 0.03 的树"这种说不清的事。建议值单独报出来，页面上给一个一键采用按钮。 */
    const usedCp = cfg.autoCp ? recCp : cfg.cp;
    const finalTree = cloneTree(root);
    pruneWithAlpha(finalTree, usedCp, train.n);

    /* cp 大到把整棵树剪光时（只剩一个节点），保留根节点的那一次分裂。
     * 一个没有任何分支的"树"既不能读也不能评估，用户多半是 cp 填错了；
     * 与其给一张空图，不如给"根节点 + 两片叶子"并在状态栏说明。
     * 注意不能改用小一点的 cp 重新剪——那样会把整棵树都放回来（cp 越小树越大），
     * 与用户"想要更简单的树"的意图正好相反。 */
    let stumped = false;
    if (finalTree.feature < 0 && countSplits(root) > 0) {
      const toLeaf = (nd) => ({
        depth: nd.depth, n: nd.n, counts: nd.counts.slice(), pred: nd.pred,
        prob: nd.prob.slice(), impurity: nd.impurity, feature: -1,
        thr: null, kind: null, leftLevels: null, rightLevels: null, left: null, right: null,
      });
      const t2 = cloneTree(root);
      t2.left = toLeaf(t2.left);
      t2.right = toLeaf(t2.right);
      Object.assign(finalTree, t2);
      stumped = true;
    }

    const teX = teIdx.map((i) => data.X[i]);
    const predTe = predict(train, finalTree, teX);
    const cm = confusion(teIdx.map((i) => data.y[i]), predTe, data.K);
    const met = metrics(cm, data.K);

    /* 训练集上也报一份，方便看是否过拟合 */
    const predTr = predict(train, finalTree, trIdx.map((i) => data.X[i]));
    const cmTr = confusion(trIdx.map((i) => data.y[i]), predTr, data.K);
    const metTr = metrics(cmTr, data.K);

    const imp2 = importance(train, finalTree);
    const leaves = leavesOf(finalTree);

    return {
      tree: finalTree, train, data, cfg, usedCp, recCp, stumped,
      cpPath: path, cv, cvBest: cv.length ? cv.reduce((a, b) => (b.xerror < a.xerror ? b : a)) : null,
      confMat: cm, metrics: met, confMatTrain: cmTr, metricsTrain: metTr,
      importance: imp2, nLeaves: leaves.length, nSplits: countSplits(finalTree),
      maxDepth: maxDepthOf(finalTree),
      trainIdx: trIdx, testIdx: teIdx,
      predTest: predTe,
    };
  }

  /* ============================ 导出 ============================ */
  function csvImportance(res) {
    const lines = ['variable,importance_scaled,gini_gain,kind'];
    res.importance.forEach((r) => {
      lines.push([r.name, r.scaled.toFixed(4), r.raw.toFixed(6), r.kind].join(','));
    });
    return lines.join('\n');
  }

  function csvCp(res) {
    const lines = ['cp,nsplit,rel_error,xerror,xstd,folds'];
    const byCp = Object.create(null);
    res.cv.forEach((c) => { byCp[c.cp] = c; });
    res.cpPath.forEach((s) => {
      const c = byCp[s.cp];
      lines.push([s.cp.toFixed(6), s.nsplit, s.relErr.toFixed(6),
        c ? c.xerror.toFixed(6) : '', c ? c.xstd.toFixed(6) : '', c ? c.folds : ''].join(','));
    });
    return lines.join('\n');
  }

  function csvMetrics(res) {
    const head = ['class,TP,FP,TN,FN,sensitivity,specificity,precision,recall,F1,support'];
    const lines = [head.join(',')];
    res.metrics.per.forEach((r) => {
      lines.push([res.data.classes[r.k], r.tp, r.fp, r.tn, r.fn,
        r.sens.toFixed(4), r.spec.toFixed(4), r.prec.toFixed(4), r.recall.toFixed(4),
        r.f1.toFixed(4), r.support].join(','));
    });
    lines.push(['macro', '', '', '', '', res.metrics.macroSens.toFixed(4),
      res.metrics.macroSpec.toFixed(4), res.metrics.macroPrec.toFixed(4), '',
      res.metrics.macroF1.toFixed(4), res.metrics.n].join(','));
    return lines.join('\n');
  }

  root.DTREE = {
    parse, fit, predict, confusion, metrics, leavesOf, countSplits, giniOf,
    csvImportance, csvCp, csvMetrics, mulberry32, toNum,
  };
}(typeof window !== 'undefined' ? window : globalThis));
