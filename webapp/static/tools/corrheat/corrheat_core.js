/* 简单相关性热图：原始多变量数据 → 相关系数矩阵 + 显著性星号（纯 SVG，无依赖）
 *
 * 与「相关热图」那张卡的区别：那张吃的是已经算好的相关矩阵，这张吃**原始观测**，
 * 自己算 r 与 p。所以要自己实现 Pearson / Spearman / Kendall 三种系数和对应的 p 值，
 * 并且逐对处理缺失（pairwise complete，与 R 的 cor.test 一致）。
 *
 * 输出：n×n 方阵，格内是 r（两位小数）+ 星号（p 的档位），右侧竖向色标 −1 ~ +1。
 */
(function (root) {
  'use strict';

  const METHODS = [
    {
      id: 'pearson', name: 'pearson 皮尔逊',
      note: '度量线性关系。要求两变量近似正态、无强离群值；关系是曲线时 r 会低估甚至接近 0。',
    },
    {
      id: 'spearman', name: 'spearman 斯皮尔曼',
      note: '对秩次求 Pearson，度量单调关系。抗离群值、不要求正态；关系非单调时同样会低估。',
    },
    {
      id: 'kendall', name: 'kendall 肯德尔',
      note: '基于一致对/不一致对的 tau-b，度量单调性。小样本更稳健，但对长尾分布的解释力弱于 Spearman。',
    },
  ];

  const DEFAULT_STYLE = {
    /* 尺寸 */
    cellW: 36,
    cellH: 30,
    pad: 10,
    /* 色标 */
    low: '#4575B4',
    mid: '#FFFFBF',
    high: '#D73027',
    zMax: 1,
    zMin: -1,
    /* 网格 */
    showBorder: true,
    borderColor: '#BBBBBB',
    borderWidth: 0.7,
    showValue: true,
    valueColor: '#222222',
    valueSize: 8,
    decimals: 2,
    numType: 'decimal',       // decimal | scientific
    showStar: true,
    starSize: 7,
    starColor: '#222222',
    /* 显著性阈值：p < limit 记对应符号；第一档（>=0.05）不标 */
    thresholds: [
      { limit: 0.05, sym: '*' },
      { limit: 0.01, sym: '**' },
      { limit: 0.005, sym: '***' },
      { limit: 0.001, sym: '****' },
    ],
    /* 文字 */
    font: 'Arial',
    showVarNames: true,
    varNameSize: 7.5,
    varNameColor: '#222222',
    rotateColName: true,
    /* 标题与图例 */
    title: '',
    titleSize: 14,
    titleColor: '#1c2230',
    showLegend: true,
    legendSize: 8,
    legendW: 11,
    legendH: 240,
    background: '#FFFFFF',
  };

  /* ------------------------------ 小工具 ------------------------------ */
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
  function hex2rgb(h) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(String(h).trim());
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [0, 0, 0];
  }
  function rgb2hex(rgb) {
    return '#' + rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  function rampColor(low, mid, high, t) {
    const a = hex2rgb(low), b = hex2rgb(mid), c = hex2rgb(high);
    const x = Math.max(0, Math.min(1, t));
    const seg = x <= 0.5 ? [a, b, x / 0.5] : [b, c, (x - 0.5) / 0.5];
    return rgb2hex([0, 1, 2].map((i) => seg[0][i] + (seg[1][i] - seg[0][i]) * seg[2]));
  }
  function lum(hex) {
    const [r, g, b] = hex2rgb(hex);
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return NaN;   // 这里的 NA 是「缺失」，不是 0
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }

  /* ------------------------------ 分布函数 ------------------------------ */
  /* 不完全 beta（Numerical Recipes 6.4）：t 分布双尾 p 要用到 */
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
  /* 相关系数的 t 检验（双尾）：t = r·sqrt((n−2)/(1−r²))，p = I_{df/(df+t²)}(df/2, 1/2) */
  function pFromR(r, n) {
    const df = n - 2;
    if (df < 1) return NaN;
    if (Math.abs(r) >= 1) return 0;
    const t2 = r * r * df / (1 - r * r);
    return ibeta(df / 2, 0.5, df / (df + t2));
  }
  /* 上尾概率：|z|>6 时 1−Φ 会被浮点吃掉（直接变 0），走渐近展开 */
  function normSF(z) {
    if (z <= 0) return 1;
    if (z < 6) return 1 - normCDF(z);
    const phi = Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);
    const x = 1 / z, x2 = x * x;
    return phi * x * (1 - x2 + 3 * x2 * x2 - 15 * x2 * x2 * x2);
  }
  function normCDF(z) {
    /* erf 近似（Abramowitz & Stegun 7.1.26），误差 < 1.5e-7，够算 p 的档位 */
    const x = Math.abs(z) / Math.SQRT2;
    const t = 1 / (1 + 0.3275911 * x);
    const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t
      + 0.254829592) * t * Math.exp(-x * x);
    return z >= 0 ? 0.5 * (1 + y) : 0.5 * (1 - y);
  }

  /* ------------------------------ 统计 ------------------------------ */
  function rankArr(a) {
    const n = a.length;
    const idx = Array.from({ length: n }, (_, i) => i).sort((i, j) => a[i] - a[j]);
    const r = new Array(n);
    let i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && a[idx[j + 1]] === a[idx[i]]) j += 1;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) r[idx[k]] = avg;
      i = j + 1;
    }
    return r;
  }

  function pearsonOf(x, y) {
    const n = x.length;
    if (n < 3) return NaN;
    let mx = 0, my = 0;
    for (let i = 0; i < n; i++) { mx += x[i]; my += y[i]; }
    mx /= n; my /= n;
    let sxx = 0, syy = 0, sxy = 0;
    for (let i = 0; i < n; i++) {
      const dx = x[i] - mx, dy = y[i] - my;
      sxx += dx * dx; syy += dy * dy; sxy += dx * dy;
    }
    if (sxx <= 0 || syy <= 0) return NaN;          // 有一列是常数，相关系数无定义
    const r = sxy / Math.sqrt(sxx * syy);
    return Math.max(-1, Math.min(1, r));
  }

  function kendallOf(x, y) {
    const n = x.length;
    if (n < 4) return NaN;
    let S = 0;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = x[i] - x[j], b = y[i] - y[j];
        S += (a > 0 ? 1 : a < 0 ? -1 : 0) * (b > 0 ? 1 : b < 0 ? -1 : 0);
      }
    }
    const tx = {}, ty = {};
    x.forEach((v) => { tx[v] = (tx[v] || 0) + 1; });
    y.forEach((v) => { ty[v] = (ty[v] || 0) + 1; });
    const tie = (o) => Object.keys(o).reduce((s, k) => s + o[k] * (o[k] - 1) / 2, 0);
    const n0 = n * (n - 1) / 2;
    const d = Math.sqrt((n0 - tie(tx)) * (n0 - tie(ty)));
    if (!(d > 0)) return NaN;
    return S / d;
  }

  /* 一行一观测；columns 里保留 NaN */
  function compute(rows, method) {
    const head = rows[0] || [];
    const names = [];
    const cols = [];
    for (let c = 0; c < head.length; c++) {
      const nm = String(head[c] == null ? '' : head[c]).trim();
      if (!nm) continue;
      names.push(nm);
      cols.push(rows.slice(1).map((r) => num((r || [])[c])));
    }
    if (names.length < 2) throw new Error('至少要有两列变量');
    const n = names.length;
    const R = [], P = [], N = [];
    for (let i = 0; i < n; i++) { R.push([]); P.push([]); N.push([]); }
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        /* 对角线：r=1 是恒等式，p 没有意义，留 NaN 以免被标上 **** */
        if (i === j) { R[i][j] = 1; P[i][j] = NaN; N[i][j] = cols[i].filter((v) => isFinite(v)).length; continue; }
        /* pairwise complete：只用两列都非缺失的观测，与 R 的 cor.test 一致 */
        const x = [], y = [];
        for (let k = 0; k < cols[i].length; k++) {
          const a = cols[i][k], b = cols[j][k];
          if (isFinite(a) && isFinite(b)) { x.push(a); y.push(b); }
        }
        let r;
        if (method === 'spearman') r = pearsonOf(rankArr(x), rankArr(y));
        else if (method === 'kendall') r = kendallOf(x, y);
        else r = pearsonOf(x, y);
        let p = NaN;
        if (isFinite(r)) {
          p = method === 'kendall' ? kendallP(r, x.length) : pFromR(r, x.length);
        }
        R[i][j] = r; P[i][j] = p; N[i][j] = x.length;
      }
    }
    const nObs = cols.length ? cols[0].length : 0;
    return { names, R, P, N, n: n, method, nObs };
  }

  function kendallP(tau, n) {
    if (n < 4) return NaN;
    const varTau = 2 * (2 * n + 5) / (9 * n * (n - 1));
    if (!(varTau > 0)) return NaN;
    const z = tau / Math.sqrt(varTau);
    /* 正态近似（R 在 n<50 且无 ties 时用精确分布，这里不做，差异主要体现在极小 p 上） */
    return Math.min(1, 2 * normSF(Math.abs(z)));
  }

  /* ------------------------------ 显著性符号 ------------------------------ */
  function starsOf(p, thresholds) {
    if (!isFinite(p)) return '';
    const list = (thresholds || []).slice().sort((a, b) => b.limit - a.limit);
    let sym = '';
    list.forEach((t) => { if (p < Number(t.limit)) sym = t.sym; });
    return sym;
  }

  /* ------------------------------ 出图 ------------------------------ */
  function fmt(v, style) {
    const d = Math.max(0, Math.min(6, Number(style.decimals) || 0));
    if (style.numType === 'scientific') return v.toExponential(d);
    const s = v.toFixed(d);
    return /^-0(\.0+)?$/.test(s) ? s.slice(1) : s;
  }

  function render(res, styleIn) {
    const style = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const head = '<svg xmlns="http://www.w3.org/2000/svg"';
    if (!res || !res.n) return head + ' width="200" height="60"><text x="10" y="30">无数据</text></svg>';

    const font = style.font;
    const pad = Math.max(2, Number(style.pad) || 10);
    const cellW = Math.max(6, Number(style.cellW) || 36);
    const cellH = Math.max(6, Number(style.cellH) || 30);
    const n = res.n;

    const titleH = style.title ? style.titleSize + 14 : 0;
    const leftW = style.showVarNames
      ? Math.max.apply(null, res.names.map((s) => textW(s, style.varNameSize))) + 8 : 4;
    const topLabH = style.showVarNames
      ? (style.rotateColName
        ? Math.max.apply(null, res.names.map((s) => textW(s, style.varNameSize))) + 8
        : style.varNameSize + 8) : 2;
    const gridX = pad + leftW;
    const gridY = pad + titleH + topLabH;
    const gridW = n * cellW;
    const gridH = n * cellH;
    /* 色标预留宽：14 间距 + 色条 + 3 + 最长刻度文字（"-0.5"）+ 余量。
     * 写死 46 会让 -0.5 这种四字符刻度被右边缘裁掉。 */
    const legendW = style.showLegend
      ? 14 + (Number(style.legendW) || 11) + 3 + textW('-0.5', style.legendSize) + 6 : 0;
    const W = Math.ceil(gridX + gridW + legendW + pad);
    const H = Math.ceil(gridY + gridH + pad);

    const blank = (x) => x == null || x === '';
    const zMax = blank(style.zMax) ? 1 : Number(style.zMax);
    const zMin = blank(style.zMin) ? -1 : Number(style.zMin);
    const tOf = (v) => (v - zMin) / ((zMax - zMin) || 1);

    const p = [];
    p.push(head + ' width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/>');
    if (style.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(pad + style.titleSize) + '" font-family="' + esc(family(font))
        + '" font-size="' + style.titleSize + '" font-weight="600" fill="' + esc(style.titleColor)
        + '" text-anchor="middle">' + esc(style.title) + '</text>');
    }

    /* 行列名：列名默认竖排（rotate −90，从下往上读），太长时容易压住格子，留 8px 余量 */
    if (style.showVarNames) {
      res.names.forEach((nm, i) => {
        const cy = gridY + i * cellH + cellH / 2;
        p.push('<text x="' + r2(gridX - 5) + '" y="' + r2(cy) + '" font-family="' + esc(family(font))
          + '" font-size="' + style.varNameSize + '" fill="' + esc(style.varNameColor)
          + '" text-anchor="end" dominant-baseline="middle">' + esc(nm) + '</text>');
        const cx = gridX + i * cellW + cellW / 2;
        const by = gridY - 5;
        p.push('<text x="' + r2(cx) + '" y="' + r2(by) + '" font-family="' + esc(family(font))
          + '" font-size="' + style.varNameSize + '" fill="' + esc(style.varNameColor)
          + '" text-anchor="start"'
          + (style.rotateColName ? ' transform="rotate(-90 ' + r2(cx) + ' ' + r2(by) + ')"' : ' text-anchor="middle"')
          + '>' + esc(nm) + '</text>');
      });
    }

    /* 格子 */
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const v = res.R[i][j];
        const x = gridX + j * cellW;
        const y = gridY + i * cellH;
        const fill = isFinite(v) ? rampColor(style.low, style.mid, style.high, tOf(v)) : '#EEEEEE';
        const stroke = style.showBorder
          ? ' stroke="' + esc(style.borderColor) + '" stroke-width="' + style.borderWidth + '"' : '';
        p.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(cellW) + '" height="' + r2(cellH)
          + '" fill="' + esc(fill) + '"' + stroke + '><title>'
          + esc(res.names[i] + ' × ' + res.names[j] + '：r = ' + (isFinite(v) ? v.toFixed(3) : 'NA')
            + '，p = ' + (isFinite(res.P[i][j]) ? res.P[i][j].toPrecision(3) : 'NA')
            + '，n = ' + res.N[i][j]) + '</title></rect>');
      }
    }

    /* 格内文字：r 在上、星号在下，两行都按格宽自动缩字号 */
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const v = res.R[i][j];
        if (!isFinite(v)) continue;
        const x = gridX + j * cellW;
        const y = gridY + i * cellH;
        const star = style.showStar ? starsOf(res.P[i][j], style.thresholds) : '';
        const txt = fmt(v, style);
        let vs = style.valueSize;
        const tw = textW(txt, vs);
        if (tw > cellW - 4) vs = Math.max(3, vs * (cellW - 4) / tw);
        const dark = lum(rampColor(style.low, style.mid, style.high, tOf(v))) < 0.42;
        const col = dark ? '#FFFFFF' : style.valueColor;
        const cx = x + cellW / 2;
        if (style.showValue) {
          const vy = star ? y + cellH / 2 - Math.max(1, style.starSize * 0.42) : y + cellH / 2;
          p.push('<text x="' + r2(cx) + '" y="' + r2(vy) + '" font-family="' + esc(family(font))
            + '" font-size="' + r2(vs) + '" fill="' + esc(col) + '" text-anchor="middle"'
            + ' dominant-baseline="middle">' + esc(txt) + '</text>');
        }
        if (star) {
          const ss = Math.max(3, Math.min(style.starSize, vs));
          p.push('<text x="' + r2(cx) + '" y="' + r2(y + cellH / 2 + Math.max(5, style.starSize * 0.9))
            + '" font-family="' + esc(family(font)) + '" font-size="' + r2(ss) + '" fill="'
            + esc(dark ? '#FFFFFF' : style.starColor) + '" text-anchor="middle">' + esc(star) + '</text>');
        }
      }
    }

    /* 色标：−1 在下、+1 在上，五档刻度（1 / 0.5 / 0 / −0.5 / −1） */
    if (style.showLegend) {
      const lx = gridX + gridW + 14;
      const lh = Math.min(Number(style.legendH) || 130, gridH);
      const ly = gridY;
      const lw = Math.max(6, Number(style.legendW) || 11);
      const stops = 40;
      for (let s = 0; s < stops; s++) {
        const t0 = s / stops, t1 = (s + 1) / stops;
        const yTop = ly + lh * (1 - t1);
        p.push('<rect x="' + r2(lx) + '" y="' + r2(yTop) + '" width="' + r2(lw)
          + '" height="' + r2(lh * (t1 - t0) + 0.4) + '" fill="'
          + rampColor(style.low, style.mid, style.high, (t0 + t1) / 2) + '"/>');
      }
      p.push('<rect x="' + r2(lx) + '" y="' + r2(ly) + '" width="' + r2(lw) + '" height="' + r2(lh)
        + '" fill="none" stroke="#999999" stroke-width="0.5"/>');
      [1, 0.5, 0, -0.5, -1].forEach((t) => {
        const v = zMin + (zMax - zMin) * (t + 1) / 2;
        const lab = Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : fmt(v, { decimals: 1, numType: 'decimal' });
        p.push('<text x="' + r2(lx + lw + 3) + '" y="' + r2(ly + lh * (1 - (t + 1) / 2) + style.legendSize * 0.36)
          + '" font-family="' + esc(family(font)) + '" font-size="' + style.legendSize
          + '" fill="#333333">' + esc(lab) + '</text>');
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  /* 导出：r / p / n 三张表拼成一张长表，补材料直接贴 */
  function toCsv(res) {
    if (!res) return '';
    const lines = ['var1,var2,method,r,p,n'];
    for (let i = 0; i < res.n; i++) {
      for (let j = 0; j < res.n; j++) {
        lines.push([res.names[i], res.names[j], res.method,
          isFinite(res.R[i][j]) ? res.R[i][j].toFixed(6) : '',
          isFinite(res.P[i][j]) ? res.P[i][j].toExponential(4) : '',
          res.N[i][j]].join(','));
      }
    }
    return lines.join('\n');
  }

  root.CH = {
    METHODS, DEFAULT_STYLE,
    compute, render, toCsv, starsOf, pFromR, kendallP, ibeta, normCDF, normSF, textW, rampColor,
  };
})(typeof window !== 'undefined' ? window : globalThis);
