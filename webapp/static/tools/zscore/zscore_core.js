/* Z-score 图核心：解析 + 计算 + SVG 出图
 *
 * 计算口径（与组学平台的 Z-score 图一致）：
 *   z_ij = (x_ij − mean_i(对照)) / sd_i(对照)     i=代谢物，j=样本
 * 对照 = 比较组文件的「第二列」；第一列是被比较的组。
 * 例：比较组文件写 B, A → 第一列 B、第二列 A → A 作对照，B 的 z 值整体偏移。
 * sd 用样本标准差（ddof=1）；对照组只有 2 个样本或 sd=0 时，z 置 0 并在结果里标注，避免 Infinity 画出图外。
 */
(function (root) {
  'use strict';

  const PALETTE = ['#E4572E', '#4C72B0', '#55A868', '#8172B3', '#DD8452', '#937860', '#DA8BC3'];

  const DEFAULT_PARAMS = {
    controlGroup: '',      // 空=用比较组文件的第二列
    transform: 'none',     // none | log10 | log2
    sortBy: 'input',       // input | effect
    clipZ: 0,              // >0 时把 |z| 截断到该值（防止极端 sd 把图拉爆）
  };

  const DEFAULT_STYLE = {
    width: 760,
    height: 760,
    colors: {},
    pointSize: 6.5,
    pointAlpha: 0.9,
    jitter: 0.62,          // 行内抖动幅度（占行距比例，0=全叠在中心）
    showMean: false,       // 每组均值短线
    meanWidth: 2,
    zeroLine: true,
    grid: true,
    gridColor: '#ECEFF5',
    title: '',
    titleSize: 18,
    xLab: 'Z-score',
    yLab: '',
    axisSize: 15,
    tickSize: 12,
    legSize: 13,
    font: 'Arial',
  };

  function num(v) {
    if (typeof v === 'number') return v;
    if (v == null) return NaN;
    const s = String(v).trim().replace(/,/g, '').replace(/[−–]/g, '-');
    if (!s || s === '-' || /^(na|nan|null)$/i.test(s)) return NaN;
    return Number(s);
  }
  function transformValue(v, mode) {
    if (!isFinite(v)) return NaN;
    if (mode === 'log10') return v > 0 ? Math.log10(v) : NaN;
    if (mode === 'log2') return v > 0 ? Math.log2(v) : NaN;
    return v;
  }
  function mean(a) { return a.reduce((s, v) => s + v, 0) / a.length; }
  function sd(a) {
    if (a.length < 2) return NaN;
    const mu = mean(a);
    return Math.sqrt(a.reduce((s, v) => s + (v - mu) ** 2, 0) / (a.length - 1));
  }

  /* ---------------- 计算 ---------------- */
  function analyze(data, paramsIn) {
    const params = Object.assign({}, DEFAULT_PARAMS, paramsIn || {});
    const { ids, samples, X, groupOf, compare } = data;
    const groups = samples.map((s) => groupOf[s] || 'NA');
    const uniq = Array.from(new Set(groups));
    if (uniq.length < 2) throw new Error('分组只有 1 组，Z-score 需要至少两组');

    const first = compare && compare[0] ? String(compare[0]).trim() : uniq[0];
    const second = compare && compare[1] ? String(compare[1]).trim() : uniq[1];
    const control = params.controlGroup || second;
    const caseG = control === second ? first : second;
    if (uniq.indexOf(control) < 0) throw new Error('比较组里的「' + control + '」在分组表中不存在');

    const ctrlIdx = samples.map((s, i) => (groups[i] === control ? i : -1)).filter((i) => i >= 0);
    const caseIdx = samples.map((s, i) => (groups[i] === caseG ? i : -1)).filter((i) => i >= 0);
    if (ctrlIdx.length < 2) throw new Error('对照组「' + control + '」只有 ' + ctrlIdx.length + ' 个样本，算不出标准差');

    const warn = [];
    if (ctrlIdx.length < 3) warn.push('对照组「' + control + '」仅 ' + ctrlIdx.length + ' 个样本，标准差很不稳定，z 值会被放大。');

    const nF = ids.length;
    const Z = [];
    const mus = [], sds = [];
    let flat = 0;
    for (let i = 0; i < nF; i++) {
      const row = X[i].map((v) => transformValue(v, params.transform));
      const ctrlVals = ctrlIdx.map((j) => row[j]).filter((v) => isFinite(v));
      const mu = ctrlVals.length ? mean(ctrlVals) : NaN;
      const s = sd(ctrlVals);
      mus.push(mu); sds.push(s);
      const zr = row.map((v) => {
        if (!isFinite(v) || !isFinite(mu)) return NaN;
        if (!isFinite(s) || s === 0) { flat += 1; return 0; }
        let z = (v - mu) / s;
        if (params.clipZ > 0) z = Math.max(-params.clipZ, Math.min(params.clipZ, z));
        return z;
      });
      Z.push(zr);
    }
    if (flat) warn.push(flat + ' 个点因对照组标准差为 0 被置为 z=0（该代谢物在对照组内无变异）');

    // 排序：输入顺序 or 按组间平均差异
    let order = ids.map((_, i) => i);
    if (params.sortBy === 'effect') {
      const score = ids.map((_, i) => {
        const a = ctrlIdx.map((j) => Z[i][j]).filter(isFinite);
        const b = caseIdx.map((j) => Z[i][j]).filter(isFinite);
        return (b.length && a.length) ? Math.abs(mean(b) - mean(a)) : 0;
      });
      order = order.slice().sort((x, y) => score[y] - score[x]);
    }

    const all = [];
    Z.forEach((r) => r.forEach((v) => { if (isFinite(v)) all.push(v); }));
    return {
      ids, samples, groups, Z, order, mus, sds,
      control, caseG, first, second,
      nCtrl: ctrlIdx.length, nCase: caseIdx.length,
      zMin: all.length ? Math.min.apply(null, all) : -1,
      zMax: all.length ? Math.max.apply(null, all) : 1,
      params, warn,
    };
  }

  /* ---------------- 出图 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x + ' ' + y + ')"' : '';
    return '<text x="' + (Math.round(x * 10) / 10) + '" y="' + (Math.round(y * 10) / 10) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + o.size + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(text) + '</text>';
  }
  function fmtTick(v) {
    const a = Math.abs(v);
    if (a === 0) return '0';
    if (a >= 1000) return v.toExponential(0).replace('e+', 'e');
    let s = a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : v.toFixed(2);
    return s.replace(/\.?0+$/, '');
  }
  function niceTicks(min, max, n) {
    n = n || 6;
    if (!isFinite(min) || !isFinite(max) || min === max) { min -= 1; max += 1; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push({ v: Math.abs(v) < step / 1e6 ? 0 : v, l: fmtTick(v) });
    return { ticks, lo, hi };
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u3400-\u9FFF]/.test(ch) ? size : size * 0.55;
    return w;
  }

  function colorOf(style, groups, g) {
    if (style.colors && style.colors[g]) return style.colors[g];
    return PALETTE[groups.indexOf(g) % PALETTE.length];
  }

  function render(res, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Math.max(420, Math.round(Number(st.width) || 900));
    const H = Math.max(320, Math.round(Number(st.height) || 900));
    const nF = res.ids.length;
    const maxIdW = Math.max.apply(null, res.ids.map((s) => textW(s, st.tickSize)));
    const pad = {
      l: Math.min(W * 0.32, Math.max(56, maxIdW + 18)),
      r: Math.max(90, W * 0.11),
      t: Math.max(30, st.title ? st.titleSize * 2.2 : 24),
      b: Math.round(H * 0.10) + st.tickSize,
    };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;

    const padX = Math.max(0.5, (res.zMax - res.zMin) * 0.05);
    const tx = niceTicks(res.zMin - padX, res.zMax + padX, 6);
    const X = (v) => x0 + (Math.max(v, tx.lo) - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
    const rowH = (y0 - y1) / Math.max(1, nF);
    const Yc = (row) => y1 + rowH * (row + 0.5);
    const Y = (row, off) => Yc(row) + off * rowH;

    let s = '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';

    // 网格
    if (st.grid) {
      tx.ticks.forEach((t) => {
        const x = X(t.v);
        s += '<line x1="' + x + '" y1="' + y1 + '" x2="' + x + '" y2="' + y0 + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"></line>';
      });
      if (!st.zeroLine && nF <= 60) {
        // 行分隔线仅在关掉零线时给，避免线条过密
        for (let r = 1; r < nF; r++) {
          s += '<line x1="' + x0 + '" y1="' + (Yc(r) - rowH / 2) + '" x2="' + x1 + '" y2="' + (Yc(r) - rowH / 2)
            + '" stroke="#F4F6FA" stroke-width="1"></line>';
        }
      }
    }
    // 零线
    if (st.zeroLine && tx.lo <= 0 && tx.hi >= 0) {
      s += '<line x1="' + X(0) + '" y1="' + y1 + '" x2="' + X(0) + '" y2="' + y0
        + '" stroke="#B9C0CC" stroke-width="1.2" stroke-dasharray="6 4"></line>';
    }

    // 点：先按组内样本排序，再给每组一个错位，避免同一行完全重叠
    const groups = Array.from(new Set(res.groups));
    const offsets = {};
    groups.forEach((g, gi) => {
      const idx = res.samples.map((s2, i) => (res.groups[i] === g ? i : -1)).filter((i) => i >= 0);
      const span = Math.min(st.jitter, 1.6);
      const gShift = groups.length > 1 ? (gi - (groups.length - 1) / 2) * (span / groups.length) * 0.9 : 0;
      idx.forEach((j, k) => {
        const t = idx.length > 1 ? (k / (idx.length - 1) - 0.5) : 0;
        offsets[j] = gShift + t * span * 0.55;
      });
    });

    res.order.forEach((fi, row) => {
      res.samples.forEach((sample, j) => {
        const z = res.Z[fi][j];
        if (!isFinite(z)) return;
        const cx = X(z), cy = Y(row, offsets[j]);
        s += '<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + st.pointSize
          + '" fill="' + colorOf(st, groups, res.groups[j]) + '" fill-opacity="' + st.pointAlpha + '"><title>'
          + esc(res.ids[fi] + ' | ' + sample + '（' + res.groups[j] + '） | z=' + z.toFixed(2))
          + '</title></circle>';
      });
      if (st.showMean) {
        groups.forEach((g) => {
          const idx = res.samples.map((s2, i) => (res.groups[i] === g ? i : -1)).filter((i) => i >= 0);
          const vals = idx.map((j) => res.Z[fi][j]).filter(isFinite);
          if (!vals.length) return;
          const m = mean(vals);
          const x = X(m);
          s += '<line x1="' + (x - 6) + '" y1="' + Yc(row) + '" x2="' + (x + 6) + '" y2="' + Yc(row)
            + '" stroke="' + colorOf(st, groups, g) + '" stroke-width="' + st.meanWidth + '"></line>';
        });
      }
    });

    // 坐标框
    s += '<rect x="' + x0 + '" y="' + y1 + '" width="' + (x1 - x0) + '" height="' + (y0 - y1)
      + '" fill="none" stroke="#9AA3B2" stroke-width="1.3"></rect>';

    // x 轴刻度
    tx.ticks.forEach((t) => {
      const x = X(t.v);
      s += '<line x1="' + x + '" y1="' + y0 + '" x2="' + x + '" y2="' + (y0 + 5) + '" stroke="#9AA3B2" stroke-width="1.2"></line>'
        + T(x, y0 + st.tickSize + 8, t.l, { anchor: 'middle', size: st.tickSize, fill: '#4A5262', font: st.font });
    });

    // y 轴代谢物名（行数多时自动抽稀，避免文字叠在一起）
    const step = Math.max(1, Math.ceil((st.tickSize + 3) / rowH));
    res.order.forEach((fi, row) => {
      if (row % step !== 0) return;
      s += T(x0 - 8, Yc(row) + st.tickSize * 0.36, res.ids[fi],
        { anchor: 'end', size: st.tickSize, fill: '#4A5262', font: st.font });
    });

    // 轴标题
    s += T((x0 + x1) / 2, y0 + st.tickSize * 2.4 + 10, st.xLab || '', { anchor: 'middle', size: st.axisSize, fill: '#26303F', font: st.font });
    if (st.yLab) {
      s += T(x0 - maxIdW - 26, (y0 + y1) / 2, st.yLab, { anchor: 'middle', size: st.axisSize, fill: '#26303F', font: st.font, rotate: -90 });
    }

    if (st.title) {
      s += T(W / 2, Math.max(st.titleSize + 6, pad.t * 0.62), st.title,
        { anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1C2230', font: st.font });
    }

    // 图例
    const lx = x1 + Math.round(W * 0.03);
    groups.forEach((g, gi) => {
      const y = y1 + st.legSize * (1.4 + gi * 1.6);
      const n = res.samples.filter((s2, i) => res.groups[i] === g).length;
      s += '<circle cx="' + (lx + 4) + '" cy="' + (y - 4) + '" r="' + (st.legSize * 0.42) + '" fill="'
        + colorOf(st, groups, g) + '"></circle>'
        + T(lx + 14, y, g + '  n=' + n, { size: st.legSize, fill: '#3A4252', font: st.font });
    });

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">' + s + '</svg>';
  }

  function toCsv(res) {
    const head = ['id'].concat(res.samples).join(',');
    const body = res.ids.map((id, i) => [id].concat(res.Z[i].map((v) => (isFinite(v) ? v.toFixed(6) : ''))).join(','));
    return '\ufeff' + [head].concat(body).join('\n');
  }

  root.ZS = { analyze, render, toCsv, DEFAULT_PARAMS, DEFAULT_STYLE, PALETTE, transformValue, mean, sd, niceTicks };
})(typeof globalThis !== 'undefined' ? globalThis : this);
