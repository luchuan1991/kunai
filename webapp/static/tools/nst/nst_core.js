/* 标准化随机率（NST / MST）内核
 *
 * 口径（页面「说明」原样复述）
 * --------------------------
 * β 相似度用 Ružička 相似（= 1 − Bray-Curtis）:
 *   C_ij = Σ_k min(p_ik, p_jk) / Σ_k max(p_ik, p_jk)
 * 零模型（对应 NST 包的 "PF"）：
 *   · 每个样本保留其观测到的丰富度 r_i（含多少个 OTU）
 *   · 按每个 OTU 的观测出现频次（出现该 OTU 的样本数）为权重，无放回抽 r_i 个 OTU 作为存在
 *   · 存在 OTU 的丰度按「区域丰度」（该 OTU 在全部样本中的总量）比例做多项式抽样，
 *     样本总 reads 与观测一致（与 NST::ab.assign 的 region 法一致）
 * 对每个组，用组内全部样本对计算（Ning et al. 2019 PNAS；NST 包 cNST 的实现）：
 *   D_ij 观测相异度，Ē_ij 零模型均值，D_k 第 k 次零模型
 *   GD = Ē/D，EC = (Dmax−Ē)/(Dmax−D)；两者取 EC≤1 时用 EC，否则用 GD，记为 ST_ij
 *   ST_min_ij = E_ij（obs≤Ē 时）或 1−E_ij（obs>Ē 时）
 *   ST_i = 组内 ST_ij 均值；ST_min = 组内 ST_min_ij 均值；ST_max = 各次零模型组内均值的最大者
 *   NST_i = (ST_i − ST_min)/(ST_max − ST_min)
 *   MST_ij = (E/C)·(Ds/Gs)，>1 时改用 (C/E)·(Gs/Ds)；MST_i = 组内均值
 * 箱线图画的是组内「样本对」的分布（与平台原图一致），不是组的单值。
 */
(function (root) {
  'use strict';

  const COLORS = ['#5bc8cd', '#e3c377', '#f2957f', '#9d8ec9', '#8cc97f', '#d79ac8', '#7f9ec9'];

  /* ---------------- 基础小工具 ---------------- */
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
  function mean(a) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return a.length ? s / a.length : NaN; }

  /* ---------------- 分布 ---------------- */
  function erf(x) {
    const s = x < 0 ? -1 : 1;
    x = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * x);
    const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
    return s * y;
  }
  function normSf(z) { return 0.5 * (1 - erf(z / Math.SQRT2)); }
  function lgamma(x) {
    const g = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, tmp = x + 5.5;
    tmp -= (x + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += g[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / x);
  }
  function gammaincLower(a, x) {
    if (x <= 0) return 0;
    if (x < a + 1) {
      let ap = a, sum = 1 / a, del = sum;
      for (let n = 0; n < 300; n++) {
        ap += 1; del *= x / ap; sum += del;
        if (Math.abs(del) < Math.abs(sum) * 1e-14) break;
      }
      return sum * Math.exp(-x + a * Math.log(x) - lgamma(a));
    }
    /* 连分式求 Q(a,x) 再用 1−Q */
    const TINY = 1e-300;
    let b = x + 1 - a, c = 1 / TINY, d = 1 / b, h = d;
    for (let i = 1; i <= 300; i++) {
      const an = -i * (i - a);
      b += 2;
      d = an * d + b; if (Math.abs(d) < TINY) d = TINY;
      c = b + an / c; if (Math.abs(c) < TINY) c = TINY;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < 1e-14) break;
    }
    const q = Math.exp(-x + a * Math.log(x) - lgamma(a)) * h;
    return 1 - q;
  }
  function chi2sf(x, df) {
    if (!(x > 0)) return 1;
    return 1 - gammaincLower(df / 2, x / 2);
  }
  /* 泊松 / 二项近似抽样 */
  function poisson(lambda, rnd) {
    if (!(lambda > 0)) return 0;
    if (lambda < 30) {
      const L = Math.exp(-lambda);
      let k = 0, p = 1;
      do { k++; p *= rnd(); } while (p > L && k < 200);
      return k - 1;
    }
    const z = Math.sqrt(lambda);
    const v = Math.round(lambda + z * gauss(rnd));
    return Math.max(0, v);
  }
  function binom(n, p, rnd) {
    if (n <= 0 || !(p > 0)) return 0;
    if (p >= 1) return n;
    const mu = n * p;
    if (mu < 30 && n * (1 - p) > 30) return Math.min(n, poisson(mu, rnd));
    const sd = Math.sqrt(n * p * (1 - p));
    if (sd < 1e-9) return Math.round(mu);
    return Math.max(0, Math.min(n, Math.round(mu + sd * gauss(rnd))));
  }
  let gaussSpare = null;
  function gauss(rnd) {
    if (gaussSpare != null) { const v = gaussSpare; gaussSpare = null; return v; }
    let u = 0, v = 0;
    while (u === 0) u = rnd();
    while (v === 0) v = rnd();
    const r = Math.sqrt(-2 * Math.log(u));
    gaussSpare = r * Math.sin(2 * Math.PI * v);
    return r * Math.cos(2 * Math.PI * v);
  }

  /* ---------------- 解析 ---------------- */
  function parseAbundance(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) throw new Error('丰度表是空的');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const samples = head.slice(1).filter((s) => s !== '');
    if (samples.length < 3) throw new Error('至少要有 3 个样本列（首行是样本名、首列是 OTU 名）');
    const dup = samples.filter((s, i) => samples.indexOf(s) !== i);
    if (dup.length) throw new Error('样本名重复：' + dup.slice(0, 5).join('、'));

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

    const ids = [], mat = [];
    for (let r = 1; r < t.length; r++) {
      const row = t[r];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) continue;
      const line = [];
      for (const j of cols) {
        const v = parseFloat(String(row[j + 1] == null ? '' : row[j + 1]).trim());
        if (!isFinite(v)) { line.push(0); continue; }
        if (v < 0) throw new Error('「' + name + '」在第 ' + (r + 1) + ' 行是负数（' + v + '）');
        line.push(v);
      }
      ids.push(name); mat.push(line);
    }
    if (!ids.length) throw new Error('丰度表只有表头，没有 OTU 行');
    if (ids.length < 3) throw new Error('只有 ' + ids.length + ' 个 OTU，做不了 β 多样性零模型');
    return { ids: ids, samples: cols.map((j) => samples[j]), mat: mat, dropped: dropped };
  }

  function parseGroups(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) return { map: {}, list: [], empty: true };
    const head = t[0].map((c) => String(c == null ? '' : c).trim().toLowerCase());
    let body = t, ig = -1, ic = -1;
    const isName = (h) => /^(id|sample|sampleid|sample_id|样本|样本名|名称|name)$/.test(h);
    const isGrp = (h) => /^(group|groups|分组|组别|groupid|class|类别|treatment|处理)$/.test(h);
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

  /* ---------------- 计算 ---------------- */
  function compute(table, grp, opt) {
    opt = opt || {};
    const rnd = mulberry32(opt.seed == null ? 20261124 : opt.seed);
    /* 样本交集 */
    const samples = table.samples.filter((s) => grp.map[s] != null);
    const missing = table.samples.filter((s) => grp.map[s] == null);
    if (samples.length < 4) {
      throw new Error('丰度表与分组表只对上了 ' + samples.length + ' 个样本（至少 4 个）。'
        + '表头样本名要和分组表第一列完全一致');
    }
    const colIdx = samples.map((s) => table.samples.indexOf(s));
    const nS = samples.length, nF = table.ids.length;

    /* 原始计数（Bray-Curtis 按 vegan::vegdist 的口径直接在计数上算，不做 closure） */
    const S = [];
    const sampTot = new Float64Array(nS);
    for (let i = 0; i < nS; i++) {
      let tot = 0;
      for (let k = 0; k < nF; k++) tot += table.mat[k][colIdx[i]];
      if (!(tot > 0)) throw new Error('样本「' + samples[i] + '」总丰度为 0');
      sampTot[i] = tot;
      const row = new Float64Array(nF);
      for (let k = 0; k < nF; k++) row[k] = table.mat[k][colIdx[i]];
      S.push(row);
    }
    const region = new Float64Array(nF);
    const occ = new Float64Array(nF);
    const rich = new Int32Array(nS);
    for (let k = 0; k < nF; k++) {
      let r = 0, o = 0;
      for (let i = 0; i < nS; i++) {
        r += table.mat[k][colIdx[i]];
        if (table.mat[k][colIdx[i]] > 0) o++;
      }
      region[k] = r; occ[k] = o;
    }
    for (let i = 0; i < nS; i++) {
      let c = 0;
      for (let k = 0; k < nF; k++) c += S[i][k] > 0 ? 1 : 0;
      rich[i] = c;
    }

    /* 组与组内样本对 */
    /* 分组顺序按分组表里首次出现的先后（与原图一致），不在表里的补在最后 */
    const levels = [];
    (grp.list || []).forEach((g) => {
      if (levels.indexOf(g) < 0 && samples.some((s) => grp.map[s] === g)) levels.push(g);
    });
    samples.forEach((s) => { const g = grp.map[s]; if (levels.indexOf(g) < 0) levels.push(g); });
    /* 组名按自然序排（Control → Treat → Treat1），避免“先出现的组”把对照组放右边 */
    levels.sort((a, b) => String(a).localeCompare(String(b), 'zh', { numeric: true }));
    if (levels.length < 2) throw new Error('只读到 1 个分组（' + levels[0] + '），箱线图至少要 2 组');
    const byGroup = {};
    levels.forEach((g) => { byGroup[g] = []; });
    samples.forEach((s, i) => byGroup[grp.map[s]].push(i));

    const pairs = [];
    levels.forEach((g) => {
      const idx = byGroup[g];
      if (idx.length < 3) throw new Error('分组「' + g + '」只有 ' + idx.length + ' 个样本，至少要 3 个才能算组内 β 多样性');
      for (let a = 0; a < idx.length; a++) {
        for (let b = a + 1; b < idx.length; b++) pairs.push({ g: g, i: idx[a], j: idx[b] });
      }
    });

    /* Bray-Curtis（= 1 − Ružička 相似） */
    const bray = (A, i, j) => {
      const ai = A[i], aj = A[j];
      let num = 0, den = 0;
      for (let k = 0; k < nF; k++) {
        const x = ai[k], y = aj[k];
        const d = x - y;
        num += d < 0 ? -d : d;
        den += x + y;
      }
      return den > 0 ? num / den : 0;
    };
    const obs = pairs.map((p) => bray(S, p.i, p.j));

    /* 零模型次数：按「零模型 × 样本 × OTU」估算，超过预算就降 */
    let R = Math.round(opt.R == null ? 1000 : opt.R);
    R = Math.max(50, Math.min(3000, R));
    const costPerNull = nS * (nF * 2 + 40) + pairs.length * nF;
    const budget = 2.2e8;
    const rCap = Math.floor(budget / Math.max(1, costPerNull));
    const Ruse = Math.max(50, Math.min(R, rCap));
    const reduced = Ruse < R;

    const nulls = [];
    for (let p = 0; p < pairs.length; p++) nulls.push(new Float64Array(Ruse));

    const occProb = new Float64Array(nF);
    let occSum = 0;
    for (let k = 0; k < nF; k++) occSum += occ[k];
    for (let k = 0; k < nF; k++) occProb[k] = occ[k] / occSum;

    const keys = new Float64Array(nF);
    const order = new Int32Array(nF);
    const N = [];
    for (let i = 0; i < nS; i++) N.push(new Float64Array(nF));

    for (let r = 0; r < Ruse; r++) {
      /* 1) 存在/缺失：按出现频次无放回抽 rich[i] 个 OTU（指数竞赛法） */
      for (let i = 0; i < nS; i++) {
        N[i].fill(0);
        const ri = rich[i];
        if (ri >= nF) {
          for (let k = 0; k < nF; k++) { keys[k] = 0; order[k] = k; }
        } else {
          for (let k = 0; k < nF; k++) {
            let u = rnd();
            if (u < 1e-12) u = 1e-12;
            keys[k] = (occProb[k] > 0 ? -Math.log(u) / occProb[k] : Infinity);
            order[k] = k;
          }
          /* 取键值最小的 ri 个（quickselect） */
          selectSmallest(keys, order, ri);
        }
        /* 2) 丰度分配：区域丰度比例为概率的多项抽样，样本总量保持不变 */
        let psum = 0;
        for (let t = 0; t < ri; t++) psum += region[order[t]];
        let extra = Math.round(sampTot[i] - ri);
        if (extra < 0) extra = 0;
        let rem = extra, remP = 1;
        for (let t = 0; t < ri; t++) {
          const k = order[t];
          const pk = psum > 0 ? region[k] / psum : 0;
          let draw = 0;
          if (t === ri - 1) draw = rem;
          else if (rem > 0 && pk > 0) {
            draw = binom(rem, Math.min(1, pk / Math.max(1e-12, remP)), rnd);
            if (draw > rem) draw = rem;
          }
          N[i][k] = draw + 1;
          rem -= draw; remP -= pk;
          if (remP < 1e-12) remP = 1e-12;
        }
      }
      /* 3) 每个样本对的相异度 */
      for (let p = 0; p < pairs.length; p++) {
        nulls[p][r] = bray(N, pairs[p].i, pairs[p].j);
      }
    }

    /* 4) cNST（与 NST::cNST 同式） */
    const Dmax = 1;
    randMeanOfCache = pairs.map((p, i) => randMeanOf(nulls[i]));
    const groups = levels.map((g) => {
      const pidx = [];
      pairs.forEach((p, i) => { if (p.g === g) pidx.push(i); });
      const obsMean = mean(pidx.map((i) => obs[i]));
      const randMean = mean(pidx.map((i) => mean(Array.from(nulls[i]))));

      /* 每个样本对的 ST / MST */
      const nstPairs = [], mstPairs = [];
      /* 组内 ST 的逐次零模型均值（含观测列） */
      const colMeans = [];
      for (let r = 0; r < Ruse; r++) {
        let s = 0;
        for (const i of pidx) {
          const Eb = randMeanOfCache[i];
          const o = obs[i], dr = nulls[i][r];
          const gd = Eb > 0 ? Eb / dr : 1;
          const ec = (Dmax - dr) > 0 ? (Dmax - Eb) / (Dmax - dr) : 1;
          s += (ec <= 1 ? ec : gd);
        }
        colMeans.push(s / pidx.length);
      }
      let sobs = 0, sminSum = 0;
      for (const i of pidx) {
        const Eb = randMeanOfCache[i];
        const gd = Eb > 0 ? Eb / obs[i] : 1;
        const ec = (Dmax - obs[i]) > 0 ? (Dmax - Eb) / (Dmax - obs[i]) : 1;
        sobs += (ec <= 1 ? ec : gd);
        const Eij = (Dmax - Eb) / Dmax;
        sminSum += obs[i] > Eb ? (1 - Eij) : Eij;
      }
      sobs /= pidx.length;
      const stMin = sminSum / pidx.length;
      const stMax = Math.max.apply(null, colMeans.concat([sobs]));
      const nst = Math.abs(stMax - stMin) < 1e-12 ? 0 : (sobs - stMin) / (stMax - stMin);

      for (const i of pidx) {
        const Eb = randMeanOfCache[i];
        const o = obs[i];
        /* ST_ij → NST_ij */
        const gd = Eb > 0 ? Eb / o : 1;
        const ec = (Dmax - o) > 0 ? (Dmax - Eb) / (Dmax - o) : 1;
        const stij = ec <= 1 ? ec : gd;
        nstPairs.push(Math.abs(stMax - stMin) < 1e-12 ? 0 : (stij - stMin) / (stMax - stMin));
        /* MST_ij */
        const Cij = (Dmax - o) / Dmax;
        const Eij = (Dmax - Eb) / Dmax;
        const Ds = o / Dmax, Gs = Eb / Dmax;
        let m = (Eij / Cij) * (Ds / Gs);
        if (!isFinite(m)) m = 1;
        if (m > 1) {
          const m2 = (Cij / Eij) * (Gs / Ds);
          m = isFinite(m2) ? m2 : 1;
        }
        mstPairs.push(m);
      }
      const mst = mean(mstPairs);

      return {
        name: g, n: byGroup[g].length, pairs: pidx.length,
        nst: nst, mst: mst, obsMean: obsMean, randMean: randMean,
        stMin: stMin, stMax: stMax,
        nstPairs: nstPairs, mstPairs: mstPairs,
        boxNst: boxStats(nstPairs), boxMst: boxStats(mstPairs),
      };
    });

    /* 5) Kruskal–Wallis + 两两 Wilcoxon（BH） */
    const kw = kruskal(groups.map((g) => g.nstPairs));
    const post = [];
    for (let a = 0; a < groups.length; a++) {
      for (let b = a + 1; b < groups.length; b++) {
        const p = wilcox(groups[a].nstPairs, groups[b].nstPairs);
        post.push({ a: groups[a].name, b: groups[b].name, p: p });
      }
    }
    bh(post);

    return {
      groups: groups, levels: levels, R: Ruse, Rasked: R, reduced: reduced,
      nS: nS, nF: nF, pairs: pairs.length, samples: samples,
      missing: missing, dropped: table.dropped || [], seed: opt.seed == null ? 20261124 : opt.seed,
      kw: kw, post: post,
      minNst: Math.min.apply(null, groups.map((g) => g.boxNst.lo)),
      maxNst: Math.max.apply(null, groups.map((g) => g.boxNst.hi)),
      minMst: Math.min.apply(null, groups.map((g) => g.boxMst.lo)),
      maxMst: Math.max.apply(null, groups.map((g) => g.boxMst.hi)),
    };
  }

  /* 递归里用到的缓存：每个样本对的零模型均值 */
  let randMeanOfCache = [];
  function randMeanOf(arr) {
    let s = 0;
    for (let i = 0; i < arr.length; i++) s += arr[i];
    return s / arr.length;
  }

  /* quickselect：把 keys 中最小的 k 个放到 order 的前 k 位 */
  function selectSmallest(keys, order, k) {
    let lo = 0, hi = keys.length - 1;
    while (lo < hi) {
      const pivot = keys[order[(lo + hi) >> 1]];
      let i = lo, j = hi;
      while (i <= j) {
        while (keys[order[i]] < pivot) i++;
        while (keys[order[j]] > pivot) j--;
        if (i <= j) {
          const t = order[i]; order[i] = order[j]; order[j] = t;
          i++; j--;
        }
      }
      if (k - 1 <= j) hi = j;
      else if (k - 1 >= i) lo = i;
      else break;
    }
  }

  /* 箱线图统计（Tukey，1.5 IQR） */
  function quantile(sorted, q) {
    const n = sorted.length;
    if (!n) return NaN;
    if (n === 1) return sorted[0];
    const h = (n - 1) * q;
    const lo = Math.floor(h), hi = Math.ceil(h);
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (h - lo);
  }
  function boxStats(v) {
    const s = v.slice().sort((a, b) => a - b);
    const q1 = quantile(s, 0.25), med = quantile(s, 0.5), q3 = quantile(s, 0.75);
    const iqr = q3 - q1;
    const loF = q1 - 1.5 * iqr, hiF = q3 + 1.5 * iqr;
    let lo = q1, hi = q3;
    const out = [];
    for (const x of s) {
      if (x < loF || x > hiF) out.push(x);
      else { if (x < lo) lo = x; if (x > hi) hi = x; }
    }
    return { q1: q1, med: med, q3: q3, lo: lo, hi: hi, out: out, n: s.length };
  }

  /* 秩（并列取平均秩） */
  function ranks(v) {
    const idx = v.map((x, i) => i).sort((a, b) => v[a] - v[b]);
    const r = new Array(v.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && v[idx[j + 1]] === v[idx[i]]) j++;
      const avg = (i + j) / 2 + 1;
      for (let t = i; t <= j; t++) r[idx[t]] = avg;
      i = j + 1;
    }
    return r;
  }
  function kruskal(groupsVals) {
    const all = [];
    const gid = [];
    groupsVals.forEach((v, g) => v.forEach((x) => { all.push(x); gid.push(g); }));
    const n = all.length;
    const r = ranks(all);
    const R = new Array(groupsVals.length).fill(0);
    const cnt = new Array(groupsVals.length).fill(0);
    for (let i = 0; i < n; i++) { R[gid[i]] += r[i]; cnt[gid[i]]++; }
    let H = 0;
    for (let g = 0; g < groupsVals.length; g++) H += R[g] * R[g] / cnt[g];
    H = 12 / (n * (n + 1)) * H - 3 * (n + 1);
    /* 并列校正 */
    let tie = 0;
    const counts = {};
    all.forEach((x) => { counts[x] = (counts[x] || 0) + 1; });
    Object.keys(counts).forEach((k) => { const t = counts[k]; if (t > 1) tie += t * t * t - t; });
    const corr = 1 - tie / (n * n * n - n);
    if (corr > 0) H /= corr;
    const df = groupsVals.length - 1;
    return { H: H, df: df, p: chi2sf(H, df), n: n };
  }
  function wilcox(a, b) {
    const all = a.concat(b);
    const r = ranks(all);
    let Ra = 0;
    for (let i = 0; i < a.length; i++) Ra += r[i];
    const n1 = a.length, n2 = b.length, n = n1 + n2;
    const U = Ra - n1 * (n1 + 1) / 2;
    const mu = n1 * n2 / 2;
    /* 并列校正方差 */
    const counts = {};
    all.forEach((x) => { counts[x] = (counts[x] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; if (t > 1) tie += t * t * t - t; });
    const varU = n1 * n2 / 12 * ((n + 1) - tie / (n * (n - 1)));
    if (!(varU > 0)) return 1;
    const z = (Math.abs(U - mu) - 0.5) / Math.sqrt(varU);
    return Math.max(0, Math.min(1, 2 * normSf(Math.max(0, z))));
  }
  function bh(list) {
    const idx = list.map((x, i) => i).sort((a, b) => list[a].p - list[b].p);
    const m = list.length;
    let prev = 1;
    for (let t = m - 1; t >= 0; t--) {
      const i = idx[t];
      const v = Math.min(prev, list[i].p * m / (t + 1));
      list[i].q = v;
      prev = v;
    }
    list.forEach((x) => {
      const p = x.q == null ? x.p : x.q;
      x.label = p < 0.001 ? '***' : p < 0.01 ? '**' : p < 0.05 ? '*' : 'NS';
    });
  }

  /* ---------------- 出图 ---------------- */
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function tickLabel(v, step) {
    if (!isFinite(v)) return '';
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    return (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec).replace(/\.0+$/, '');
  }

  function panelSvg(res, key, x0, y0, w, h, st) {
    /* key: 'nst' | 'mst' */
    const isN = key === 'nst';
    const boxOf = (g) => (isN ? g.boxNst : g.boxMst);
    const font = st.font || 'Arial';
    const base = +st.fontSize || 10;
    const axisSize = Math.max(6, base * 0.78);
    const titleSize = Math.max(8, base * 1.15);
    const labelSize = Math.max(6, base * 0.78);

    const ml = 54, mr = 12, mt = 34, mb = 44;
    const L = x0 + ml, R = x0 + w - mr, Tp = y0 + mt, B = y0 + h - mb;
    const groups = res.groups;

    let vmin = Infinity, vmax = -Infinity;
    groups.forEach((g) => {
      const b = boxOf(g);
      vmin = Math.min(vmin, b.lo, b.out.length ? Math.min.apply(null, b.out) : b.lo);
      vmax = Math.max(vmax, b.hi, b.out.length ? Math.max.apply(null, b.out) : b.hi);
    });
    let lo = Math.min(0, vmin), hi = vmax;
    const span = Math.max(0.2, hi - lo);
    /* 归一化残差可能略低于 0，留一点点空间即可，不必为它把轴拉低一整档 */
    if (vmin < 0) lo = vmin - span * 0.04;
    hi = hi + span * 0.16 + 0.14 * Math.max(1, groups.length);
    const step = niceStep(hi - lo, 5) || 0.2;
    hi = Math.ceil(hi / step - 1e-9) * step;
    const Y = (v) => B - (v - lo) / (hi - lo) * (B - Tp);
    const slot = (R - L) / groups.length;
    const bw = Math.min(46, slot * 0.52);

    const out = [];
    const frame = st.frameColor || '#333b47';
    /* 轴 */
    out.push('<line x1="' + L + '" y1="' + Tp + '" x2="' + L + '" y2="' + B + '" stroke="' + esc(frame) + '" stroke-width="1"/>');
    out.push('<line x1="' + L + '" y1="' + B + '" x2="' + R + '" y2="' + B + '" stroke="' + esc(frame) + '" stroke-width="1"/>');
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) {
      const y = Y(v);
      out.push('<line x1="' + (L - 4) + '" y1="' + y.toFixed(1) + '" x2="' + L + '" y2="' + y.toFixed(1)
        + '" stroke="' + esc(frame) + '" stroke-width="0.9"/>');
      out.push(T(L - 6, y + 3, tickLabel(v, step), { size: axisSize, anchor: 'end', font: font }));
    }
    /* 面板标题 */
    out.push(T((L + R) / 2, y0 + 16, isN ? 'NST' : 'MST', {
      size: titleSize, anchor: 'middle', font: font, fill: '#1c2230',
    }));
    /* y 轴标题 */
    out.push(T(x0 + 14, (Tp + B) / 2, st.ylab || 'Normalized stochasticity ratio', {
      size: axisSize, anchor: 'middle', font: font, fill: '#1c2230', rotate: -90,
    }));

    /* 箱体 */
    groups.forEach((g, gi) => {
      const cx = L + slot * (gi + 0.5);
      const col = (st.colors && st.colors[g.name]) || COLORS[gi % COLORS.length];
      const b = boxOf(g);
      const x1 = cx - bw / 2, x2 = cx + bw / 2;
      out.push('<rect x="' + x1.toFixed(1) + '" y="' + Y(b.q3).toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + Math.max(1, Y(b.q1) - Y(b.q3)).toFixed(1)
        + '" fill="#ffffff" stroke="' + esc(col) + '" stroke-width="' + (+st.boxW || 1.3).toFixed(2) + '"/>');
      out.push('<line x1="' + x1.toFixed(1) + '" y1="' + Y(b.med).toFixed(1) + '" x2="' + x2.toFixed(1)
        + '" y2="' + Y(b.med).toFixed(1) + '" stroke="' + esc(col) + '" stroke-width="' + (+st.medW || 1.8).toFixed(2) + '"/>');
      /* 须 */
      out.push('<line x1="' + cx.toFixed(1) + '" y1="' + Y(b.q3).toFixed(1) + '" x2="' + cx.toFixed(1)
        + '" y2="' + Y(b.hi).toFixed(1) + '" stroke="' + esc(col) + '" stroke-width="' + (+st.boxW || 1.3).toFixed(2) + '"/>');
      out.push('<line x1="' + (cx - bw * 0.22).toFixed(1) + '" y1="' + Y(b.hi).toFixed(1) + '" x2="'
        + (cx + bw * 0.22).toFixed(1) + '" y2="' + Y(b.hi).toFixed(1) + '" stroke="' + esc(col)
        + '" stroke-width="' + (+st.boxW || 1.3).toFixed(2) + '"/>');
      out.push('<line x1="' + cx.toFixed(1) + '" y1="' + Y(b.q1).toFixed(1) + '" x2="' + cx.toFixed(1)
        + '" y2="' + Y(b.lo).toFixed(1) + '" stroke="' + esc(col) + '" stroke-width="' + (+st.boxW || 1.3).toFixed(2) + '"/>');
      out.push('<line x1="' + (cx - bw * 0.22).toFixed(1) + '" y1="' + Y(b.lo).toFixed(1) + '" x2="'
        + (cx + bw * 0.22).toFixed(1) + '" y2="' + Y(b.lo).toFixed(1) + '" stroke="' + esc(col)
        + '" stroke-width="' + (+st.boxW || 1.3).toFixed(2) + '"/>');
      /* 离群点 */
      if (st.showOutliers !== false) {
        b.out.forEach((v) => {
          out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + Y(v).toFixed(1) + '" r="1.6" fill="none" stroke="'
            + esc(col) + '" stroke-width="0.9"/>');
        });
      }
      /* 组名 */
      out.push(T(cx, B + 14, g.name, { size: labelSize, anchor: 'middle', font: font, fill: '#26303f' }));
    });

    /* 显著性括号（只做 NST 面板，MST 面板同一套比较的结论会重复） */
    const post = (res.post || []).filter((x) => !st.stars || st.stars !== 'none');
    if (isN && post.length) {
      const idxOf = (name) => groups.findIndex((g) => g.name === name);
      const levelsY = [];
      let yTop = hi - (hi - lo) * 0.06;
      post.forEach((pp, k) => {
        const a = idxOf(pp.a), b = idxOf(pp.b);
        if (a < 0 || b < 0) return;
        const xa = L + slot * (a + 0.5), xb = L + slot * (b + 0.5);
        const yy = yTop - k * ((hi - lo) * 0.075);
        levelsY.push(yy);
        const tickH = 6;
        out.push('<path d="M' + xa.toFixed(1) + ' ' + (Y(yy) + tickH).toFixed(1) + 'V' + Y(yy).toFixed(1)
          + 'H' + xb.toFixed(1) + 'V' + (Y(yy) + tickH).toFixed(1) + '" fill="none" stroke="#7a8290" stroke-width="0.9"/>');
        let label = '';
        if (!st.stars || st.stars === 'star') label = pp.label;
        else if (st.stars === 'p') label = 'p=' + (pp.p < 0.001 ? '<0.001' : pp.p.toFixed(3));
        if (label) {
          out.push(T((xa + xb) / 2, Y(yy) - 3, label, {
            size: Math.max(6, base * 0.72), anchor: 'middle', font: font, fill: '#4a5262',
          }));
        }
      });
    }
    return out.join('');
  }

  function fig(res, st) {
    st = st || {};
    const panel = st.panel || 'both';
    const both = panel === 'both';
    const W = Math.max(360, +st.width || (both ? 860 : 480));
    const H = Math.max(300, +st.height || 460);
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(st.font || 'Arial')) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    const gap = both ? 26 : 0;
    const pw = both ? (W - gap) / 2 : W;
    if (both) {
      out.push(panelSvg(res, 'nst', 0, 0, pw, H, st));
      out.push(panelSvg(res, 'mst', pw + gap, 0, pw, H, st));
    } else {
      out.push(panelSvg(res, panel, 0, 0, W, H, st));
    }
    out.push('</svg>');
    return out.join('');
  }

  function csvCell(v) {
    const s = v == null ? '' : String(v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function csvOf(res) {
    const rows = [['组', '样本数', '样本对数', 'NST(组)', 'NST中位数', 'MST(组)', 'MST中位数', 'STmin', 'STmax']];
    res.groups.forEach((g) => {
      rows.push([g.name, g.n, g.pairs, g.nst.toFixed(4), g.boxNst.med.toFixed(4),
        g.mst.toFixed(4), g.boxMst.med.toFixed(4), g.stMin.toFixed(4), g.stMax.toFixed(4)]);
    });
    rows.push([]);
    rows.push(['检验', 'Kruskal-Wallis H', res.kw.H.toFixed(4), 'df', res.kw.df, 'p', res.kw.p.toFixed(6)]);
    res.post.forEach((p) => {
      rows.push(['两两比较', p.a + ' vs ' + p.b, 'p=' + p.p.toFixed(6), 'q=' + (p.q == null ? '' : p.q.toFixed(6)), p.label]);
    });
    rows.push([]);
    rows.push(['组', '样本对', 'NST_ij', 'MST_ij']);
    res.groups.forEach((g) => {
      g.nstPairs.forEach((v, i) => {
        rows.push([g.name, i + 1, v.toFixed(5), g.mstPairs[i].toFixed(5)]);
      });
    });
    rows.push([]);
    rows.push(['零模型次数', res.R, '随机种子', res.seed, 'OTU 数', res.nF, '样本数', res.nS]);
    return '\ufeff' + rows.map((r) => r.map(csvCell).join(',')).join('\n');
  }

  root.NSTC = {
    COLORS: COLORS, parseAbundance: parseAbundance, parseGroups: parseGroups,
    compute: compute, fig: fig, csvOf: csvOf,
    _stats: { kruskal: kruskal, wilcox: wilcox, boxStats: boxStats, chi2sf: chi2sf },
  };
})(typeof window !== 'undefined' ? window : this);
