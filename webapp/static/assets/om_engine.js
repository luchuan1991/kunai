/* 组学分析（蛋白组 / 代谢组 / 基因组 / 机器学习）· 计算与绘图内核
 *
 * 这四块共用同一种数据形态：**特征 × 样本的数值矩阵**（蛋白强度、代谢物峰面积、
 * CpG 甲基化 β 值），所以共用一套解析、差异检验与降维代码；差别在
 * 「阈值含义」与「出什么图」。
 *
 * 边界
 * ----
 * GO 富集、OPLS-DA、染色体密度图需要外部注释库或专门算法，标「需后端」。
 * KSEA 走 app/ksea_service.py 的本地底物库（PSP + NetworKIN，24 万条），工具页单独渲染。
 * KEGG 富集只用内置的 8 条代谢通路（真实代谢物名），够看方向，不替代 KEGG 全库。
 * 蛋白互作网络的边由用户提供（STRING/BioGRID 导出），本页只负责画图——
 * 把「相关网络」伪装成 PPI 是最常见的错误之一，这里不做。
 */
'use strict';

(function (root) {
  const PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860',
    '#DA8BC3', '#7F7F7F', '#64B5CD', '#B07AA1', '#88A868', '#B87A5A'];
  const FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif";

  /* 代谢通路（真实代谢物名，条目有限） */
  const META_PATHWAYS = {
    '糖酵解 Glycolysis': ['Glucose', 'G6P', 'F6P', 'F1,6BP', 'GAP', 'DHAP', '1,3BPG', '3PG',
      '2PG', 'PEP', 'Pyruvate', 'Lactate'],
    '三羧酸循环 TCA cycle': ['Citrate', 'Isocitrate', 'a-Ketoglutarate', 'Succinyl-CoA', 'Succinate',
      'Fumarate', 'Malate', 'Oxaloacetate', 'Acetyl-CoA'],
    '嘌呤代谢 Purine': ['AMP', 'ADP', 'ATP', 'GMP', 'GDP', 'GTP', 'IMP', 'Adenosine', 'Inosine',
      'Hypoxanthine', 'Xanthine', 'Uric acid'],
    '嘧啶代谢 Pyrimidine': ['UMP', 'UDP', 'UTP', 'CMP', 'CDP', 'CTP', 'Cytidine', 'Uridine', 'Thymidine'],
    '脂肪酸代谢 Fatty acid': ['Palmitate', 'Stearate', 'Oleate', 'Linoleate', 'Arachidonate',
      'Carnitine', 'Palmitoylcarnitine', 'Malonyl-CoA'],
    '氨基酸代谢 Amino acid': ['Glutamine', 'Glutamate', 'Alanine', 'Aspartate', 'Serine', 'Glycine',
      'Arginine', 'Ornithine', 'Citrulline', 'Tryptophan', 'Phenylalanine', 'Tyrosine', 'Leucine',
      'Isoleucine', 'Valine'],
    '胆汁酸 Bile acid': ['Cholate', 'Chenodeoxycholate', 'Deoxycholate', 'Lithocholate', 'Taurocholate',
      'Glycocholate'],
    '花生四烯酸 Arachidonic': ['Arachidonate', 'PGE2', 'PGF2a', 'LTB4', '5-HETE', '12-HETE', 'TXB2'],
  };

  /* ---------------- 基础工具 ---------------- */
  const sum = (a) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s; };
  const mean = (a) => (a.length ? sum(a) / a.length : 0);
  function variance(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return sum(a.map((v) => (v - m) * (v - m))) / (a.length - 1);
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function rng(seed) {
    let s = (seed == null ? 20261123 : seed) >>> 0;
    return function () {
      s = (s + 0x6D2B79F5) >>> 0;
      let t = s;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function gauss(r) {
    let u = 0, v = 0;
    while (u === 0) u = r();
    while (v === 0) v = r();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  function lgamma(x) {
    const g = 7;
    const c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028,
      771.32342877765313, -176.61502916214059, 12.507343278686905,
      -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
    if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x);
    x -= 1;
    let a = c[0];
    const t = x + g + 0.5;
    for (let i = 1; i < g + 2; i++) a += c[i] / (x + i);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
  }
  const lchoose = (n, k) => (k < 0 || k > n ? -Infinity : lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1));

  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-14, FPMIN = 1e-300;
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
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const lbeta = lgamma(a + b) - lgamma(a) - lgamma(b);
    const bt = Math.exp(lbeta + a * Math.log(x) + b * Math.log1p(-x));
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }
  const tTwoSided = (t, df) => (df > 0 && isFinite(t) ? betai(df / 2, 0.5, df / (df + t * t)) : NaN);

  function bhFdr(ps) {
    const n = ps.length;
    const idx = ps.map((p, i) => [p, i]).filter((x) => isFinite(x[0])).sort((a, b) => a[0] - b[0]);
    const q = new Array(n).fill(NaN);
    let prev = 1;
    for (let k = idx.length; k > 0; k--) {
      const [p, i] = idx[k - 1];
      const v = Math.min(prev, p * idx.length / k);
      q[i] = v; prev = v;
    }
    return q;
  }

  function pearson(x, y) {
    const mx = mean(x), my = mean(y);
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < x.length; i++) {
      const dx = x[i] - mx, dy = y[i] - my;
      sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
    }
    return sxx > 0 && syy > 0 ? sxy / Math.sqrt(sxx * syy) : NaN;
  }

  /* ---------------- 读表 ---------------- */
  function splitLines(text) {
    return String(text).replace(/^\uFEFF/, '').replace(/\r/g, '').split('\n')
      .filter((l) => l.trim() !== '' && !/^#/.test(l));
  }
  const unquote = (s) => String(s).trim().replace(/^"|"$/g, '');
  function sniff(line) {
    const t = (line.match(/\t/g) || []).length, c = (line.match(/,/g) || []).length;
    return t >= c ? '\t' : ',';
  }

  function parseMatrix(text) {
    const lines = splitLines(text);
    if (lines.length < 3) throw new Error('矩阵至少要有表头 + 2 行特征');
    const d = sniff(lines[0]);
    const header = lines[0].split(d).map(unquote);
    if (header.length < 3) throw new Error('除特征列外至少要有 2 个样本');
    const samples = header.slice(1);
    const features = [], mat = [];
    lines.slice(1).forEach((l) => {
      const c = l.split(d).map(unquote);
      if (!c[0]) return;
      features.push(c[0]);
      mat.push(c.slice(1).map((v) => {
        const x = parseFloat(String(v).replace(/,/g, ''));
        return isFinite(x) ? x : 0;
      }));
    });
    if (features.length < 5) throw new Error('解析到的特征太少（' + features.length + ' 行）');
    const derived = deriveGroups(samples);
    const all = [].concat.apply([], mat);
    return {
      features, samples, mat, nF: features.length, nS: samples.length,
      groups: derived.groups, levels: derived.levels,
      range: { min: Math.min.apply(null, all), max: Math.max.apply(null, all) },
      source: '',
    };
  }

  function deriveGroups(samples) {
    const g = {};
    samples.forEach((s) => {
      // 只去掉「分隔符 + 可选 rep/r + 数字」或纯数字；
      // 旧写法会把 Tumor1 末尾的 r 当成重复标记，剥成 Tumo。
      let k = String(s);
      const dup = /([_\-.\s](?:rep|r)?\d+)$/i.exec(k);
      k = dup ? k.slice(0, dup.index) : k.replace(/\d+$/, '');
      if (!k) k = String(s);
      g[s] = k;
    });
    const levels = [];
    samples.forEach((s) => { if (levels.indexOf(g[s]) < 0) levels.push(g[s]); });
    return { groups: g, levels };
  }

  function groupLevels(model) {
    const out = [];
    model.samples.forEach((s) => {
      const g = model.groups[s] || 'NA';
      if (out.indexOf(g) < 0) out.push(g);
    });
    return out;
  }

  /* ---------------- 差异检验 ---------------- */
  /** Welch t + BH；`metric` 只影响字段名（log2FC / Δβ / Δ强度）。 */
  function diff(model, refGroup, altGroup, opts) {
    opts = opts || {};
    const levels = groupLevels(model);
    const ref = refGroup || levels[0];
    const alt = altGroup || levels.filter((g) => g !== ref)[0];
    if (!alt) throw new Error('只有一个分组，无法比较');
    const iRef = [], iAlt = [];
    model.samples.forEach((s, i) => {
      const g = model.groups[s] || 'NA';
      if (g === ref) iRef.push(i);
      else if (g === alt) iAlt.push(i);
    });
    if (iRef.length < 2 || iAlt.length < 2) {
      throw new Error('每组至少 2 个样本（当前 ' + ref + ' ' + iRef.length + ' 个、' + alt + ' ' + iAlt.length + ' 个）');
    }
    const rows = model.features.map((f, fi) => {
      const a = iRef.map((i) => model.mat[fi][i]);
      const b = iAlt.map((i) => model.mat[fi][i]);
      const ma = mean(a), mb = mean(b);
      const va = variance(a) / a.length, vb = variance(b) / b.length;
      const se = Math.sqrt(va + vb);
      const t = se > 0 ? (mb - ma) / se : 0;
      const df = (va + vb) * (va + vb)
        / (((va * va) / (a.length - 1)) + ((vb * vb) / (b.length - 1)) || 1);
      return { feature: f, meanRef: ma, meanAlt: mb, delta: mb - ma, t, p: se > 0 ? tTwoSided(t, df) : 1 };
    });
    const q = bhFdr(rows.map((r) => r.p));
    rows.forEach((r, i) => { r.padj = q[i]; });
    rows.sort((a, b) => a.p - b.p);
    return {
      rows, ref, alt, nRef: iRef.length, nAlt: iAlt.length,
      contrast: alt + ' vs ' + ref, scale: opts.scale || 'log2',
    };
  }

  function sigRows(de, o) {
    o = o || {};
    const d = o.delta == null ? (de.scale === 'beta' ? 0.1 : 1) : o.delta;
    const q = o.q == null ? 0.05 : o.q;
    return de.rows.filter((r) => r.padj <= q && Math.abs(r.delta) >= d);
  }

  /* ---------------- PCA / PLS-DA ---------------- */
  function jacobi(Ain) {
    const n = Ain.length;
    const A = Ain.map((r) => r.slice());
    const V = A.map((r, i) => r.map((__, j) => (i === j ? 1 : 0)));
    for (let sweep = 0; sweep < 60; sweep++) {
      let off = 0;
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) off += A[i][j] * A[i][j];
      if (off < 1e-20) break;
      for (let p = 0; p < n - 1; p++) {
        for (let q = p + 1; q < n; q++) {
          if (Math.abs(A[p][q]) < 1e-16) continue;
          const theta = (A[q][q] - A[p][p]) / (2 * A[p][q]);
          const t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
          const c = 1 / Math.sqrt(t * t + 1), s = t * c;
          for (let k = 0; k < n; k++) {
            const kp = A[k][p], kq = A[k][q];
            A[k][p] = c * kp - s * kq; A[k][q] = s * kp + c * kq;
          }
          for (let k = 0; k < n; k++) {
            const pk = A[p][k], qk = A[q][k];
            A[p][k] = c * pk - s * qk; A[q][k] = s * pk + c * qk;
          }
          for (let k = 0; k < n; k++) {
            const vkp = V[k][p], vkq = V[k][q];
            V[k][p] = c * vkp - s * vkq; V[k][q] = s * vkp + c * vkq;
          }
        }
      }
    }
    return { values: A.map((r, i) => r[i]), vectors: V };
  }

  function standardize(model) {
    return model.features.map((f, fi) => {
      const v = model.mat[fi];
      const m = mean(v);
      const sd = Math.sqrt(variance(v)) || 1;
      return v.map((x) => (x - m) / sd);
    });
  }

  function pca(model) {
    const Z = standardize(model);          // 特征 × 样本
    const n = model.nS;
    const C = [];
    for (let i = 0; i < n; i++) {
      C.push(new Array(n).fill(0));
      for (let j = 0; j <= i; j++) {
        const a = Z.map((row) => row[i]);
        const b = Z.map((row) => row[j]);
        const r = pearson(a, b) || 0;
        C[i][j] = r; C[j][i] = r;
      }
    }
    const e = jacobi(C);
    const order = e.values.map((v, i) => [v, i]).sort((a, b) => b[0] - a[0]);
    const pos = order.reduce((s, o) => s + Math.max(o[0], 0), 0) || 1;
    const coords = model.samples.map((_, i) => [0, 0]);
    const expl = [];
    for (let k = 0; k < 2; k++) {
      const [val, col] = order[k];
      expl.push(Math.max(val, 0) / pos);
      for (let i = 0; i < n; i++) coords[i][k] = e.vectors[i][col] * Math.sqrt(Math.max(val, 0));
    }
    return { coords, explained: expl };
  }

  function plsda(model, refGroup) {
    const levels = groupLevels(model);
    if (levels.length < 2) throw new Error('PLS-DA 至少需要 2 个分组');
    const Z = standardize(model);
    const X = model.samples.map((_, si) => Z.map((row) => row[si]));  // 样本 × 特征
    const n = X.length, p = X[0].length;
    const y = model.samples.map((s) => levels.indexOf(model.groups[s] || 'NA'));
    const Y0 = y.map((_, i) => levels.map((__, g) => (y[i] === g ? 1 : 0)));
    const Ymu = levels.map((__, g) => mean(Y0.map((r) => r[g])));
    let Y = Y0.map((r) => r.map((v, g) => v - Ymu[g]));
    let Xr = X.map((r) => r.slice());
    const T = [], expl = [];
    for (let c = 0; c < 2; c++) {
      let w = new Array(p).fill(0);
      for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) w[j] += Xr[i][j] * Y[i][0];
      const nw = Math.sqrt(sum(w.map((x) => x * x)));
      if (!isFinite(nw) || nw < 1e-12) break;
      w = w.map((v) => v / nw);
      const t = Xr.map((r) => sum(r.map((v, j) => v * w[j])));
      const tt = sum(t.map((x) => x * x));
      if (tt < 1e-14) break;
      const pl = new Array(p).fill(0);
      for (let j = 0; j < p; j++) pl[j] = sum(Xr.map((r, i) => r[j] * t[i])) / tt;
      const q = new Array(Y[0].length).fill(0);
      for (let g = 0; g < Y[0].length; g++) q[g] = sum(Y.map((r, i) => r[g] * t[i])) / tt;
      expl.push(sum(pl.map((v) => v * v * tt)));
      for (let i = 0; i < n; i++) {
        for (let j = 0; j < p; j++) Xr[i][j] -= t[i] * pl[j];
        for (let g = 0; g < Y[0].length; g++) Y[i][g] -= t[i] * q[g];
      }
      T.push(t);
    }
    if (!T.length) throw new Error('PLS 分解失败：数据变异太小');
    const total = sum(expl) || 1;
    return {
      scores: model.samples.map((_, i) => T.map((t) => t[i])),
      levels, explained: expl.map((v) => v / total),
    };
  }

  /* ---------------- SVG 基础设施 ---------------- */
  function svgWrap(w, h, inner, font) {
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + w + ' ' + h
      + '" width="' + w + '" height="' + h + '" font-family="' + (font || FONT)
      + '" font-size="11" fill="#1c2230">'
      + '<rect width="' + w + '" height="' + h + '" fill="#fff"></rect>' + inner + '</svg>';
  }
  const T = (x, y, s, o) => {
    o = o || {};
    return '<text x="' + x + '" y="' + y + '" fill="' + (o.fill || '#3c4657') + '"'
      + ' font-size="' + (o.size || 11) + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x + ' ' + y + ')"' : '')
      + '>' + esc(s) + '</text>';
  };
  function legend(items, x, y, cols, gap) {
    cols = cols || 1; gap = gap || 110;
    return items.map((it, i) => {
      const cx = x + (i % cols) * gap, cy = y + Math.floor(i / cols) * 16;
      return '<rect x="' + cx + '" y="' + (cy - 8) + '" width="9" height="9" rx="2" fill="' + it.color + '"></rect>'
        + T(cx + 13, cy, it.label, { fill: '#5b6472', size: 10 });
    }).join('');
  }
  function fmtAxis(v) {
    if (!isFinite(v)) return '—';
    const a = Math.abs(v);
    if (a >= 1e4) return (v / 1e4).toFixed(1) + '万';
    if (a >= 100) return String(Math.round(v));
    return String(Math.round(v * 100) / 100);
  }
  function niceTicks(min, max, n) {
    n = n || 5;
    if (min === max) { min -= 1; max += 1; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push({ v, l: fmtAxis(v) });
    return { ticks, lo, hi };
  }

  /* ---------------- 图：火山（蛋白/代谢物/CpG） ---------------- */
  /** 火山图默认样式：字段与 python 侧 VolcanoStyle 一一对应，方便两边画同一张图。 */
  function volcanoStyle() {
    return {
      width: 680, height: 520,
      padT: 16, padB: 16, padL: 16, padR: 20,
      font: "'Arial','Helvetica','PingFang SC','Microsoft YaHei',sans-serif",
      title: '', titleSize: 12, titleColor: '#1c2230',
      axisSize: 10.5, tickSize: 9.5, legendSize: 9.5,
      xlab: '', ylab: '-log10(FDR)',
      xmin: null, xmax: null, ymax: null, yCap: 40,
      pointSize: 0, gridX: false, gridY: true,
      legend: true, legendLoc: 'right', legendFrame: false, legendCounts: true,
      xtickAngle: 0, annotate: 0,
      colors: {
        ns: '#bdbdbd', down: '#2f6fbf', lightblue: '#9dc3e6',
        lightred: '#f2a679', up: '#d43a1e',
      },
    };
  }

  /** 五类判定：显著 × 方向 × 是否过 Δ 阈值（与 python dmp.classify_dmp 同一口径）。 */
  function volcanoClasses(delta, padj, cut, q) {
    if (!(padj <= q)) return 'ns';
    if (delta <= -cut) return 'down';
    if (delta < 0) return 'lightblue';
    if (delta < cut) return 'lightred';
    return 'up';
  }

  const fmtTick = (v) => {
    if (!isFinite(v)) return '';
    if (Math.abs(v) < 1e-9) return '0';
    const a = Math.abs(v);
    if (a >= 100) return String(Math.round(v));
    if (a >= 1) return String(Math.round(v * 1000) / 1000);
    return String(Math.round(v * 100) / 100);
  };

  function figVolcano(de, o) {
    o = o || {};
    const isBeta = de.scale === 'beta';
    const st = Object.assign(volcanoStyle(), o.style || {});
    const cut = o.delta == null ? (isBeta ? 0.1 : 1) : o.delta;
    const qCut = o.q == null ? 0.05 : o.q;
    const rows = de.rows;

    const xs = [], ys = [], cls = [];
    const yCap = st.yCap == null ? 40 : +st.yCap;
    rows.forEach((r) => {
      xs.push(r.delta);
      // FDR 下溢成 0 时 -log10 → 300，不封顶整张图会被一条极值拉扁
      ys.push(Math.min(-Math.log10(Math.max(r.padj, 1e-300)), yCap));
      cls.push(volcanoClasses(r.delta, r.padj, cut, qCut));
    });
    if (!xs.length) return svgWrap(st.width, st.height, T(24, 66, '没有可画的位点', { size: 12 }));

    // 轴范围：优先用户设定，否则留 5% 余量并保证阈值线在框内
    const xLo = st.xmin != null ? +st.xmin : Math.min(Math.min.apply(null, xs), -cut) * 1.05;
    const xHi = st.xmax != null ? +st.xmax : Math.max(Math.max.apply(null, xs), cut) * 1.05;
    const yHi = st.ymax != null ? +st.ymax
      : Math.max(Math.max.apply(null, ys) * 1.04, -Math.log10(qCut) * 1.25);
    const W = Math.max(320, +st.width || 680);
    const H = Math.max(280, +st.height || 520);
    const legendOut = st.legend && st.legendLoc === 'right';
    const hasTitle = !!(st.title || '').trim();
    const left = st.padL + 62;
    const right = W - st.padR - (legendOut ? 104 : 14);
    const top = st.padT + (hasTitle ? 26 : 8);
    const bottom = H - st.padB - (st.xtickAngle ? 62 : 44);
    const x0 = left, x1 = right, y0 = bottom, y1 = top;
    const px = (v) => x0 + (v - xLo) / (xHi - xLo || 1) * (x1 - x0);
    const py = (v) => y0 - (v - 0) / (yHi || 1) * (y0 - y1);

    let s = '';
    // 网格（先画，压在最底层）
    if (st.gridY) {
      niceTicks(0, yHi, 5).ticks.forEach((t) => {
        if (t.v < 0) return;
        s += '<line x1="' + x0 + '" y1="' + py(t.v).toFixed(1) + '" x2="' + x1 + '" y2="' + py(t.v).toFixed(1)
          + '" stroke="#eef1f7" stroke-width="1"></line>';
      });
    }
    if (st.gridX) {
      niceTicks(xLo, xHi, 5).ticks.forEach((t) => {
        s += '<line x1="' + px(t.v).toFixed(1) + '" y1="' + y1 + '" x2="' + px(t.v).toFixed(1) + '" y2="' + y0
          + '" stroke="#eef1f7" stroke-width="1"></line>';
      });
    }
    // 刻度（超出上界的刻度要丢掉，否则会画到标题上）
    niceTicks(0, yHi, 5).ticks.forEach((t) => {
      if (t.v < 0 || t.v > yHi + 1e-9) return;
      s += T(x0 - 6, py(t.v) + 3.5, fmtTick(t.v), { anchor: 'end', size: st.tickSize, fill: '#7b8496' });
    });
    const tx = niceTicks(xLo, xHi, 5);
    tx.ticks.forEach((t) => {
      const xv = px(t.v);
      if (xv < x0 - 0.5 || xv > x1 + 0.5) return;
      s += T(xv, y0 + 15, fmtTick(t.v),
        { anchor: st.xtickAngle ? 'end' : 'middle', size: st.tickSize, fill: '#7b8496',
          rotate: st.xtickAngle || 0 });
    });
    // 轴与阈值线
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#3c4657" stroke-width="1"></line>'
      + '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#3c4657" stroke-width="1"></line>';
    [-cut, cut].forEach((v) => {
      if (v < xLo || v > xHi) return;
      s += '<line x1="' + px(v).toFixed(1) + '" y1="' + y1 + '" x2="' + px(v).toFixed(1) + '" y2="' + y0
        + '" stroke="#7d8797" stroke-width="0.9" stroke-dasharray="5 4"></line>';
    });
    s += '<line x1="' + x0 + '" y1="' + py(-Math.log10(qCut)).toFixed(1) + '" x2="' + x1 + '" y2="'
      + py(-Math.log10(qCut)).toFixed(1) + '" stroke="#7d8797" stroke-width="0.9" stroke-dasharray="5 4"></line>';

    // 点：ns 先画，显著点后画（否则会被灰点盖住）
    const counts = { ns: 0, lightblue: 0, lightred: 0, down: 0, up: 0 };
    const n = rows.length;
    const baseS = st.pointSize && st.pointSize > 0 ? st.pointSize
      : n <= 2000 ? 7 : n <= 8000 ? 5 : 3.2;
    const rOf = (k) => Math.sqrt((k === 'ns' ? baseS * 0.75 : baseS * (k === 'up' || k === 'down' ? 1.15 : 0.95)) / Math.PI) * 1.35;
    ['ns', 'lightblue', 'lightred', 'down', 'up'].forEach((k) => {
      const op = k === 'ns' ? 0.45 : 0.85;
      for (let i = 0; i < n; i++) {
        if (cls[i] !== k) continue;
        counts[k] += 1;
        s += '<circle cx="' + px(xs[i]).toFixed(1) + '" cy="' + py(ys[i]).toFixed(1)
          + '" r="' + rOf(k).toFixed(2) + '" fill="' + st.colors[k] + '" fill-opacity="' + op
          + '"><title>' + esc(rows[i].feature + '  Δ=' + xs[i].toFixed(3) + '  padj=' + rows[i].padj.toExponential(1))
          + '</title></circle>';
      }
    });

    // 标注：每侧最显著的若干个
    if (+st.annotate > 0) {
      ['up', 'down'].forEach((k) => {
        let c = 0;
        for (let i = 0; i < n && c < st.annotate; i++) {
          if (cls[i] !== k) continue;
          c += 1;
          const lx = px(xs[i]), ly = py(ys[i]);
          s += T(lx + (k === 'up' ? 5 : -5), ly - 5 - (c - 1) * 11,
            rows[i].feature.length > 12 ? rows[i].feature.slice(0, 11) + '…' : rows[i].feature,
            { anchor: k === 'up' ? 'start' : 'end', size: 7.8, fill: '#2b3444' });
        }
      });
    }

    // 轴名
    const xlab = st.xlab || (isBeta ? 'Delta Beta' : '差值（比较组 − 参照组，log2）');
    s += T((x0 + x1) / 2, y0 + (st.xtickAngle ? 56 : 38), xlab,
      { anchor: 'middle', size: st.axisSize, fill: '#3c4657' })
      + T(12, (y0 + y1) / 2, st.ylab || '-log10(FDR)',
        { anchor: 'middle', size: st.axisSize, fill: '#3c4657', rotate: -90 });
    if (hasTitle) {
      s += T(st.padL, Math.max(16, st.padT + 2), st.title,
        { size: st.titleSize, fill: st.titleColor, weight: 600 });
    }

    // 图例
    if (st.legend) {
      const names = { ns: 'Not', lightblue: 'lightblue', lightred: 'lightred', down: 'Down', up: 'Up' };
      const items = ['ns', 'lightblue', 'lightred', 'down', 'up'].map((k) => ({
        label: names[k] + (st.legendCounts ? ' ' + counts[k] : ''),
        color: st.colors[k],
      }));
      const rowH = st.legendSize + 5.5;
      let lx, ly;
      const loc = st.legendLoc;
      if (loc === 'right') { lx = x1 + 16; ly = y1 + 12; }
      else if (loc === 'upper left') { lx = x0 + 12; ly = y1 + 16; }
      else if (loc === 'lower right') { lx = x1 - 86; ly = y0 - items.length * rowH - 6; }
      else if (loc === 'lower left') { lx = x0 + 12; ly = y0 - items.length * rowH - 6; }
      else { lx = x1 - 86; ly = y1 + 16; }   // upper right
      if (st.legendFrame) {
        s += '<rect x="' + (lx - 7) + '" y="' + (ly - 12) + '" width="96" height="'
          + (items.length * rowH + 8) + '" rx="4" fill="#fff" fill-opacity="0.92" stroke="#e6e9f0"></rect>';
      }
      items.forEach((it, i) => {
        const cy = ly + i * rowH;
        s += '<circle cx="' + (lx + 2) + '" cy="' + (cy - 3) + '" r="3.4" fill="' + it.color + '"></circle>'
          + T(lx + 11, cy, it.label, { size: st.legendSize, fill: '#3c4657' });
      });
    }
    return svgWrap(W, H, s, st.font);
  }

  /* ---------------- 图：热图（z 分数 + 聚类） ---------------- */
  function upgma(D) {
    const n = D.length;
    let clusters = D.map((_, i) => ({ members: [i], height: 0, a: null, b: null }));
    while (clusters.length > 1) {
      let bi = 0, bj = 1, bd = Infinity;
      for (let i = 0; i < clusters.length; i++) {
        for (let j = i + 1; j < clusters.length; j++) {
          let s = 0, c = 0;
          clusters[i].members.forEach((a) => clusters[j].members.forEach((b) => { s += D[a][b]; c++; }));
          const d = c ? s / c : 0;
          if (d < bd) { bd = d; bi = i; bj = j; }
        }
      }
      const A = clusters[bi], B = clusters[bj];
      const merged = { members: A.members.concat(B.members), height: bd, a: A, b: B };
      clusters = clusters.filter((c, i) => i !== bi && i !== bj);
      clusters.push(merged);
    }
    return clusters[0];
  }
  function clusterOrder(D) {
    const root = upgma(D);
    const out = [];
    (function walk(node) {
      if (!node.a) { out.push(node.members[0]); return; }
      walk(node.a); walk(node.b);
    })(root);
    return out;
  }

  function figHeatmap(model, rows, o) {
    o = o || {};
    const top = (o.top || 24);
    const use = rows.slice(0, top);
    if (!use.length) return svgWrap(520, 140, T(24, 66, '没有可画的差异特征', { size: 12, fill: '#8b94a5' }));
    const features = use.map((r) => r.feature);
    const fidx = features.map((f) => model.features.indexOf(f));
    const prof = model.samples.map((s, si) => fidx.map((fi) => model.mat[fi][si]));
    const n = model.nS;
    const D = [];
    for (let i = 0; i < n; i++) {
      D.push(new Array(n).fill(0));
      for (let j = 0; j < i; j++) {
        const d = 1 - (pearson(prof[i], prof[j]) || 0);
        D[i][j] = d; D[j][i] = d;
      }
    }
    const order = clusterOrder(D);
    const cell = Math.max(12, Math.min(30, Math.floor(520 / n)));
    const rowH = Math.max(12, Math.min(18, Math.floor(420 / features.length)));
    const padL = 120, padT = 76, padR = 120;
    const W = padL + n * cell + padR;
    const H = padT + features.length * rowH + 62;
    let s = '';
    const z = fidx.map((fi) => {
      const v = model.mat[fi];
      const m = mean(v);
      const sd = Math.sqrt(variance(v)) || 1;
      return v.map((x) => (x - m) / sd);
    });
    // 分组泳道
    order.forEach((oi, j) => {
      const g = model.groups[model.samples[oi]] || 'NA';
      const gi = Math.max(0, model.levels.indexOf(g));
      s += '<rect x="' + (padL + j * cell) + '" y="' + (padT - 10) + '" width="' + (cell - 1)
        + '" height="5" fill="' + PAL[gi % PAL.length] + '"></rect>';
    });
    features.forEach((f, r) => {
      s += T(padL - 8, padT + r * rowH + rowH / 2 + 3.5,
        f.length > 18 ? f.slice(0, 17) + '…' : f, { anchor: 'end', size: 9, fill: '#3c4657' });
      order.forEach((oi, j) => {
        const t = Math.max(-2.5, Math.min(2.5, z[r][oi]));
        const col = t >= 0
          ? 'rgb(' + Math.round(250 - t * 60) + ',' + Math.round(250 - t * 190) + ',' + Math.round(250 - t * 160) + ')'
          : 'rgb(' + Math.round(250 + t * 60) + ',' + Math.round(250 + t * 45) + ',' + Math.round(250 - t * 30) + ')';
        s += '<rect x="' + (padL + j * cell) + '" y="' + (padT + r * rowH) + '" width="' + (cell - 1)
          + '" height="' + (rowH - 1) + '" fill="' + col + '"></rect>';
      });
    });
    order.forEach((oi, j) => {
      if (n <= 24 || j % Math.ceil(n / 16) === 0) {
        s += T(padL + j * cell + cell / 2, padT + features.length * rowH + 10, model.samples[oi],
          { anchor: 'end', size: 8, fill: '#8b94a5', rotate: -45 });
      }
    });
    s += T(12, 18, o.title || '差异特征热图（行 z 分数，样本按相关聚类）', { size: 11.5, weight: 600, fill: '#2b3444' });
    for (let i = 0; i <= 20; i++) {
      const t = -2.5 + 5 * i / 20;
      const col = t >= 0
        ? 'rgb(' + Math.round(250 - t * 60) + ',' + Math.round(250 - t * 190) + ',' + Math.round(250 - t * 160) + ')'
        : 'rgb(' + Math.round(250 + t * 60) + ',' + Math.round(250 + t * 45) + ',' + Math.round(250 - t * 30) + ')';
      s += '<rect x="' + (padL + i * 5) + '" y="' + (H - 34) + '" width="5" height="8" fill="' + col + '"></rect>';
    }
    s += T(padL, H - 18, '−2.5', { size: 8.5, fill: '#8b94a5' })
      + T(padL + 100, H - 18, '+2.5', { size: 8.5, fill: '#8b94a5' });
    s += legend(model.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), padL + 120, H - 38, 3);
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：PCA / PLS-DA 散点 ---------------- */
  function figScores(coords, explained, model, o) {
    o = o || {};
    const W = 600, H = 460, pad = { l: 58, r: 20, t: 46, b: 56 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const xs = coords.map((c) => c[0]), ys = coords.map((c) => c[1]);
    const tx = niceTicks(Math.min.apply(null, xs), Math.max.apply(null, xs), 5);
    const ty = niceTicks(Math.min.apply(null, ys), Math.max.apply(null, ys), 5);
    let s = '';
    ty.ticks.forEach((t) => {
      const y = y0 - (t.v - ty.lo) / (ty.hi - ty.lo || 1) * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, t.l, { anchor: 'end', size: 9.5, fill: '#7b8496' });
    });
    tx.ticks.forEach((t) => {
      const x = x0 + (t.v - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
      s += T(x, y0 + 14, t.l, { anchor: 'middle', size: 9.5, fill: '#7b8496' });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
      + '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#c9d0dd"></line>';
    coords.forEach((c, i) => {
      const g = model.groups[model.samples[i]] || 'NA';
      const gi = Math.max(0, model.levels.indexOf(g));
      const x = x0 + (c[0] - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
      const y = y0 - (c[1] - ty.lo) / (ty.hi - ty.lo || 1) * (y0 - y1);
      s += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="4.2" fill="' + PAL[gi % PAL.length]
        + '" stroke="#fff" stroke-width="1.2"><title>' + esc(model.samples[i]) + '</title></circle>';
      if (model.nS <= 14) s += T(x + 6, y - 5, model.samples[i], { size: 8.5, fill: '#8b94a5' });
    });
    s += T(12, 18, o.title || 'PCA', { size: 11.5, weight: 600, fill: '#2b3444' })
      + T((x0 + x1) / 2, y0 + 40, o.xlab || ('PC1 (' + (explained[0] * 100).toFixed(1) + '%)'),
        { anchor: 'middle', size: 10, fill: '#7b8496' })
      + T(14, (y0 + y1) / 2, o.ylab || ('PC2 (' + (explained[1] * 100).toFixed(1) + '%)'),
        { anchor: 'middle', size: 10, fill: '#7b8496', rotate: -90 });
    s += legend(model.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), x1 - 110, y1 + 12, 1, 0);
    if (o.sub) s += T(12, 34, o.sub, { size: 9.5, fill: '#8b94a5' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：蛋白互作网络 ---------------- */
  function parseEdges(text) {
    const lines = splitLines(text);
    const edges = [];
    lines.forEach((l) => {
      const p = l.split(/[\t,;]+|\s{2,}/).map((x) => x.trim()).filter(Boolean);
      if (p.length < 2) return;
      if (/^(source|from|node1|蛋白a)$/i.test(p[0])) return;   // 表头
      const w = p.length > 2 ? parseFloat(p[2]) : 1;
      edges.push({ a: p[0], b: p[1], w: isFinite(w) ? w : 1 });
    });
    if (!edges.length) throw new Error('没有解析到边：每行至少要有两个节点名');
    return edges;
  }

  function figPpi(edges, o) {
    o = o || {};
    const nodes = [];
    const idx = {};
    edges.forEach((e) => {
      [e.a, e.b].forEach((n) => {
        if (idx[n] == null) { idx[n] = nodes.length; nodes.push({ id: n, deg: 0 }); }
      });
    });
    edges.forEach((e) => { nodes[idx[e.a]].deg += 1; nodes[idx[e.b]].deg += 1; });
    const n = nodes.length;
    const W = 640, H = 560, cx = W / 2, cy = H / 2 + 4;
    // 按度数分环：度高的靠内，避免中心拥挤
    const sorted = nodes.slice().sort((a, b) => b.deg - a.deg);
    const pos = {};
    sorted.forEach((nd, i) => {
      const ring = i < n * 0.3 ? 0.55 : i < n * 0.7 ? 0.8 : 1;
      const k = i < n * 0.3 ? i : i < n * 0.7 ? i - Math.round(n * 0.3) : i - Math.round(n * 0.7);
      const cnt = i < n * 0.3 ? Math.round(n * 0.3)
        : i < n * 0.7 ? Math.round(n * 0.7) - Math.round(n * 0.3) : n - Math.round(n * 0.7);
      const ang = -Math.PI / 2 + (k / Math.max(cnt, 1)) * Math.PI * 2;
      pos[nd.id] = [cx + Math.cos(ang) * 210 * ring, cy + Math.sin(ang) * 200 * ring];
    });
    let s = '';
    edges.forEach((e) => {
      const a = pos[e.a], b = pos[e.b];
      if (!a || !b) return;
      s += '<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1) + '" x2="' + b[0].toFixed(1)
        + '" y2="' + b[1].toFixed(1) + '" stroke="#9fb0c9" stroke-opacity="0.35" stroke-width="1"></line>';
    });
    nodes.forEach((nd) => {
      const p = pos[nd.id];
      const r = 4 + Math.min(9, nd.deg * 0.9);
      s += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="' + r
        + '" fill="' + PAL[nd.deg % PAL.length] + '" fill-opacity="0.85" stroke="#fff" stroke-width="1"></circle>'
        + T(p[0], p[1] - r - 4, nd.id, { anchor: 'middle', size: 8.5, fill: '#3c4657' });
    });
    s += T(12, 18, o.title || ('蛋白互作网络：' + n + ' 个节点 / ' + edges.length + ' 条边'),
      { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '边来自你提供的互作表（STRING / BioGRID 导出），节点大小按连接度。',
        { size: 9.5, fill: '#8b94a5' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 富集（代谢通路） ---------------- */
  function hypergeom(k, K, n, N) {
    const hi = Math.min(K, n);
    let logSum = -Infinity;
    for (let x = k; x <= hi; x++) {
      const lp = lchoose(K, x) + lchoose(N - K, n - x) - lchoose(N, n);
      if (!isFinite(lp)) continue;
      logSum = logSum === -Infinity ? lp : (function () {
        const m = Math.max(logSum, lp);
        return m + Math.log(Math.exp(logSum - m) + Math.exp(lp - m));
      })();
    }
    return logSum === -Infinity ? 0 : Math.exp(logSum);
  }

  function enrichment(de, sets, o) {
    o = o || {};
    const isBeta = de.scale === 'beta';
    const cut = o.delta == null ? (isBeta ? 0.1 : 1) : o.delta;
    const q = o.q == null ? 0.05 : o.q;
    const fg = sigRows(de, { delta: cut, q }).map((r) => r.feature);
    if (!fg.length) throw new Error('没有显著差异特征（阈值 ' + cut + ' / padj ' + q + '），无法富集');
    const universe = de.rows.map((r) => r.feature);
    const fgSet = new Set(fg);
    const N = universe.length;
    const n = fg.filter((g) => universe.indexOf(g) >= 0).length;
    const rows = Object.keys(sets).map((term) => {
      const gs = sets[term].filter((g) => universe.indexOf(g) >= 0);
      const hits = gs.filter((g) => fgSet.has(g));
      const p = gs.length && n ? hypergeom(hits.length, gs.length, n, N) : 1;
      return {
        term, size: gs.length, count: hits.length, genes: hits,
        geneRatio: n ? hits.length / n : 0,
        fold: (n && gs.length) ? (hits.length / n) / (gs.length / N) : 0,
        p,
      };
    }).filter((r) => r.count > 0);
    const qs = bhFdr(rows.map((r) => r.p));
    rows.forEach((r, i) => { r.padj = qs[i]; });
    rows.sort((a, b) => a.p - b.p);
    return { rows, fg, n, N, contrast: de.contrast };
  }

  function figEnrich(en, o) {
    o = o || {};
    const rows = en.rows.slice(0, o.top || 8).slice().reverse();
    if (!rows.length) return svgWrap(560, 140, T(24, 66, '没有显著富集的通路', { size: 12, fill: '#8b94a5' }));
    const rowH = 26, W = 660, H = rows.length * rowH + 96;
    const padL = 190, padR = 80;
    const maxR = Math.max.apply(null, rows.map((r) => r.count)) || 1;
    const maxL = Math.max.apply(null, rows.map((r) => -Math.log10(Math.max(r.padj, 1e-10)))) || 1;
    let s = T(12, 18, o.title || ('代谢通路富集（' + en.contrast + '）'), { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '前景 ' + en.n + ' 个差异代谢物 / 背景 ' + en.N + ' 个；点大小 = 命中数，颜色 = −log10 padj。',
        { size: 9.5, fill: '#8b94a5' });
    rows.forEach((r, i) => {
      const y = 56 + i * rowH;
      const t = -Math.log10(Math.max(r.padj, 1e-10)) / maxL;
      const col = 'rgb(' + Math.round(240 - t * 120) + ',' + Math.round(240 - t * 180) + ',' + Math.round(240 - t * 160) + ')';
      const x = padL + r.geneRatio / Math.max.apply(null, rows.map((x2) => x2.geneRatio)) * (W - padL - padR);
      s += T(padL - 8, y + 6, r.term.split(' ')[0], { anchor: 'end', size: 9.5, fill: '#3c4657' })
        + '<circle cx="' + x + '" cy="' + y + '" r="' + (4 + r.count / maxR * 9) + '" fill="' + col + '" stroke="#c9d0dd"></circle>';
    });
    s += T(padL, H - 24, 'GeneRatio（命中 / 前景）', { size: 9.5, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：机器学习流程 ---------------- */
  /* 已弃用：组学页的「机器学习工具」条目改为直接内嵌 #/ml（真实训练），
   * 不再画这张流程对照图；保留函数是为了老链接/导出脚本不报错。 */
  function figMlFlow() {
    const steps = [
      ['01', '数据与标签', '表格或影像；确认结局定义', '#/datasets'],
      ['02', '划分与预处理', '训练/验证/测试；缺失与标准化', '#/ml'],
      ['03', '特征筛选', '单因素、LASSO、重要性', '#/ml'],
      ['04', '训练与调参', '交叉验证 + 网格搜索', '#/ml'],
      ['05', '评价与解释', 'ROC / 校准 / DCA / SHAP', '#/ml'],
    ];
    const W = 900, H = 220;
    let s = T(12, 20, '机器学习流程：每一步做什么、在本平台对应哪个页面',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    const bw = 156, gap = 26;
    steps.forEach((st, i) => {
      const x = 18 + i * (bw + gap);
      s += '<rect x="' + x + '" y="46" width="' + bw + '" height="130" rx="9" fill="#fbfcfe" stroke="#e6e9f0"></rect>'
        + '<rect x="' + x + '" y="46" width="' + bw + '" height="26" rx="9" fill="' + PAL[i % PAL.length] + '"></rect>'
        + '<rect x="' + x + '" y="62" width="' + bw + '" height="10" fill="' + PAL[i % PAL.length] + '"></rect>'
        + T(x + 10, 64, st[0] + '  ' + st[1], { size: 10.5, weight: 600, fill: '#fff' })
        + T(x + 10, 100, st[2], { size: 9.5, fill: '#3c4657' })
        + T(x + 10, 152, '入口：' + st[3], { size: 8.5, fill: '#8b94a5' });
      if (i < steps.length - 1) {
        s += '<path d="M' + (x + bw + 4) + ',111 L' + (x + bw + gap - 6) + ',111" stroke="#b9c2d4" stroke-width="1.4"></path>'
          + '<path d="M' + (x + bw + gap - 10) + ',107 L' + (x + bw + gap - 6) + ',111 L'
          + (x + bw + gap - 10) + ',115" fill="none" stroke="#b9c2d4" stroke-width="1.4"></path>';
      }
    });
    s += T(18, 200, '建模的具体执行在「机器学习」页（后端训练）；本页只做流程对照，避免出现第二套模型。',
      { size: 9.5, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 示例数据 ---------------- */
  function demoLabels(n, prefix, groupName) {
    const out = [];
    for (let i = 1; i <= n; i++) out.push(prefix + i);
    void groupName;
    return out;
  }

  function demoProt() {
    const r = rng(20261123);
    const groups = ['Control', 'Treat'];
    const samples = [];
    groups.forEach((g) => { for (let i = 1; i <= 6; i++) samples.push(g + i); });
    const feats = [];
    for (let i = 0; i < 200; i++) feats.push('PROT' + String(i + 1).padStart(4, '0'));
    // 掺入真实蛋白名，便于写图注时像回事
    const named = ['TP53', 'EGFR', 'AKT1', 'MAPK1', 'STAT3', 'GAPDH', 'ACTB', 'HSP90AA1', 'CDK1'];
    named.forEach((n, i) => { feats[i] = n; });
    const rows = [['Protein'].concat(samples).join('\t')];
    feats.forEach((f, fi) => {
      const base = 18 + r() * 4;
      // 30 个真实差异蛋白、效应 1.8、噪声 0.4：BH 校正后仍能显著（否则演示图会一个点都不红）
      const effect = fi < 30 ? (r() < 0.5 ? 1.8 : -1.8) : 0;
      const vals = samples.map((s) => {
        const grp = s.replace(/\d+$/, '');
        return Math.max(0, base + (grp === 'Treat' ? effect : 0) + gauss(r) * 0.4).toFixed(2);
      });
      rows.push([f].concat(vals).join('\t'));
    });
    return rows.join('\n');
  }

  function demoMeta() {
    const r = rng(20261124);
    const groups = ['Control', 'Model', 'Drug'];
    const samples = [];
    groups.forEach((g) => { for (let i = 1; i <= 6; i++) samples.push(g + i); });
    const metab = [];
    Object.keys(META_PATHWAYS).forEach((t) => META_PATHWAYS[t].forEach((m) => {
      if (metab.indexOf(m) < 0) metab.push(m);
    }));
    for (let i = 0; i < 60; i++) metab.push('Unknown_' + String(i + 1).padStart(3, '0'));
    const upModel = new Set([].concat(META_PATHWAYS['糖酵解 Glycolysis'], META_PATHWAYS['三羧酸循环 TCA cycle']));
    const dnModel = new Set(META_PATHWAYS['脂肪酸代谢 Fatty acid']);
    const rows = [['Metabolite'].concat(samples).join('\t')];
    metab.forEach((m) => {
      const base = 12 + r() * 3;
      const vals = samples.map((s) => {
        const grp = s.replace(/\d+$/, '');
        let mu = base;
        if (grp === 'Model') {
          if (upModel.has(m)) mu += 1.6;
          if (dnModel.has(m)) mu -= 1.4;
        } else if (grp === 'Drug') {
          if (upModel.has(m)) mu += 0.5;
        }
        return Math.max(0, mu + gauss(r) * 0.45).toFixed(2);
      });
      rows.push([m].concat(vals).join('\t'));
    });
    return rows.join('\n');
  }

  function demoMethyl() {
    const r = rng(20261125);
    const groups = ['Normal', 'Tumor'];
    const samples = [];
    groups.forEach((g) => { for (let i = 1; i <= 6; i++) samples.push(g + i); });
    const cg = [];
    for (let i = 0; i < 400; i++) cg.push('cg' + String(1000 + i));
    const rows = [['CpG'].concat(samples).join('\t')];
    cg.forEach((c, ci) => {
      const base = 0.2 + r() * 0.6;
      const eff = ci < 40 ? (r() < 0.55 ? -0.28 : 0.26) : 0;
      const vals = samples.map((s) => {
        const grp = s.replace(/\d+$/, '');
        let v = base + (grp === 'Tumor' ? eff : 0) + gauss(r) * 0.04;
        return Math.max(0, Math.min(1, v)).toFixed(3);
      });
      rows.push([c].concat(vals).join('\t'));
    });
    return rows.join('\n');
  }

  function demoEdges() {
    const E = [
      ['TP53', 'MDM2', '0.99'], ['TP53', 'BAX', '0.95'], ['TP53', 'CDKN1A', '0.97'],
      ['MDM2', 'AKT1', '0.9'], ['AKT1', 'MTOR', '0.96'], ['MTOR', 'RPTOR', '0.93'],
      ['EGFR', 'GRB2', '0.98'], ['GRB2', 'SOS1', '0.97'], ['SOS1', 'KRAS', '0.95'],
      ['KRAS', 'BRAF', '0.96'], ['BRAF', 'MAP2K1', '0.94'], ['MAP2K1', 'MAPK1', '0.97'],
      ['STAT3', 'JAK2', '0.95'], ['JAK2', 'IL6ST', '0.9'], ['STAT3', 'BCL2', '0.88'],
      ['CDK1', 'CCNB1', '0.99'], ['CDK1', 'CDC25C', '0.92'], ['CCNB1', 'CDK1', '0.99'],
      ['HSP90AA1', 'AKT1', '0.93'], ['HSP90AA1', 'EGFR', '0.9'], ['ACTB', 'ACTG1', '0.98'],
      ['GAPDH', 'PGK1', '0.9'], ['PGK1', 'ENO1', '0.88'], ['ENO1', 'PKM', '0.91'],
      ['BCL2', 'BAX', '0.86'], ['CASP3', 'BAX', '0.84'], ['PTEN', 'AKT1', '0.92'],
      ['PIK3CA', 'AKT1', '0.94'], ['RB1', 'E2F1', '0.9'], ['E2F1', 'CDK1', '0.87'],
    ];
    return ['source\ttarget\tscore'].concat(E.map((e) => e.join('\t'))).join('\n');
  }

  const API = {
    PAL, META_PATHWAYS,
    parseMatrix, deriveGroups, groupLevels, diff, sigRows,
    pca, plsda, standardize, clusterOrder, upgma, tTwoSided, bhFdr,
    figVolcano, volcanoStyle, volcanoClasses, figHeatmap, figScores, figPpi, figEnrich, figMlFlow,
    parseEdges, enrichment, hypergeom, mean, variance, pearson,
    demoProt, demoMeta, demoMethyl, demoEdges,
  };
  root.OMEngine = API;
  if (typeof module !== 'undefined' && module.exports) module.exports = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
