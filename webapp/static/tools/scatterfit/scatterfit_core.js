/* 多组散点 + 拟合曲线：计算内核（纯前端，数据不上传）
 *
 * 输入是一张长表：group / x / y。每组各算一个相关系数与一条拟合曲线，
 * 图上把两组信息放在一起：点看分布，线看趋势，左上角标注看相关强度与 p。
 *
 * 口径要点（与 R 对齐）：
 *   Pearson  r 的 p 用 t 分布双尾，df = n − 2；
 *   Spearman 先取平均秩（处理 ties）再做 Pearson，p 同样走 t 近似；
 *   Kendall  用 tau-b（处理 ties），p 走正态近似（R 在 n<50 且无 ties 时用精确分布，
 *            强相关时本实现 p 会偏小，说明页已注明）。
 * 拟合曲线的阶数不是固定值，而是在 1..maxDeg 之间按 BIC 取最小者：
 * 数据本来是直的就不会被强行弯成 5 次曲线。
 */
(function (root) {
  'use strict';

  /* ggsci NPG 配色：与平台卡片的默认观感一致，换平台时读者不用重新认颜色 */
  const PAL = ['#E64B35', '#4DBBD5', '#00A087', '#3C5488', '#F39B7F',
    '#8491B4', '#91D1C2', '#DC0000', '#7E6148', '#B09C85'];

  const METHODS = [
    { id: 'pearson', name: 'Pearson', sym: 'R', cn: '皮尔逊' },
    { id: 'spearman', name: 'Spearman', sym: 'ρ', cn: '斯皮尔曼' },
    { id: 'kendall', name: 'Kendall', sym: 'τ', cn: '肯德尔' },
  ];

  const DEFAULT_STYLE = {
    width: 660, height: 520,
    font: 'Arial',
    title: '', titleSize: 15, titleColor: '#232a35',
    axisSize: 10.5, labelSize: 11.5,
    xTitle: null, yTitle: null,
    grid: false, gridColor: '#c8d6dc',
    panelBg: '#EAF4F7', panelBorder: '#2f3640',
    pointSize: 4.4, pointAlpha: 0.8,
    showFit: true, lineWidth: 4.2,
    showAnn: true, annSize: 11, annHeaderBg: '#BFDCEC', annText: '#0B6E8F',
    showLegend: true, legendSize: 10,
    colors: PAL.slice(),
    labelColor: '#232a35', axisColor: '#4b5563',
  };

  /* ------------------------------ 基础工具 ------------------------------ */
  function toNum(v) {
    if (v == null || v === '') return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || /^(na|nan|null|none|-|\/)$/i.test(s)) return NaN;
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function mean(a) {
    let s = 0;
    for (let i = 0; i < a.length; i++) s += a[i];
    return a.length ? s / a.length : 0;
  }

  /* ------------------------------ 分布函数 ------------------------------ */
  /* 正态上/下尾：用 Abramowitz–Stegun 7.1.26 的 erf 近似，误差 < 1.5e-7。
   * 只用来定 p 的显示与星号，这个精度足够；Kendall 的 p 就走它。 */
  function erf(x) {
    const s = x < 0 ? -1 : 1;
    const ax = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * ax);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
      - 0.284496736) * t + 0.254829592) * t * Math.exp(-ax * ax);
    return s * y;
  }
  function normCdf(z) { return 0.5 * (1 + erf(z / Math.SQRT2)); }
  function normTwoSided(z) { return 2 * (1 - normCdf(Math.abs(z))); }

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

  function betai(a, b, x) {
    if (!(x > 0)) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b)
      + a * Math.log(x) + b * Math.log(1 - x));
    if (x < (a + 1) / (a + b + 2)) return (bt * betacf(a, b, x)) / a;
    return 1 - (bt * betacf(b, a, 1 - x)) / b;
  }

  /* t 分布双侧 p：P(|T|>t) = I_{df/(df+t²)}(df/2, 1/2)
   * 记得先取绝对值：相关系数可以是负的，直接用 t<0 走「t>0 才计算」的分支会返回 1，
   * 看起来像「完全不显著」，而实际上 r=-0.01 的 p 应该接近 1、r=-0.8 的 p 很小。 */
  function tTwoSided(t, df) {
    if (!isFinite(t) || df <= 0) return NaN;
    const at = Math.abs(t);
    if (!(at > 0)) return 1;
    return betai(df / 2, 0.5, df / (df + at * at));
  }

  /* ------------------------------ 相关分析 ------------------------------ */
  function pearson(x, y) {
    const n = x.length;
    if (n < 3) return { r: NaN, p: NaN, n };
    const mx = mean(x), my = mean(y);
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < n; i++) {
      const dx = x[i] - mx, dy = y[i] - my;
      sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
    }
    if (!(sxx > 0) || !(syy > 0)) return { r: NaN, p: NaN, n };
    const r = sxy / Math.sqrt(sxx * syy);
    const rr = Math.max(-0.999999999999, Math.min(0.999999999999, r));
    const t = rr * Math.sqrt((n - 2) / (1 - rr * rr));
    return { r, p: tTwoSided(t, n - 2), n };
  }

  /* 平均秩：值相同的取平均名次，与 R 的 rank(ties="average") 一致 */
  function rankOf(a) {
    const n = a.length;
    const idx = Array.from({ length: n }, (_, i) => i);
    idx.sort((i, j) => a[i] - a[j]);
    const r = new Float64Array(n);
    let i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && a[idx[j + 1]] === a[idx[i]]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) r[idx[k]] = avg;
      i = j + 1;
    }
    return r;
  }

  function spearman(x, y) {
    if (x.length < 3) return { r: NaN, p: NaN, n: x.length };
    const rk = pearson(rankOf(x), rankOf(y));
    return { r: rk.r, p: rk.p, n: x.length };
  }

  /* Kendall tau-b：一致对 − 不一致对，分母对 ties 做校正 */
  function kendall(x, y) {
    const n = x.length;
    if (n < 3) return { r: NaN, p: NaN, n };
    let c = 0, d = 0, tx = 0, ty = 0;
    for (let i = 0; i < n - 1; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = x[i] - x[j], b = y[i] - y[j];
        if (a === 0 && b === 0) { tx++; ty++; continue; }
        if (a === 0) { tx++; continue; }
        if (b === 0) { ty++; continue; }
        if (a * b > 0) c++; else d++;
      }
    }
    const n0 = (n * (n - 1)) / 2;
    const den = Math.sqrt((n0 - tx) * (n0 - ty));
    if (!(den > 0)) return { r: NaN, p: NaN, n };
    const tau = (c - d) / den;
    /* tau-b 的零分布方差（无 ties 时简化为 2(2n+5)/(9n(n−1))） */
    const v = (2 * (2 * n + 5)) / (9 * n * (n - 1));
    const z = tau / Math.sqrt(v);
    return { r: tau, p: normTwoSided(z), n };
  }

  function corrOf(x, y, method) {
    if (method === 'spearman') return spearman(x, y);
    if (method === 'kendall') return kendall(x, y);
    return pearson(x, y);
  }

  /* ------------------------------ 多项式拟合 ------------------------------ */
  /* 先把 x 标准化再解正规方程：x 的量级差几个数量级时（比如 0–10000），
   * 直接对原始 x 求 5 次幂会让范德蒙矩阵条件数爆掉，系数解不出来。 */
  function solve(A, b) {
    const n = b.length;
    const M = A.map((row, i) => row.concat([b[i]]));
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (Math.abs(M[p][c]) < 1e-14) return null;
      if (p !== c) { const t = M[p]; M[p] = M[c]; M[c] = t; }
      const piv = M[c][c];
      for (let r = c + 1; r < n; r++) {
        const f = M[r][c] / piv;
        if (!f) continue;
        for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k];
      }
    }
    const out = new Array(n).fill(0);
    for (let r = n - 1; r >= 0; r--) {
      let s = M[r][n];
      for (let k = r + 1; k < n; k++) s -= M[r][k] * out[k];
      out[r] = s / M[r][r];
    }
    return out;
  }

  function polyFit(x, y, deg) {
    const n = x.length;
    if (n < deg + 2) return null;
    const mx = mean(x);
    let sx = 0;
    for (let i = 0; i < n; i++) sx += (x[i] - mx) * (x[i] - mx);
    sx = Math.sqrt(sx / Math.max(1, n - 1)) || 1;
    const z = new Float64Array(n);
    for (let i = 0; i < n; i++) z[i] = (x[i] - mx) / sx;

    const k = deg + 1;
    const A = Array.from({ length: k }, () => new Array(k).fill(0));
    const b = new Array(k).fill(0);
    for (let i = 0; i < n; i++) {
      const pw = new Array(k).fill(1);
      for (let p = 1; p < k; p++) pw[p] = pw[p - 1] * z[i];
      for (let r = 0; r < k; r++) {
        b[r] += pw[r] * y[i];
        for (let c = 0; c < k; c++) A[r][c] += pw[r] * pw[c];
      }
    }
    const co = solve(A, b);
    if (!co) return null;
    let rss = 0;
    const pred = (xi) => {
      const zz = (xi - mx) / sx;
      let s = 0, pw = 1;
      for (let p = 0; p < k; p++) { s += co[p] * pw; pw *= zz; }
      return s;
    };
    for (let i = 0; i < n; i++) {
      const e = y[i] - pred(x[i]);
      rss += e * e;
    }
    const my = mean(y);
    let tss = 0;
    for (let i = 0; i < n; i++) tss += (y[i] - my) * (y[i] - my);
    const r2 = tss > 0 ? 1 - rss / tss : NaN;
    /* 极小残差时 log(0) 会让 BIC 变 -Inf，所有高阶都被选中；给个下限 */
    const rssSafe = Math.max(rss, tss * 1e-12, 1e-300);
    const bic = n * Math.log(rssSafe / n) + k * Math.log(n);
    return { deg, co, pred, rss, r2, bic, mx, sx };
  }

  function bestFit(x, y, maxDeg) {
    const n = x.length;
    let best = null;
    const tried = [];
    const top = Math.max(1, Math.min(maxDeg, n - 2));
    for (let d = 1; d <= top; d++) {
      const f = polyFit(x, y, d);
      if (!f) continue;
      tried.push({ deg: d, bic: f.bic, r2: f.r2 });
      if (!best || f.bic < best.bic - 1e-9) best = f;
    }
    if (best) best.tried = tried;
    return best;
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少需要一行表头和两个样本');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    /* 表尾的空列不算列：Excel 里删了内容但格式还在，读出来是一串空表头 */
    let nCol = 0;
    head.forEach((h, i) => {
      if (i < 12 && (h !== '' || rows.slice(1, 20).some((r) => r && r[i] != null && r[i] !== ''))) {
        nCol = i + 1;
      }
    });
    if (nCol < 2) {
      throw new Error('需要至少 2 列数值（X、Y）；带分组时用 3 列：组别 / X / Y');
    }

    const body = rows.slice(1).filter((r) => r && r.some((v) => v != null && v !== ''));
    const labelIsText = body.filter((r) => {
      const v = r[0];
      return v != null && v !== '' && !isFinite(toNum(v));
    }).length;
    /* 首列是不是「组别」，不能只看它是不是文字：组名完全可以叫 4、5、6 这种数字，
     * 那时候 toNum 都能转成功，按文字判会把它当成 X 列，整张表塌成 1 组、
     * 相关系数也随之算错。加两条结构判据：取值种类少 + 每个取值重复多次。 */
    const c0 = body.map((r) => String(r[0] == null ? '' : r[0]).trim()).filter(Boolean);
    const uniq0 = new Set(c0).size;
    const repeat = c0.length / Math.max(1, uniq0);
    const fewKinds = uniq0 <= Math.max(12, body.length * 0.35) && repeat >= 3;
    const longFormat = nCol >= 3 && (labelIsText > body.length * 0.5 || fewKinds);

    const xsName = head[1] || 'X';
    const ysName = head[2] || 'Y';
    const groups = new Map();
    let dropped = 0;

    if (longFormat) {
      body.forEach((r) => {
        const g = String(r[0] == null ? '' : r[0]).trim();
        const x = toNum(r[1]), y = toNum(r[2]);
        if (!g || !isFinite(x) || !isFinite(y)) { dropped++; return; }
        if (!groups.has(g)) groups.set(g, { name: g, x: [], y: [] });
        const o = groups.get(g);
        o.x.push(x); o.y.push(y);
      });
    } else {
      /* 宽表兜底：两列数值就是一组，别再逼用户加一列组别 */
      const g = { name: head[0] && !isFinite(toNum(head[0])) ? head[0] : 'All', x: [], y: [] };
      body.forEach((r) => {
        const x = toNum(r[0]), y = toNum(r[1]);
        if (!isFinite(x) || !isFinite(y)) { dropped++; return; }
        g.x.push(x); g.y.push(y);
      });
      if (g.x.length) groups.set(g.name, g);
    }

    const list = Array.from(groups.values())
      .filter((g) => g.x.length >= 3)
      .map((g) => ({ name: g.name, n: g.x.length, x: Float64Array.from(g.x), y: Float64Array.from(g.y) }));
    if (!list.length) throw new Error('没有可用的数值对：请检查第 2、3 列是否为数值');

    return {
      groups: list, xName: xsName, yName: ysName,
      longFormat, n: list.reduce((a, g) => a + g.n, 0), dropped,
      nGroups: list.length,
    };
  }

  /* ------------------------------ 计算 ------------------------------ */
  function compute(data, opt) {
    const o = opt || {};
    const method = METHODS.some((m) => m.id === o.method) ? o.method : 'pearson';
    const maxDeg = Math.max(1, Math.min(9, +o.maxDeg || 5));
    const wantFit = o.fit !== false;

    const groups = data.groups.map((g, i) => {
      const c = corrOf(Array.from(g.x), Array.from(g.y), method);
      const f = wantFit ? bestFit(Array.from(g.x), Array.from(g.y), maxDeg) : null;
      let curve = null;
      if (f) {
        let x0 = Infinity, x1 = -Infinity;
        for (let k = 0; k < g.n; k++) { if (g.x[k] < x0) x0 = g.x[k]; if (g.x[k] > x1) x1 = g.x[k]; }
        const N = 100;
        curve = [];
        for (let k = 0; k <= N; k++) {
          const xv = x0 + ((x1 - x0) * k) / N;
          curve.push([xv, f.pred(xv)]);
        }
      }
      return {
        index: i, name: g.name, n: g.n, x: g.x, y: g.y,
        r: c.r, p: c.p, method,
        deg: f ? f.deg : null, r2: f ? f.r2 : null, curve,
        xmin: g.x.reduce((a, b) => Math.min(a, b), Infinity),
        xmax: g.x.reduce((a, b) => Math.max(a, b), -Infinity),
      };
    });

    let xlo = Infinity, xhi = -Infinity, ylo = Infinity, yhi = -Infinity;
    groups.forEach((g) => {
      for (let k = 0; k < g.n; k++) {
        if (g.x[k] < xlo) xlo = g.x[k];
        if (g.x[k] > xhi) xhi = g.x[k];
        if (g.y[k] < ylo) ylo = g.y[k];
        if (g.y[k] > yhi) yhi = g.y[k];
      }
    });
    return {
      groups, xlo, xhi, ylo, yhi, method, maxDeg, fit: wantFit,
      xName: data.xName, yName: data.yName,
      n: data.n, nGroups: groups.length,
    };
  }

  /* ------------------------------ 绘制辅助 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  /* 粗略字宽：SVG 里量不到真实宽度，按字形的平均占宽估。 */
  function textW(s, size, italic) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[\u4e00-\u9fa5]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!]/.test(ch)) w += size * 0.3;
      else if (/[mwMW]/.test(ch)) w += size * 0.85;
      else w += size * 0.57;
    }
    return w * (italic ? 1.06 : 1);
  }

  function ticksIn(lo, hi, count) {
    const span = hi - lo;
    if (!(span > 0)) return [lo];
    const raw = span / Math.max(2, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
    const start = Math.ceil(lo / step - 1e-9) * step;
    const out = [];
    for (let v = start; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return out.length ? out : [lo];
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    return Math.max(0, Math.min(4, -Math.floor(Math.log10(step) + 1e-9)));
  }

  function fmtP(p) {
    if (!isFinite(p)) return 'NA';
    if (p < 1e-3) {
      const s = p.toExponential(1);
      return s.replace('e-', 'e-').replace('e+', 'e');
    }
    return p.toFixed(3);
  }

  function fmtR(r) {
    if (!isFinite(r)) return 'NA';
    /* 两位有效数字：0.898 → 0.9、0.853 → 0.85，与截图的写法一致 */
    const v = Number(Math.abs(r).toPrecision(2));
    return (r < 0 ? '-' : '') + String(v);
  }

  /* ------------------------------ 渲染 ------------------------------ */
  function render(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = Math.max(420, Math.round(+st.width || 660));
    const H = Math.max(320, Math.round(+st.height || 520));
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');
    const axisSize = +st.axisSize || 10.5;
    const labelSize = +st.labelSize || 11.5;
    const out = [];

    const groups = res.groups;
    const colors = groups.map((g, i) => (st.colors && st.colors[i]) || PAL[i % PAL.length]);

    /* 留白：右侧给图例，左侧给 Y 轴标题，底部给 X 轴标题 */
    const legendW = st.showLegend === false ? 18 : Math.min(150, W * 0.24);
    const mL = 66, mR = legendW, mT = (st.title ? +st.titleSize + 20 : 18), mB = 58;
    const x0 = mL, y0 = mT;
    const pw = Math.max(80, W - mL - mR);
    const ph = Math.max(80, H - mT - mB);

    /* 数据范围留 5% 边：点不贴边，拟合线末端也不会被裁 */
    const padX = (res.xhi - res.xlo) * 0.05 || Math.abs(res.xhi || 1) * 0.05 || 1;
    const padY = (res.yhi - res.ylo) * 0.06 || Math.abs(res.yhi || 1) * 0.06 || 1;
    const xlo = res.xlo - padX, xhi = res.xhi + padX;
    const ylo = res.ylo - padY, yhi = res.yhi + padY;
    const sx = (v) => x0 + ((v - xlo) / (xhi - xlo)) * pw;
    const sy = (v) => y0 + ph - ((v - ylo) / (yhi - ylo)) * ph;

    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    if (st.title) {
      out.push('<text x="' + (W / 2) + '" y="' + (+st.titleSize + 6) + '" font-size="' + (+st.titleSize || 15)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="'
        + esc(st.titleColor || '#232a35') + '">' + esc(st.title) + '</text>');
    }

    /* 面板：浅蓝底 + 深色细边框，与截图一致 */
    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + pw + '" height="' + ph
      + '" fill="' + esc(st.panelBg || '#EAF4F7') + '" stroke="' + esc(st.panelBorder || '#2f3640')
      + '" stroke-width="1"/>');

    const xt = ticksIn(xlo, xhi, 6), yt = ticksIn(ylo, yhi, 6);
    const xd = tickDec(xt), yd = tickDec(yt);

    if (st.grid) {
      xt.forEach((v) => out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1)
        + '" y2="' + (y0 + ph) + '" stroke="' + esc(st.gridColor || '#c8d6dc') + '" stroke-width="0.7"/>'));
      yt.forEach((v) => out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1) + '" x2="' + (x0 + pw)
        + '" y2="' + sy(v).toFixed(1) + '" stroke="' + esc(st.gridColor || '#c8d6dc') + '" stroke-width="0.7"/>'));
    }

    xt.forEach((v) => {
      const px = sx(v);
      out.push('<line x1="' + px.toFixed(1) + '" y1="' + (y0 + ph) + '" x2="' + px.toFixed(1) + '" y2="'
        + (y0 + ph + 4) + '" stroke="' + esc(st.panelBorder || '#2f3640') + '"/>');
      out.push('<text x="' + px.toFixed(1) + '" y="' + (y0 + ph + 16) + '" font-size="' + axisSize
        + '" text-anchor="middle" font-family="' + font + '" fill="' + esc(st.axisColor || '#4b5563')
        + '">' + v.toFixed(xd) + '</text>');
    });
    yt.forEach((v) => {
      const py = sy(v);
      out.push('<line x1="' + (x0 - 4) + '" y1="' + py.toFixed(1) + '" x2="' + x0 + '" y2="' + py.toFixed(1)
        + '" stroke="' + esc(st.panelBorder || '#2f3640') + '"/>');
      out.push('<text x="' + (x0 - 7) + '" y="' + (py + axisSize * 0.35).toFixed(1) + '" font-size="' + axisSize
        + '" text-anchor="end" font-family="' + font + '" fill="' + esc(st.axisColor || '#4b5563')
        + '">' + v.toFixed(yd) + '</text>');
    });

    /* 轴标题：Y 轴旋转 90°，与截图一样贴着刻度外侧 */
    const xTitle = st.xTitle == null ? res.xName : st.xTitle;
    const yTitle = st.yTitle == null ? res.yName : st.yTitle;
    if (xTitle) {
      out.push('<text x="' + (x0 + pw / 2) + '" y="' + (y0 + ph + 40) + '" font-size="' + (labelSize + 0.5)
        + '" text-anchor="middle" font-family="' + font + '" fill="' + esc(st.labelColor || '#232a35')
        + '">' + esc(xTitle) + '</text>');
    }
    if (yTitle) {
      out.push('<text transform="translate(' + (axisSize + 12) + ',' + (y0 + ph / 2).toFixed(1)
        + ') rotate(-90)" font-size="' + (labelSize + 0.5) + '" text-anchor="middle" font-family="' + font
        + '" fill="' + esc(st.labelColor || '#232a35') + '">' + esc(yTitle) + '</text>');
    }

    /* 点：先画点再画线，线压在上面（与截图层次一致） */
    const rP = Math.max(1.2, +st.pointSize || 4.4);
    const alpha = Math.max(0.05, Math.min(1, st.pointAlpha == null ? 0.8 : +st.pointAlpha));
    groups.forEach((g, gi) => {
      const col = colors[gi];
      let d = '';
      for (let i = 0; i < g.n; i++) {
        d += '<circle cx="' + sx(g.x[i]).toFixed(1) + '" cy="' + sy(g.y[i]).toFixed(1) + '" r="' + rP
          + '" fill="' + esc(col) + '" fill-opacity="' + alpha + '"><title>'
          + esc(g.name + '：x=' + (+g.x[i]).toFixed(3) + '，y=' + (+g.y[i]).toFixed(3)) + '</title></circle>';
      }
      out.push(d);
    });

    if (res.fit) {
      const lw = Math.max(0.6, +st.lineWidth || 4.2);
      groups.forEach((g, gi) => {
        if (!g.curve || g.curve.length < 2) return;
        const d = g.curve.map((p, i) => (i ? 'L' : 'M') + sx(p[0]).toFixed(1) + ' ' + sy(p[1]).toFixed(1)).join(' ');
        out.push('<path d="' + d + '" fill="none" stroke="' + esc(colors[gi]) + '" stroke-width="' + lw
          + '" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"><title>'
          + esc(g.name + '：' + g.deg + ' 次多项式拟合，R²=' + (isFinite(g.r2) ? g.r2.toFixed(3) : 'NA'))
          + '</title></path>');
      });
    }

    /* 左上角相关标注：表头一格 + 每组一行，颜色跟组走 */
    if (st.showAnn !== false) {
      const m = METHODS.find((x) => x.id === res.method) || METHODS[0];
      const fs = +st.annSize || 11;
      const header = m.name + "'s correlation";
      const rows = groups.map((g) => m.sym + '=' + fmtR(g.r) + ', p=' + fmtP(g.p));
      /* 字宽只能估：斜体 + 数字 + e-14 这类组合，估算普遍偏窄 5–8%，
       * 不留余量时最长那行最后一个字会被框边切掉（"p=3.8e-0" 就是被切出来的）。 */
      let wMax = textW(header, fs + 1) * 1.06 + 24;
      rows.forEach((t) => { wMax = Math.max(wMax, textW(t, fs, true) * 1.1 + 22); });
      const bw = Math.min(pw * 0.96, wMax);
      const hh = fs + 11;
      const rh = fs + 6.5;
      const bh = hh + rows.length * rh + 5;

      out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1)
        + '" fill="#F6FBFD" fill-opacity="0.98" stroke="' + esc(st.panelBorder || '#2f3640')
        + '" stroke-width="0.8"/>');
      out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + bw.toFixed(1) + '" height="' + hh.toFixed(1)
        + '" fill="' + esc(st.annHeaderBg || '#BFDCEC') + '" stroke="' + esc(st.panelBorder || '#2f3640')
        + '" stroke-width="0.8"/>');
      out.push('<text x="' + (x0 + bw / 2).toFixed(1) + '" y="' + (y0 + hh - 4.5) + '" font-size="' + (fs + 1)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="700" fill="'
        + esc(st.annText || '#0B6E8F') + '">' + esc(header) + '</text>');
      rows.forEach((t, i) => {
        out.push('<text x="' + (x0 + 9).toFixed(1) + '" y="' + (y0 + hh + (i + 1) * rh - 3) + '" font-size="' + fs
          + '" font-family="' + font + '" font-style="italic" fill="' + esc(colors[i]) + '">'
          + esc(t) + '</text>');
      });
    }

    /* 图例：短粗线 + 中点，正是 geom_point + geom_line 的键样式 */
    if (st.showLegend !== false) {
      const ls = +st.legendSize || 10;
      const lx = x0 + pw + 16;
      let ly = y0 + 12;
      groups.forEach((g, gi) => {
        const cy = ly + ls * 0.35;
        out.push('<line x1="' + lx + '" y1="' + cy.toFixed(1) + '" x2="' + (lx + 20) + '" y2="' + cy.toFixed(1)
          + '" stroke="' + esc(colors[gi]) + '" stroke-width="' + Math.min(6, +st.lineWidth || 4.2)
          + '" stroke-linecap="round"/>');
        out.push('<circle cx="' + (lx + 10) + '" cy="' + cy.toFixed(1) + '" r="' + Math.min(3.4, rP * 0.8)
          + '" fill="' + esc(colors[gi]) + '"/>');
        out.push('<text x="' + (lx + 26) + '" y="' + (cy + ls * 0.35).toFixed(1) + '" font-size="' + ls
          + '" font-family="' + font + '" fill="' + esc(st.labelColor || '#232a35') + '">'
          + esc(g.name) + '</text>');
        ly += ls + 9;
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  /* ------------------------------ 导出 ------------------------------ */
  function toCsv(res) {
    const m = METHODS.find((x) => x.id === res.method) || METHODS[0];
    const head = ['group', 'n', 'method', 'r', 'p', 'poly_degree', 'fit_r2', 'x_min', 'x_max'];
    const lines = [head.join(',')];
    res.groups.forEach((g) => {
      lines.push([
        '"' + String(g.name).replace(/"/g, '""') + '"', g.n, m.id,
        isFinite(g.r) ? g.r.toFixed(6) : 'NA',
        isFinite(g.p) ? g.p.toExponential(4) : 'NA',
        g.deg == null ? 'NA' : g.deg,
        isFinite(g.r2) ? g.r2.toFixed(6) : 'NA',
        g.xmin.toFixed(4), g.xmax.toFixed(4),
      ].join(','));
    });
    return lines.join('\n') + '\n';
  }

  root.SFIT = {
    PAL, METHODS, DEFAULT_STYLE,
    parse, compute, render, toCsv,
    pearson, spearman, kendall, bestFit, polyFit, tTwoSided, normTwoSided,
    ticksIn, fmtR, fmtP, textW, toNum,
  };
}(typeof window !== 'undefined' ? window : globalThis));
