/* 时间序列趋势图内核
 *
 * 输入是「行 = 年份、列 = 月份英文缩写」的宽表，转成等间隔月度序列；
 * 用 Holt-Winters 加性模型（趋势 + 季节）拟合，向前预测 h 个月；
 * 区间用残差 bootstrap：从最终状态出发反复模拟 h 步，取分位数，宽度自然随步长张开。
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

    /* 月份列：按 Jan..Dec 的标准顺序排，不按表里的物理顺序 */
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

    const m = cols.length;                 /* 季节周期：一般 12 */
    const series = [];
    let missing = 0, filled = 0;

    rows.forEach((row) => {
      cols.forEach((c) => {
        const v = toNum(row.raw[c.j]);
        if (!isFinite(v)) { series.push({ year: row.year, m: c.m, value: null }); missing++; return; }
        series.push({ year: row.year, m: c.m, value: v });
      });
    });
    if (!series.length) throw new Error('没有可用数值');

    /* 模型要求等间隔：缺的用线性插值补上（绘图时这些点仍然断开） */
    const y = [];
    const missFlag = [];
    let prevIdx = -1;
    series.forEach((p, i) => {
      p.missing = p.value == null;
      missFlag.push(p.missing);
      if (!p.missing) {
        if (prevIdx >= 0 && i - prevIdx > 1) {
          const v0 = y[prevIdx], v1 = p.value;
          const span = i - prevIdx;
          for (let k = 1; k < span; k++) {
            y[prevIdx + k] = v0 + (v1 - v0) * k / span;
            filled++;
          }
        }
        y[i] = p.value;
        prevIdx = i;
      }
    });
    /* 头尾缺的用最近值兜底 */
    for (let i = 0; i < y.length; i++) if (y[i] == null) y[i] = y.find((v) => v != null) || 0;

    const years = series.map((p) => p.year);
    const tOf = (p) => p.year + p.m / 12;     /* x 轴：小数年 */

    return {
      series: series,
      y: y,
      years: years,
      months: cols.map((c) => c.name),
      period: m,
      n: series.length,
      t: series.map(tOf),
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
    if (n < m * 2) throw new Error('数据不足：至少要有 2 个完整周期的数据（当前 ' + n + ' 个点）');

    /* 初始化：第一季均值作为水平，前两季均值差作为趋势，第一季去趋势作为季节项 */
    let l = 0;
    for (let i = 0; i < m; i++) l += y[i];
    l /= m;
    let l2 = 0;
    for (let i = m; i < m * 2; i++) l2 += y[i];
    l2 /= m;
    let b = (l2 - l) / m;

    const s = new Array(n + m * 2).fill(0);
    for (let i = 0; i < m; i++) s[i] = y[i] - l;

    const fitted = new Array(n).fill(0);
    let sse = 0;

    for (let t = 0; t < n; t++) {
      const si = t % m;
      const prevS = s[t];                 /* 当前季节项（上一周期同月） */
      const pred = l + b + prevS;
      fitted[t] = pred;
      const e = y[t] - pred;
      sse += e * e;

      const newL = alpha * (y[t] - prevS) + (1 - alpha) * (l + b);
      const newB = beta * (newL - l) + (1 - beta) * b;
      const newS = gamma * (y[t] - newL) + (1 - gamma) * prevS;
      l = newL;
      b = newB;
      s[t + m] = newS;                    /* 存到下个周期同月 */
      s[t] = newS;
    }

    return { l: l, b: b, s: s, m: m, sse: sse, fitted: fitted, n: n };
  }

  function gridSearch(y, m) {
    let best = null;
    const grid = [];
    for (let a = 0.1; a <= 0.901; a += 0.1) grid.push(Math.round(a * 10) / 10);

    for (const a of grid) {
      for (const b of grid) {
        for (const g of grid) {
          let fit;
          try { fit = fitHW(y, m, a, b, g); } catch (e) { continue; }
          if (!best || fit.sse < best.sse) best = Object.assign({ alpha: a, beta: b, gamma: g }, fit);
        }
      }
    }
    if (!best) throw new Error('拟合失败：检查数据是否恒为常数');
    return best;
  }

  /* 点预测：l + h*b + s[对应月份] */
  function pointForecast(fit, h, lastT) {
    const out = [];
    for (let k = 1; k <= h; k++) {
      const season = (lastT + k) % fit.m;
      out.push(fit.l + k * fit.b + fit.s[season + fit.m]);
    }
    return out;
  }

  /* ============================ 残差 bootstrap ============================ */
  function bootstrap(fit, h, lastT, B, qLo, qHi) {
    const n = fit.n;
    const resid = [];
    for (let t = 0; t < n; t++) resid.push(fit.fitted[t] - fit.fitted[t] + 0);  /* 占位，下面重算 */
    /* 重新算残差：y - fitted */
    return null;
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
    const ci1 = o.ci1 || 80;
    const ci2 = o.ci2 || 95;

    const fit = gridSearch(data.y, m);

    /* 残差池 */
    const resid = [];
    for (let t = 0; t < data.n; t++) resid.push(data.y[t] - fit.fitted[t]);
    const sd = Math.sqrt(resid.reduce((a, b) => a + b * b, 0) / Math.max(1, data.n - 1));

    const pred = pointForecast(fit, h, data.n - 1);

    /* 模拟：从最终状态出发，每步加一个重采样残差并更新状态 */
    const B = 800;
    const paths = [];
    for (let b = 0; b < B; b++) {
      let l = fit.l, bb = fit.b;
      const sArr = fit.s.slice();
      const path = [];
      for (let k = 1; k <= h; k++) {
        const season = (data.n - 1 + k) % m;
        const base = l + bb + sArr[season + m];
        const eps = resid[Math.floor(Math.random() * resid.length)] || 0;
        const sim = base + eps;
        path.push(sim);
        /* 用模拟值更新状态，使后续步的不确定性累积 */
        const newL = fit.alpha * (sim - sArr[season + m]) + (1 - fit.alpha) * (l + bb);
        const newB = fit.beta * (newL - l) + (1 - fit.beta) * bb;
        const newS = fit.gamma * (sim - newL) + (1 - fit.gamma) * sArr[season + m];
        l = newL; bb = newB;
        sArr[season + m] = newS;
        sArr[season] = newS;
      }
      paths.push(path);
    }

    function band(q) {
      const lo = [], hi = [];
      for (let k = 0; k < h; k++) {
        const vals = paths.map((p) => p[k]).sort((a, b) => a - b);
        lo.push(quantile(vals, (1 - q / 100) / 2));
        hi.push(quantile(vals, 1 - (1 - q / 100) / 2));
      }
      return { lo: lo, hi: hi };
    }

    const b1 = band(ci1);
    const b2 = band(ci2);

    /* 预测期的时间轴 */
    const last = data.series[data.n - 1];
    const futT = [];
    const futLabels = [];
    let yy = last.year, mm = last.m;
    for (let k = 1; k <= h; k++) {
      mm++;
      if (mm > 11) { mm = 0; yy++; }
      futT.push(yy + mm / 12);
      futLabels.push(yy + '-' + String(mm + 1).padStart(2, '0'));
    }

    return {
      data: data,
      fit: fit,
      pred: pred,
      futT: futT,
      futLabels: futLabels,
      b1: b1,
      b2: b2,
      band1: { q: ci1, lo: b1.lo, hi: b1.hi },
      band2: { q: ci2, lo: b2.lo, hi: b2.hi },
      h: h,
      ci1: ci1,
      ci2: ci2,
      sd: sd,
      mape: (() => {
        let s = 0, c = 0;
        for (let t = 0; t < data.n; t++) {
          if (data.y[t] > 0) { s += Math.abs(resid[t] / data.y[t]); c++; }
        }
        return c ? s / c * 100 : NaN;
      })(),
      params: { alpha: fit.alpha, beta: fit.beta, gamma: fit.gamma },
      warnings: data.missing ? [data.missing + ' 个月份缺数据，图上留空；模型内按线性插值补齐'] : [],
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
