/* PLS-DA 内核（微生物群落：OTU 丰度表 + 分组表 → 有监督降维得分图）
 *
 * 口径（可在页面「说明」里原样复述）
 * --------------------------------
 * 1. 预处理：按样本做 closure（相对丰度）→ 可选 UV 标准化 / Hellinger。
 * 2. Y 为 0/1 指示矩阵（G 列，G = 分组数），中心化、不缩放。
 * 3. PLS2 用 NIPALS：w ← Xᵀu，t ← Xw，q ← Yᵀt，u ← Yq，迭代至 u 收敛；
 *    去膨胀 X ← X − tpᵀ，Y ← Y − tqᵀ。与 sklearn PLSRegression / mixOmics pls 同解。
 * 4. 解释率 = var(t_h) / Σ_j var(X_j)，即该成分解释的 X 方差比例（逐成分，不累加）。
 * 5. R²Y = 1 − SSE/SST（把 Y 回归到前 h 个得分上，h = 2）。
 * 6. 置换检验：打乱分组标签（保持各组样本数不变），统计量取 R²Y；
 *    p = (1 + #{R²Y_perm ≥ R²Y}) / (B + 1)。
 *
 * 不做的事：不给 Q²（留一交叉验证在 7 组 / 56 样本上会给出负值，容易误导），
 * 不画置信椭圆（mixOmics 默认也不画）。
 */
(function (root) {
  'use strict';

  const PALETTE = ['#e8453c', '#2f4fd8', '#1a9e7f', '#f2a900', '#8e44ad', '#2e8b57', '#c2500f', '#0b7fa8'];
  const SHAPES = [
    { id: 'circle', label: '圆形' },
    { id: 'square', label: '方形' },
    { id: 'triangle', label: '上三角' },
    { id: 'diamond', label: '菱形' },
    { id: 'triangleDown', label: '下三角' },
    { id: 'cross', label: '十字' },
  ];
  const PREPS = [
    { id: 'rel', label: '相对丰度（推荐）', note: '每个样本除以自身总丰度，消除测序深度差异；OTU 之间的量级差保留' },
    { id: 'relUV', label: '相对丰度 + UV 标准化', note: '再让每个 OTU 除以自身标准差（mixOmics scale=TRUE 的口径）；低丰度/稀疏 OTU 会被抬高' },
    { id: 'hell', label: 'Hellinger 转换', note: '√相对丰度，压缩高丰度 OTU 的主导作用，对稀疏表更温和' },
  ];

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (cjk(ch)) w += size;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[a-z]/.test(ch)) w += size * 0.52;
      else if (/[0-9]/.test(ch)) w += size * 0.56;
      else w += size * 0.32;
    }
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ---------------- 解析 ---------------- */
  /* 丰度表：首列特征名，首行样本名。数量性状列为 OTU，非数值列（分类注释等）跳过 */
  function parseAbundance(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) throw new Error('丰度表是空的');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const samples = head.slice(1).filter((s) => s !== '');
    if (samples.length < 2) throw new Error('丰度表至少要有 2 个样本列（首行是样本名）');
    if (samples.length > 2000) throw new Error('样本列有 ' + samples.length + ' 个，超过 2000；请先在「OTU 筛选」里收窄');
    const dup = samples.filter((s, i) => samples.indexOf(s) !== i);
    if (dup.length) throw new Error('样本名重复：' + dup.slice(0, 5).join('、'));

    /* 哪些列是数值：非数值列（比如 taxonomy）直接丢掉，不当作丰度 */
    const cols = [];
    const dropped = [];
    for (let j = 0; j < samples.length; j++) {
      let num = 0, tot = 0;
      for (let r = 1; r < t.length; r++) {
        const v = String(t[r][j + 1] == null ? '' : t[r][j + 1]).trim();
        if (v === '') continue;
        tot++;
        if (isFinite(parseFloat(v))) num++;
      }
      if (tot && num / tot >= 0.8) cols.push(j);
      else dropped.push(samples[j]);
    }
    if (!cols.length) throw new Error('表里没有数值列——请确认首行是样本名、首列是 OTU 名');
    const keep = cols.map((j) => samples[j]);

    const ids = [], mat = [];
    for (let r = 1; r < t.length; r++) {
      const row = t[r];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) continue;
      const line = [];
      for (const j of cols) {
        const v = parseFloat(String(row[j + 1] == null ? '' : row[j + 1]).trim());
        if (!isFinite(v)) { line.push(0); continue; }
        if (v < 0) throw new Error('「' + name + '」在第 ' + (r + 1) + ' 行是负数（' + v + '），丰度不能为负');
        line.push(v);
      }
      ids.push(name); mat.push(line);
    }
    if (!ids.length) throw new Error('丰度表只有表头，没有 OTU 行');
    const dupO = ids.filter((s, i) => ids.indexOf(s) !== i);
    if (dupO.length) throw new Error('OTU 名重复：' + dupO.slice(0, 5).join('、'));
    if (ids.length < 2) throw new Error('只有 ' + ids.length + ' 个 OTU，做不了判别分析');
    return { ids: ids, samples: keep, mat: mat, dropped: dropped };
  }

  function parseGroups(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) return { map: {}, list: [], empty: true };
    const head = t[0].map((c) => String(c == null ? '' : c).trim().toLowerCase());
    let body = t, ig = -1, ic = -1;
    const isName = (h) => /^(id|sample|sampleid|sample_id|样本|样本名|名称)$/.test(h);
    const isGrp = (h) => /^(group|groups|分组|组别|groupid|class|类别)$/.test(h);
    for (let i = 0; i < head.length; i++) {
      if (ig < 0 && isName(head[i])) ig = i;
      if (ic < 0 && isGrp(head[i])) ic = i;
    }
    if (ig < 0 && ic < 0) { ig = 0; ic = 1; body = t; }
    else { body = t.slice(1); if (ig < 0) ig = 0; if (ic < 0) ic = 1; }
    const map = {}, list = [];
    for (const r of body) {
      const id = String(r[ig] == null ? '' : r[ig]).trim();
      const g = String(r[ic] == null ? '' : r[ic]).trim();
      if (!id) continue;
      map[id] = g || '未分组';
      if (list.indexOf(map[id]) < 0) list.push(map[id]);
    }
    return { map: map, list: list };
  }

  /* ---------------- 矩阵小工具 ---------------- */
  function colMean(M, j, rows) {
    let s = 0;
    for (let i = 0; i < rows; i++) s += M[i][j];
    return s / rows;
  }
  function solve(A, b) {
    /* 高斯消元（带主元），A 为 n×n，b 为 n 长；A 会被改写 */
    const n = b.length;
    const x = new Array(n).fill(0);
    for (let c = 0; c < n; c++) {
      let piv = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(A[r][c]) > Math.abs(A[piv][c])) piv = r;
      if (Math.abs(A[piv][c]) < 1e-12) return null;
      if (piv !== c) { const tmp = A[piv]; A[piv] = A[c]; A[c] = tmp; const tb = b[piv]; b[piv] = b[c]; b[c] = tb; }
      for (let r = c + 1; r < n; r++) {
        const f = A[r][c] / A[c][c];
        if (!f) continue;
        for (let k = c; k < n; k++) A[r][k] -= f * A[c][k];
        b[r] -= f * b[c];
      }
    }
    for (let r = n - 1; r >= 0; r--) {
      let s = b[r];
      for (let k = r + 1; k < n; k++) s -= A[r][k] * x[k];
      x[r] = s / A[r][r];
    }
    return x;
  }

  /* ---------------- PLS2（NIPALS，多响应） ---------------- */
  function nipals(X0, Y0, ncomp) {
    const n = X0.length;
    const p = X0[0].length;
    const q = Y0[0].length;
    const X = X0.map((r) => r.slice());
    const Y = Y0.map((r) => r.slice());
    const T = [], P = [], W = [], Q = [], ssT = [];
    for (let h = 0; h < ncomp; h++) {
      /* 起始 u 取 Y 第一列（与 ropls / sklearn 一致即可，收敛后与初值无关） */
      let u = Y.map((r) => r[0]);
      let w = new Array(p).fill(0);
      let t = new Array(n).fill(0);
      let ok = false;
      for (let it = 0; it < 200; it++) {
        /* w = Xᵀu / uᵀu，归一化 */
        let uu = 0;
        for (let i = 0; i < n; i++) uu += u[i] * u[i];
        if (uu < 1e-14) break;
        for (let j = 0; j < p; j++) w[j] = 0;
        for (let i = 0; i < n; i++) {
          const ui = u[i];
          if (!ui) continue;
          const xi = X[i];
          for (let j = 0; j < p; j++) w[j] += xi[j] * ui;
        }
        let nw = 0;
        for (let j = 0; j < p; j++) nw += w[j] * w[j];
        nw = Math.sqrt(nw);
        if (!isFinite(nw) || nw < 1e-12) break;
        for (let j = 0; j < p; j++) w[j] /= nw;
        /* t = Xw */
        let tt = 0;
        for (let i = 0; i < n; i++) {
          let s = 0;
          const xi = X[i];
          for (let j = 0; j < p; j++) s += xi[j] * w[j];
          t[i] = s; tt += s * s;
        }
        if (tt < 1e-14) break;
        /* q = Yᵀt / tᵀt，归一化后 u = Yq */
        const qq = new Array(q).fill(0);
        for (let g = 0; g < q; g++) {
          let s = 0;
          for (let i = 0; i < n; i++) s += Y[i][g] * t[i];
          qq[g] = s / tt;
        }
        let nq = 0;
        for (let g = 0; g < q; g++) nq += qq[g] * qq[g];
        nq = Math.sqrt(nq);
        if (!isFinite(nq) || nq < 1e-12) break;
        const un = new Array(n).fill(0);
        for (let i = 0; i < n; i++) {
          let s = 0;
          for (let g = 0; g < q; g++) s += Y[i][g] * (qq[g] / nq);
          un[i] = s;
        }
        let diff = 0, base = 0;
        for (let i = 0; i < n; i++) { diff += (un[i] - u[i]) * (un[i] - u[i]); base += un[i] * un[i]; }
        u = un;
        if (base < 1e-20 || diff / base < 1e-12) { ok = true; break; }
        ok = true;
      }
      if (!ok) break;
      const pl = new Array(p).fill(0);
      let tt2 = 0;
      for (let i = 0; i < n; i++) tt2 += t[i] * t[i];
      for (let j = 0; j < p; j++) {
        let s = 0;
        for (let i = 0; i < n; i++) s += X[i][j] * t[i];
        pl[j] = s / tt2;
      }
      const qr = new Array(q).fill(0);
      for (let g = 0; g < q; g++) {
        let s = 0;
        for (let i = 0; i < n; i++) s += Y[i][g] * t[i];
        qr[g] = s / tt2;
      }
      /* 去膨胀 */
      for (let i = 0; i < n; i++) {
        const ti = t[i];
        if (!ti) continue;
        const xi = X[i], yi = Y[i];
        for (let j = 0; j < p; j++) xi[j] -= ti * pl[j];
        for (let g = 0; g < q; g++) yi[g] -= ti * qr[g];
      }
      T.push(t); P.push(pl); W.push(w); Q.push(qr); ssT.push(tt2);
    }
    return { T: T, P: P, W: W, Q: Q, ssT: ssT, ncomp: T.length };
  }

  /* Y 回归到得分 T 上，返回 R²Y 与 VIF 无关的正规方程解 */
  function r2y(T, Yc) {
    const h = T.length;
    if (!h) return 0;
    const n = Yc.length;
    let sst = 0;
    for (let i = 0; i < n; i++) for (let g = 0; g < Yc[i].length; g++) sst += Yc[i][g] * Yc[i][g];
    if (sst <= 0) return 0;
    const A = [], B = [];
    for (let a = 0; a < h; a++) {
      A.push(new Array(h).fill(0));
      B.push(new Array(Yc[0].length).fill(0));
    }
    for (let a = 0; a < h; a++) {
      for (let b = 0; b < h; b++) {
        let s = 0;
        for (let i = 0; i < n; i++) s += T[a][i] * T[b][i];
        A[a][b] = s;
      }
      for (let g = 0; g < Yc[0].length; g++) {
        let s = 0;
        for (let i = 0; i < n; i++) s += T[a][i] * Yc[i][g];
        B[a][g] = s;
      }
    }
    /* 极小岭项，避免成分共线时奇异 */
    let tr = 0;
    for (let a = 0; a < h; a++) tr += A[a][a];
    for (let a = 0; a < h; a++) A[a][a] += tr * 1e-10 + 1e-14;
    const coef = [];
    for (let g = 0; g < Yc[0].length; g++) {
      const bb = B.map((row) => row[g]);
      const sol = solve(A.map((r) => r.slice()), bb);
      coef.push(sol || new Array(h).fill(0));
    }
    let sse = 0;
    for (let i = 0; i < n; i++) {
      for (let g = 0; g < Yc[i].length; g++) {
        let fit = 0;
        for (let a = 0; a < h; a++) fit += T[a][i] * coef[g][a];
        sse += (Yc[i][g] - fit) * (Yc[i][g] - fit);
      }
    }
    return Math.max(0, 1 - sse / sst);
  }

  /* ---------------- 主流程 ---------------- */
  function compute(table, grp, opt) {
    opt = opt || {};
    const prep = opt.prep || 'rel';
    const ncomp = Math.min(opt.comps || 2, 5);

    /* 样本取交集 */
    const samples = table.samples.filter((s) => grp.map[s] != null);
    const missing = table.samples.filter((s) => grp.map[s] == null);
    if (samples.length < 4) {
      throw new Error('丰度表与分组表只对上了 ' + samples.length + ' 个样本（至少 4 个）。'
        + '表头样本名要和分组表第一列完全一致；'
        + '如果丰度表是「样本 × OTU」转置着放的，请先转置（首行必须是样本名）');
    }
    const extra = Object.keys(grp.map).filter((s) => table.samples.indexOf(s) < 0);
    const gi = samples.map((s) => table.samples.indexOf(s));

    const levels = [];
    samples.forEach((s) => { const g = grp.map[s]; if (levels.indexOf(g) < 0) levels.push(g); });
    if (levels.length < 2) throw new Error('只读到 1 个分组（' + levels[0] + '），判别分析至少要 2 组');

    /* 相对丰度 + 可选变换；table.mat 是「特征 × 样本」 */
    const n = samples.length, p = table.ids.length;
    let X = [];
    for (let i = 0; i < n; i++) {
      const col = gi[i];
      let tot = 0;
      for (let j = 0; j < p; j++) tot += table.mat[j][col];
      if (!(tot > 0)) throw new Error('样本「' + samples[i] + '」总丰度为 0，无法换算相对丰度');
      const row = new Array(p);
      for (let j = 0; j < p; j++) {
        const r = table.mat[j][col] / tot;
        row[j] = prep === 'hell' ? Math.sqrt(r) : r;
      }
      X.push(row);
    }
    /* 零方差 OTU 剔除（UV 时 sd=0 会除零） */
    const kept = [];
    for (let j = 0; j < p; j++) {
      let m = 0;
      for (let i = 0; i < n; i++) m += X[i][j];
      m /= n;
      let v = 0;
      for (let i = 0; i < n; i++) v += (X[i][j] - m) * (X[i][j] - m);
      if (v / (n - 1) > 0) kept.push(j);
    }
    if (kept.length < 2) throw new Error('去掉零方差 OTU 后只剩 ' + kept.length + ' 个变量，做不了 PLS');

    const Xc = [];
    const mu = [], sd = [];
    for (const j of kept) {
      let m = 0;
      for (let i = 0; i < n; i++) m += X[i][j];
      m /= n;
      let v = 0;
      for (let i = 0; i < n; i++) v += (X[i][j] - m) * (X[i][j] - m);
      const s = Math.sqrt(v / (n - 1));
      mu.push(m); sd.push(prep === 'relUV' ? (s || 1) : 1);
    }
    for (let i = 0; i < n; i++) {
      const row = new Array(kept.length);
      for (let k = 0; k < kept.length; k++) row[k] = (X[i][kept[k]] - mu[k]) / sd[k];
      Xc.push(row);
    }
    const pp = kept.length;

    /* Y 指示矩阵（中心化，不缩放） */
    const G = levels.length;
    const Y0 = samples.map((s) => levels.map((l) => (grp.map[s] === l ? 1 : 0)));
    const ymu = new Array(G).fill(0);
    for (let i = 0; i < n; i++) for (let g = 0; g < G; g++) ymu[g] += Y0[i][g];
    for (let g = 0; g < G; g++) ymu[g] /= n;
    const Yc = Y0.map((r) => r.map((v, g) => v - ymu[g]));

    const fit = nipals(Xc, Yc, ncomp);
    if (!fit.ncomp) throw new Error('PLS 分解失败：数据变异太小（检查是否所有样本组成几乎相同）');

    /* 解释 X 方差 */
    let ssX = 0;
    for (let i = 0; i < n; i++) for (let j = 0; j < pp; j++) ssX += Xc[i][j] * Xc[i][j];
    const explained = fit.ssT.map((ss) => ss / (ssX || 1));
    const r2xv = [];
    let acc = 0;
    fit.ssT.forEach((ss, h) => { acc += explained[h]; r2xv.push(acc); });
    /* 只解出 1 个成分时也要有第二轴，不然页面读 explained[1] 会拿到 undefined */
    while (explained.length < 2) { explained.push(0); r2xv.push(acc); }

    const r2yVal = r2y(fit.T, Yc);

    /* VIP */
    const ssY = fit.Q.map((q, h) => {
      let s = 0;
      for (let g = 0; g < G; g++) s += q[g] * q[g];
      return s * fit.ssT[h];
    });
    const ssYsum = ssY.reduce((a, b) => a + b, 0) || 1;
    const vip = kept.map((j, k) => {
      let s = 0;
      for (let h = 0; h < fit.ncomp; h++) s += ssY[h] * fit.W[h][k] * fit.W[h][k]; /* w 已归一化 */
      return Math.sqrt(pp * s / ssYsum);
    });

    const scores = samples.map((_, i) => {
      const row = fit.T.map((t) => t[i]);
      while (row.length < 2) row.push(0);
      return row;
    });

    /* 置换检验：只对 R²Y，B 随数据规模自适应 */
    let perm = { skipped: '', B: 0, p: NaN };
    const cells = n * pp;
    let B = 199;
    if (cells > 40000) B = 99;
    if (cells > 150000) B = 0;
    if (!B) {
      perm.skipped = '样本×变量 = ' + cells + '，置换太慢，已跳过';
    } else {
      const rnd = mulberry32(20261124);
      const labels = samples.map((s) => grp.map[s]);
      let ge = 0;
      for (let b = 0; b < B; b++) {
        const shuffled = labels.slice();
        for (let i = shuffled.length - 1; i > 0; i--) {
          const j = Math.floor(rnd() * (i + 1));
          const t = shuffled[i]; shuffled[i] = shuffled[j]; shuffled[j] = t;
        }
        const Yp = shuffled.map((g) => levels.map((l) => (g === l ? 1 : 0)));
        for (let g = 0; g < G; g++) {
          let m = 0;
          for (let i = 0; i < n; i++) m += Yp[i][g];
          m /= n;
          for (let i = 0; i < n; i++) Yp[i][g] -= m;
        }
        const fp = nipals(Xc, Yp, fit.ncomp);
        const r2p = fp.ncomp ? r2y(fp.T, Yp) : 0;
        if (r2p >= r2yVal - 1e-12) ge++;
      }
      perm = { skipped: '', B: B, p: (1 + ge) / (B + 1) };
    }

    return {
      samples: samples, groups: samples.map((s) => grp.map[s]), levels: levels,
      scores: scores, n: n, nVar: pp, nVarAll: p, ncomp: fit.ncomp,
      explained: explained, cumExplained: r2xv, r2y: r2yVal, vip: vip,
      vipIds: kept.map((j) => table.ids[j]),
      weights: kept.map((j, k) => fit.W.map((w) => w[k])),
      prep: prep, perm: perm,
      missing: missing, extra: extra, dropped: table.dropped || [],
      meanX: mu, sdX: sd,
    };
  }

  /* ---------------- 出图 ---------------- */
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const step = mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
    return step;
  }
  function tickLabel(v, step) {
    if (!isFinite(v)) return '';
    /* 小数位跟步长走：步长 0.2 → 1 位，0.05 → 2 位，2 → 0 位 */
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = Math.abs(v) < step * 1e-9 ? 0 : v;
    return s.toFixed(dec);
  }
  function axisScale(min, max, target) {
    let lo = min, hi = max;
    if (!(hi > lo)) { lo -= 0.5; hi += 0.5; }
    const pad = (hi - lo) * 0.06;
    lo -= pad; hi += pad;
    const step = niceStep(hi - lo, target);
    const a = Math.floor(lo / step) * step;
    const b = Math.ceil(hi / step) * step;
    const ticks = [];
    for (let v = a; v <= b + step * 1e-6; v += step) ticks.push(+v.toFixed(10));
    return { lo: a, hi: b, step: step, ticks: ticks };
  }

  function poly(pts, fill) {
    return '<polygon points="' + pts.map((p) => p[0].toFixed(2) + ',' + p[1].toFixed(2)).join(' ')
      + '" fill="' + esc(fill) + '"/>';
  }
  function marker(cx, cy, r, shape, fill) {
    const f = esc(fill);
    if (shape === 'square') {
      const s = r * 1.62;
      return '<rect x="' + (cx - s / 2).toFixed(2) + '" y="' + (cy - s / 2).toFixed(2)
        + '" width="' + s.toFixed(2) + '" height="' + s.toFixed(2) + '" fill="' + f + '"/>';
    }
    if (shape === 'triangle') {
      return poly([[cx, cy - r * 1.25], [cx - r * 1.15, cy + r * 0.95], [cx + r * 1.15, cy + r * 0.95]], fill);
    }
    if (shape === 'triangleDown') {
      return poly([[cx, cy + r * 1.25], [cx - r * 1.15, cy - r * 0.95], [cx + r * 1.15, cy - r * 0.95]], fill);
    }
    if (shape === 'diamond') {
      return poly([[cx, cy - r * 1.35], [cx + r * 1.2, cy], [cx, cy + r * 1.35], [cx - r * 1.2, cy]], fill);
    }
    if (shape === 'cross') {
      const w = Math.max(0.9, r * 0.55);
      return '<path d="M' + (cx - r).toFixed(2) + ' ' + cy.toFixed(2) + 'H' + (cx + r).toFixed(2)
        + 'M' + cx.toFixed(2) + ' ' + (cy - r).toFixed(2) + 'V' + (cy + r).toFixed(2)
        + '" stroke="' + f + '" stroke-width="' + w.toFixed(2) + '" stroke-linecap="round" fill="none"/>';
    }
    return '<circle cx="' + cx.toFixed(2) + '" cy="' + cy.toFixed(2) + '" r="' + r.toFixed(2) + '" fill="' + f + '"/>';
  }

  function fig(res, st) {
    st = st || {};
    const W = Math.max(360, +st.width || 640);
    const H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const titleSize = +st.titleSize || 13;
    const axisSize = +st.axisSize || 8;
    const axisTitleSize = +st.axisTitleSize || 9;
    const ptR = +st.pointR || 2.4;
    const labelSize = +st.labelSize || 8;
    const showPct = st.showPct !== false;
    const title = st.title == null ? 'Plsda' : st.title;

    const ml = 68, mr = 26, mt = title ? 46 : 26, mb = 58;
    const L = ml, R = W - mr, Tp = mt, B = H - mb;
    if (R - L < 80 || B - Tp < 80) throw new Error('画布太小：宽高至少 360 × 320');

    let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity;
    res.scores.forEach((c) => {
      xmin = Math.min(xmin, c[0]); xmax = Math.max(xmax, c[0]);
      ymin = Math.min(ymin, c[1]); ymax = Math.max(ymax, c[1]);
    });
    const xs = axisScale(xmin, xmax, 5);
    const ys = axisScale(ymin, ymax, 5);
    const X = (v) => L + (v - xs.lo) / (xs.hi - xs.lo) * (R - L);
    const Y = (v) => B - (v - ys.lo) / (ys.hi - ys.lo) * (B - Tp);

    const cols = { titleSize: titleSize, font: font };
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '"'
      + ' font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格 */
    if (st.grid) {
      xs.ticks.forEach((v) => {
        out.push('<line x1="' + X(v).toFixed(1) + '" y1="' + Tp + '" x2="' + X(v).toFixed(1) + '" y2="' + B
          + '" stroke="#e8ebf2" stroke-width="1"/>');
      });
      ys.ticks.forEach((v) => {
        out.push('<line x1="' + L + '" y1="' + Y(v).toFixed(1) + '" x2="' + R + '" y2="' + Y(v).toFixed(1)
          + '" stroke="#e8ebf2" stroke-width="1"/>');
      });
    }

    /* 点 + 标签 */
    const groupOf = (i) => res.groups[i];
    const colorOf = (g) => (st.colors && st.colors[g]) || PALETTE[Math.max(0, res.levels.indexOf(g)) % PALETTE.length];
    const shapeOf = (g) => {
      const k = (st.shapes && st.shapes[g]) || SHAPES[Math.max(0, res.levels.indexOf(g)) % SHAPES.length].id;
      return k;
    };
    const pct = (h) => showPct ? ': ' + (res.explained[h] * 100).toFixed(2) + '%' : '';
    const xlab = (st.xlab != null && st.xlab !== '') ? st.xlab : 'pls1' + pct(0);
    const ylab = (st.ylab != null && st.ylab !== '') ? st.ylab : 'pls2' + pct(1);

    /* 轴标题 */
    out.push(T((L + R) / 2, B + 40, xlab, { size: axisTitleSize, fill: st.axisTitleColor || '#1c2230', anchor: 'middle', font: font }));
    out.push(T(20, (Tp + B) / 2, ylab, {
      size: axisTitleSize, fill: st.axisTitleColor || '#1c2230', anchor: 'middle', font: font, rotate: -90,
    }));

    /* 刻度 + 刻度值 */
    xs.ticks.forEach((v) => {
      const x = X(v);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + B + '" x2="' + x.toFixed(1) + '" y2="' + (B + 4)
        + '" stroke="' + esc(st.frameColor || '#333b47') + '" stroke-width="0.9"/>');
      out.push(T(x, B + 15, tickLabel(v, xs.step), { size: axisSize, fill: st.axisColor || '#26303f', anchor: 'middle', font: font }));
    });
    ys.ticks.forEach((v) => {
      const y = Y(v);
      out.push('<line x1="' + (L - 4) + '" y1="' + y.toFixed(1) + '" x2="' + L + '" y2="' + y.toFixed(1)
        + '" stroke="' + esc(st.frameColor || '#333b47') + '" stroke-width="0.9"/>');
      out.push(T(L - 7, y + 2.7, tickLabel(v, ys.step), { size: axisSize, fill: st.axisColor || '#26303f', anchor: 'end', font: font }));
    });

    /* 外框 */
    out.push('<rect x="' + L + '" y="' + Tp + '" width="' + (R - L) + '" height="' + (B - Tp)
      + '" fill="none" stroke="' + esc(st.frameColor || '#333b47') + '" stroke-width="1"/>');

    /* 标题 */
    if (title) {
      out.push(T((L + R) / 2, mt - 18, title, {
        size: titleSize, fill: st.titleColor || '#1c2230', anchor: 'middle', font: font,
        weight: st.titleBold ? '700' : '',
      }));
    }

    /* 数据点 */
    const showLbl = st.showLabels !== false;
    const mode = st.labelMode || 'index';
    const px = res.scores.map((c) => ({ x: X(c[0]), y: Y(c[1]) }));

    res.scores.forEach((c, i) => {
      const g = groupOf(i);
      const col = colorOf(g);
      const pctStr = 'pls1 ' + c[0].toFixed(3) + ' / pls2 ' + c[1].toFixed(3);
      const tip = (res.samples[i] + ' · ' + g + ' · ' + pctStr);
      out.push('<g><title>' + esc(tip) + '</title>'
        + marker(px[i].x, px[i].y, ptR, shapeOf(g), col) + '</g>');
    });

    /* 标签：绕点试 8 个方位，躲开已放的标签与所有点，避免挤成一团 */
    if (showLbl) {
      const placed = px.map((p) => ({
        x1: p.x - ptR - 0.8, x2: p.x + ptR + 0.8, y1: p.y - ptR - 0.8, y2: p.y + ptR + 0.8,
      }));
      const hit = (b) => placed.some((o) => b.x1 < o.x2 + 1 && b.x2 > o.x1 - 1 && b.y1 < o.y2 + 1 && b.y2 > o.y1 - 1);
      const cand = [
        [ptR + 2.2, labelSize * 0.34, 'start'],
        [-(ptR + 2.2), labelSize * 0.34, 'end'],
        [0, -(ptR + 3.4), 'middle'],
        [0, ptR + 3.4 + labelSize, 'middle'],
        [ptR + 2.6, -(ptR + 0.6), 'start'],
        [-(ptR + 2.6), -(ptR + 0.6), 'end'],
        [ptR + 7, labelSize * 1.1, 'start'],
        [-(ptR + 7), labelSize * 1.1, 'end'],
        [ptR + 7, -(labelSize * 0.9), 'start'],
        [-(ptR + 7), -(labelSize * 0.9), 'end'],
      ];
      res.scores.forEach((c, i) => {
        const g = groupOf(i);
        const txt = mode === 'name' ? res.samples[i] : String(i + 1);
        const tw = textW(txt, labelSize);
        let best = null;
        for (const k of cand) {
          const ax = px[i].x + k[0], ay = px[i].y + k[1];
          const x1 = k[2] === 'start' ? ax : k[2] === 'end' ? ax - tw : ax - tw / 2;
          const b = { x1: x1, x2: x1 + tw, y1: ay - labelSize * 0.82, y2: ay + labelSize * 0.28, ax: ax, ay: ay, anchor: k[2] };
          if (b.x1 < L + 1 || b.x2 > R - 1 || b.y1 < Tp + 1 || b.y2 > B - 1) continue;
          if (hit(b)) continue;
          best = b;
          break;
        }
        if (!best) {
          const k = cand[0];
          const ax = px[i].x + k[0], ay = px[i].y + k[1];
          best = { x1: ax, x2: ax + tw, y1: ay - labelSize * 0.82, y2: ay + labelSize * 0.28, ax: ax, ay: ay, anchor: 'start' };
        }
        placed.push(best);
        out.push(T(best.ax, best.ay, txt, {
          size: labelSize,
          fill: st.labelFixed ? (st.labelColor || '#26303f') : colorOf(g),
          anchor: best.anchor === 'middle' ? 'middle' : best.anchor,
          font: font,
        }));
      });
    }

    /* 图例 */
    if (st.legend !== false) {
      const ls = +st.legendSize || 8;
      const rows = res.levels.map((g) => ({ g: g, t: g }));
      const wMax = Math.max.apply(null, rows.map((r) => textW(r.t, ls)));
      const boxW = wMax + 26;
      const rowH = Math.max(12, ls + 4.5);
      const boxH = rows.length * rowH + 8;
      let bx = R - 8 - boxW, by = Tp + 8;
      if (st.legendPos === 'tl') { bx = L + 8; by = Tp + 8; }
      if (st.legendPos === 'bl') { bx = L + 8; by = B - 8 - boxH; }
      if (st.legendPos === 'br') { bx = R - 8 - boxW; by = B - 8 - boxH; }
      out.push('<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + boxW.toFixed(1)
        + '" height="' + boxH.toFixed(1) + '" fill="#ffffff" fill-opacity="0.94" stroke="'
        + esc(st.frameColor || '#333b47') + '" stroke-width="0.9"/>');
      rows.forEach((r, k) => {
        const cy = by + 4 + rowH * (k + 0.5);
        out.push(marker(bx + 9, cy, Math.max(1.9, ptR * 0.9), shapeOf(r.g), colorOf(r.g)));
        out.push(T(bx + 17, cy + ls * 0.36, r.t, { size: ls, fill: '#26303f', font: font }));
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  /* ---------------- 导出表 ---------------- */
  function csvCell(v) {
    const s = v == null ? '' : String(v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function csvOf(res) {
    const rows = [['样本', '分组', 'pls1', 'pls2']];
    res.samples.forEach((s, i) => {
      rows.push([s, res.groups[i], res.scores[i][0].toFixed(6),
        res.scores[i].length > 1 ? res.scores[i][1].toFixed(6) : '']);
    });
    rows.push([]);
    rows.push(['成分', '解释X方差(%)', '累计(%)']);
    res.explained.forEach((v, i) => {
      rows.push(['pls' + (i + 1), (v * 100).toFixed(2), (res.cumExplained[i] * 100).toFixed(2)]);
    });
    rows.push([]);
    rows.push(['R2Y(前' + res.ncomp + '成分)', (res.r2y * 100).toFixed(2) + '%']);
    if (res.perm && !res.perm.skipped) {
      rows.push(['置换检验 p（R2Y, B=' + res.perm.B + '）', res.perm.p.toFixed(4)]);
    } else {
      rows.push(['置换检验', res.perm && res.perm.skipped ? res.perm.skipped : '未做']);
    }
    rows.push(['预处理', res.prep]);
    rows.push(['样本数', res.n]);
    rows.push(['变量数（进入模型）', res.nVar]);
    return '\ufeff' + rows.map((r) => r.map(csvCell).join(',')).join('\n');
  }
  function vipCsv(res) {
    const rows = [['OTU', 'VIP', 'pls1权重', 'pls2权重']];
    const idx = res.vip.map((v, i) => i).sort((a, b) => res.vip[b] - res.vip[a]);
    idx.forEach((i) => {
      const w = res.weights ? res.weights[i] : [];
      rows.push([res.vipIds[i], res.vip[i].toFixed(4),
        w[0] != null ? w[0].toFixed(5) : '', w[1] != null ? w[1].toFixed(5) : '']);
    });
    return '\ufeff' + rows.map((r) => r.map(csvCell).join(',')).join('\n');
  }

  root.MBD = {
    PALETTE: PALETTE, SHAPES: SHAPES, PREPS: PREPS,
    parseAbundance: parseAbundance, parseGroups: parseGroups,
    compute: compute, fig: fig, csvOf: csvOf, vipCsv: vipCsv,
  };
})(typeof window !== 'undefined' ? window : this);
