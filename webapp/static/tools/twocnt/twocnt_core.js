/* 两组检验柱状图
 * 三张表：表达量矩阵 + 样本分组 + 比较组 → 每个比较组的差异物质上下调计数。
 * 参数：t / Wilcoxon、P 或 Q（BH）、阈值、log2FC 阈值、配对。
 * 输出：左竖柱 + 右横柱（UP 蓝 / DOWN 橙）。
 */
(function (root) {
  'use strict';

  const TESTS = [
    { id: 't_test', name: 't_test', note: '双样本 t 检验（合并方差）；勾选配对后改为配对 t 检验。' },
    { id: 'wilcox_test', name: 'wilcox_test', note: 'Mann-Whitney U；勾选配对后改为 Wilcoxon 符号秩（正态近似）。' },
  ];
  const STATS = [
    { id: 'p', name: 'P', note: '直接用原始 P 值判断显著性。' },
    { id: 'q', name: 'Q', note: 'P 值经 Benjamini-Hochberg（FDR）校正后判断，适合物质数多的场景。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 8, labelSize: 8.5,
    colorUp: '#3B33D6', colorDown: '#F0952E',
    width: 760, height: 420,
    barWidth: 0.34, showValue: true, valueSize: 7.5,
    showLegend: true, legendSize: 8,
    title: '', titleSize: 13, titleColor: '#1c2230',
    yTitle: 'Number', xTitle: 'Number',
    axisColor: '#333333', suffix: '_Metabo',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    if (v == null) return NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || s === '-' || s.toLowerCase() === 'na') return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function mean(a) { return a.reduce((s, v) => s + v, 0) / a.length; }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, v) => s + (v - m) * (v - m), 0) / (a.length - 1));
  }
  function tSF(t, df) {
    if (!(df > 0)) return 1;
    if (typeof CH !== 'undefined' && typeof CH.ibeta === 'function') return CH.ibeta(df / 2, 0.5, df / (df + t * t));
    return 1;
  }
  function rankArr(all) {
    const idx = all.map((v, i) => i).sort((i, j) => all[i] - all[j]);
    const r = new Array(all.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && all[idx[j + 1]] === all[idx[i]]) j++;
      for (let k = i; k <= j; k++) r[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    return r;
  }
  function mannWhitneyP(a, b) {
    const all = a.concat(b);
    const r = rankArr(all);
    let R1 = 0;
    for (let k = 0; k < a.length; k++) R1 += r[k];
    const U = R1 - a.length * (a.length + 1) / 2;
    const n1 = a.length, n2 = b.length, N = n1 + n2;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t * t * t - t; });
    const varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined') return 1;
    const z = Math.abs(U - n1 * n2 / 2) - 0.5;
    return Math.min(1, 2 * CH.normSF(Math.max(0, z) / Math.sqrt(varU)));
  }
  function wilcoxonP(a, b) {
    const d = [];
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      const x = a[i] - b[i];
      if (x !== 0) d.push(x);
    }
    const n = d.length;
    if (!n) return 1;
    const abs = d.map((v) => Math.abs(v));
    const rk = rankArr(abs);
    let Wp = 0;
    d.forEach((v, k) => { if (v > 0) Wp += rk[k]; });
    const mu = n * (n + 1) / 4;
    const counts = {};
    abs.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t * t * t - t; });
    const sig = Math.sqrt(n * (n + 1) * (2 * n + 1) / 24 - tie / 48);
    if (!(sig > 0) || typeof CH === 'undefined') return 1;
    const z = (Math.abs(Wp - mu) - 0.5) / sig;
    return Math.min(1, 2 * CH.normSF(Math.max(0, z)));
  }
  function bh(pv) {
    const m = pv.length;
    const order = pv.map((p, i) => i).sort((a, b) => pv[a] - pv[b]);
    const out = new Array(m);
    let run = 1;
    for (let k = m - 1; k >= 0; k--) {
      const idx = order[k];
      run = Math.min(run, pv[idx] * m / (k + 1));
      out[idx] = run;
    }
    return out;
  }

  /* 表二/表三常无表头：首行若都是已知样本名/组名，则视为数据 */
  function pairsOf(rows, known) {
    if (!rows || !rows.length) return [];
    const out = [];
    rows.forEach((r, i) => {
      if (!r || !r.length) return;
      const a = String(r[0] == null ? '' : r[0]).trim();
      const b = String(r[1] == null ? '' : r[1]).trim();
      if (!a || !b) return;
      if (i === 0 && known && !(known.has(a) && known.has(b))) return;   // 表头，跳过
      out.push([a, b]);
    });
    return out;
  }

  function compute(exprRows, groupRows, compRows, opt) {
    const o = opt || {};
    const test = o.test || 't_test';
    const useQ = o.stat === 'q';
    const alpha = isFinite(o.alpha) ? Number(o.alpha) : 0.05;
    const lfcCut = isFinite(o.log2fc) ? Number(o.log2fc) : 1;
    const paired = !!o.paired;

    if (!exprRows || exprRows.length < 3) throw new Error('数据一至少需要表头和两行物质');
    if (!groupRows || !groupRows.length) throw new Error('数据二（分组表）为空');
    if (!compRows || !compRows.length) throw new Error('数据三（比较组表）为空');

    const head = exprRows[0] || [];
    const samplesAll = head.slice(1).map((h) => String(h == null ? '' : h).trim());
    const sampleSet = new Set(samplesAll.filter(Boolean));
    const groups = pairsOf(groupRows, sampleSet);
    if (!groups.length) throw new Error('数据二没有解析出「样本-分组」对，请检查是否首列样本、次列分组');
    const s2g = {};
    groups.forEach(([s, g]) => { s2g[s] = g; });
    const comps = pairsOf(compRows, new Set(Object.values(s2g)));
    if (!comps.length) throw new Error('数据三没有解析出「实验组-对照组」对');

    const mids = [];
    const mat = {};
    exprRows.slice(1).forEach((r) => {
      if (!r || !r.length) return;
      const mid = String(r[0] == null ? '' : r[0]).trim();
      if (!mid) return;
      const v = samplesAll.map((_, i) => num(r[i + 1]));
      if (v.every((x) => !isFinite(x))) return;
      mids.push(mid);
      mat[mid] = v;
    });
    if (!mids.length) throw new Error('数据一没有有效数值');

    const detail = [];
    const summary = [];
    comps.forEach(([e, c]) => {
      const ei = [], ci = [];
      samplesAll.forEach((s, i) => {
        if (s2g[s] === e) ei.push(i);
        else if (s2g[s] === c) ci.push(i);
      });
      if (!ei.length || !ci.length) {
        summary.push({ name: e + 'vs' + c, up: 0, down: 0, total: 0, warn: '缺少样本' });
        return;
      }
      const pv = [];
      mids.forEach((mid) => {
        const a = ei.map((i) => mat[mid][i]).filter((x) => isFinite(x));
        const b = ci.map((i) => mat[mid][i]).filter((x) => isFinite(x));
        let p = 1;
        if (a.length >= 2 && b.length >= 2) {
          if (test === 'wilcox_test') p = paired ? wilcoxonP(a, b) : mannWhitneyP(a, b);
          else if (paired) {
            const d = [];
            for (let k = 0; k < Math.min(a.length, b.length); k++) d.push(a[k] - b[k]);
            const md = mean(d), sdd = sd(d);
            p = sdd > 0 ? tSF(Math.abs(md) / (sdd / Math.sqrt(d.length)), d.length - 1) : (md === 0 ? 1 : 0);
          } else {
            const n1 = a.length, n2 = b.length;
            const sp2 = ((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2);
            const se = Math.sqrt(sp2 * (1 / n1 + 1 / n2));
            p = se > 0 ? tSF(Math.abs(mean(a) - mean(b)) / se, n1 + n2 - 2) : (mean(a) === mean(b) ? 1 : 0);
          }
        }
        pv.push(Math.min(1, Math.max(0, p)));
      });
      const qv = useQ ? bh(pv) : pv;
      let up = 0, down = 0;
      mids.forEach((mid, k) => {
        const ei2 = ei.map((i) => mat[mid][i]).filter((x) => isFinite(x));
        const ci2 = ci.map((i) => mat[mid][i]).filter((x) => isFinite(x));
        const lfc = Math.log2(Math.max(mean(ei2), 1e-12) / Math.max(mean(ci2), 1e-12));
        const stat = useQ ? qv[k] : pv[k];
        const sig = stat < alpha && Math.abs(lfc) > lfcCut;
        detail.push({ comp: e + 'vs' + c, mid, lfc, p: pv[k], q: qv[k], sig, dir: sig ? (lfc > 0 ? 'UP' : 'DOWN') : '' });
        if (sig) { if (lfc > 0) up++; else down++; }
      });
      summary.push({ name: e + 'vs' + c, up, down, total: up + down });
    });

    return { summary, detail, test, useQ, alpha, lfcCut, paired, suffix: o.suffix == null ? '_Metabo' : o.suffix };
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.summary.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60"><text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(560, Number(st.width) || 880);
    const H = Math.max(300, Number(st.height) || 420);
    const n = data.summary.length;
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const mt = titleH + 18, mb = 46;
    const ml = 44, mrL = st.showLegend ? 62 : 12, gap = 54;
    const halfW = (W - ml - mrL - gap) / 2;
    const plotH = Math.max(120, H - mt - mb);
    const labels = data.summary.map((s) => s.name + (st.suffix || ''));
    const maxV = Math.max(1, ...data.summary.map((s) => Math.max(s.up, s.down)));
    const topV = maxV * 1.18;
    const bw = halfW / (n + 0.5) * Number(st.barWidth) * 2;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    const yOf = (v) => mt + plotH - v / topV * plotH;
    const ticks = (function () {
      const step = Math.max(1, Math.ceil(topV / 6));
      const out = [];
      for (let v = 0; v <= topV; v += step) out.push(v);
      return out;
    })();

    /* 左：竖向并排柱 */
    ticks.forEach((t) => {
      p.push('<text x="' + (ml - 6) + '" y="' + r2(yOf(t) + st.fontSize * 0.35) + '" font-size="'
        + st.fontSize + '" fill="#333333" text-anchor="end">' + t + '</text>');
    });
    p.push('<line x1="' + ml + '" y1="' + r2(mt) + '" x2="' + ml + '" y2="' + r2(mt + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + ml + '" y1="' + r2(mt + plotH) + '" x2="' + r2(ml + halfW) + '" y2="'
      + r2(mt + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    data.summary.forEach((s, i) => {
      const slot = halfW / n;
      const cx = ml + slot * (i + 0.5);
      const hw = bw / 2;
      const yD = yOf(s.down), yU = yOf(s.up);
      p.push('<rect x="' + r2(cx - hw - 1) + '" y="' + r2(yD) + '" width="' + r2(hw - 1) + '" height="'
        + r2(mt + plotH - yD) + '" fill="' + esc(st.colorDown) + '"/>');
      p.push('<rect x="' + r2(cx + 1) + '" y="' + r2(yU) + '" width="' + r2(hw - 1) + '" height="'
        + r2(mt + plotH - yU) + '" fill="' + esc(st.colorUp) + '"/>');
      if (st.showValue) {
        p.push('<text x="' + r2(cx - hw / 2 - 1) + '" y="' + r2(yD - 2) + '" font-size="' + st.valueSize
          + '" fill="#333333" text-anchor="middle">' + s.down + '</text>');
        p.push('<text x="' + r2(cx + hw / 2 + 1) + '" y="' + r2(yU - 2) + '" font-size="' + st.valueSize
          + '" fill="#333333" text-anchor="middle">' + s.up + '</text>');
      }
      const lx = cx, ly = mt + plotH + 12;
      p.push('<text x="' + r2(lx) + '" y="' + r2(ly) + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="middle">' + esc(labels[i]) + '</text>');
    });
    p.push('<text x="' + r2(ml - 26) + '" y="' + r2(mt + plotH / 2) + '" font-size="' + st.labelSize
      + '" fill="#333333" text-anchor="middle" transform="rotate(-90 ' + r2(ml - 26) + ' '
      + r2(mt + plotH / 2) + ')">' + esc(st.yTitle) + '</text>');

    /* 右：横向并排柱 */
    const rx = ml + halfW + gap + 8;
    const rw = W - rx - mrL - 6;
    const xOf = (v) => rx + v / topV * rw;
    ticks.forEach((t) => {
      p.push('<text x="' + r2(xOf(t)) + '" y="' + r2(mt + plotH + 14) + '" font-size="' + st.fontSize
        + '" fill="#333333" text-anchor="middle">' + t + '</text>');
    });
    p.push('<line x1="' + r2(rx) + '" y1="' + r2(mt) + '" x2="' + r2(rx) + '" y2="' + r2(mt + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + r2(rx) + '" y1="' + r2(mt + plotH) + '" x2="' + r2(rx + rw) + '" y2="'
      + r2(mt + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    const rowH = plotH / n;
    data.summary.forEach((s, i) => {
      const cy = mt + rowH * (i + 0.5);
      const hh = Math.min(rowH * 0.34, rowH / 2.6);
      p.push('<rect x="' + r2(rx) + '" y="' + r2(cy - hh - 1) + '" width="' + r2(xOf(s.down) - rx)
        + '" height="' + r2(hh) + '" fill="' + esc(st.colorDown) + '"/>');
      p.push('<rect x="' + r2(rx) + '" y="' + r2(cy + 1) + '" width="' + r2(xOf(s.up) - rx)
        + '" height="' + r2(hh) + '" fill="' + esc(st.colorUp) + '"/>');
      if (st.showValue) {
        p.push('<text x="' + r2(xOf(s.down) + 3) + '" y="' + r2(cy - hh / 2 + 1) + '" font-size="'
          + st.valueSize + '" fill="#333333">' + s.down + '</text>');
        p.push('<text x="' + r2(xOf(s.up) + 3) + '" y="' + r2(cy + hh / 2 + 3) + '" font-size="'
          + st.valueSize + '" fill="#333333">' + s.up + '</text>');
      }
      p.push('<text x="' + r2(rx - 6) + '" y="' + r2(cy + 3) + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="end">' + esc(labels[i]) + '</text>');
    });
    p.push('<text x="' + r2(rx + rw / 2) + '" y="' + r2(H - 8) + '" font-size="' + st.labelSize
      + '" fill="#333333" text-anchor="middle">' + esc(st.xTitle) + '</text>');

    /* 图例（两块各一份） */
    if (st.showLegend) {
      const draw = (bx, by) => {
        p.push('<rect x="' + r2(bx) + '" y="' + r2(by) + '" width="9" height="9" fill="' + esc(st.colorDown) + '"/>');
        p.push('<text x="' + r2(bx + 13) + '" y="' + r2(by + 8) + '" font-size="' + st.legendSize
          + '" fill="#333333">DOWN</text>');
        p.push('<rect x="' + r2(bx) + '" y="' + r2(by + 15) + '" width="9" height="9" fill="' + esc(st.colorUp) + '"/>');
        p.push('<text x="' + r2(bx + 13) + '" y="' + r2(by + 23) + '" font-size="' + st.legendSize
          + '" fill="#333333">UP</text>');
      };
      draw(ml + halfW * 0.40, mt + plotH * 0.26);
      draw(W - mrL + 12, mt + plotH * 0.42);
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    const lines = ['比较组,物质,log2FC,P值,Q值,显著,方向'];
    data.detail.forEach((d) => {
      lines.push([d.comp, d.mid, d.lfc.toFixed(4), d.p.toPrecision(6), d.q.toPrecision(6),
        d.sig ? 'yes' : 'no', d.dir].join(','));
    });
    return lines.join('\n');
  }

  root.TWOCNT = { TESTS, STATS, DEFAULT_STYLE, compute, render, toCsv, bh };
})(typeof window !== 'undefined' ? window : globalThis);
