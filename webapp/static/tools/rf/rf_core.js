/* 随机森林：分类树集成 + OOB 估计 + 变量重要性（纯 JS，无依赖）
 *
 * 为什么要在前端真算而不是调后端：这张卡的两张图（OOB 错误率曲线、重要性点棒图）
 * 都必须来自同一次训练，后端算完再传参数会让「改 ntree 看曲线怎么收敛」这件事变得很慢。
 * iris 这种规模（150×4）500 棵树在 1 秒内，交互式调参才有意义。
 *
 * 口径尽量贴 R randomForest：
 *   - bootstrap 有放回抽样，每棵树完全生长（nodesize=1）
 *   - 每次分裂随机取 mtry = floor(sqrt(p)) 个变量，按 Gini 不纯度下降选最优切点
 *   - err.rate = 用前 1..t 棵树的 OOB 多数投票算的**累计**误分率（含每类）
 *   - MeanDecreaseGini = Σ 节点样本数 × Gini 下降（不归一化，所以是 0–100 量级）
 *   - MeanDecreaseAccuracy = OOB 上置换该变量后误分率的上升量（按 R 的单树置换口径）
 */
(function (root) {
  'use strict';

  const DEFAULT_PARAMS = {
    ntree: 500,
    mtry: 0,          // 0 = floor(sqrt(p))
    nodesize: 1,
    seed: 42,
  };

  const DEFAULT_STYLE = {
    /* 画布 */
    width: 760,
    height: 360,
    panelGap: 40,
    background: '#FFFFFF',
    font: 'Arial',
    /* 线图 */
    lineWidth: 1.1,
    showLegend: true,
    legendSize: 8,
    legendPos: 'right',
    grid: false,
    gridColor: '#EFEFEF',
    dotSize: 3,
    baseLine: true,          // 底部 0 水平虚线
    /* 点棒图 */
    lolliLineWidth: 1,
    lolliDot: 4,
    lolliLabelSize: 8.5,
    lolliValueLabel: false,
    /* 标题与轴 */
    title: '',
    titleSize: 14,
    titleColor: '#1c2230',
    subTitle: '',
    subTitleSize: 10,
    axisSize: 9,
    axisColor: '#333333',
    xTitle: '',
    yTitle: 'Error',
    xTitle2: '',
    yTitle2: '',
    /* 颜色 */
    classColors: ['#3B7DD8', '#3FAE6A', '#D6453D', '#8E6CC0', '#E08A2E', '#2FA3A3',
      '#B4577E', '#7A8B3A'],
    oobColor: '#1F2D3D',
    /* 表格 */
    tableSize: 12,
  };

  /* ------------------------------ 工具 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u4e00-\u9fa5\uff00-\uffef]/.test(ch) ? 1 : 0.55;
    return w * size;
  }
  /* 可复现的伪随机（mulberry32）：同一个 seed 每次跑出同一片森林，
   * 否则每次点「开始做图」重要性排序都会抖，没法写进论文。 */
  function rng(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要有一行表头和两行样本');
    const head = rows[0] || [];
    const vars = [];
    for (let c = 1; c < head.length; c++) {
      const nm = String(head[c] == null ? '' : head[c]).trim();
      if (nm) vars.push({ name: nm, idx: c });
    }
    if (!vars.length) throw new Error('除分组列外至少要有一个指标列');

    const X = [];
    const labels = [];
    let dropped = 0;
    rows.slice(1).forEach((r) => {
      const y = String((r || [])[0] == null ? '' : r[0]).trim();
      if (!y) { dropped += 1; return; }
      const vals = vars.map((v) => num(r[v.idx]));
      if (vals.some((v) => !isFinite(v))) { dropped += 1; return; }   // 这个卡片不做缺失填补，整行剔除
      X.push(vals);
      labels.push(y);
    });
    if (X.length < 8) throw new Error('有效样本不足 8 行（缺失行会被剔除）');

    const levels = [];
    labels.forEach((y) => { if (levels.indexOf(y) < 0) levels.push(y); });
    if (levels.length < 2) throw new Error('分组列只有一个水平，无法分类');
    const yi = labels.map((y) => levels.indexOf(y));
    return {
      X, y: yi, labels, levels,
      vars: vars.map((v) => v.name),
      n: X.length, p: vars.length,
      dropped,
      classCount: levels.map((lv, li) => yi.filter((v) => v === li).length),
    };
  }

  /* ------------------------------ 决策树 ------------------------------ */
  /* 单棵树：递归二分，节点里只存分裂变量、切点与左右子节点；叶存预测类别 */
  function growTree(data, idx, rand, opts) {
    const { X, y } = data;
    const nClass = data.levels.length;
    const mtry = opts.mtry;
    const nodesize = opts.nodesize;
    const giniImportance = new Float64Array(data.p);

    function nodeOf(ids) {
      const cnt = new Array(nClass).fill(0);
      ids.forEach((i) => { cnt[y[i]] += 1; });
      let best = 0;
      for (let c = 1; c < nClass; c++) if (cnt[c] > cnt[best]) best = c;
      const node = { n: ids.length, pred: best, cnt };
      if (ids.length <= nodesize) return node;

      /* 纯节点直接成叶 */
      let pure = false;
      for (let c = 0; c < nClass; c++) if (cnt[c] === ids.length) pure = true;
      if (pure) return node;

      /* 随机挑 mtry 个变量（R 的每次分裂都是重新抽，不是全树固定） */
      const p = data.p;
      const pool = Array.from({ length: p }, (_, i) => i);
      for (let i = pool.length - 1; i > 0; i--) {
        const j = Math.floor(rand() * (i + 1));
        const t = pool[i]; pool[i] = pool[j]; pool[j] = t;
      }
      const feats = pool.slice(0, Math.min(mtry, p));

      let parentGini = 1;
      for (let c = 0; c < nClass; c++) { const q = cnt[c] / ids.length; parentGini -= q * q; }

      let split = null;
      feats.forEach((f) => {
        /* 按该变量排序后线性扫描，只在「相邻两个值不同」的位置试切点 */
        const pairs = ids.map((i) => [X[i][f], y[i]]).sort((a, b) => a[0] - b[0]);
        const left = new Array(nClass).fill(0);
        const total = cnt.slice();
        for (let k = 0; k < pairs.length - 1; k++) {
          left[pairs[k][1]] += 1;
          if (pairs[k][0] === pairs[k + 1][0]) continue;
          const nL = k + 1, nR = pairs.length - nL;
          if (nL < nodesize || nR < nodesize) continue;
          let gl = 1, gr = 1;
          for (let c = 0; c < nClass; c++) {
            const pl = left[c] / nL, pr = (total[c] - left[c]) / nR;
            gl -= pl * pl; gr -= pr * pr;
          }
          const score = (nL * gl + nR * gr) / pairs.length;
          if (!split || score < split.score) {
            split = { f, thr: (pairs[k][0] + pairs[k + 1][0]) / 2, score, k: null };
          }
        }
      });

      if (!split || split.score >= parentGini - 1e-12) return node;
      const gain = parentGini - split.score;
      giniImportance[split.f] += gain * ids.length;   // R 口径：乘节点样本数

      const L = [], R = [];
      ids.forEach((i) => { if (X[i][split.f] <= split.thr) L.push(i); else R.push(i); });
      if (!L.length || !R.length) return node;
      node.f = split.f;
      node.thr = split.thr;
      node.left = nodeOf(L);
      node.right = nodeOf(R);
      return node;
    }

    const tree = nodeOf(idx);
    tree.gini = giniImportance;
    return tree;
  }

  function predictTree(node, x) {
    while (node.f != null) {
      node = x[node.f] <= node.thr ? node.left : node.right;
    }
    return node.pred;
  }

  /* ------------------------------ 训练 ------------------------------ */
  /* 分块执行，避免 800 棵树把 UI 卡死：每 chunk 棵让出一帧 */
  function train(data, params, onProgress) {
    const opts = Object.assign({}, DEFAULT_PARAMS, params || {});
    const ntree = Math.max(10, Math.min(5000, Math.floor(opts.ntree) || 500));
    const mtry = opts.mtry > 0 ? Math.floor(opts.mtry) : Math.max(1, Math.floor(Math.sqrt(data.p)));
    const nodesize = Math.max(1, Math.floor(opts.nodesize) || 1);
    const rand = rng(opts.seed || 42);
    const n = data.n, nClass = data.levels.length;
    const genes = data.vars;

    const trees = [];
    const inBagMark = [];        // 每棵树的 inBag 布尔数组，用来判 OOB
    const giniSum = new Float64Array(data.p);
    const accSum = new Float64Array(data.p);
    const voteCum = Array.from({ length: n }, () => new Array(nClass).fill(0));
    const oobPred = new Array(n).fill(-1);
    const errRate = [];          // [overall, ...perClass]
    const chunk = 20;

    let t = 0;
    return new Promise((resolve) => {
      const step = () => {
        const end = Math.min(ntree, t + chunk);
        for (; t < end; t++) {
          /* bootstrap */
          const idx = new Array(n);
          const inBag = new Uint8Array(n);
          for (let i = 0; i < n; i++) {
            const k = Math.floor(rand() * n);
            idx[i] = k;
            inBag[k] = 1;
          }
          const tree = growTree(data, idx, rand, { mtry, nodesize });
          trees.push(tree);
          inBagMark.push(inBag);
          for (let f = 0; f < data.p; f++) giniSum[f] += tree.gini[f];

          /* OOB 投票（累计） */
          const oobIdx = [];
          for (let i = 0; i < n; i++) if (!inBag[i]) oobIdx.push(i);
          /* 置换重要性：先算这棵树在 OOB 上的基准误分率 */
          let baseWrong = 0;
          const preds = new Array(n).fill(-1);
          oobIdx.forEach((i) => {
            const pr = predictTree(tree, data.X[i]);
            preds[i] = pr;
            voteCum[i][pr] += 1;
            if (pr !== data.y[i]) baseWrong += 1;
          });
          if (oobIdx.length) {
            for (let f = 0; f < data.p; f++) {
              /* 把该变量在 OOB 样本内打乱，看误分率升多少 */
              const perm = oobIdx.slice();
              for (let k = perm.length - 1; k > 0; k--) {
                const j = Math.floor(rand() * (k + 1));
                const tmp = perm[k]; perm[k] = perm[j]; perm[j] = tmp;
              }
              let wrong = 0;
              for (let k = 0; k < oobIdx.length; k++) {
                const i = oobIdx[k];
                const src = perm[k];
                const x = data.X[i].slice();
                x[f] = data.X[src][f];
                if (predictTree(tree, x) !== data.y[i]) wrong += 1;
              }
              accSum[f] += (wrong - baseWrong) / oobIdx.length;
            }
          }

          /* 累计 OOB 误分率：用第 1..t+1 棵树的投票 */
          let wrongAll = 0;
          const perClass = new Array(nClass).fill(0);
          for (let i = 0; i < n; i++) {
            let bestC = 0;
            for (let c = 1; c < nClass; c++) if (voteCum[i][c] > voteCum[i][bestC]) bestC = c;
            const voted = voteCum[i].some((v) => v > 0);
            if (voted && bestC !== data.y[i]) {
              wrongAll += 1;
              perClass[data.y[i]] += 1;
            }
            oobPred[i] = voted ? bestC : -1;
          }
          errRate.push([wrongAll / n].concat(perClass.map((c, ci) => {
            const tot = data.classCount[ci] || 1;
            return c / tot;
          })));
        }
        if (onProgress) onProgress(Math.min(1, t / ntree), t);
        if (t < ntree) setTimeout(step, 0);
        else {
          const importance = data.vars.map((nm, f) => ({
            name: nm,
            gini: giniSum[f] / ntree,
            acc: accSum[f] / ntree,
          }));
          /* 总体 OOB 混淆矩阵，供状态栏与表格用 */
          const confusion = Array.from({ length: nClass }, () => new Array(nClass).fill(0));
          for (let i = 0; i < n; i++) if (oobPred[i] >= 0) confusion[data.y[i]][oobPred[i]] += 1;
          const oobErr = errRate.length ? errRate[errRate.length - 1][0] : NaN;
          resolve({
            data, trees, inBagMark, errRate, oobPred, importance, confusion,
            ntree: trees.length, mtry, nodesize, seed: opts.seed || 42,
            oobErr, levels: data.levels, vars: genes,
          });
        }
      };
      setTimeout(step, 0);
    });
  }

  /* ------------------------------ 画图 ------------------------------ */
  function niceTicks(max, n) {
    if (!(max > 0)) return { hi: 1, step: 0.2 };
    const raw = max / (n || 4);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    return { hi: Math.ceil(max / step) * step, step };
  }

  function renderOOB(model, styleIn, W, H) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const w = W || Math.round(st.width * 0.56);
    const h = H || st.height;
    const font = st.font;
    const m = { l: 46, r: st.showLegend ? 86 : 16, t: 26, b: 40 };
    const errs = model.errRate;
    if (!errs.length) return '<svg xmlns="http://www.w3.org/2000/svg" width="' + w + '" height="' + h + '"></svg>';

    let maxErr = 0;
    errs.forEach((row) => row.forEach((v) => { if (v > maxErr) maxErr = v; }));
    const tk = niceTicks((maxErr || 0.1) * 1.05, 4);
    const plotW = w - m.l - m.r;
    const plotH = h - m.t - m.b;
    /* x 轴按「第几棵树」定位：第 i 棵树画在 (i+1)/ntree 处，
     * 这样刻度能用 0/100/200… 这种整数，而不是 1/126/251 这种怪数 */
    const X = (i) => m.l + ((i + 1) / errs.length) * plotW;
    const Y = (v) => m.t + plotH - (v / tk.hi) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + w + '" height="' + h
      + '" viewBox="0 0 ' + w + ' ' + h + '">');
    p.push('<rect width="' + w + '" height="' + h + '" fill="' + esc(st.background) + '"/>');

    if (st.grid) {
      for (let v = 0; v <= tk.hi + 1e-9; v += tk.step) {
        p.push('<line x1="' + r2(m.l) + '" y1="' + r2(Y(v)) + '" x2="' + r2(m.l + plotW)
          + '" y2="' + r2(Y(v)) + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>');
      }
    }

    /* 坐标轴 */
    p.push('<line x1="' + m.l + '" y1="' + r2(m.t + plotH) + '" x2="' + r2(m.l + plotW)
      + '" y2="' + r2(m.t + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + m.l + '" y1="' + m.t + '" x2="' + m.l + '" y2="' + r2(m.t + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    for (let v = 0; v <= tk.hi + 1e-9; v += tk.step) {
      const lab = Math.abs(v) < 1e-9 ? '0' : (tk.step >= 1 ? String(Math.round(v)) : v.toFixed(2).replace(/0$/, ''));
      p.push('<text x="' + (m.l - 5) + '" y="' + r2(Y(v) + st.axisSize * 0.35) + '" font-family="' + esc(family(font))
        + '" font-size="' + st.axisSize + '" fill="' + esc(st.axisColor) + '" text-anchor="end">' + esc(lab) + '</text>');
    }
    /* x 轴刻度：0 起、按 nice 步长到树数，标签是「第几棵树」 */
    const n = errs.length;
    const stepX = n <= 120 ? 20 : n <= 250 ? 50 : n <= 600 ? 100 : n <= 1200 ? 200 : 500;
    for (let v = 0; v <= n; v += stepX) {
      const x = v === 0 ? m.l : X(v - 1);
      p.push('<text x="' + r2(x) + '" y="' + r2(m.t + plotH + st.axisSize + 6) + '" font-family="' + esc(family(font))
        + '" font-size="' + st.axisSize + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + esc(String(v)) + '</text>');
    }
    p.push('<text x="' + r2(m.l + plotW / 2) + '" y="' + r2(h - 8) + '" font-family="' + esc(family(font))
      + '" font-size="' + (st.axisSize + 0.5) + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">'
      + esc(st.xTitle || 'Number of trees') + '</text>');
    p.push('<text x="14" y="' + r2(m.t + plotH / 2) + '" font-family="' + esc(family(font))
      + '" font-size="' + (st.axisSize + 0.5) + '" fill="' + esc(st.axisColor) + '" text-anchor="middle"'
      + ' transform="rotate(-90 14 ' + r2(m.t + plotH / 2) + ')">' + esc(st.yTitle) + '</text>');

    if (st.title) {
      p.push('<text x="' + r2(w / 2) + '" y="16" font-family="' + esc(family(font))
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* 0 基线虚线（截图里那条浅蓝横线） */
    if (st.baseLine) {
      p.push('<line x1="' + m.l + '" y1="' + r2(Y(0)) + '" x2="' + r2(m.l + plotW) + '" y2="' + r2(Y(0))
        + '" stroke="#7FB3E8" stroke-width="1" stroke-dasharray="4 3"/>');
    }

    /* 折线：每类一条 + OOB 总错误率（最上、最深） */
    const series = [];
    for (let c = 0; c < model.levels.length; c++) {
      series.push({
        name: model.levels[c],
        color: st.classColors[c % st.classColors.length],
        vals: errs.map((row) => row[c + 1]),
        w: st.lineWidth,
      });
    }
    series.push({
      name: 'OOB',
      color: st.oobColor,
      vals: errs.map((row) => row[0]),
      w: st.lineWidth + 0.5,
    });
    series.forEach((s) => {
      const d = s.vals.map((v, i) => (i ? 'L' : 'M') + r2(X(i)) + ' ' + r2(Y(v))).join('');
      p.push('<path d="' + d + '" fill="none" stroke="' + esc(s.color) + '" stroke-width="' + s.w
        + '" stroke-linejoin="round"/>');
    });

    if (st.showLegend) {
      const lx = m.l + plotW + 12;
      let ly = m.t + 6;
      series.forEach((s) => {
        p.push('<line x1="' + r2(lx) + '" y1="' + r2(ly) + '" x2="' + r2(lx + 14) + '" y2="' + r2(ly)
          + '" stroke="' + esc(s.color) + '" stroke-width="' + (s.w + 0.4) + '"/>');
        p.push('<text x="' + r2(lx + 18) + '" y="' + r2(ly + st.legendSize * 0.36)
          + '" font-family="' + esc(family(font)) + '" font-size="' + st.legendSize
          + '" fill="#333333">' + esc(s.name) + '</text>');
        ly += Math.max(12, st.legendSize + 5);
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  function renderImp(model, styleIn, W, H, topN) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const w = W || Math.round(st.width * 0.4);
    const h = H || st.height;
    const font = st.font;
    const list = model.importance.slice()
      .sort((a, b) => b.gini - a.gini)
      .slice(0, Math.max(1, topN || 30));
    const m = { l: 12, r: 40, t: 22, b: 42 };
    const labelW = Math.max.apply(null, list.map((it) => textW(it.name, st.lolliLabelSize))) + 10;
    const left = m.l + labelW;
    const plotW = w - left - m.r;
    const plotH = h - m.t - m.b;
    const maxV = Math.max.apply(null, list.map((it) => it.gini)) || 1;
    const tk = niceTicks(maxV, 3);

    const rowH = plotH / Math.max(1, list.length);
    const barGap = Math.min(10, rowH * 0.4);

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + w + '" height="' + h
      + '" viewBox="0 0 ' + w + ' ' + h + '">');
    p.push('<rect width="' + w + '" height="' + h + '" fill="' + esc(st.background) + '"/>');
    p.push('<line x1="' + left + '" y1="' + m.t + '" x2="' + left + '" y2="' + r2(m.t + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + left + '" y1="' + r2(m.t + plotH) + '" x2="' + r2(left + plotW)
      + '" y2="' + r2(m.t + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    if (st.grid) {
      for (let v = 0; v <= tk.hi + 1e-9; v += tk.step) {
        const x = left + (v / tk.hi) * plotW;
        p.push('<line x1="' + r2(x) + '" y1="' + m.t + '" x2="' + r2(x) + '" y2="' + r2(m.t + plotH)
          + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>');
      }
    }

    list.forEach((it, i) => {
      const cy = m.t + rowH * i + rowH / 2;
      const xEnd = left + (it.gini / tk.hi) * plotW;
      const col = st.classColors[i % st.classColors.length];
      /* 棒：从 0 拉到值；点：端点圆。变量名在左侧、右对齐 */
      p.push('<line x1="' + r2(left) + '" y1="' + r2(cy) + '" x2="' + r2(xEnd) + '" y2="' + r2(cy)
        + '" stroke="' + esc(col) + '" stroke-width="' + st.lolliLineWidth + '"/>');
      p.push('<circle cx="' + r2(xEnd) + '" cy="' + r2(cy) + '" r="' + st.lolliDot
        + '" fill="' + esc(col) + '"><title>' + esc(it.name + '：Gini ' + it.gini.toFixed(2)
          + '｜Accuracy ' + it.acc.toFixed(3)) + '</title></circle>');
      p.push('<text x="' + r2(left - 6) + '" y="' + r2(cy + st.lolliLabelSize * 0.35)
        + '" font-family="' + esc(family(font)) + '" font-size="' + st.lolliLabelSize
        + '" fill="#222222" text-anchor="end">' + esc(it.name) + '</text>');
      if (st.lolliValueLabel) {
        p.push('<text x="' + r2(xEnd + st.lolliDot + 3) + '" y="' + r2(cy + st.axisSize * 0.35)
          + '" font-family="' + esc(family(font)) + '" font-size="' + st.axisSize
          + '" fill="#555555">' + esc(it.gini.toFixed(2)) + '</text>');
      }
    });

    for (let v = 0; v <= tk.hi + 1e-9; v += tk.step) {
      const x = left + (v / tk.hi) * plotW;
      const lab = tk.step >= 1 ? String(Math.round(v)) : v.toFixed(1);
      p.push('<text x="' + r2(x) + '" y="' + r2(m.t + plotH + st.axisSize + 5) + '" font-family="' + esc(family(font))
        + '" font-size="' + st.axisSize + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + esc(lab) + '</text>');
    }
    p.push('<text x="' + r2(left + plotW / 2) + '" y="' + r2(h - 8) + '" font-family="' + esc(family(font))
      + '" font-size="' + (st.axisSize + 0.5) + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">'
      + esc(st.xTitle2 || 'MeanDecreaseGini') + '</text>');
    if (st.subTitle) {
      p.push('<text x="' + r2(w / 2) + '" y="14" font-family="' + esc(family(font))
        + '" font-size="' + st.subTitleSize + '" fill="' + esc(st.titleColor) + '" text-anchor="middle">'
        + esc(st.subTitle) + '</text>');
    }
    p.push('</svg>');
    return p.join('');
  }

  /* 组合图：左 OOB 曲线、右重要性点棒（截图里「图一」就是这个版式） */
  function renderPanel(model, style, topN, mode) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    if (mode === 'oob') return renderOOB(model, st, st.width, st.height);
    if (mode === 'imp') return renderImp(model, st, st.width, st.height, topN);

    const leftW = Math.round((st.width - st.panelGap) * 0.56);
    const rightW = st.width - st.panelGap - leftW;
    const a = renderOOB(model, st, leftW, st.height);
    const b = renderImp(model, st, rightW, st.height, topN);
    /* 拼两个 SVG：外层套一个画布，内部用 <g transform> 平移右图 */
    const wrap = '<svg xmlns="http://www.w3.org/2000/svg" width="' + st.width + '" height="' + st.height
      + '" viewBox="0 0 ' + st.width + ' ' + st.height + '">'
      + '<rect width="' + st.width + '" height="' + st.height + '" fill="' + esc(st.background) + '"/>'
      + '<g>' + a.replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '') + '</g>'
      + '<g transform="translate(' + (leftW + st.panelGap) + ',0)">'
      + b.replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '') + '</g>'
      + '</svg>';
    return wrap;
  }

  /* 图三：重要性表。画成 SVG 而不是 HTML —— 这样四个格式的导出走同一条通道，
   * 用户不用记「表格页不能导图」这种例外。 */
  function renderTable(model, styleIn, topN) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const rows = toTableRows(model).slice(0, Math.max(1, topN || 30));
    const cols = [
      { key: 'rank', title: '#', align: 'end' },
      { key: 'name', title: 'Variable', align: 'start' },
      { key: 'gini', title: 'MeanDecreaseGini', align: 'end' },
      { key: 'acc', title: 'MeanDecreaseAccuracy', align: 'end' },
    ];
    const fs = st.tableSize;
    const rowH = fs + 11;
    const pad = 8;
    const widths = cols.map((c) => {
      const head = textW(c.title, fs) + pad * 2;
      const body = Math.max.apply(null, rows.map((r) => textW(
        c.key === 'gini' ? r.gini.toFixed(2) : c.key === 'acc' ? r.acc.toFixed(3) : String(r[c.key]), fs
      ))) + pad * 2;
      return Math.max(head, body, 34);
    });
    const W = Math.ceil(widths.reduce((a, b) => a + b, 0) + 2);
    const H = Math.ceil(rowH * (rows.length + 1) + 4);
    const p = [];
    /* inline style 盖掉 #tk-plot svg{width:100%}：表格是内容驱动的宽度，
     * 拉满容器会把 348px 的表撑到 700px，列宽和字号全变形。 */
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" style="width:auto;max-width:100%;height:auto" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');
    /* 表头 */
    p.push('<rect x="0" y="0" width="' + W + '" height="' + rowH + '" fill="#EEF1F7"/>');
    let x = 1;
    cols.forEach((c, ci) => {
      const tx = c.align === 'end' ? x + widths[ci] - pad : x + pad;
      p.push('<text x="' + r2(tx) + '" y="' + r2(rowH / 2 + fs * 0.36) + '" font-family="' + esc(family(st.font))
        + '" font-size="' + fs + '" font-weight="600" fill="#3A4252"'
        + (c.align === 'end' ? ' text-anchor="end"' : '') + '>' + esc(c.title) + '</text>');
      x += widths[ci];
    });
    /* 行 */
    rows.forEach((r, i) => {
      const y = rowH * (i + 1);
      if (i % 2 === 1) p.push('<rect x="0" y="' + r2(y) + '" width="' + W + '" height="' + r2(rowH)
        + '" fill="#FAFBFD"/>');
      let cx = 1;
      cols.forEach((c, ci) => {
        const val = c.key === 'gini' ? r.gini.toFixed(2) : c.key === 'acc' ? r.acc.toFixed(3) : String(r[c.key]);
        const tx = c.align === 'end' ? cx + widths[ci] - pad : cx + pad;
        p.push('<text x="' + r2(tx) + '" y="' + r2(y + rowH / 2 + fs * 0.36) + '" font-family="' + esc(family(st.font))
          + '" font-size="' + fs + '" fill="#333333"'
          + (c.align === 'end' ? ' text-anchor="end"' : '') + '>' + esc(val) + '</text>');
        cx += widths[ci];
      });
      p.push('<line x1="0" y1="' + r2(y) + '" x2="' + W + '" y2="' + r2(y)
        + '" stroke="#E3E7EF" stroke-width="0.6"/>');
    });
    p.push('<line x1="0" y1="' + r2(rowH * (rows.length + 1)) + '" x2="' + W + '" y2="'
      + r2(rowH * (rows.length + 1)) + '" stroke="#D5DAE4" stroke-width="0.8"/>');
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 导出 ------------------------------ */
  function toCsv(model) {
    const lines = ['variable,MeanDecreaseGini,MeanDecreaseAccuracy'];
    model.importance.slice().sort((a, b) => b.gini - a.gini).forEach((it) => {
      lines.push([it.name, it.gini.toFixed(4), it.acc.toFixed(4)].join(','));
    });
    lines.push('');
    lines.push('oob_error,' + model.oobErr.toFixed(4));
    lines.push('ntree,' + model.ntree);
    lines.push('mtry,' + model.mtry);
    lines.push('seed,' + model.seed);
    lines.push('');
    lines.push('confusion(obspred),' + model.levels.join(','));
    model.confusion.forEach((row, i) => {
      lines.push([model.levels[i]].concat(row).join(','));
    });
    return lines.join('\n');
  }

  function toTableRows(model) {
    const rows = model.importance.slice().sort((a, b) => b.gini - a.gini).map((it, i) => ({
      rank: i + 1, name: it.name, gini: it.gini, acc: it.acc,
    }));
    return rows;
  }

  root.RF = {
    DEFAULT_PARAMS, DEFAULT_STYLE,
    parse, train, renderOOB, renderImp, renderPanel, renderTable,
    toCsv, toTableRows, predictTree, textW, rng,
  };
})(typeof window !== 'undefined' ? window : globalThis);
