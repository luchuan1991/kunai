/* K-means 聚类内核
 *
 * 这张卡要回答两件事：分几类合适（肘部图），以及分出来的类长什么样（散点图 + 椭圆）。
 * 全部在浏览器里算，数据不出本地。
 *
 * 几个刻意的选择：
 *  1) k-means++ 初始化 + 多次重启（nstart）。R 的 kmeans() 默认 nstart=1，
 *     R 的教程里几乎都会写 nstart=25——因为单次随机初始化的结果能差出 30% 的 WSS。
 *     本实现默认 10 次重启，取 WSS 最小的那一组，结果可复现（固定种子）。
 *  2) 标准化用样本标准差（除以 n−1），与 R 的 scale() 一致，方便与原始结果对数。
 *  3) 散点图的二维空间 = 聚类实际使用的空间：p>2 时在同一个矩阵上做 PCA，
 *     p=2 时直接就是这两列。这样椭圆、质心、点的远近与聚类结果自洽。
 *  4) 置信椭圆用 χ² 分位（"norm" 口径，与 car::ellipse / fviz_cluster 的
 *     ellipse.type="norm" 一致），不是凸包也不是 ±1SD 十字。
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
  /* 首列样本 ID，其余列指标。整列都不是数字的列（比如混进来的分组列）直接跳过并记账，
   * 而不是让整张表报错——用户从 Excel 复制粘贴时这种列很常见。 */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头 + 2 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (body.length < 3) throw new Error('有效数据不足 3 行');

    const p0 = head.length - 1;
    if (p0 < 2) throw new Error('除样本 ID 列外至少要 2 列指标，否则没有聚类的意义');

    const names = [];
    const keepJ = [];
    const skipped = [];
    for (let j = 1; j < head.length; j++) {
      let ok = 0, tot = 0;
      for (const r of body) {
        tot++;
        if (isFinite(toNum(r[j]))) ok++;
      }
      if (tot && ok / tot >= 0.8) {
        names.push(head[j] || ('V' + j));
        keepJ.push(j);
      } else {
        skipped.push(head[j] || ('V' + j));
      }
    }
    if (names.length < 2) {
      throw new Error('数值列只有 ' + names.length + ' 个，至少需要 2 个（' +
        (skipped.length ? '这几列不是数字：' + skipped.join('、') : '检查一下数据格式') + '）');
    }

    const ids = [];
    const X = [];
    let dropped = 0;
    for (const r of body) {
      const row = new Float64Array(names.length);
      let bad = false;
      for (let j = 0; j < names.length; j++) {
        const v = toNum(r[keepJ[j]]);
        if (!isFinite(v)) { bad = true; break; }
        row[j] = v;
      }
      if (bad) { dropped++; continue; }
      const id = String(r[0] == null ? '' : r[0]).trim();
      ids.push(id || ('S' + (ids.length + 1)));
      X.push(row);
    }
    if (ids.length < 3) throw new Error('剔除缺失后只剩 ' + ids.length + ' 行，做不了聚类');

    return { ids, names, n: ids.length, p: names.length, X, dropped, skipped, idName: head[0] || 'ID' };
  }

  /* ============================ 标准化 ============================ */
  /* 除以 n−1 的样本标准差，与 R 的 scale() 一致；常数列 sd=0，置零并记账。
   * 量纲差异大的指标（Murder 0–20 与 Assault 40–400）不标准化时，
   * 距离几乎完全由大数量级那一列决定，聚类等于只看那一列。 */
  function standardize(data) {
    const { n, p, X } = data;
    const mu = new Float64Array(p), sd = new Float64Array(p);
    for (let j = 0; j < p; j++) {
      let s = 0;
      for (let i = 0; i < n; i++) s += X[i][j];
      const m = s / n;
      let q = 0;
      for (let i = 0; i < n; i++) { const d = X[i][j] - m; q += d * d; }
      mu[j] = m;
      sd[j] = n > 1 ? Math.sqrt(q / (n - 1)) : 0;
    }
    const flat = new Float64Array(n * p);
    const constCols = [];
    for (let j = 0; j < p; j++) {
      if (!(sd[j] > 1e-12)) constCols.push(data.names[j]);
      for (let i = 0; i < n; i++) {
        flat[i * p + j] = sd[j] > 1e-12 ? (X[i][j] - mu[j]) / sd[j] : 0;
      }
    }
    return { flat, n, p, mu, sd, constCols };
  }

  /* ============================ 距离与 k-means ============================ */
  function d2(flat, p, a, c) {
    let s = 0;
    for (let j = 0; j < p; j++) { const d = flat[a * p + j] - c[j]; s += d * d; }
    return s;
  }

  /* k-means++：第一个中心随机，之后每个中心以「到最近已有中心的距离平方」为权重抽。
   * 比纯随机初始化稳得多，配合 nstart 基本能稳定拿到全局最优附近的解。 */
  function kppInit(flat, n, p, k, rnd) {
    const centers = [];
    const first = Math.floor(rnd() * n);
    centers.push(Float64Array.from(flat.subarray(first * p, first * p + p)));
    const best = new Float64Array(n).fill(Infinity);
    for (let c = 1; c < k; c++) {
      let sum = 0;
      for (let i = 0; i < n; i++) {
        const dd = d2(flat, p, i, centers[c - 1]);
        if (dd < best[i]) best[i] = dd;
        sum += best[i];
      }
      let pick = -1;
      if (sum > 0) {
        let r = rnd() * sum;
        for (let i = 0; i < n; i++) { r -= best[i]; if (r <= 0) { pick = i; break; } }
      }
      if (pick < 0) pick = Math.floor(rnd() * n);
      centers.push(Float64Array.from(flat.subarray(pick * p, pick * p + p)));
    }
    return centers;
  }

  /* 单次 Lloyd 迭代。空簇处理：把离自己中心最远的点迁过去当新中心，
   * 否则空簇会一直空着、k 实际变小，肘部图的点就对不上 k 了。 */
  function lloyd(flat, n, p, k, centers, maxIter) {
    const asg = new Int16Array(n).fill(-1);
    const sum = [];
    const cnt = [];
    for (let c = 0; c < k; c++) { sum.push(new Float64Array(p)); cnt.push(0); }
    let changed = 0, iter = 0;
    for (iter = 0; iter < maxIter; iter++) {
      changed = 0;
      for (let c = 0; c < k; c++) { sum[c].fill(0); cnt[c] = 0; }
      for (let i = 0; i < n; i++) {
        let bi = 0, bd = Infinity;
        for (let c = 0; c < k; c++) {
          const dd = d2(flat, p, i, centers[c]);
          if (dd < bd) { bd = dd; bi = c; }
        }
        if (asg[i] !== bi) { asg[i] = bi; changed++; }
        cnt[bi]++;
        const s = sum[bi];
        for (let j = 0; j < p; j++) s[j] += flat[i * p + j];
      }
      for (let c = 0; c < k; c++) {
        if (!cnt[c]) continue;
        for (let j = 0; j < p; j++) centers[c][j] = sum[c][j] / cnt[c];
      }
      if (!changed) break;
    }
    // 清空簇：从最远的点重新播种
    for (let c = 0; c < k; c++) {
      if (cnt[c]) continue;
      let far = -1, fd = -1;
      for (let i = 0; i < n; i++) {
        const dd = d2(flat, p, i, centers[asg[i]]);
        if (dd > fd) { fd = dd; far = i; }
      }
      if (far >= 0) {
        centers[c] = Float64Array.from(flat.subarray(far * p, far * p + p));
        asg[far] = c;
      }
    }
    let wss = 0;
    for (let i = 0; i < n; i++) wss += d2(flat, p, i, centers[asg[i]]);
    return { asg, centers, wss, iter };
  }

  function kmeans(flat, n, p, k, seed, nstart) {
    if (k < 1) throw new Error('聚类数量要 ≥ 1');
    if (k > n - 1) throw new Error('聚类数量 ' + k + ' 超过了样本数 ' + n + '，无法分成这么多簇');
    const rnd = mulberry32(seed || 1);
    let best = null;
    const starts = k === 1 ? 1 : Math.max(1, nstart || 10);
    for (let s = 0; s < starts; s++) {
      const dir = kppInit(flat, n, p, k, rnd);
      const r = lloyd(flat, n, p, k, dir, 100);
      if (!best || r.wss < best.wss - 1e-9) best = r;
    }
    /* 按簇大小重排编号（大簇 = 1），颜色与图例才可复现；
     * k-means 本身的编号是随机的，同一份数据两次跑可能互换，读者会以为结果变了。 */
    const cnt = new Array(k).fill(0);
    for (let i = 0; i < n; i++) cnt[best.asg[i]]++;
    const order = Array.from({ length: k }, (_, c) => c).sort((a, b) => cnt[b] - cnt[a] || a - b);
    const map = new Array(k);
    order.forEach((old, idx) => { map[old] = idx; });
    const asg = new Int16Array(n);
    for (let i = 0; i < n; i++) asg[i] = map[best.asg[i]];
    const centers = new Array(k);
    const sizes = new Array(k).fill(0);
    order.forEach((old, idx) => { centers[idx] = best.centers[old]; });
    for (let i = 0; i < n; i++) sizes[asg[i]]++;
    return { asg, centers, sizes, wss: best.wss, iter: best.iter, k };
  }

  /* ============================ 肘部 ============================ */
  /* k=1..maxK 的簇内平方和。k=1 时 WSS = 总平方和，是第一段下降最猛的点。 */
  function elbow(flat, n, p, maxK, seed, nstart) {
    const out = [];
    const kmax = Math.max(1, Math.min(maxK, n - 1, 20));
    for (let k = 1; k <= kmax; k++) {
      const r = kmeans(flat, n, p, k, (seed || 1) + k * 977, nstart);
      out.push({ k, wss: r.wss });
    }
    const total = out.length ? out[0].wss : 0;
    out.forEach((o) => { o.r2 = total > 0 ? 1 - o.wss / total : 0; });
    /* 相邻两段下降幅度：肘部就是“再增加 k 得到的回报骤减”的那个点。
     * 用相对下降比（WSS_{k-1}−WSS_k)/WSS_{k-1}，直接从图上看拐点。 */
    out.forEach((o, i) => {
      o.drop = i > 0 && out[i - 1].wss > 0 ? (out[i - 1].wss - o.wss) / out[i - 1].wss : 0;
    });
    const suggest = suggestK(out);
    return { points: out, maxK: kmax, suggest };
  }

  /* 不用人眼看拐点：kneedle 法。把 k 与 WSS 各自归一化到 [0,1]，
   * 连首尾两点作一条直线，离这条线最远的点就是肘部。
   *
   * 为什么不用"相邻两段相对下降最大"：k=1→2 那一段永远是最大的（WSS 从总平方和
   * 直接砍半），会稳定地把答案指到 k=2，与图上肉眼看到的手肘对不上。
   * 相对下降仍算在 points 里，供表格引用，但不作为建议值。 */
  function suggestK(pts) {
    if (pts.length < 3) return pts.length ? pts[pts.length - 1].k : 1;
    const xs = pts.map((o) => o.k), ys = pts.map((o) => o.wss);
    const x0 = xs[0], x1 = xs[xs.length - 1];
    const y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    const sx = (v) => (x1 > x0 ? (v - x0) / (x1 - x0) : 0);
    const sy = (v) => (y1 > y0 ? (v - y0) / (y1 - y0) : 0);
    let bi = 0, bv = -Infinity;
    for (let i = 0; i < pts.length; i++) {
      /* 直线从 (0,1) 到 (1,0)，曲线在其下方；取垂直距离最大者 */
      const d = (1 - sx(xs[i])) - sy(ys[i]);
      if (d > bv) { bv = d; bi = i; }
    }
    return pts[Math.max(1, bi)].k;
  }

  /* ============================ 轮廓系数 ============================ */
  /* s(i) = (b−a)/max(a,b)，a = 到本簇其他点的平均距离，b = 到最近别的簇的平均距离。
   * 只看 WSS 会一直偏好大 k（k=n 时 WSS=0），轮廓系数能拦住这种退化。 */
  function silhouette(flat, n, p, asg, k) {
    if (k < 2) return { mean: 0, per: new Float64Array(n).fill(0), byCluster: [] };
    const per = new Float64Array(n);
    const cnt = new Array(k).fill(0);
    for (let i = 0; i < n; i++) cnt[asg[i]]++;
    for (let i = 0; i < n; i++) {
      const acc = new Float64Array(k);
      const ib = i * p;
      for (let j = 0; j < n; j++) {
        if (i === j) continue;
        const jb = j * p;
        let q = 0;
        for (let a = 0; a < p; a++) { const d = flat[ib + a] - flat[jb + a]; q += d * d; }
        acc[asg[j]] += Math.sqrt(q);
      }
      const own = asg[i];
      const a = cnt[own] > 1 ? acc[own] / (cnt[own] - 1) : 0;
      let b = Infinity;
      for (let c = 0; c < k; c++) {
        if (c === own || !cnt[c]) continue;
        const v = acc[c] / cnt[c];
        if (v < b) b = v;
      }
      per[i] = (cnt[own] > 1 && isFinite(b) && Math.max(a, b) > 0) ? (b - a) / Math.max(a, b) : 0;
    }
    let s = 0;
    for (let i = 0; i < n; i++) s += per[i];
    const byCluster = [];
    for (let c = 0; c < k; c++) {
      let t = 0, m = 0;
      for (let i = 0; i < n; i++) if (asg[i] === c) { t += per[i]; m++; }
      byCluster.push(m ? t / m : 0);
    }
    return { mean: s / n, per, byCluster };
  }

  /* ============================ PCA ============================ */
  /* Jacobi 旋转求对称矩阵特征分解。p 一般 ≤ 几十，这个精度足够且没有依赖。 */
  function jacobi(Ain, p) {
    const A = [];
    for (let i = 0; i < p; i++) A.push(Float64Array.from(Ain[i]));
    const V = [];
    for (let i = 0; i < p; i++) {
      const r = new Float64Array(p);
      r[i] = 1;
      V.push(r);
    }
    for (let sweep = 0; sweep < 60; sweep++) {
      let off = 0;
      for (let i = 0; i < p; i++) for (let j = i + 1; j < p; j++) off += A[i][j] * A[i][j];
      if (off < 1e-20) break;
      for (let i = 0; i < p; i++) {
        for (let j = i + 1; j < p; j++) {
          if (Math.abs(A[i][j]) < 1e-18) continue;
          const theta = (A[j][j] - A[i][i]) / (2 * A[i][j]);
          const t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
          const c = 1 / Math.sqrt(t * t + 1), s = t * c;
          for (let m = 0; m < p; m++) {
            const aim = A[m][i], ajm = A[m][j];
            A[m][i] = c * aim - s * ajm;
            A[m][j] = s * aim + c * ajm;
          }
          for (let m = 0; m < p; m++) {
            const ami = A[i][m], amj = A[j][m];
            A[i][m] = c * ami - s * amj;
            A[j][m] = s * ami + c * amj;
          }
          for (let m = 0; m < p; m++) {
            const vmi = V[m][i], vmj = V[m][j];
            V[m][i] = c * vmi - s * vmj;
            V[m][j] = s * vmi + c * vmj;
          }
        }
      }
    }
    const ev = [];
    for (let i = 0; i < p; i++) ev.push({ val: A[i][i], idx: i });
    ev.sort((a, b) => b.val - a.val);
    return { values: ev.map((e) => e.val), vectors: ev.map((e) => V.map((row) => row[e.idx])) };
  }

  /* 前 2 个主成分的得分。符号不定：让每个主成分绝对值最大的载荷为正，
   * 这样同一次数据反复算出来方向不会翻（否则整张散点图可能左右镜像）。 */
  function pca(flat, n, p) {
    const mu = new Float64Array(p);
    for (let j = 0; j < p; j++) {
      let s = 0;
      for (let i = 0; i < n; i++) s += flat[i * p + j];
      mu[j] = s / n;
    }
    const C = [];
    for (let a = 0; a < p; a++) C.push(new Float64Array(p));
    for (let i = 0; i < n; i++) {
      for (let a = 0; a < p; a++) {
        const da = flat[i * p + a] - mu[a];
        for (let b = a; b < p; b++) C[a][b] += da * (flat[i * p + b] - mu[b]);
      }
    }
    for (let a = 0; a < p; a++) {
      for (let b = a; b < p; b++) { C[a][b] /= (n - 1); C[b][a] = C[a][b]; }
    }
    const eig = jacobi(C, p);
    const total = eig.values.reduce((s, v) => s + Math.max(0, v), 0);
    const comps = [];
    for (let c = 0; c < Math.min(2, p); c++) {
      const v = Float64Array.from(eig.vectors[c]);
      let imax = 0;
      for (let j = 1; j < p; j++) if (Math.abs(v[j]) > Math.abs(v[imax])) imax = j;
      if (v[imax] < 0) for (let j = 0; j < p; j++) v[j] = -v[j];
      comps.push({ v, ratio: total > 0 ? Math.max(0, eig.values[c]) / total : 0 });
    }
    const xs = new Float64Array(n), ys = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      let a = 0, b = 0;
      for (let j = 0; j < p; j++) {
        const x = flat[i * p + j];
        a += x * comps[0].v[j];
        if (comps[1]) b += x * comps[1].v[j];
      }
      xs[i] = a;
      ys[i] = b;
    }
    return { xs, ys, ratios: comps.map((c) => c.ratio), loadings: comps.map((c) => c.v) };
  }

  /* ============================ 置信椭圆 ============================ */
  /* χ² 分位：df=2 时精确解是 −2ln(1−p)；一般 df 用 Wilson–Hilferty 近似。 */
  function normQuantile(p) {
    /* Acklam 有理逼近，误差 < 1.15e-9 */
    const a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
      1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
    const b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
      6.680131188771972e+01, -1.328068155288572e+01];
    const c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
      -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
    const d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
      3.754408661907416e+00];
    const pl = 0.02425;
    let q, r;
    if (p < pl) {
      q = Math.sqrt(-2 * Math.log(p));
      return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    if (p > 1 - pl) {
      q = Math.sqrt(-2 * Math.log(1 - p));
      return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    q = p - 0.5; r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
      / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }

  function chi2Quantile(df, prob) {
    const q = Math.max(1e-9, Math.min(1 - 1e-12, prob));
    if (df === 2) return -2 * Math.log(1 - q);
    const z = normQuantile(q);
    const t = 2 / (9 * df);
    const v = 1 - t + z * Math.sqrt(t);
    return df * v * v * v;
  }

  /* 一群二维点的置信椭圆：中心 = 均值，轴 = 协方差特征向量的方向，
   * 半轴长 = √(λ·χ²_{2,level})。level=0.95 时等价于“95% 的点落在里面”。 */
  function ellipse(pts, level) {
    const m = pts.length;
    if (m < 3) return null;
    let cx = 0, cy = 0;
    for (const p of pts) { cx += p[0]; cy += p[1]; }
    cx /= m; cy /= m;
    let sxx = 0, syy = 0, sxy = 0;
    for (const p of pts) {
      const dx = p[0] - cx, dy = p[1] - cy;
      sxx += dx * dx; syy += dy * dy; sxy += dx * dy;
    }
    sxx /= (m - 1); syy /= (m - 1); sxy /= (m - 1);
    const tr = sxx + syy;
    const det = sxx * syy - sxy * sxy;
    const disc = Math.max(0, tr * tr / 4 - det);
    const l1 = tr / 2 + Math.sqrt(disc);
    const l2 = Math.max(1e-12, tr / 2 - Math.sqrt(disc));
    let vx = 1, vy = 0;
    if (Math.abs(sxy) > 1e-12) { vx = l1 - syy; vy = sxy; }
    else if (sxx >= syy) { vx = 1; vy = 0; } else { vx = 0; vy = 1; }
    const nv = Math.hypot(vx, vy) || 1;
    vx /= nv; vy /= nv;
    const q = chi2Quantile(2, level);
    return {
      cx, cy, ang: Math.atan2(vy, vx),
      rx: Math.sqrt(Math.max(1e-12, l1) * q),
      ry: Math.sqrt(Math.max(1e-12, l2) * q),
      n: m,
    };
  }

  /* ============================ 一次跑完 ============================ */
  function run(data, opt) {
    const o = opt || {};
    const standardizeOn = o.standardize !== false;
    const seed = +o.seed || 20261124;
    const nstart = Math.max(1, Math.min(50, +o.nstart || 10));
    const maxK = Math.max(2, Math.min(20, +o.maxK || 10, data.n - 1));
    let k = Math.max(2, Math.round(+o.k || 4));
    let clamped = '';
    if (k > maxK) { clamped = '聚类数量 ' + k + ' 超过最大聚类数量 ' + maxK + '，已按 ' + maxK + ' 计算'; k = maxK; }
    if (k > data.n - 1) { k = data.n - 1; clamped = '聚类数量超过样本数，已降到 ' + k; }

    const space = standardizeOn ? standardize(data) : {
      flat: (() => {
        const f = new Float64Array(data.n * data.p);
        for (let i = 0; i < data.n; i++) for (let j = 0; j < data.p; j++) f[i * data.p + j] = data.X[i][j];
        return f;
      })(),
      n: data.n, p: data.p, mu: new Float64Array(data.p), sd: new Float64Array(data.p),
      constCols: [],
    };
    const flat = space.flat, n = data.n, p = data.p;

    const elb = elbow(flat, n, p, maxK, seed, nstart);
    const km = kmeans(flat, n, p, k, seed, nstart);
    const sil = silhouette(flat, n, p, km.asg, k);
    /* 二维投影：p=2 直接用这两列；否则 PCA 前两轴 */
    let xs, ys, axisX, axisY, ratios = null, loadings = null, projKind;
    if (p === 2) {
      xs = new Float64Array(n); ys = new Float64Array(n);
      for (let i = 0; i < n; i++) { xs[i] = flat[i * p]; ys[i] = flat[i * p + 1]; }
      axisX = data.names[0] + (standardizeOn ? '（标准化）' : '');
      axisY = data.names[1] + (standardizeOn ? '（标准化）' : '');
      projKind = 'raw';
    } else {
      const pc = pca(flat, n, p);
      xs = pc.xs; ys = pc.ys; ratios = pc.ratios; loadings = pc.loadings;
      axisX = 'PC1（' + (pc.ratios[0] * 100).toFixed(1) + '%）';
      axisY = 'PC2（' + ((pc.ratios[1] || 0) * 100).toFixed(1) + '%）';
      projKind = 'pca';
    }

    const clusters = [];
    for (let c = 0; c < k; c++) {
      const idx = [];
      for (let i = 0; i < n; i++) if (km.asg[i] === c) idx.push(i);
      const pts = idx.map((i) => [xs[i], ys[i]]);
      clusters.push({
        id: c + 1, idx, n: idx.length,
        cx2: idx.length ? idx.reduce((s, i) => s + xs[i], 0) / idx.length : 0,
        cy2: idx.length ? idx.reduce((s, i) => s + ys[i], 0) / idx.length : 0,
        ellipse: ellipse(pts, Math.max(0.5, Math.min(0.999, +o.level || 0.95))),
        sil: sil.byCluster[c],
        center: km.centers[c],
      });
    }
    if (clusters.some((c) => !c.n)) {
      throw new Error('有簇被清空了（数据里有重复点或 k 太大），把聚类数量调小一点再试');
    }

    return {
      n, p, k, clamped, standardize: standardizeOn, seed, nstart,
      names: data.names, ids: data.ids,
      elbow: elb, wss: km.wss, totalSS: elb.points[0] ? elb.points[0].wss : km.wss,
      r2: elb.points[0] && elb.points[0].wss > 0 ? 1 - km.wss / elb.points[0].wss : 0,
      silhouette: sil.mean,
      projKind, xs, ys, axisX, axisY, ratios, loadings,
      clusters, asg: km.asg, iter: km.iter,
      constCols: space.constCols,
      level: Math.max(0.5, Math.min(0.999, +o.level || 0.95)),
    };
  }

  /* ============================ 导出 ============================ */
  function csvOf(res) {
    const head = ['sample', res.projKind === 'pca' ? 'PC1' : res.names[0],
      res.projKind === 'pca' ? 'PC2' : res.names[1], 'cluster'];
    const lines = [head.join(',')];
    for (let i = 0; i < res.n; i++) {
      lines.push([res.ids[i], res.xs[i].toFixed(6), res.ys[i].toFixed(6), res.asg[i] + 1].join(','));
    }
    return lines.join('\n');
  }

  /* 肘部数据另存一份，方便在正文里引用具体 WSS 值 */
  function elbowCsv(res) {
    const lines = ['k,wss,r2,drop_ratio'];
    res.elbow.points.forEach((o) => {
      lines.push([o.k, o.wss.toFixed(6), o.r2.toFixed(6), o.drop.toFixed(6)].join(','));
    });
    return lines.join('\n');
  }

  root.KMEANS = {
    parse, standardize, kmeans, elbow, silhouette, pca, ellipse, chi2Quantile, run,
    csvOf, elbowCsv, mulberry32, toNum,
  };
}(typeof window !== 'undefined' ? window : globalThis));
