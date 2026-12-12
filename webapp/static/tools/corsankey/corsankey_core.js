/* 关联桑基图（跨组学相关）：计算内核
 *
 * 两张「物质 × 样本」矩阵 → 两两求相关 → 只留 |r| ≥ R 阈值且 p < P 阈值的配对，
 * 画成两列节点的通量图（左侧组学 1、右侧组学 2），带宽 ∝ |r|，红正蓝负。
 *
 * 节点高度 = 最小高度 + 剩余空间按「该节点所有 |r| 之和」分配，
 * 所以连得多、连得强的节点更高（截图里 Meta38 那种高块就是这么来的）。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760, height: 560,
    font: 'Arial',
    title: '', titleSize: 15, titleColor: '#232a35',
    nodeW: 56, nodeGap: 6, minNodeH: 16,
    posColor: '#F0878C', negColor: '#8A8AF0', linkAlpha: 0.62,
    border: '#4a4a4a', borderW: 0.8,
    showLabel: true, labelSize: 7.2, labelColor: '#1f2430',
    nodeColors: ['#8FA0E0', '#F1CACF', '#DB97DD', '#BCD676', '#86E4D8', '#CBCB97',
      '#DE9178', '#B7C8EE', '#D8C8F0', '#A9D8A0', '#F0D0A0', '#9FD0E8'],
    order: 'weight',
    showValue: false,
  };

  function toNum(v) {
    if (v == null || v === '') return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || /^(na|nan|null|none|-|\/)$/i.test(s)) return NaN;
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parseWide(rows, label) {
    const tag = label || '数据';
    if (!rows || rows.length < 3) throw new Error(tag + '：至少需要一行表头和两个物质');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    let nCol = head.length;
    while (nCol > 1 && head[nCol - 1] === ''
      && !rows.slice(1, 20).some((r) => r && r[nCol - 1] != null && r[nCol - 1] !== '')) nCol--;
    const samples = head.slice(1, nCol);
    if (samples.length < 5) {
      throw new Error(tag + '：样本列只有 ' + samples.length + ' 个，至少要 5 个');
    }
    const names = [], M = [];
    let dropped = 0, zeroRows = 0;
    rows.slice(1).forEach((r) => {
      if (!r || r.slice(0, nCol).every((v) => v == null || v === '')) return;
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { dropped++; return; }
      const vals = [];
      let allZero = true;
      for (let c = 1; c < nCol; c++) {
        const v = toNum(r[c]);
        if (!isFinite(v)) { dropped++; return; }
        if (v !== 0) allZero = false;
        vals.push(v);
      }
      if (allZero) { zeroRows++; return; }
      names.push(nm);
      M.push(vals);
    });
    if (!names.length) throw new Error(tag + '：没有可用的行（样本列必须是数值）');
    return { names, M, samples, n: names.length, dropped, zeroRows, label: tag };
  }

  function alignSamples(a, b) {
    if (a.samples.length !== b.samples.length) {
      throw new Error('两个文件的样本数不同（' + a.samples.length + ' vs ' + b.samples.length + '）');
    }
    const idx = a.samples.map((s) => b.samples.indexOf(s));
    const miss = a.samples.filter((s, i) => idx[i] < 0);
    if (miss.length) {
      throw new Error('两个文件的样本名对不上，缺少：' + miss.slice(0, 5).join('、')
        + (miss.length > 5 ? ' 等' : ''));
    }
    if (idx.every((v, i) => v === i)) return b;
    return {
      names: b.names, M: b.M.map((row) => idx.map((k) => row[k])),
      samples: a.samples, n: b.n, dropped: b.dropped, zeroRows: b.zeroRows, label: b.label,
    };
  }

  /* ------------------------------ 相关 ------------------------------ */
  function zscore(v) {
    const n = v.length;
    let m = 0;
    for (let i = 0; i < n; i++) m += v[i];
    m /= n;
    let s = 0;
    for (let i = 0; i < n; i++) s += (v[i] - m) * (v[i] - m);
    s = Math.sqrt(s / Math.max(1, n - 1));
    const out = new Float64Array(n);
    if (!(s > 0)) return out;
    for (let i = 0; i < n; i++) out[i] = (v[i] - m) / s;
    return out;
  }

  function rankRow(v) {
    const n = v.length;
    const idx = Array.from({ length: n }, (_, i) => i);
    idx.sort((i, j) => v[i] - v[j]);
    const out = new Float64Array(n);
    let i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && v[idx[j + 1]] === v[idx[i]]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) out[idx[k]] = avg;
      i = j + 1;
    }
    return out;
  }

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

  function tTwoSided(t, df) {
    if (!isFinite(t) || df <= 0) return NaN;
    const at = Math.abs(t);
    if (!(at > 0)) return 1;
    const x = df / (df + at * at);
    const a = df / 2, b = 0.5;
    const bt = Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b) + a * Math.log(x) + b * Math.log(1 - x));
    const v = x < (a + 1) / (a + b + 2)
      ? (bt * betacf(a, b, x)) / a
      : 1 - (bt * betacf(b, a, 1 - x)) / b;
    return Math.max(0, Math.min(1, v));
  }

  function scan(a, b, opt) {
    const o = opt || {};
    const method = o.method === 'spearman' ? 'spearman' : 'pearson';
    const rCut = Math.abs(+o.rCut || 0.8);
    const pCut = Math.abs(+o.pCut || 0.05);
    const n = a.samples.length;
    const prep = (d) => d.M.map((row) => {
      const v = Float64Array.from(row);
      return zscore(method === 'spearman' ? rankRow(v) : v);
    });
    const Z1 = prep(a), Z2 = prep(b);
    const df = n - 2;
    const out = [];
    for (let i = 0; i < a.n; i++) {
      const z1 = Z1[i];
      for (let j = 0; j < b.n; j++) {
        const z2 = Z2[j];
        let s = 0;
        for (let k = 0; k < n; k++) s += z1[k] * z2[k];
        const r = s / (n - 1);
        if (Math.abs(r) < rCut) continue;
        const rr = Math.max(-0.999999999, Math.min(0.999999999, r));
        const p = tTwoSided(rr * Math.sqrt(df / (1 - rr * rr)), df);
        if (!(p < pCut)) continue;
        out.push({ i, j, a: a.names[i], b: b.names[j], r, p });
      }
    }
    return out;
  }

  /* ------------------------------ 布局 ------------------------------ */
  /* 节点顺序：weight（|r| 之和降序）/ name（自然序）/ origin（原始行序） */
  function sortNodes(items, mode) {
    const nat = (s) => String(s).replace(/(\d+)/g, (m, d) => '000000'.slice(0, 7 - d.length) + d);
    if (mode === 'name') return items.slice().sort((x, y) => nat(x.name).localeCompare(nat(y.name)));
    if (mode === 'origin') return items.slice().sort((x, y) => x.idx - y.idx);
    return items.slice().sort((x, y) => (y.w - x.w) || nat(x.name).localeCompare(nat(y.name)));
  }

  function build(links, opt) {
    const o = opt || {};
    const orderMode = o.order || 'weight';
    const mkSide = (key) => {
      const map = new Map();
      links.forEach((l) => {
        const nm = l[key];
        if (!map.has(nm)) map.set(nm, { name: nm, w: 0, n: 0, idx: map.size });
        const it = map.get(nm);
        it.w += Math.abs(l.r);
        it.n++;
      });
      return sortNodes(Array.from(map.values()), orderMode);
    };
    const left = mkSide('a');
    const right = mkSide('b');
    left.forEach((n, i) => { n.pos = i; });
    right.forEach((n, i) => { n.pos = i; });

    /* 每条链在两端节点内的堆叠顺序：按对面节点的位置排，减少交叉 */
    const lIdx = new Map(left.map((n) => [n.name, n]));
    const rIdx = new Map(right.map((n) => [n.name, n]));
    const byLeft = new Map();
    const byRight = new Map();
    links.forEach((l) => {
      if (!byLeft.has(l.a)) byLeft.set(l.a, []);
      if (!byRight.has(l.b)) byRight.set(l.b, []);
      byLeft.get(l.a).push(l);
      byRight.get(l.b).push(l);
    });
    byLeft.forEach((arr) => arr.sort((x, y) => rIdx.get(x.b).pos - rIdx.get(y.b).pos));
    byRight.forEach((arr) => arr.sort((x, y) => lIdx.get(x.a).pos - lIdx.get(y.a).pos));

    /* 端点处各占多少高度：节点内按 |r| 占比分配 */
    links.forEach((l) => {
      const ln = lIdx.get(l.a), rn = rIdx.get(l.b);
      l.lShare = Math.abs(l.r) / (ln.w || 1);
      l.rShare = Math.abs(l.r) / (rn.w || 1);
      l.lNode = ln;
      l.rNode = rn;
    });

    return {
      left, right, links,
      nLeft: left.length, nRight: right.length, n: links.length,
      nPos: links.filter((l) => l.r > 0).length,
      nNeg: links.filter((l) => l.r < 0).length,
      method: o.method, rCut: o.rCut, pCut: o.pCut, order: orderMode,
    };
  }

  /* ------------------------------ 绘制 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[\u4e00-\u9fa5]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!]/.test(ch)) w += size * 0.3;
      else if (/[mwMW]/.test(ch)) w += size * 0.85;
      else if (/[A-Z]/.test(ch)) w += size * 0.66;
      else w += size * 0.55;
    }
    return w;
  }

  function render(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = Math.max(360, Math.round(+st.width || 760));
    const H = Math.max(300, Math.round(+st.height || 560));
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');
    const out = [];

    const mT = (st.title ? +st.titleSize + 22 : 14);
    const mB = 18, mL = 12, mR = 12;
    const plotH = Math.max(60, H - mT - mB);
    const y0 = mT;
    const nodeW = Math.max(10, +st.nodeW || 44);
    const gap = Math.max(0, +st.nodeGap || 6);
    const minH = Math.min(40, Math.max(8, +st.minNodeH || 16));

    const laid = (nodes, side) => {
      const k = nodes.length;
      const avail = plotH - gap * Math.max(0, k - 1);
      const totalW = nodes.reduce((s, n) => s + n.w, 0) || 1;
      const free = Math.max(0, avail - minH * k);
      let y = y0;
      nodes.forEach((n) => {
        n.h = Math.min(avail - (k - 1) * gap, minH + free * (n.w / totalW));
        n.y = y;
        n.x = side === 'left' ? mL : W - mR - nodeW;
        y += n.h + gap;
      });
      /* 内容不足画布高度时整体垂直居中 */
      const bottom = y - gap;
      const shift = (y0 + plotH - bottom) / 2;
      if (shift > 0.5) {
        nodes.forEach((n) => { n.y += shift; });
      }
    };
    laid(res.left, 'left');
    laid(res.right, 'right');

    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (st.title) {
      out.push('<text x="' + (W / 2) + '" y="' + (+st.titleSize + 6) + '" font-size="' + (+st.titleSize || 15)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="'
        + esc(st.titleColor || '#232a35') + '">' + esc(st.title) + '</text>');
    }

    /* 端点偏移：每条链在节点内累加，按对面顺序排好，才能画出不互相压的带 */
    res.left.forEach((n) => { n._cur = n.y; });
    res.right.forEach((n) => { n._cur = n.y; });
    const bands = [];
    res.left.forEach((n) => {
      const arr = res.links.filter((l) => l.a === n.name);
      arr.forEach((l) => {
        const hh = n.h * l.lShare;
        l.y0 = n._cur;
        l.y1 = n._cur + hh;
        n._cur += hh;
      });
    });
    res.right.forEach((n) => {
      const arr = res.links.filter((l) => l.b === n.name);
      arr.forEach((l) => {
        const hh = n.h * l.rShare;
        l.y2 = n._cur;
        l.y3 = n._cur + hh;
        n._cur += hh;
      });
    });

    const xa = mL + nodeW, xb = W - mR - nodeW;
    const xm = (xa + xb) / 2;
    const alpha = Math.max(0.05, Math.min(1, st.linkAlpha == null ? 0.62 : +st.linkAlpha));

    /* 先画带、后画节点，节点压住带端，边缘才干净 */
    res.links.forEach((l) => {
      const col = l.r >= 0 ? st.posColor : st.negColor;
      const d = 'M' + xa.toFixed(1) + ' ' + l.y0.toFixed(1)
        + ' C' + xm.toFixed(1) + ' ' + l.y0.toFixed(1) + ' ' + xm.toFixed(1) + ' ' + l.y2.toFixed(1) + ' '
        + xb.toFixed(1) + ' ' + l.y2.toFixed(1)
        + ' L' + xb.toFixed(1) + ' ' + l.y3.toFixed(1)
        + ' C' + xm.toFixed(1) + ' ' + l.y3.toFixed(1) + ' ' + xm.toFixed(1) + ' ' + l.y1.toFixed(1) + ' '
        + xa.toFixed(1) + ' ' + l.y1.toFixed(1) + ' Z';
      bands.push('<path d="' + d + '" fill="' + esc(col) + '" fill-opacity="' + alpha + '"><title>'
        + esc(l.a + ' × ' + l.b + '：r=' + l.r.toFixed(3) + ', p=' + l.p.toExponential(1)) + '</title></path>');
    });
    out.push(bands.join(''));

    const colors = st.nodeColors && st.nodeColors.length ? st.nodeColors : DEFAULT_STYLE.nodeColors;
    const drawNodes = (nodes, side) => {
      nodes.forEach((n, i) => {
        const c = colors[i % colors.length];
        out.push('<rect x="' + n.x.toFixed(1) + '" y="' + n.y.toFixed(1) + '" width="' + nodeW
          + '" height="' + n.h.toFixed(1) + '" fill="' + esc(c) + '" stroke="' + esc(st.border || '#4a4a4a')
          + '" stroke-width="' + (+st.borderW || 0.8) + '"><title>' + esc(n.name + '：' + n.n + ' 条关联，Σ|r|=' + n.w.toFixed(2))
          + '</title></rect>');
        if (st.showLabel !== false) {
          const fs = +st.labelSize || 7.2;
          out.push('<text x="' + (n.x + nodeW / 2).toFixed(1) + '" y="' + (n.y + n.h / 2 + fs * 0.35).toFixed(1)
            + '" font-size="' + fs + '" text-anchor="middle" font-family="' + font
            + '" fill="' + esc(st.labelColor || '#1f2430') + '">' + esc(n.name) + '</text>');
        }
      });
    };
    drawNodes(res.left, 'left');
    drawNodes(res.right, 'right');

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  function toCsv(res) {
    const lines = ['substance1,substance2,r,p'];
    res.links.slice().sort((x, y) => Math.abs(y.r) - Math.abs(x.r)).forEach((l) => {
      lines.push(['"' + String(l.a).replace(/"/g, '""') + '"', '"' + String(l.b).replace(/"/g, '""') + '"',
        l.r.toFixed(6), l.p.toExponential(4)].join(','));
    });
    return lines.join('\n') + '\n';
  }

  root.SK = {
    DEFAULT_STYLE,
    parseWide, alignSamples, scan, build, render, toCsv, textW, tTwoSided, zscore, rankRow,
  };
}(typeof window !== 'undefined' ? window : globalThis));
