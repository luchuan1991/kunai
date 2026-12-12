/* 时间序列趋势图内核
 *
 * 输入是「行 = 年份、列 = 月份英文缩写」的宽表，转成等间隔月度序列；
 * 用 Holt-Winters 加性模型（水平 + 趋势 + 季节）拟合，向前预测 h 个月；
 * 区间用残差 bootstrap：从最终状态出发反复模拟 h 步并更新状态，取分位数，
 * 宽度会随步长自然张开。
 */
(function (root) {
  'use strict';

  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/|)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const cleaned = s.replace(/,/g, '').replace(/[^\d.eE+\-]/g, '');
    if (!/\d/.test(cleaned)) return NaN;
    const x = Number(cleaned);
    return isFinite(x) ? x : NaN;
  }

  function monthIndex(name) {
    const s = String(name || '').trim().toLowerCase();
    if (!s) return -1;
    for (let i = 0; i < 12; i++) {
      const abbr = MONTHS[i].toLowerCase();
      if (s === abbr || s === abbr + '.' || s.indexOf(abbr) === 0) return i;
    }
    return -1;
  }

  /* ============================ 解析 ============================ */
  function parse(aoa) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());

    /* 月份列按 Jan..Dec 的标准顺序排，不按表里的物理顺序 */
    const cols = [];
    header.forEach((h, j) => {
      if (j === 0) return;
      const mi = monthIndex(h);
      if (mi >= 0) cols.push({ j: j, m: mi, name: MONTHS[mi] });
    });
    if (cols.length < 2) throw new Error('没找到月份列：列名要用 Jan/Feb/…/Dec 这类英文缩写');
    cols.sort((a, b) => a.m - b.m);

    const rows = [];
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const yr = toNum(r[0]);
      if (!isFinite(yr)) continue;
      rows.push({ year: Math.round(yr), raw: r });
    }
    if (!rows.length) throw new Error('第一列没读到年份');
    rows.sort((a, b) => a.year - b.year);

    const m = cols.length;
    const series = [];
    let missing = 0;

    rows.forEach((row) => {
      cols.forEach((c) => {
        const v = toNum(row.raw[c.j]);
        series.push({ year: row.year, m: c.m, value: isFinite(v) ? v : null });
        if (!isFinite(v)) missing++;
      });
    });
    if (!series.length) throw new Error('没有可用数值');

    /* 模型要求等间隔：缺的线性插值补齐，绘图时仍然留空 */
    const y = new Array(series.length).fill(null);
    let prev = -1;
    let filled = 0;
    series.forEach((p, i) => {
      p.missing = p.value == null;
      if (p.value != null) {
        if (prev >= 0 && i - prev > 1) {
          const v0 = y[prev], v1 = p.value;
          const span = i - prev;
          for (let k = 1; k < span; k++) { y[prev + k] = v0 + (v1 - v0) * k / span; filled++; }
        }
        y[i] = p.value;
        prev = i;
      }
    });
    const firstVal = y.find((v) => v != null);
    for (let i = 0; i < y.length; i++) if (y[i] == null) y[i] = firstVal == null ? 0 : firstVal;

    return {
      series: series,
      y: y,
      months: cols.map((c) => c.name),
      period: m,
      n: series.length,
      t: series.map((p) => p.year + p.m / 12),
      startYear: rows[0].year,
      endYear: rows[rows.length - 1].year,
      missing: missing,
      filled: filled,
      nYears: rows.length,
    };
  }

  /* ============================ Holt-Winters（加性） ============================ */
  function fitHW(y, m, alpha, beta, gamma) {
    const n = y.length;
    if (n < m * 2) throw new Error('数据不足：至少要有 2 个完整周期（当前 ' + n + ' 个点，周期 ' + m + '）');

    let l = 0;
    for (let i = 0; i < m; i++) l += y[i];
    l /= m;
    let l2 = 0;
    for (let i = m; i < m * 2; i++) l2 += y[i];
    l2 /= m;
    let b = (l2 - l) / m;

    /* 季节项按月份循环存，长度就是周期 m —— 这样预测时直接取 s[(n+k-1)%m] */
    const s = new Array(m).fill(0);
    for (let i = 0; i < m; i++) s[i] = y[i] - l;

    const fitted = new Array(n).fill(0);
    let sse = 0;

    for (let t = 0; t < n; t++) {
      const k = t % m;
      const pred = l + b + s[k];
      fitted[t] = pred;
      const e = y[t] - pred;
      sse += e * e;

      const newL = alpha * (y[t] - s[k]) + (1 - alpha) * (l + b);
      const newB = beta * (newL - l) + (1 - beta) * b;
      s[k] = gamma * (y[t] - newL) + (1 - gamma) * s[k];
      l = newL;
      b = newB;
    }

    return { l: l, b: b, s: s, m: m, sse: sse, fitted: fitted, n: n, alpha: alpha, beta: beta, gamma: gamma };
  }

  function gridSearch(y, m) {
    let best = null;
    const grid = [];
    for (let a = 1; a <= 9; a++) grid.push(a / 10);

    for (const a of grid) {
      for (const b of grid) {
        for (const g of grid) {
          let fit;
          try { fit = fitHW(y, m, a, b, g); } catch (e) { continue; }
          if (!best || fit.sse < best.sse) best = fit;
        }
      }
    }
    if (!best) throw new Error('拟合失败：检查数据是否恒为常数');
    return best;
  }

  function quantile(sorted, q) {
    if (!sorted.length) return NaN;
    const pos = (sorted.length - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  /* ============================ 主流程 ============================ */
  function run(aoa, opt) {
    const o = opt || {};
    const data = parse(aoa);
    const m = data.period;
    const h = Math.max(1, Math.min(120, Math.round(o.h || 24)));
    const ci1 = Math.max(50, Math.min(99, o.ci1 || 80));
    const ci2 = Math.max(50, Math.min(99.9, o.ci2 || 95));

    const fit = gridSearch(data.y, m);
    const last = data.n - 1;

    /* 点预测 */
    const pred = [];
    for (let k = 1; k <= h; k++) pred.push(fit.l + k * fit.b + fit.s[(data.n + k - 1) % m]);

    /* 残差池 */
    const resid = [];
    for (let t = 0; t < data.n; t++) resid.push(data.y[t] - fit.fitted[t]);

    /* bootstrap：从最终状态出发，逐步加残差并更新状态 */
    const B = 700;
    const paths = [];
    for (let r = 0; r < B; r++) {
      let l = fit.l, b = fit.b;
      const s = fit.s.slice();
      const path = [];
      for (let k = 1; k <= h; k++) {
        const ki = (data.n + k - 1) % m;
        const base = l + b + s[ki];
        const eps = resid[(Math.random() * resid.length) | 0];
        const sim = base + eps;
        path.push(sim);

        const newL = fit.alpha * (sim - s[ki]) + (1 - fit.alpha) * (l + b);
        const newB = fit.beta * (newL - l) + (1 - fit.beta) * b;
        s[ki] = fit.gamma * (sim - newL) + (1 - fit.gamma) * s[ki];
        l = newL;
        b = newB;
      }
      paths.push(path);
    }

    function bandOf(q) {
      const lo = [], hi = [];
      const a = (1 - q / 100) / 2;
      for (let k = 0; k < h; k++) {
        const vals = paths.map((p) => p[k]).sort((x, y2) => x - y2);
        lo.push(quantile(vals, a));
        hi.push(quantile(vals, 1 - a));
      }
      return { lo: lo, hi: hi };
    }

    /* 预测期时间轴 */
    const lastPt = data.series[data.n - 1];
    const futT = [];
    let yy = lastPt.year, mm = lastPt.m;
    for (let k = 1; k <= h; k++) {
      mm++;
      if (mm > 11) { mm = 0; yy++; }
      futT.push(yy + mm / 12);
    }

    let sse = 0, c = 0;
    for (let t = 0; t < data.n; t++) {
      if (data.y[t] > 0) { sse += Math.abs(resid[t] / data.y[t]); c++; }
    }

    return {
      data: data,
      fit: fit,
      pred: pred,
      futT: futT,
      b1: bandOf(ci1),
      b2: bandOf(ci2),
      h: h,
      ci1: ci1,
      ci2: ci2,
      mape: c ? sse / c * 100 : NaN,
      rmse: Math.sqrt(resid.reduce((a, b) => a + b * b, 0) / Math.max(1, data.n - 1)),
      params: { alpha: fit.alpha, beta: fit.beta, gamma: fit.gamma },
      warnings: data.missing ? [data.missing + ' 个月份缺数据，图上留空，模型内按线性插值补齐'] : [],
    };
  }

  root.TSD = {
    MONTHS: MONTHS,
    toNum: toNum,
    parse: parse,
    fitHW: fitHW,
    run: run,
    quantile: quantile,
  };
})(window);
