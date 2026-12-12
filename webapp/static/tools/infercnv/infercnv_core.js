/* inferCNV 出图：单细胞拷贝数热图（矢量外壳 + 栅格热图主体）
 *
 * 流程（全在浏览器里算，表达矩阵不上传）：
 *   1. 基因按 HGNC 细胞遗传带排成线性基因组序（gene_pos_hsa.json）；
 *   2. 每个基因减去跨细胞均值 → 相对表达；
 *   3. 按染色体分箱（默认约 700 列），箱内取均值；
 *   4. 沿基因组滑动平均（宽度按箱计）+ 3 箱中值滤波去噪；
 *   5. 指定参考细胞时，逐箱减去参考细胞均值；
 *   6. HMM=TRUE 时每行做 3 状态 Viterbi（缺失 / 中性 / 扩增），状态值即显示值；
 *   7. 颜色：蓝（缺失）— 白（中性）— 红（扩增）。
 *
 * 为什么热图主体走 canvas 再嵌进 SVG：一行细胞不到 1 像素，用 <rect> 要几十万个元素，
 * 浏览器会卡死。栅格化后一张 700×600 的位图几十毫秒；坐标、树、注释条、图例仍是矢量。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 760,
    height: 640,
    title: 'inferCNV',
    colorLow: '#2f6fd0',      // 缺失（蓝）
    colorMid: '#ffffff',      // 中性（白）
    colorHigh: '#c62828',     // 扩增（红）
    font: 'Arial',
    titleSize: 16,
    fontSize: 11,
    labelSize: 10,
    showDendro: true,
    showLegend: true,
    scaleBar: true,
    chrLabel: true,
    maxRows: 600,
    maxRefRows: 80,
    maxCluster: 400,
  };

  const COLORS = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860',
    '#DA8BC3', '#8C8C8C', '#CCB974', '#64B5CD', '#B07AA1', '#76B7B2',
    '#FF9DA7', '#9C755F', '#BAB0AC', '#59A14F', '#F28E2B', '#EDC948'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", "PingFang SC", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + (Math.round(x * 10) / 10) + '" y="' + (Math.round(y * 10) / 10) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + o.size + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (Math.round(x * 10) / 10) + ' '
        + (Math.round(y * 10) / 10) + ')"' : '')
      + '>' + esc(text) + '</text>';
  }
  function hex2rgb(h) {
    h = String(h || '#888888').replace('#', '');
    if (h.length === 3) h = h.split('').map((c) => c + c).join('');
    return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    return A.map((v, i) => Math.round(v + (B[i] - v) * Math.max(0, Math.min(1, t))));
  }
  function isCJK(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textWidth(s, size) {
    let w = 0;
    for (const ch of String(s)) w += isCJK(ch) ? size : size * 0.55;
    return w;
  }
  function colorAt(st, v) {
    const t = Math.max(-1, Math.min(1, v));
    return t < 0 ? mix(st.colorMid, st.colorLow, -t) : mix(st.colorMid, st.colorHigh, t);
  }

  /* ============================ 基因定序 ============================ */
  function geneIndex(pos) {
    const dict = new Map();
    const arr = pos.genes.split(',');
    for (let i = 0; i < arr.length; i++) dict.set(arr[i], i);
    return { dict, n: arr.length };
  }
  function chrOfFactory(chrSpans) {
    return function (oi) {
      for (let i = chrSpans.length - 1; i >= 0; i--) if (oi >= chrSpans[i].a) return i;
      return 0;
    };
  }
  function orderGenes(genes, idx) {
    const used = [];
    const seen = new Set();
    for (let g = 0; g < genes.length; g++) {
      const oi = idx.dict.get(String(genes[g]).replace(/"/g, '').toUpperCase().trim());
      if (oi == null || seen.has(oi)) continue;
      seen.add(oi);
      used.push([g, oi]);
    }
    used.sort((a, b) => a[1] - b[1]);
    return used;
  }
  function makeBins(used, chrSpans, chrOf, targetBins) {
    const bins = [];
    let p = 0;
    while (p < used.length) {
      const span = chrSpans[chrOf(used[p][1])];
      let q = p;
      while (q < used.length && chrSpans[chrOf(used[q][1])].n === span.n) q++;
      const nGene = q - p;
      const nb = Math.max(1, Math.round(nGene / Math.max(1, used.length) * targetBins));
      const per = nGene / nb;
      for (let b = 0; b < nb; b++) {
        const a = p + Math.floor(b * per), e = p + Math.floor((b + 1) * per);
        if (e > a) bins.push({ a, b: e, chr: span.n });
      }
      p = q;
    }
    return bins;
  }

  /* ============================ 主计算 ============================ */
  /* input: {genes:[], cells:[], types?:[], mat:Float32Array(基因×细胞，行优先)} */
  function compute(input, pos, opts) {
    opts = Object.assign({
      refTypes: [], minExpr: 0.1, bins: 700, smooth: 5, hmm: true, denoise: true,
    }, opts || {});
    const idx = geneIndex(pos);
    const chrOf = chrOfFactory(pos.chr);
    const used = orderGenes(input.genes, idx);
    const nCell = input.cells.length;
    const M = input.mat;
    if (!used.length) throw new Error('表达矩阵里的基因一个都没匹配上（要基因符号，如 A1BG / TP53）');

    /* 基因均值 + 低表达过滤 */
    const gMean = new Float32Array(used.length);
    const keep = new Uint8Array(used.length);
    let nUsed = 0;
    for (let i = 0; i < used.length; i++) {
      const g = used[i][0];
      let s = 0;
      const go = g * nCell;
      for (let c = 0; c < nCell; c++) s += M[go + c];
      const m = s / nCell;
      gMean[i] = m;
      if (m >= opts.minExpr) { keep[i] = 1; nUsed++; }
    }
    if (nUsed < 50) {
      throw new Error('平均表达 ≥ ' + opts.minExpr + ' 的基因只剩 ' + nUsed
        + ' 个，画不了 CNV。若矩阵已取过对数，把「最低平均表达」改成 0 或 0.01');
    }
    const usedK = [];
    for (let i = 0; i < used.length; i++) if (keep[i]) usedK.push(used[i]);

    const bins = makeBins(usedK, pos.chr, chrOf, opts.bins);
    const nBin = bins.length;

    /* 逐细胞：箱内相对表达均值 */
    const mat = new Float32Array(nCell * nBin);
    for (let c = 0; c < nCell; c++) {
      const off = c * nBin;
      for (let b = 0; b < nBin; b++) {
        const bn = bins[b];
        let s = 0;
        for (let k = bn.a; k < bn.b; k++) s += M[usedK[k][0] * nCell + c] - gMean[k];
        mat[off + b] = s / (bn.b - bn.a);
      }
    }

    /* 噪声尺度必须在平滑**之前**估：3 箱中值滤波会把相邻差抹成 0，
     * 平滑后再估就会把噪声估成 0，整张图被放大成满屏色块（实测踩过）。 */
    const sig = robustSigma(mat, nCell, nBin, bins);
    smoothRows(mat, nCell, nBin, Math.max(1, opts.smooth | 0));
    if (opts.denoise) medianRows(mat, nCell, nBin, 1);

    /* 参考细胞扣除 */
    const types = input.types || [];
    const isRef = new Uint8Array(nCell);
    let nRef = 0;
    if (opts.refTypes && opts.refTypes.length) {
      const want = new Set(opts.refTypes.map((s) => String(s).trim().toLowerCase()).filter(Boolean));
      for (let c = 0; c < nCell; c++) {
        if (want.has(String(types[c] || '').trim().toLowerCase())) { isRef[c] = 1; nRef++; }
      }
      if (nRef) {
        const rm = new Float32Array(nBin);
        for (let c = 0; c < nCell; c++) {
          if (!isRef[c]) continue;
          for (let b = 0; b < nBin; b++) rm[b] += mat[c * nBin + b] / nRef;
        }
        for (let c = 0; c < nCell; c++) {
          if (isRef[c]) continue;
          for (let b = 0; b < nBin; b++) mat[c * nBin + b] -= rm[b];
        }
      }
    }

    /* 标定：逐细胞减中位数（去掉测序深度造成的整体偏移），再除以 4 倍稳健噪声。
     * 噪声用「相邻箱差的中位数」估，不用整体标准差——整体标准差会被真实 CNV 抬高，
     * 结果就是正常细胞也被放大成满屏色块（这里踩过）。按 4σ 归一后，噪声的幅度约 0.25，
     * 而状态判定阈值在 0.5，等于要求至少 2 个噪声 sd 才算一段 CNV。 */
    const k = 1 / (4 * sig);
    for (let c = 0; c < nCell; c++) {
      const off = c * nBin;
      const med = medianOf(mat, off, nBin);
      for (let b = 0; b < nBin; b++) mat[off + b] = (mat[off + b] - med) * k;
    }

    const out = new Float32Array(nCell * nBin);
    if (opts.hmm) {
      for (let c = 0; c < nCell; c++) {
        out.set(viterbi3(mat.subarray(c * nBin, (c + 1) * nBin), nBin), c * nBin);
      }
    } else {
      for (let i = 0; i < mat.length; i++) out[i] = Math.max(-1, Math.min(1, mat[i]));
    }

    return {
      cells: input.cells, types, isRef, refTypes: (opts.refTypes || []).filter(Boolean),
      nBin, val: out, chrSpans: spansOf(bins),
      stats: {
        genesIn: input.genes.length, genesUsed: nUsed, cells: nCell, refCells: nRef,
        bins: nBin, smooth: opts.smooth, hmm: !!opts.hmm, minExpr: opts.minExpr,
        genome: pos.genome, totalGenes: idx.n,
      },
    };
  }

  /* 相邻箱差的中位数 / 0.954 ≈ 高斯噪声的 σ（差分为 N(0, σ√2)，中位 |X−Y| = 0.954σ） */
  function robustSigma(mat, nR, nC, bins) {
    const stride = Math.max(1, Math.floor((nR * nC) / 200000));
    const d = [];
    let i = 0;
    for (let c = 0; c < nR; c++) {
      const off = c * nC;
      for (let b = 1; b < nC; b++) {
        if (bins[b].chr !== bins[b - 1].chr) continue;
        if ((i++ % stride) !== 0) continue;
        d.push(Math.abs(mat[off + b] - mat[off + b - 1]));
      }
    }
    if (!d.length) return 1;
    d.sort((a, b) => a - b);
    const med = d[d.length >> 1];
    return (med / 0.954) || 1e-3;
  }
  function medianOf(arr, off, n) {
    const t = Array.prototype.slice.call(arr, off, off + n);
    t.sort((a, b) => a - b);
    return t[t.length >> 1];
  }

  function smoothRows(mat, nR, nC, w) {
    if (w <= 1) return;
    const tmp = new Float32Array(nC);
    const half = Math.floor(w / 2);
    for (let r = 0; r < nR; r++) {
      const off = r * nC;
      for (let i = 0; i < nC; i++) {
        let s = 0, k = 0;
        for (let j = i - half; j <= i + half; j++) {
          if (j < 0 || j >= nC) continue;
          s += mat[off + j]; k++;
        }
        tmp[i] = s / k;
      }
      mat.set(tmp, off);
    }
  }
  function medianRows(mat, nR, nC, half) {
    const win = [];
    for (let r = 0; r < nR; r++) {
      const off = r * nC;
      const src = Array.from(mat.subarray(off, off + nC));
      for (let i = 0; i < nC; i++) {
        win.length = 0;
        for (let j = i - half; j <= i + half; j++) if (j >= 0 && j < nC) win.push(src[j]);
        win.sort((a, b) => a - b);
        mat[off + i] = win[win.length >> 1];
      }
    }
  }

  /* 3 状态 Viterbi：−1 缺失 / 0 中性 / +1 扩增。
   * 输入已按全局噪声尺度归一（见 compute），所以这里不能再按细胞自己标准化：
   * 一个「什么都没发生」的细胞，它自己的 sd 很小，标准化之后噪声会被放大成满屏假 CNV。 */
  function viterbi3(src, n) {
    const MU = [-1, 0, 1], SIG = 0.5, stay = 0.993, jump = (1 - stay) / 2;
    const emit = (s, v) => {
      const z = (v - MU[s]) / SIG;
      return -0.5 * z * z - Math.log(SIG);
    };
    const cost = new Float32Array(3 * n);
    const back = new Uint8Array(3 * n);
    for (let s = 0; s < 3; s++) cost[s] = emit(s, src[0]);
    for (let i = 1; i < n; i++) {
      for (let s = 0; s < 3; s++) {
        let best = -Infinity, bi = 0;
        for (let p = 0; p < 3; p++) {
          const c = cost[(i - 1) * 3 + p] + Math.log(p === s ? stay : jump);
          if (c > best) { best = c; bi = p; }
        }
        cost[i * 3 + s] = best + emit(s, src[i]);
        back[i * 3 + s] = bi;
      }
    }
    let last = 0, bv = -Infinity;
    for (let s = 0; s < 3; s++) if (cost[(n - 1) * 3 + s] > bv) { bv = cost[(n - 1) * 3 + s]; last = s; }
    const out = new Float32Array(n);
    let s = last;
    for (let i = n - 1; i >= 0; i--) { out[i] = MU[s]; s = back[i * 3 + s]; }
    return out;
  }

  function spansOf(bins) {
    const out = [];
    let prev = null;
    for (let i = 0; i < bins.length; i++) {
      if (bins[i].chr !== prev) { out.push({ n: bins[i].chr, a: i, b: i + 1 }); prev = bins[i].chr; }
      else out[out.length - 1].b = i + 1;
    }
    return out;
  }

  /* ============================ 层次聚类（平均连接） ============================ */
  /* 返回 {order:[局部下标...], merges:[{a,b,h}]}，中间节点编号 = n + j */
  function clusterCells(val, cells, nBin, dim, maxN) {
    const n = cells.length;
    const identity = () => ({ order: cells.map((_, i) => i), merges: [], n });
    if (n < 3 || n > maxN) return identity();
    const d = Math.max(1, Math.min(dim, nBin));
    const step = nBin / d;
    const prof = new Float32Array(n * d);
    for (let c = 0; c < n; c++) {
      const off = cells[c] * nBin;
      for (let k = 0; k < d; k++) {
        let s = 0, q = 0;
        for (let b = Math.floor(k * step); b < Math.floor((k + 1) * step); b++) { s += val[off + b]; q++; }
        prof[c * d + k] = q ? s / q : 0;
      }
    }
    const N2 = 2 * n;
    const D = new Float32Array(N2 * N2);
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        let s = 0;
        for (let k = 0; k < d; k++) { const t = prof[i * d + k] - prof[j * d + k]; s += t * t; }
        const dv = Math.sqrt(s);
        D[i * N2 + j] = dv; D[j * N2 + i] = dv;
      }
    }
    const size = new Int32Array(N2).fill(1);
    const active = new Uint8Array(N2);
    for (let i = 0; i < n; i++) active[i] = 1;
    const nn = new Int32Array(N2).fill(-1);
    const nd = new Float32Array(N2).fill(Infinity);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        if (i !== j && D[i * N2 + j] < nd[i]) { nd[i] = D[i * N2 + j]; nn[i] = j; }
      }
    }
    const merges = [];
    let next = n;
    for (let step2 = 0; step2 < n - 1; step2++) {
      let a = -1, b = -1, best = Infinity;
      for (let i = 0; i < next; i++) {
        if (!active[i] || nn[i] < 0) continue;
        if (active[nn[i]] && nd[i] < best) { best = nd[i]; a = i; b = nn[i]; }
      }
      if (a < 0) break;
      merges.push({ a, b, h: best });
      for (let k = 0; k < next; k++) {
        if (!active[k] || k === a || k === b) continue;
        const v = (D[a * N2 + k] * size[a] + D[b * N2 + k] * size[b]) / (size[a] + size[b]);
        D[next * N2 + k] = v; D[k * N2 + next] = v;
      }
      size[next] = size[a] + size[b];
      active[a] = 0; active[b] = 0; active[next] = 1;
      nn[a] = -1; nn[b] = -1;
      for (let k = 0; k < next + 1; k++) {
        if (!active[k]) continue;
        if (k === next || nn[k] === a || nn[k] === b) {
          let bj = -1, bd = Infinity;
          for (let j = 0; j < next + 1; j++) {
            if (!active[j] || j === k) continue;
            const dv = D[k * N2 + j];
            if (dv < bd) { bd = dv; bj = j; }
          }
          nn[k] = bj; nd[k] = bd;
        }
      }
      next++;
    }
    /* 中序取叶子顺序 */
    const left = new Int32Array(N2).fill(-1);
    const right = new Int32Array(N2).fill(-1);
    merges.forEach((m, i) => { left[n + i] = m.a; right[n + i] = m.b; });
    const order = [];
    const stack = [n + merges.length - 1];
    while (stack.length) {
      const v = stack.pop();
      if (v < 0) continue;
      if (v < n) { order.push(v); continue; }
      stack.push(right[v]); stack.push(left[v]);
    }
    return { order, merges, n };
  }

  /* ============================ 出图 ============================ */
  function svgWrap(st, inner, W, H) {
    W = Math.round(W || st.width); H = Math.round(H || st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
      + ' width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }

  /* 一块热图 → data:image/png */
  function heatImage(vals, rows, cellIdx, cols, st) {
    const cv = document.createElement('canvas');
    cv.width = cols; cv.height = rows;
    const ctx = cv.getContext('2d');
    const img = ctx.createImageData(cols, rows);
    const px = img.data;
    const cache = new Map();
    for (let r = 0; r < rows; r++) {
      const base = cellIdx[r] * cols;
      for (let c = 0; c < cols; c++) {
        const k = Math.round(vals[base + c] * 100);
        let rgb = cache.get(k);
        if (!rgb) { rgb = colorAt(st, k / 100); cache.set(k, rgb); }
        const i = (r * cols + c) * 4;
        px[i] = rgb[0]; px[i + 1] = rgb[1]; px[i + 2] = rgb[2]; px[i + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
    return cv.toDataURL('image/png');
  }

  /* 树状图：每个内部节点画一个 U 形。yOfLeaf(i) 给第 i 个叶子的纵坐标 */
  function dendroSvg(merges, nLeaf, yOfLeaf, x0, w, color) {
    if (!merges || !merges.length) return '';
    const yOf = new Map();
    for (let i = 0; i < nLeaf; i++) yOf.set(i, yOfLeaf(i));
    let hmax = 1e-9;
    merges.forEach((m) => { if (m.h > hmax) hmax = m.h; });
    let s = '';
    merges.forEach((m) => {
      const ya = yOf.get(m.a) != null ? yOf.get(m.a) : 0;
      const yb = yOf.get(m.b) != null ? yOf.get(m.b) : 0;
      const y = (ya + yb) / 2;
      yOf.set(m.node, y);
      const x = x0 + w - (m.h / hmax) * w;
      s += '<path d="M' + (x0 + w).toFixed(1) + ',' + ya.toFixed(1) + ' H' + x.toFixed(1)
        + ' V' + yb.toFixed(1) + ' H' + (x0 + w).toFixed(1) + '" fill="none" stroke="' + color
        + '" stroke-width="0.55" stroke-linejoin="round"></path>';
    });
    return s;
  }

  function typeColorMap(res) {
    const map = new Map();
    const list = [];
    for (let i = 0; i < res.types.length; i++) {
      const t = res.types[i] || '未分组';
      if (!map.has(t)) { map.set(t, COLORS[list.length % COLORS.length]); list.push(t); }
    }
    return { map, list };
  }

  function figHeatmap(res, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    if (!res || !res.nBin) {
      return svgWrap(st, T(W / 2, H / 2, '没有可画的数据', { anchor: 'middle', size: 14, fill: '#8b94a5' }));
    }

    /* 行：参考块 + 观察块 */
    const refIdx = [], obsIdx = [];
    for (let c = 0; c < res.cells.length; c++) (res.isRef[c] ? refIdx : obsIdx).push(c);
    const pick = (arr, max) => {
      if (!arr.length) return [];
      if (arr.length <= max || max < 2) return arr.slice(0, Math.max(1, max));
      const out = [];
      for (let i = 0; i < max; i++) out.push(arr[Math.round(i * (arr.length - 1) / (max - 1))]);
      return out;
    };
    const obsRows = pick(obsIdx, st.maxRows);
    const refRows = pick(refIdx, st.maxRefRows);
    const tmap = typeColorMap(res);

    /* 布局 */
    const padT = st.title ? 46 : 24;
    const dW = st.showDendro ? Math.min(92, Math.max(46, W * 0.1)) : 0;
    const aW = 9;
    const x0 = 14 + dW + aW + 6;
    const x1 = W - 34;
    const heatW = Math.max(40, x1 - x0);
    const refH = refRows.length ? Math.max(16, Math.min(64, Math.round(H * 0.09))) : 0;
    const gapH = refRows.length ? 14 : 0;
    const obsTop = padT + 12 + refH + gapH;

    /* 图例槽宽与行数（决定底部留白） */
    const slot = Math.max(120, Math.min(190, heatW / Math.max(1, Math.ceil(tmap.list.length / 2))));
    const perRow = Math.max(1, Math.floor(heatW / slot));
    const legendRows = st.showLegend ? Math.ceil(tmap.list.length / perRow) : 0;
    const padB = 44 + legendRows * 16 + (legendRows ? 6 : 0);
    const obsH = Math.max(60, H - padB - obsTop);
    const zB = obsTop + obsH;

    let s = '';

    /* 参考块 */
    if (refRows.length) {
      const ord = orderBlock(res, refRows, st);
      const img = heatImage(res.val, ord.cells.length, ord.cells, res.nBin, st);
      const rh = refH / Math.max(1, ord.cells.length);
      if (st.showDendro) {
        s += dendroSvg(ord.merges, ord.cells.length, (i) => padT + 12 + (i + 0.5) * rh, 14, dW - 6, '#9aa3b2');
      }
      s += strip(res, ord.cells, x0 - aW - 3, padT + 12, aW, refH, tmap);
      s += '<image x="' + x0 + '" y="' + (padT + 12) + '" width="' + heatW + '" height="' + refH
        + '" href="' + img + '" xlink:href="' + img + '" preserveAspectRatio="none"></image>';
      s += T(x1 + 8, padT + 12 + refH / 2, 'Reference Cells',
        { size: st.labelSize - 1, fill: '#8b94a5', font: st.font, rotate: 90 });
    }

    /* 观察块 */
    if (obsRows.length) {
      const ord = orderBlock(res, obsRows, st);
      const img = heatImage(res.val, ord.cells.length, ord.cells, res.nBin, st);
      const rh = obsH / Math.max(1, ord.cells.length);
      if (st.showDendro) {
        s += dendroSvg(ord.merges, ord.cells.length, (i) => obsTop + (i + 0.5) * rh, 14, dW - 6, '#6b7484');
      }
      s += strip(res, ord.cells, x0 - aW - 3, obsTop, aW, obsH, tmap);
      s += '<image x="' + x0 + '" y="' + obsTop + '" width="' + heatW + '" height="' + obsH
        + '" href="' + img + '" xlink:href="' + img + '" preserveAspectRatio="none"></image>';
      s += T(x1 + 8, obsTop + obsH / 2, 'Observation Cells',
        { size: st.labelSize - 1, fill: '#8b94a5', font: st.font, rotate: 90 });
    } else {
      s += T(x0 + heatW / 2, obsTop + 40, '没有观察细胞（全是参考细胞？）', { anchor: 'middle', size: 12, fill: '#8b94a5' });
    }

    /* 染色体分隔与标签 */
    const bx = (b) => x0 + b / res.nBin * heatW;
    res.chrSpans.forEach((sp) => {
      if (sp.a > 0) {
        s += '<line x1="' + bx(sp.a).toFixed(1) + '" y1="' + (padT + 12) + '" x2="' + bx(sp.a).toFixed(1)
          + '" y2="' + zB + '" stroke="#9aa3b2" stroke-width="0.8"></line>';
      }
      if (st.chrLabel) {
        const wpx = bx(sp.b) - bx(sp.a);
        const cx = (bx(sp.a) + bx(sp.b)) / 2;
        s += T(cx, zB + 13, sp.n, {
          anchor: wpx < 13 ? 'end' : 'middle', size: wpx < 13 ? st.labelSize - 2.5 : st.labelSize,
          fill: '#3a4252', font: st.font, rotate: wpx < 13 ? 90 : 0,
        });
      }
    });
    s += T((x0 + x1) / 2, zB + 28, 'Genomic Region', { anchor: 'middle', size: st.fontSize, fill: '#26303f', font: st.font });

    /* 细胞类型图例 */
    if (st.showLegend) {
      tmap.list.forEach((t, i) => {
        const col = i % perRow, row = Math.floor(i / perRow);
        const lx = x0 + col * slot, ly = zB + 46 + row * 16;
        const isRef = res.refTypes.indexOf(t) >= 0;
        const label = t + (isRef ? '（参考）' : '');
        const maxW = slot - 20;
        let txt = label;
        if (textWidth(label, st.labelSize) > maxW) {
          txt = label;
          while (txt.length > 3 && textWidth(txt + '…', st.labelSize) > maxW) txt = txt.slice(0, -1);
          txt += '…';
        }
        s += '<rect x="' + lx + '" y="' + (ly - 8) + '" width="10" height="10" rx="2" fill="'
          + tmap.map.get(t) + '"><title>' + esc(label) + '</title></rect>'
          + T(lx + 14, ly, txt, { size: st.labelSize, fill: '#4a5262', font: st.font });
      });
    }

    /* 色标 */
    if (st.scaleBar) {
      const sx = 14, sy = padT - 10;
      for (let i = 0; i < 46; i++) {
        const c = colorAt(st, -1 + i / 45 * 2);
        s += '<rect x="' + (sx + i * 2).toFixed(1) + '" y="' + sy + '" width="2.2" height="7" fill="rgb('
          + c.join(',') + ')"></rect>';
      }
      s += T(sx + 98, sy + 6.5, '缺失 ← 0 → 扩增', { size: st.labelSize - 1, fill: '#6b7484', font: st.font });
    }

    if (st.title) s += T(W / 2, 24, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1c2230', font: st.font });
    return svgWrap(st, s, W, H);
  }

  /* 一个块的细胞顺序：先按分组聚在一起，组内再层次聚类 */
  function orderBlock(res, rows, st) {
    const groups = [];
    const gi = new Map();
    rows.forEach((c) => {
      const t = res.types[c] || '未分组';
      if (!gi.has(t)) { gi.set(t, groups.length); groups.push({ t, cells: [] }); }
      groups[gi.get(t)].cells.push(c);
    });
    groups.sort((a, b) => b.cells.length - a.cells.length);
    const out = [];
    const merges = [];
    let seq = rows.length;                       // 节点编号从「叶子总数」之后开始，避免与叶子号撞
    groups.forEach((g) => {
      const cl = clusterCells(res.val, g.cells, res.nBin, 40, st.maxCluster || 400);
      const base = out.length;
      cl.order.forEach((i) => out.push(g.cells[i]));
      if (!cl.merges.length) return;
      const ids = cl.merges.map(() => seq++);
      const local = (x) => (x < cl.n ? base + x : ids[x - cl.n]);
      cl.merges.forEach((m, j) => merges.push({ a: local(m.a), b: local(m.b), h: m.h, node: ids[j] }));
    });
    return { cells: out, merges };
  }

  function strip(res, ordered, x, y, w, h, tmap) {
    const rh = h / Math.max(1, ordered.length);
    let s = '';
    ordered.forEach((c, i) => {
      const t = res.types[c] || '未分组';
      s += '<rect x="' + x + '" y="' + (y + i * rh).toFixed(1) + '" width="' + w + '" height="'
        + Math.max(0.6, rh + 0.3).toFixed(1) + '" fill="' + (tmap.map.get(t) || '#cccccc') + '"></rect>';
    });
    return s;
  }

  /* 按分组统计每条染色体的平均 CNV 强度（可导出成表） */
  function tableCsv(res) {
    const tmap = typeColorMap(res);
    const head = ['cell_type', 'n_cells'].concat(res.chrSpans.map((c) => 'chr' + c.n));
    const body = tmap.list.map((t) => {
      const cs = [];
      for (let i = 0; i < res.cells.length; i++) if ((res.types[i] || '未分组') === t) cs.push(i);
      const row = ['"' + t.replace(/"/g, '""') + '"', cs.length];
      res.chrSpans.forEach((sp) => {
        let s = 0, n = 0;
        cs.forEach((c) => { for (let b = sp.a; b < sp.b; b++) { s += res.val[c * res.nBin + b]; n++; } });
        row.push(n ? (s / n).toFixed(4) : '');
      });
      return row.join(',');
    });
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  /* ============================ 示例数据 ============================ */
  /* 用真实基因座顺序造一批单细胞：2 组正常细胞 + 4 个恶性亚克隆，
   * 每个亚克隆带整段染色体级别的扩增/缺失——这样 HMM 与参考扣除都能看出效果。 */
  function demo(pos, opts) {
    opts = Object.assign({ step: 12, seed: 20261123 }, opts || {});
    const all = pos.genes.split(',');
    const chrOf = chrOfFactory(pos.chr);
    const genes = [], geneChr = [], geneFrac = [];
    for (let i = 0; i < all.length; i += opts.step) {
      const ci = chrOf(i);
      const sp = pos.chr[ci];
      genes.push(all[i]);
      geneChr.push(sp.n);
      geneFrac.push((i - sp.a) / Math.max(1, sp.b - sp.a));   // 在该染色体上的相对位置
    }
    /* 事件按「染色体 + 区段比例」给：整条 q 臂扩增、整条 p 臂缺失这种最常见。
     * frac < 1 表示亚克隆（只有一部分细胞带这段）。 */
    const plan = [
      { t: 'Monocyte/Macrophage', n: 16, ev: [] },
      { t: 'Oligodendrocyte (non-malignant)', n: 12, ev: [] },
      { t: 'malignant_MGH68', n: 30, ev: [
        { c: '7', a: 0.52, b: 1, d: 0.55 }, { c: '10', a: 0, b: 0.46, d: -0.5 },
        { c: '1', a: 0, b: 1, d: 0.28, frac: 0.6 }] },
      { t: 'malignant_MGH63', n: 26, ev: [
        { c: '1', a: 0, b: 0.45, d: -0.55 }, { c: '19', a: 0, b: 1, d: 0.5 },
        { c: '17', a: 0.5, b: 1, d: -0.45, frac: 0.75 }] },
      { t: 'malignant_93', n: 28, ev: [
        { c: '3', a: 0.3, b: 1, d: 0.5 }, { c: '9', a: 0, b: 1, d: -0.55 },
        { c: '8', a: 0.55, b: 1, d: 0.45, frac: 0.45 }] },
      { t: 'malignant_97', n: 24, ev: [
        { c: '8', a: 0, b: 0.6, d: 0.55 }, { c: '17', a: 0, b: 0.5, d: -0.5 },
        { c: '20', a: 0.2, b: 1, d: 0.35 }] },
    ];
    let seed = opts.seed;
    const rnd = () => {
      seed = (1103515245 * seed + 12345) % 2147483648;
      return seed / 2147483648;
    };
    const base = new Float32Array(genes.length);
    for (let g = 0; g < genes.length; g++) base[g] = Math.exp((rnd() - 0.5) * 2.2) * 1.4 + 0.05;

    const cells = [], types = [];
    const nG = genes.length;
    const cols = [];
    plan.forEach((p) => {
      for (let i = 0; i < p.n; i++) {
        cells.push(p.t.replace(/[^A-Za-z0-9]+/g, '_') + '_' + (i + 1));
        types.push(p.t);
        const col = new Float32Array(nG);
        const depth = (rnd() - 0.5) * 0.4;
        const jit = 0.75 + rnd() * 0.5;                      // 同一亚克隆内部幅度也有差异
        const carry = p.ev.map((e) => e.frac == null || rnd() < e.frac);
        for (let g = 0; g < nG; g++) {
          let d = 0;
          for (let k = 0; k < p.ev.length; k++) {
            const e = p.ev[k];
            if (!carry[k] || geneChr[g] !== e.c || geneFrac[g] < e.a || geneFrac[g] > e.b) continue;
            d += e.d;
          }
          const noise = (rnd() + rnd() + rnd() - 1.5) * 0.4;
          col[g] = Math.max(0, base[g] * (1 + d * jit) + depth + noise * Math.sqrt(base[g] + 0.2));
        }
        cols.push(col);
      }
    });
    const nC = cells.length;
    const flat = new Float32Array(nG * nC);
    for (let c = 0; c < nC; c++) {
      const col = cols[c];
      for (let g = 0; g < nG; g++) flat[g * nC + c] = col[g];
    }
    return { genes, cells, types, mat: flat, source: '示例' };
  }

  root.ICNV = {
    compute, figHeatmap, tableCsv, DEFAULTS, demo,
    geneIndex, orderGenes, clusterCells, colorAt, viterbi3,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
