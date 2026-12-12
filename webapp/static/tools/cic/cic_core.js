/* 临床影响曲线（Clinical Impact Curve, CIC）：阈概率下「被判为高风险的人数」与「其中真正发生事件的人数」
 *
 * 这张图是决策曲线（DCA）的兄弟：DCA 看净收益，CIC 看「按这个阈值拦人，会拦下多少人、拦住的人里有多少是真的」。
 * 做法：先拟合一个风险模型得到每人的预测概率，再沿阈值 0→1 扫描，
 *   Number high risk        = #{p̂ ≥ t}        换算成每 1000 人
 *   Number high risk with event = #{p̂ ≥ t 且结局=1}
 * 周围细线是二项比例的 95% Wilson 区间（不随机，所以用解析区间而不是 bootstrap，结果可复现）。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 700,
    height: 420,
    pad: { l: 66, r: 26, t: 26, b: 52 },
    font: 'Arial',
    fontSize: 9,
    axisSize: 9,
    axisColor: '#333333',
    tickLen: 4,
    lineWidth: 1.6,
    ciWidth: 0.8,
    showCI: true,
    ciOpacity: 0.55,
    showGrid: false,
    gridColor: '#EFEFEF',
    showLegend: true,
    legendPos: 'tl',
    legendSize: 9,
    legendBox: 9,
    highColor: '#EC3022',
    eventColor: '#D8DB24',
    highDash: '',
    eventDash: '5 3',
    /* 标题 */
    title: '',
    titleSize: 14,
    titleColor: '#1c2230',
    xTitle: 'High Risk Threshold',
    yTitle: 'Number',
    background: '#FFFFFF',
  };

  const DEFAULT_OPTS = {
    outcome: 'Cancer',
    pred: 'ALL',            // 'ALL' = 用除结局外的全部列；也可指定单列
    scale: 0,               // 0 = 用实际人数；填 1000 则换算成 per 1000
    step: 0.01,
    z: 1.96,
  };

  /* ------------------------------ 工具 ------------------------------ */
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
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function solve(A, b) {
    const n = b.length;
    const M = A.map((row, i) => row.slice().concat([b[i]]));
    for (let c = 0; c < n; c++) {
      let piv = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      if (Math.abs(M[piv][c]) < 1e-12) return null;
      if (piv !== c) { const t = M[piv]; M[piv] = M[c]; M[c] = t; }
      const d = M[c][c];
      for (let k = c; k <= n; k++) M[c][k] /= d;
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const f = M[r][c];
        if (!f) continue;
        for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k];
      }
    }
    return M.map((row) => row[n]);
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    if (!rows || rows.length < 20) throw new Error('样本太少（<20 行），CIC 没有意义');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const oi = head.findIndex((h) => h.toLowerCase() === String(o.outcome).toLowerCase());
    if (oi < 0) throw new Error('找不到结局列「' + o.outcome + '」（当前列名：' + head.join('、') + '）');

    let preds;
    if (String(o.pred).toUpperCase() === 'ALL') {
      preds = head.map((h, i) => ({ name: h, idx: i })).filter((c) => c.idx !== oi && c.name);
    } else {
      const pi = head.findIndex((h) => h.toLowerCase() === String(o.pred).toLowerCase());
      if (pi < 0) throw new Error('找不到预测变量「' + o.pred + '」');
      preds = [{ name: head[pi], idx: pi }];
    }
    if (!preds.length) throw new Error('除结局列外没有可用的预测变量');

    const X = [], y = [];
    let dropped = 0;
    rows.slice(1).forEach((r) => {
      if (!r || !r.length) return;
      const out = num(r[oi]);
      if (!isFinite(out)) { dropped += 1; return; }
      const vals = preds.map((c) => num(r[c.idx]));
      if (vals.some((v) => !isFinite(v))) { dropped += 1; return; }
      X.push(vals);
      y.push(out > 0 ? 1 : 0);
    });
    if (X.length < 20) throw new Error('剔除缺失后样本不足 20 行');
    const events = y.reduce((a, b) => a + b, 0);
    if (events < 5) throw new Error('事件数太少（' + events + '），模型与曲线都不稳');
    if (events === X.length) throw new Error('结局列只有一个取值，无法建模');
    return {
      X, y, n: X.length, events, p: preds.length,
      predNames: preds.map((c) => c.name),
      outcome: head[oi], names: head, dropped,
    };
  }

  /* ------------------------------ Logistic ------------------------------ */
  /* 标准化 + IRLS；返回每人的预测概率（原始尺度） */
  function fitLogistic(X, y) {
    const n = X.length, p0 = X[0].length;
    const mu = [], sd = [];
    for (let j = 0; j < p0; j++) {
      let m = 0;
      for (let i = 0; i < n; i++) m += X[i][j];
      m /= n;
      let v = 0;
      for (let i = 0; i < n; i++) { const d = X[i][j] - m; v += d * d; }
      v /= n;
      mu.push(m); sd.push(Math.sqrt(v) || 1);
    }
    const Z = X.map((row) => [1].concat(row.map((val, j) => (val - mu[j]) / sd[j])));
    const p = p0 + 1;
    let b = new Array(p).fill(0);
    for (let iter = 0; iter < 60; iter++) {
      const g = new Array(p).fill(0);
      const H = Array.from({ length: p }, () => new Array(p).fill(0));
      for (let i = 0; i < n; i++) {
        const eta = b.reduce((s, v, k) => s + v * Z[i][k], 0);
        const m = 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, eta))));
        const w = Math.max(1e-6, m * (1 - m));
        const res = y[i] - m;
        for (let a = 0; a < p; a++) {
          g[a] += res * Z[i][a];
          for (let c = 0; c < p; c++) H[a][c] += w * Z[i][a] * Z[i][c];
        }
      }
      const step = solve(H, g);
      if (!step) throw new Error('Logistic Hessian 奇异：某个预测变量可能全同值，或数据完全分离');
      b = b.map((v, k) => v + step[k]);
      if (Math.max.apply(null, step.map(Math.abs)) < 1e-9) break;
    }
    const prob = Z.map((row) => {
      const eta = b.reduce((s, v, k) => s + v * row[k], 0);
      return 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, eta))));
    });
    /* 显示用的系数要还原到原始尺度：β_raw = b_j / sd_j，截距同理扣掉中心化项。
     * 不还原则 Age 会显示成 β=1.05（每岁 OR 2.9），那是标准化尺度，写进正文会闹笑话。 */
    const betaRaw = b.slice(1).map((v, j) => v / sd[j]);
    const interceptRaw = b[0] - betaRaw.reduce((acc, bj, j) => acc + bj * mu[j], 0);
    return { coef: b, betaRaw, interceptRaw, prob, mu, sd };
  }

  /* Wilson 区间：k/n 的 95% 可信范围（解析式，不用 bootstrap，换台机器结果一样） */
  function wilson(k, n, z) {
    if (!n) return [0, 0];
    const p = k / n;
    const z2 = z * z;
    const denom = 1 + z2 / n;
    const center = (p + z2 / (2 * n)) / denom;
    const half = (z * Math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom;
    return [Math.max(0, center - half), Math.min(1, center + half)];
  }

  /* ------------------------------ CIC 计算 ------------------------------ */
  function compute(data, opts) {
    const o = Object.assign({}, DEFAULT_OPTS, opts || {});
    const fit = fitLogistic(data.X, data.y);
    const prob = fit.prob;
    const n = data.n;
    const scale = Number(o.scale) > 0 ? Number(o.scale) : n;
    const step = Math.max(0.002, Math.min(0.05, Number(o.step) || 0.01));
    const z = Number(o.z) || 1.96;

    const curve = [];
    for (let t = 0; t <= 1 + 1e-9; t += step) {
      const tt = Math.min(1, Math.round(t * 1000) / 1000);
      let k1 = 0, k2 = 0;
      for (let i = 0; i < n; i++) {
        if (prob[i] >= tt) { k1 += 1; if (data.y[i] === 1) k2 += 1; }
      }
      const ci1 = wilson(k1, n, z);
      const ci2 = wilson(k2, n, z);
      curve.push({
        t: tt,
        high: k1 / n * scale,
        event: k2 / n * scale,
        highLo: ci1[0] * scale, highHi: ci1[1] * scale,
        evtLo: ci2[0] * scale, evtHi: ci2[1] * scale,
      });
    }
    const maxProb = Math.max.apply(null, prob);
    const minProb = Math.min.apply(null, prob);
    return {
      curve, fit, data, scale, n,
      events: data.events, maxProb, minProb,
      coef: fit.coef,
    };
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(res, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Math.max(360, Number(st.width) || DEFAULT_STYLE.width);
    const H = Math.max(240, Number(st.height) || DEFAULT_STYLE.height);
    const m = st.pad;
    const plotW = W - m.l - m.r;
    const plotH = H - m.t - m.b;

    let yMax = 0;
    res.curve.forEach((d) => { yMax = Math.max(yMax, d.high, d.highHi); });
    yMax = Math.max(yMax, res.scale * 0.1);
    /* y 轴取整到 200 的倍数，和原图的 0/200/…/1000 一致 */
    const stepY = yMax > 4000 ? 2000 : yMax > 1500 ? 500 : 200;
    const yHi = Math.ceil(yMax / stepY) * stepY;

    const X = (t) => m.l + t * plotW;
    const Y = (v) => m.t + plotH - (v / yHi) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');

    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(m.t - 8) + '" font-family="' + esc(family(st.font))
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    if (st.showGrid) {
      for (let v = 0; v <= yHi + 1e-9; v += stepY) {
        p.push('<line x1="' + m.l + '" y1="' + r2(Y(v)) + '" x2="' + r2(m.l + plotW) + '" y2="' + r2(Y(v))
          + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>');
      }
    }

    /* 坐标轴 */
    p.push('<line x1="' + m.l + '" y1="' + r2(m.t + plotH) + '" x2="' + r2(m.l + plotW) + '" y2="'
      + r2(m.t + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    for (let v = 0; v <= yHi + 1e-9; v += stepY) {
      p.push('<line x1="' + (m.l - st.tickLen) + '" y1="' + r2(Y(v)) + '" x2="' + m.l + '" y2="' + r2(Y(v))
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      p.push('<text x="' + (m.l - st.tickLen - 4) + '" y="' + r2(Y(v) + st.axisSize * 0.35)
        + '" font-family="' + esc(family(st.font)) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="end">' + esc(v.toLocaleString('en-US')) + '</text>');
    }
    /* y 轴标题：竖排（原图轴旁有一列竖字） */
    p.push('<text x="14" y="' + r2(m.t + plotH / 2) + '" font-family="' + esc(family(st.font))
      + '" font-size="' + (st.axisSize + 0.5) + '" fill="' + esc(st.axisColor) + '" text-anchor="middle"'
      + ' transform="rotate(-90 14 ' + r2(m.t + plotH / 2) + ')">' + esc(st.yTitle) + '</text>');

    /* x 轴刻度 0,0.2,…,1 */
    for (let i = 0; i <= 5; i++) {
      const t = i / 5;
      const xx = X(t);
      p.push('<line x1="' + r2(xx) + '" y1="' + r2(m.t + plotH) + '" x2="' + r2(xx) + '" y2="'
        + r2(m.t + plotH + st.tickLen) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      p.push('<text x="' + r2(xx) + '" y="' + r2(m.t + plotH + st.tickLen + st.axisSize + 3)
        + '" font-family="' + esc(family(st.font)) + '" font-size="' + st.axisSize
        + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">'
        + esc(i === 0 ? '0' : i === 5 ? '1' : t.toFixed(1)) + '</text>');
    }
    if (st.xTitle) {
      p.push('<text x="' + r2(m.l + plotW / 2) + '" y="' + r2(H - 8) + '" font-family="' + esc(family(st.font))
        + '" font-size="' + (st.axisSize + 0.5) + '" fill="' + esc(st.axisColor) + '" text-anchor="middle">'
        + esc(st.xTitle) + '</text>');
    }

    /* 曲线：先画置信带细线，再画主曲线，保证主线压在带上 */
    const path = (key) => res.curve.map((d, i) => (i ? 'L' : 'M') + r2(X(d.t)) + ' ' + r2(Y(d[key]))).join('');
    if (st.showCI) {
      [['highLo', st.highColor, st.highDash], ['highHi', st.highColor, st.highDash],
        ['evtLo', st.eventColor, st.eventDash], ['evtHi', st.eventColor, st.eventDash]].forEach((cf) => {
        p.push('<path d="' + path(cf[0]) + '" fill="none" stroke="' + esc(cf[1]) + '" stroke-width="'
          + st.ciWidth + '" stroke-opacity="' + st.ciOpacity + '"'
          + (cf[2] ? ' stroke-dasharray="' + cf[2] + '"' : '') + '/>');
      });
    }
    p.push('<path d="' + path('high') + '" fill="none" stroke="' + esc(st.highColor) + '" stroke-width="'
      + st.lineWidth + '"' + (st.highDash ? ' stroke-dasharray="' + st.highDash + '"' : '') + '/>');
    p.push('<path d="' + path('event') + '" fill="none" stroke="' + esc(st.eventColor) + '" stroke-width="'
      + st.lineWidth + '"' + (st.eventDash ? ' stroke-dasharray="' + st.eventDash + '"' : '') + '/>');

    /* 图例：原图用实心方块 + 文字，放在左上角 */
    if (st.showLegend) {
      const items = [
        { c: st.highColor, t: 'Number high risk' },
        { c: st.eventColor, t: 'Number high risk with event' },
      ];
      const lw = Math.max.apply(null, items.map((it) => textW(it.t, st.legendSize))) + st.legendBox + 8;
      const lh = items.length * (st.legendBox + 7);
      let lx = m.l + 8, ly = m.t + 6;
      if (st.legendPos === 'tr') lx = m.l + plotW - lw - 6;
      if (st.legendPos === 'bl') ly = m.t + plotH - lh - 6;
      if (st.legendPos === 'br') { lx = m.l + plotW - lw - 6; ly = m.t + plotH - lh - 6; }
      items.forEach((it, i) => {
        const yy = ly + i * (st.legendBox + 7);
        p.push('<rect x="' + r2(lx) + '" y="' + r2(yy) + '" width="' + st.legendBox + '" height="'
          + st.legendBox + '" fill="' + esc(it.c) + '"/>');
        p.push('<text x="' + r2(lx + st.legendBox + 5) + '" y="' + r2(yy + st.legendBox * 0.82)
          + '" font-family="' + esc(family(st.font)) + '" font-size="' + st.legendSize
          + '" fill="#333333">' + esc(it.t) + '</text>');
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(res) {
    const lines = ['threshold,number_high_risk,high_lo,high_hi,number_high_risk_with_event,event_lo,event_hi'];
    res.curve.forEach((d) => {
      lines.push([d.t.toFixed(3), d.high.toFixed(2), d.highLo.toFixed(2), d.highHi.toFixed(2),
        d.event.toFixed(2), d.evtLo.toFixed(2), d.evtHi.toFixed(2)].join(','));
    });
    lines.push('');
    lines.push('n,' + res.n);
    lines.push('events,' + res.events);
    lines.push('scale,' + res.scale);
    lines.push('predictors,' + res.data.predNames.join('+'));
    lines.push('max_pred_prob,' + res.maxProb.toFixed(4));
    return lines.join('\n');
  }

  root.CIC = {
    DEFAULT_STYLE, DEFAULT_OPTS,
    parse, compute, render, toCsv, wilson, textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
