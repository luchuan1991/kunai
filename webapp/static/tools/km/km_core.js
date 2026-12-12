/* Kaplan-Meier 生存曲线（页面内核）
 *
 * 数据：第 1 列样本名 / 第 2 列生存状态（0/1）/ 第 3 列生存时间 / 第 4 列分组变量
 *   → 分组（maxstat / median / 手动，或直接用已有的分类列）
 *   → 每组 KM 估计 + Greenwood 置信区间 + log-rank 检验
 *   → SVG 出图（阶梯曲线 + 删失标记 + 可选置信带 + p 值）
 *
 * 时间单位口径与原平台一致：day 一律 ÷30 换成月，轴标题固定写 Months；
 * month / year 不做数值换算，只改轴标题。
 */
(function (root) {
  'use strict';

  /* ------------------------------ 工具函数 ------------------------------ */
  function num(v) {
    if (v == null) return NaN;
    const s = String(v).trim();
    if (s === '' || /^(na|nan|null|none|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function isNumStr(v) {
    const s = String(v == null ? '' : v).trim();
    return s !== '' && /^[-+]?\d*\.?\d+([eE][-+]?\d+)?$/.test(s);
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function r1(v) { return Math.round(v * 10) / 10; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function median(arr) {
    const a = arr.slice().sort((x, y) => x - y);
    const n = a.length;
    if (!n) return NaN;
    return n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2;
  }
  function textW(s, size) {
    const str = String(s == null ? '' : s);
    let w = 0;
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!\[\]()]/.test(ch)) w += size * 0.30;
      else if (/[A-Z0-9mwMW]/.test(ch)) w += size * 0.66;
      else w += size * 0.53;
    }
    return w;
  }
  function niceTicks(lo, hi, n) {
    if (!(isFinite(lo) && isFinite(hi)) || hi <= lo) return [lo];
    const raw = (hi - lo) / Math.max(1, n);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 3 ? 3
      : norm <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
    }
    return out;
  }
  function normCDF(z) {
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989422804014327 * Math.exp(-z * z / 2);
    const p = d * t * (0.319381530 + t * (-0.356563782 + t * (1.781477937
      + t * (-1.821255978 + t * 1.330274429))));
    return z >= 0 ? 1 - p : p;
  }
  function normSF(z) {
    if (z <= 0) return 1;
    if (z < 6) return 1 - normCDF(z);
    const phi = Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);
    const x = 1 / z, x2 = x * x;
    return phi * x * (1 - x2 + 3 * x2 * x2 - 15 * x2 * x2 * x2);
  }
  function chi2SF1(x) { return x <= 0 ? 1 : Math.min(1, 2 * normSF(Math.sqrt(x))); }

  /* ------------------------------ 解析 ------------------------------ */
  const DEFAULT_OPTS = {
    timeUnit: 'day',
    groupMethod: 'maxstat',     // maxstat | median | manual | auto（直接用分类列）
    manualCut: 0,
    groupCol: '',               // 留空 = 第 4 列
    timeCol: '', statusCol: '', sampleCol: '',
    minProp: 0.10,              // maxstat 的最小段比例（R maxstat 默认 0.1）
    digits: 2,
  };

  function parse(rows, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    if (!rows || rows.length < 5) throw new Error('数据太少：至少需要 5 行（含表头）');
    /* 表头判定：状态列不是 0/1 数字 → 有表头 */
    const hasHead = !isNumStr(rows[0][1]) || !isNumStr(rows[0][2]);
    const head = hasHead ? rows[0].map((s) => String(s == null ? '' : s).trim())
      : rows[0].map((_, i) => 'col' + (i + 1));
    const body = hasHead ? rows.slice(1) : rows;

    const lower = head.map((h) => h.toLowerCase());
    const pick = (name, patterns, fallback) => {
      if (name) {
        const k = head.findIndex((h) => h.toLowerCase() === String(name).toLowerCase());
        if (k >= 0) return k;
        throw new Error('找不到列「' + name + '」，当前列名：' + head.join('、'));
      }
      for (let i = 0; i < lower.length; i++) {
        if (patterns.some((p) => p.test(lower[i]))) return i;
      }
      return fallback;
    };
    /* 平台约定：1 样本 / 2 状态 / 3 时间 / 4 分组；有列名时优先按名字认 */
    const si = pick(o.statusCol, [/^(os|status|event|dead|death|censor|vital_status|survival_status)$/], 1);
    const ti = pick(o.timeCol, [/^(os\.time|os_time|time|survival_time|month|months|days|days_to_death|days_to_last_followup)$/], 2);
    const gi = o.groupCol ? pick(o.groupCol, [], 3) : 3;
    let pi = pick(o.sampleCol, [/^(sample|sampleid|sample_id|id|name|patient|barcode|bcr_patient_barcode)$/], 0);
    if (pi === si || pi === ti || pi === gi) pi = -1;
    if (gi >= head.length) throw new Error('找不到分组变量列（第 4 列）。当前只有 ' + head.length + ' 列');
    if (si === ti) throw new Error('状态列与时间列识别到同一列，请手动指定列名');

    const unit = o.timeUnit || 'day';
    const div = unit === 'day' ? 30 : 1;

    const samples = [], time = [], status = [], rawGroup = [];
    let dropped = 0;
    body.forEach((r) => {
      if (!r || r.every((v) => String(v == null ? '' : v).trim() === '')) return;
      const t = num(r[ti]);
      /* 状态列兼容 0/1 与 alive/dead 这类文字，避免整表被当缺失剔光 */
      const rawS = String(r[si] == null ? '' : r[si]).trim();
      let sv = num(rawS);
      if (!isFinite(sv)) {
        if (/^(dead|death|deceased|yes|true|event|1)$/i.test(rawS)) sv = 1;
        else if (/^(alive|living|no|false|censor|censored|0)$/i.test(rawS)) sv = 0;
      }
      if (!isFinite(t) || t < 0) { dropped += 1; return; }
      if (!isFinite(sv)) { dropped += 1; return; }
      time.push(t / div);
      status.push(sv > 0 ? 1 : 0);
      samples.push(pi >= 0 ? String(r[pi] == null ? '' : r[pi]).trim() : 'S' + (samples.length + 1));
      rawGroup.push(String(r[gi] == null ? '' : r[gi]).trim());
    });
    if (time.length < 10) throw new Error('有效样本只有 ' + time.length + ' 例，画不了 KM 曲线');
    const events = status.reduce((a, b) => a + b, 0);
    if (!events) throw new Error('一件事件都没有（状态列全 0），KM 曲线是一条水平线');

    /* 分组变量是数值还是分类 */
    const isCat = rawGroup.some((v) => v !== '' && !isNumStr(v));
    const levels = [];
    rawGroup.forEach((v) => { if (v !== '' && levels.indexOf(v) < 0) levels.push(v); });
    if (isCat && levels.length < 2) throw new Error('分组列只有一个水平（' + levels[0] + '），无法比较两组');
    if (isCat && levels.length > 6) {
      throw new Error('分组列有 ' + levels.length + ' 个水平，KM 曲线超过 6 组会看不清；请先合并分组');
    }

    return {
      head, samples, time, status, rawGroup, isCat, levels,
      n: time.length, events, dropped, hasHead, timeUnit: unit,
      cols: { sample: pi, status: si, time: ti, group: gi },
      groupName: head[gi],
    };
  }

  /* ------------------------------ KM 估计 ------------------------------ */
  /* S(t) = Π (1 − d_i / n_i)，事件时间点逐段下降。
   * Greenwood 方差 → 置信区间用 log-log 变换（R survfit 的 conf.type="log-log"），
   * 在 S 接近 0 时不会超出 [0,1]。 */
  function kmFit(time, status) {
    const idx = time.map((t, i) => i).sort((a, b) => time[a] - time[b]);
    const n = time.length;
    const pts = [];          /* { t, s, lo, hi } 每个事件时点 */
    const censor = [];       /* 删失时点 */
    let s = 1, cum = 0;      /* cum = Σ d/(n(n−d)) */
    let i = 0;
    while (i < n) {
      const t = time[idx[i]];
      let j = i, d = 0, c = 0;
      while (j < n && time[idx[j]] === t) {
        if (status[idx[j]]) d += 1; else c += 1;
        j += 1;
      }
      const atRisk = n - i;
      if (d > 0) {
        s *= (1 - d / atRisk);
        if (atRisk - d > 0) cum += d / (atRisk * (atRisk - d));
        const se = Math.sqrt(cum);
        let lo = 0, hi = 1;
        if (s > 0 && s < 1 && se > 0) {
          /* log(−log S) 尺度上的区间，再变换回来 */
          const lnS = Math.log(s);
          const z = 1.959964;
          const w = z * se / Math.abs(lnS);
          lo = Math.pow(s, Math.exp(w));
          hi = Math.pow(s, Math.exp(-w));
          lo = Math.max(0, Math.min(1, lo));
          hi = Math.max(0, Math.min(1, hi));
        } else if (s <= 0) { lo = 0; hi = 0; } else if (s >= 1) { lo = 1; hi = 1; }
        pts.push({ t, s, lo, hi, nRisk: atRisk, d });
      }
      if (c > 0) censor.push({ t, s, n: c });
      i = j;
    }
    /* 中位生存时间：S 首次 ≤ 0.5 的时点 */
    let med = null;
    for (let k = 0; k < pts.length; k++) {
      const cur = k === 0 ? 1 : pts[k - 1].s;
      if (cur > 0.5 && pts[k].s <= 0.5) { med = pts[k].t; break; }
    }
    return { pts, censor, n, events: status.reduce((a, b) => a + b, 0), median: med, tMax: time[n - 1] };
  }

  /* 两组 log-rank（Mantel–Cox） */
  function logRank(t1, s1, t2, s2) {
    const all = t1.concat(t2);
    const grp = t1.map(() => 0).concat(t2.map(() => 1));
    const sta = s1.concat(s2);
    const times = Array.from(new Set(all.filter((_, i) => sta[i] === 1))).sort((a, b) => a - b);
    let O1 = 0, E1 = 0, V = 0;
    times.forEach((t) => {
      let n1 = 0, n2 = 0, d1 = 0, d2 = 0;
      for (let i = 0; i < all.length; i++) {
        if (all[i] >= t) { if (grp[i] === 0) n1 += 1; else n2 += 1; }
        if (all[i] === t && sta[i] === 1) { if (grp[i] === 0) d1 += 1; else d2 += 1; }
      }
      const nn = n1 + n2, d = d1 + d2;
      if (!nn || !d) return;
      O1 += d1; E1 += d * n1 / nn;
      if (nn > 1) V += (n1 * n2 * d * (nn - d)) / (nn * nn * (nn - 1));
    });
    const chi2 = V > 0 ? Math.pow(O1 - E1, 2) / V : 0;
    return { chi2, p: V > 0 ? chi2SF1(chi2) : 1, O1, E1, V };
  }

  /* maxstat：在所有候选切点上取 log-rank χ² 最大处。
   * 注意：给出的 p 是「在该切点上的 log-rank p」，**没有**对切点搜索做多重比较校正
   * （R maxstat.test 会用 Lausen–Schumacher 近似给校正后的 p，明显更大）。
   * 这一点在状态栏与说明页都写清楚，避免把 0.02 当成校正后的结论。 */
  function maxstatCut(x, time, status, minProp) {
    const mp = isFinite(minProp) && minProp > 0 ? minProp : 0.1;
    const uniq = Array.from(new Set(x)).sort((a, b) => a - b);
    const n = x.length;
    const minN = Math.max(5, Math.floor(n * mp));
    let best = { cut: median(x), chi2: 0, p: 1, nHigh: 0, nLow: 0 };
    for (let k = 0; k < uniq.length - 1; k++) {
      const c = uniq[k];
      const m1 = x.filter((v) => v <= c).length;
      const m2 = n - m1;
      if (m1 < minN || m2 < minN) continue;
      const i1 = [], t1 = [], s1 = [], i2 = [], t2 = [], s2 = [];
      for (let i = 0; i < n; i++) {
        if (x[i] <= c) { t1.push(time[i]); s1.push(status[i]); } else { t2.push(time[i]); s2.push(status[i]); }
      }
      const lr = logRank(t1, s1, t2, s2);
      if (lr.chi2 > best.chi2) best = { cut: c, chi2: lr.chi2, p: lr.p, nHigh: m2, nLow: m1 };
    }
    return best;
  }

  /* ------------------------------ 分组 ------------------------------ */
  function groupify(d, optIn) {
    const o = Object.assign({}, DEFAULT_OPTS, optIn || {});
    const time = d.time, status = d.status;
    const n = d.n;
    let grp = new Array(n).fill(0);     /* 0 = Low, 1 = High（数值型时 High 是较大值一侧） */
    let levels = ['Low', 'High'];
    let cut = null, cutText = '', method = o.groupMethod;

    if (d.isCat || method === 'auto') {
      /* 分类列：第一个水平当作参照（画在下面），其余分组 */
      levels = d.levels.slice(0, 6);
      grp = d.rawGroup.map((v) => Math.max(0, levels.indexOf(v)));
      method = 'cat';
      cutText = '直接使用「' + d.groupName + '」的 ' + levels.length + ' 个水平';
    } else {
      const x = d.rawGroup.map((v) => num(v));
      if (x.some((v) => !isFinite(v))) throw new Error('分组列里既有数字又有文字，请先整理该列');
      if (method === 'median') {
        cut = median(x);
        cutText = '中位数切点 ' + fmtNum(cut);
      } else if (method === 'manual') {
        cut = isFinite(Number(o.manualCut)) ? Number(o.manualCut) : median(x);
        cutText = '手动切点 ' + fmtNum(cut);
      } else {
        const ms = maxstatCut(x, time, status, o.minProp);
        cut = ms.cut;
        cutText = 'maxstat 切点 ' + fmtNum(cut) + '（χ²=' + ms.chi2.toFixed(2) + '，未做切点搜索校正）';
        method = 'maxstat';
      }
      grp = x.map((v) => (v > cut ? 1 : 0));
      levels = ['Low', 'High'];
    }

    /* 每组单独拟合 */
    const groups = [];
    levels.forEach((nm, k) => {
      const idx = grp.map((g, i) => (g === k ? i : -1)).filter((i) => i >= 0);
      if (!idx.length) return;
      const t = idx.map((i) => time[i]);
      const s = idx.map((i) => status[i]);
      const fit = kmFit(t, s);
      groups.push({ name: nm, idx, time: t, status: s, fit, n: idx.length, events: fit.events });
    });
    if (groups.length < 2) throw new Error('分组后只剩 1 组（切点可能落在极值上），请换切点方法');

    /* 两组时给 log-rank p 与 HR */
    let lr = null, hr = null;
    if (groups.length === 2) {
      lr = logRank(groups[0].time, groups[0].status, groups[1].time, groups[1].status);
      const g1 = groups[1];
      const g0 = groups[0];
      const tt = g1.time.concat(g0.time);
      const ss = g1.status.concat(g0.status);
      const gg = g1.time.map(() => 1).concat(g0.time.map(() => 0));
      const co = coxUni(gg, tt, ss);
      if (co) hr = { est: Math.exp(co.beta), lo: Math.exp(co.beta - 1.96 * co.se), hi: Math.exp(co.beta + 1.96 * co.se) };
    }

    return { groups, cut, cutText, method, lr, hr, levels, grp, data: d };
  }

  /* 单变量 Cox（分组指示变量）→ HR 与 SE */
  function coxUni(g, time, status) {
    const n = time.length;
    const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => time[b] - time[a]);
    function evalAt(b) {
      let ll = 0, U = 0, H = 0;
      let rW = 0, rX = 0, rXX = 0;
      let emax = 0;
      const w = time.map((_, i) => Math.exp(b * g[i]));
      for (let i = 0; i < n; i++) if (w[i] > emax) emax = w[i];
      const ww = w.map((v) => v / (emax || 1));
      let i = 0;
      while (i < n) {
        let j = i;
        while (j + 1 < n && time[order[j + 1]] === time[order[i]]) j += 1;
        for (let k = i; k <= j; k++) {
          const id = order[k];
          rW += ww[id]; rX += ww[id] * g[id]; rXX += ww[id] * g[id] * g[id];
        }
        for (let k = i; k <= j; k++) {
          const id = order[k];
          if (!status[id]) continue;
          const m = rX / rW;
          ll += b * g[id] - Math.log(rW);
          U += g[id] - m;
          H -= rXX / rW - m * m;
        }
        i = j + 1;
      }
      return { ll, U, H };
    }
    let b = 0, cur = evalAt(0), ok = false;
    for (let it = 0; it < 40; it++) {
      if (!(Math.abs(cur.H) > 1e-12)) return null;
      const step = cur.U / (-cur.H);
      let s = 1, done = false;
      for (let t = 0; t < 12; t++) {
        const ev = evalAt(b + s * step);
        if (ev.ll >= cur.ll - 1e-9) { b += s * step; cur = ev; done = true; break; }
        s /= 2;
      }
      if (!done) { ok = true; break; }
      if (Math.abs(step) < 1e-10) { ok = true; break; }
    }
    if (!(Math.abs(cur.H) > 1e-12)) return null;
    return { beta: b, se: Math.sqrt(1 / (-cur.H)) };
  }

  function fmtNum(v) {
    if (!isFinite(v)) return 'NA';
    const a = Math.abs(v);
    if (a >= 1000) return String(Math.round(v));
    if (a >= 10) return r1(v).toString();
    if (a >= 1) return r2(v).toString();
    return (Math.round(v * 1000) / 1000).toString();
  }

  function fmtP(p) {
    if (!isFinite(p)) return 'NA';
    if (p < 0.001) return '<0.001';
    return p.toFixed(2) === '0.00' ? p.toFixed(3) : p.toFixed(2);
  }

  /* ------------------------------ 样式 ------------------------------ */
  const DEFAULT_STYLE = {
    width: 520, height: 470,
    pad: 16,
    font: 'Arial',
    title: '',
    titleSize: 13,
    axisLabelSize: 11.5,
    axisSize: 10,
    legendSize: 10,
    legendTitleSize: 11,
    pSize: 10,
    yLabel: 'OS rate',
    xLabel: '',
    yMin: 0, yMax: 1.05,
    xMin: 0, xMax: 0,            // 0 = 自动
    lineWidth: 1.4,
    censorSize: 5,
    showCensor: true,
    showCI: false,
    ciOpacity: 0.16,
    showP: true,
    pPos: 'bl',
    showLegend: true,
    legendPos: 'tr',
    legendTitle: 'Cells',
    highFirst: true,
    xTicks: 6,
    highLabel: 'High',
    lowLabel: 'Low',
    colors: ['#1414F0', '#F8615A', '#3DAE5A', '#B07BD6', '#E8A33D', '#7A7A7A'],
    bg: '#FFFFFF',
    axisColor: '#333333',
    grid: false,
  };

  /* ------------------------------ 出图 ------------------------------ */
  function render(g, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const groups = g.groups;
    const W = Math.max(300, Math.round(Number(st.width) > 0 ? Number(st.width) : 520));
    const H = Math.max(240, Math.round(Number(st.height) > 0 ? Number(st.height) : 470));
    const titleH = st.title ? st.titleSize + 12 : 0;

    /* 轴范围 */
    /* 横轴要包含删失时间：最后一个事件之后往往还有大量随访（本例事件到 103 月、
     * 随访到 150 月），只按事件时间定轴会把右半段砍掉。 */
    const tAll = [];
    groups.forEach((x) => {
      x.fit.pts.forEach((q) => tAll.push(q.t));
      x.fit.censor.forEach((q) => tAll.push(q.t));
      tAll.push.apply(tAll, x.time);
    });
    const xMaxAuto = Math.max.apply(null, tAll) * 1.02 || 1;
    const xMax = Number(st.xMax) > 0 ? Number(st.xMax) : xMaxAuto;
    const yMin = isFinite(st.yMin) ? Number(st.yMin) : 0;
    const yMax = Number(st.yMax) > 0 ? Number(st.yMax) : 1.05;

    const xTicks = niceTicks(0, xMax, st.xTicks || 6);
    const yTicks = [];
    const yStep = yMax <= 1.05 ? 0.2 : null;
    if (yStep) { for (let v = 0; v <= yMax + 1e-9; v += yStep) yTicks.push(Math.round(v * 100) / 100); }
    else niceTicks(yMin, yMax, 5).forEach((v) => yTicks.push(v));

    const padL = st.pad + 10 + Math.max.apply(null, yTicks.map((v) => textW(v.toFixed(1), st.axisSize))) + 8;
    const padB = st.pad + st.axisSize + 8 + st.axisLabelSize + 10;
    const padT = st.pad + titleH + 6;
    const padR = st.pad + 12;
    const plotW = Math.max(80, W - padL - padR);
    const plotH = Math.max(80, H - padT - padB);
    const X = (t) => padL + (t / (xMax || 1)) * plotW;
    const Y = (s) => padT + plotH - ((s - yMin) / ((yMax - yMin) || 1)) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(st.font) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');

    if (st.title) {
      p.push('<text x="' + r1(W / 2) + '" y="' + r1(st.pad + st.titleSize) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="#222222" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* 网格 */
    if (st.grid) {
      xTicks.forEach((t) => p.push('<line x1="' + r1(X(t)) + '" y1="' + r1(padT) + '" x2="' + r1(X(t))
        + '" y2="' + r1(padT + plotH) + '" stroke="#EDEDED" stroke-width="0.8"/>'));
      yTicks.forEach((v) => p.push('<line x1="' + r1(padL) + '" y1="' + r1(Y(v)) + '" x2="' + r1(padL + plotW)
        + '" y2="' + r1(Y(v)) + '" stroke="#EDEDED" stroke-width="0.8"/>'));
    }

    /* 坐标轴（theme_classic 风格：只有左、下两条线） */
    p.push('<line x1="' + r1(padL) + '" y1="' + r1(padT) + '" x2="' + r1(padL) + '" y2="' + r1(padT + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + r1(padL) + '" y1="' + r1(padT + plotH) + '" x2="' + r1(padL + plotW) + '" y2="'
      + r1(padT + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    yTicks.forEach((v) => {
      p.push('<line x1="' + r1(padL - 4) + '" y1="' + r1(Y(v)) + '" x2="' + r1(padL) + '" y2="' + r1(Y(v))
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      const yLab = yStep ? v.toFixed(1) : fmtNum(v);
      p.push('<text x="' + r1(padL - 6) + '" y="' + r1(Y(v) + st.axisSize * 0.35) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="end">' + yLab + '</text>');
    });
    xTicks.forEach((t) => {
      p.push('<line x1="' + r1(X(t)) + '" y1="' + r1(padT + plotH) + '" x2="' + r1(X(t)) + '" y2="'
        + r1(padT + plotH + 4) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      p.push('<text x="' + r1(X(t)) + '" y="' + r1(padT + plotH + 6 + st.axisSize) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + fmtNum(t) + '</text>');
    });
    /* 轴标题 */
    const xLab = st.xLabel || (g.data.timeUnit === 'year' ? 'Years' : 'Months');
    p.push('<text x="' + r1(padL + plotW / 2) + '" y="' + r1(H - st.pad + 2) + '" font-size="' + st.axisLabelSize
      + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">' + esc(xLab) + '</text>');
    p.push('<text x="' + r1(st.pad + st.axisLabelSize * 0.2) + '" y="' + r1(padT + plotH / 2)
      + '" font-size="' + st.axisLabelSize + '" fill="' + esc(st.axisColor) + '" text-anchor="middle" transform="rotate(-90 '
      + r1(st.pad + st.axisLabelSize * 0.2) + ' ' + r1(padT + plotH / 2) + ')">' + esc(st.yLabel) + '</text>');

    /* 曲线：先画置信带（垫底），再画阶梯线，最后画删失标记 */
    const colorOf = (k) => st.colors[k % st.colors.length];
    const stepPath = (pts, from) => {
      /* 起点 (0, 1) → 每个事件时点水平走到 t、垂直落到 s */
      let d = 'M' + r2(X(0)) + ' ' + r2(Y(from));
      pts.forEach((q) => {
        d += 'H' + r2(X(q.t)) + 'V' + r2(Y(q.s));
      });
      /* 最后一个事件之后曲线是水平的，要补到轴右端，否则线是断的 */
      return d + 'H' + r2(X(xMax));
    };
    if (st.showCI) {
      groups.forEach((x, k) => {
        const pts = x.fit.pts;
        if (!pts.length) return;
        /* 上边界从左到右 → 最右侧垂直下到下限 → 下边界从右到左 → 闭合 */
        let d = 'M' + r2(X(0)) + ' ' + r2(Y(1));
        pts.forEach((q) => { d += 'H' + r2(X(q.t)) + 'V' + r2(Y(q.hi)); });
        d += 'H' + r2(X(xMax));
        const last = pts[pts.length - 1];
        d += 'V' + r2(Y(last.lo));
        for (let i = pts.length - 1; i >= 0; i--) {
          d += 'H' + r2(X(pts[i].t)) + 'V' + r2(Y(pts[i].lo));
        }
        d += 'H' + r2(X(0)) + 'Z';
        p.push('<path d="' + d + '" fill="' + esc(colorOf(k)) + '" fill-opacity="' + st.ciOpacity
          + '" stroke="none"/>');
      });
    }
    groups.forEach((x, k) => {
      const col = esc(colorOf(k));
      p.push('<path d="' + stepPath(x.fit.pts, 1) + '" fill="none" stroke="' + col
        + '" stroke-width="' + st.lineWidth + '" stroke-linejoin="round"/>');
      if (st.showCensor) {
        x.fit.censor.forEach((c) => {
          const cx = X(c.t), cy = Y(c.s);
          const h = st.censorSize / 2;
          p.push('<path d="M' + r2(cx - h) + ' ' + r1(cy) + 'H' + r2(cx + h) + 'M' + r2(cx) + ' ' + r1(cy - h)
            + 'V' + r1(cy + h) + '" stroke="' + col + '" stroke-width="1.1" fill="none"/>');
        });
      }
    });

    /* p 值 */
    if (st.showP && g.lr) {
      const txt = 'p=' + fmtP(g.lr.p);
      const x = st.pPos.indexOf('l') >= 0 ? padL + 10 : padL + plotW - textW(txt, st.pSize) - 10;
      const y = st.pPos.indexOf('b') >= 0 ? padT + plotH - 14 : padT + st.pSize + 8;
      p.push('<text x="' + r1(x) + '" y="' + r1(y) + '" font-size="' + st.pSize
        + '" fill="' + esc(st.axisColor) + '">' + esc(txt) + '</text>');
    }

    /* 图例 */
    if (st.showLegend) {
      /* 数值分组时图例把 High 放上面（与原平台一致）；分类分组按水平顺序 */
      const orderIdx = (g.method === 'cat' || !st.highFirst)
        ? groups.map((_, k) => k) : groups.map((_, k) => groups.length - 1 - k);
      const items = orderIdx.map((k) => ({
        label: (k === 0 ? st.lowLabel : k === 1 ? st.highLabel : groups[k].name) + ' (n = ' + groups[k].n + ')',
        color: colorOf(k),
      }));
      const lw = Math.max.apply(null, items.map((it) => textW(it.label, st.legendSize))) + 26;
      const lh = st.legendTitleSize + 6 + items.length * (st.legendSize + 5);
      let lx = padL + plotW - lw - 6, ly = padT + 6;
      if (st.legendPos.indexOf('l') >= 0) lx = padL + 8;
      if (st.legendPos.indexOf('b') >= 0) ly = padT + plotH - lh - 6;
      p.push('<text x="' + r1(lx) + '" y="' + r1(ly + st.legendTitleSize) + '" font-size="' + st.legendTitleSize
        + '" font-weight="600" fill="#222222">' + esc(st.legendTitle) + '</text>');
      let yy = ly + st.legendTitleSize + 10;
      items.forEach((it) => {
        p.push('<line x1="' + r1(lx) + '" y1="' + r1(yy - 3) + '" x2="' + r1(lx + 14) + '" y2="' + r1(yy - 3)
          + '" stroke="' + esc(it.color) + '" stroke-width="' + Math.max(1.2, st.lineWidth) + '"/>');
        p.push('<text x="' + r1(lx + 18) + '" y="' + r1(yy) + '" font-size="' + st.legendSize
          + '" fill="#333333">' + esc(it.label) + '</text>');
        yy += st.legendSize + 5;
      });
    }

    p.push('</svg>');
    return { svg: p.join(''), width: W, height: H, xMax: xMax };
  }

  /* ------------------------------ 导出 ------------------------------ */
  const toCsv = (g) => {
    const lines = ['Group,Time,Survival,CI_low,CI_high,AtRisk,Events'];
    g.groups.forEach((x) => {
      lines.push([x.name, 0, 1, '', '', x.n, x.events].join(','));
      x.fit.pts.forEach((q) => {
        lines.push([x.name, fmtNum(q.t), q.s.toFixed(5), q.lo.toFixed(5), q.hi.toFixed(5), q.nRisk, q.d].join(','));
      });
    });
    return lines.join('\n');
  };

  const summaryCsv = (g) => {
    const lines = ['Group,N,Events,Median_survival'];
    g.groups.forEach((x) => lines.push([x.name, x.n, x.events, x.fit.median == null ? 'NR' : fmtNum(x.fit.median)].join(',')));
    if (g.lr) {
      lines.push('');
      lines.push('log-rank chi2,' + g.lr.chi2.toFixed(4));
      lines.push('log-rank p,' + g.lr.p.toExponential(4));
    }
    if (g.hr) lines.push('HR(High vs Low),' + g.hr.est.toFixed(4) + ',' + g.hr.lo.toFixed(4) + ',' + g.hr.hi.toFixed(4));
    if (g.cut != null) lines.push('cut,' + g.cut);
    return lines.join('\n');
  };

  root.KM = {
    DEFAULT_OPTS, DEFAULT_STYLE,
    parse, groupify, kmFit, logRank, maxstatCut, coxUni, render,
    toCsv, summaryCsv, fmtNum, fmtP, textW, median, chi2SF1,
  };
}(typeof window !== 'undefined' ? window : globalThis));
