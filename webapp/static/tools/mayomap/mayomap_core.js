/* scMayoMap 风格自动注释：marker 打分 + UMAP 着色 + 簇×细胞类型 score 热图
 *
 * 输入是单细胞宽表（细胞为行：UMAP1/UMAP2、亚群列、若干基因列）+ 一份 marker 表（细胞类型 → 基因）。
 * 做法：
 *   1. 取亚群（用表里的，或按分辨率重新 k-means 聚一次）；
 *   2. 对每个基因，算它在各簇的平均表达，再跨簇 z 标准化（衡量「这个基因有多专属这一簇」）；
 *   3. 某细胞类型的 score = 它所有命中 marker 在该簇的 z 分数均值；
 *   4. 每簇取 score 最高的类型作为注释结果，同时给出与第二名的差距（margin）。
 *
 * 与 scMayoMap 原版的差别：没有它自带的组织 marker 库（本页只内置一套人工整理的肺组织经典标记，
 * 供跑通流程；正式分析请上传你自己的 marker 表），打分是跨簇 z 均值而不是它的加权方案。
 */
(function (root) {
  'use strict';

  /* ---------------- 内置肺组织 marker（人工整理的经典标记） ----------------
   * 注意：这是通用教科书级标记，不是 scMayoMap 原始库，也没有做组织特异性的严格筛选。
   * 正式分析请用你自己的 marker 表覆盖它。 */
  const LUNG = {
    'AT1 (alveolar type I)': ['AGER', 'PDPN', 'CAV1', 'HOPX', 'AQP4', 'EMP2'],
    'AT2 (alveolar type II)': ['SFTPC', 'SFTPB', 'SFTPA1', 'ABCA3', 'NAPSA', 'LAMP3'],
    'Capillary aerocyte': ['CA4', 'EDNRB', 'TBX2', 'HPGD', 'SLC6A4'],
    'General capillary EC': ['PECAM1', 'VWF', 'CD36', 'GPIHBP1', 'EMCN'],
    'Club cell': ['SCGB1A1', 'SCGB3A1', 'CYP2F1', 'KRT19'],
    'Ciliated cell': ['FOXJ1', 'PCDH', 'TPPP3', 'DNAH5', 'CAPS'],
    'Basal cell': ['KRT5', 'TP63', 'KRT17', 'KRT14'],
    'Myeloid cell': ['LYZ', 'CD68', 'CSF1R', 'C1QA', 'MARCO', 'FCGR3A'],
    'T cell': ['CD3D', 'CD3E', 'IL7R', 'CD2', 'CD8A'],
    'NK cell': ['NKG7', 'GNLY', 'KLRD1', 'PRF1'],
    'B cell': ['CD79A', 'MS4A1', 'CD19', 'IGHM'],
    'Fibroblast': ['COL1A1', 'COL1A2', 'DCN', 'LUM', 'PDGFRA'],
    'Smooth muscle': ['ACTA2', 'MYH11', 'TAGLN', 'CNN1'],
    'Pericyte': ['RGS5', 'PDGFRB', 'NOTCH3', 'KCNJ8', 'ABCC9'],
    'Mast cell': ['TPSAB1', 'CPA3', 'MS4A2', 'KIT'],
  };

  const TISSUES = [
    { v: 'lung', t: 'lung（肺，内置示例 marker）' },
    { v: 'custom', t: '自定义（用上传的 marker 文件）' },
  ];

  const DEFAULTS = {
    width: 760,
    height: 560,
    title: '',
    titleColor: '#1c2230',
    titleSize: 15,
    labelSize: 10,
    axisSize: 11,
    legendSize: 10,
    font: 'Arial',
    pointSize: 2.6,
    pointOpacity: 0.75,
    showLegend: true,
    legendCols: 1,
    panel: true,          // 浅色面板底 + 边框
    r: 6,                 // 点圆角无关，留给 marker 大小
  };

  const PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860',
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
  function isCJK(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += isCJK(ch) ? size : size * 0.55;
    return w;
  }
  function fitText(s, size, maxW) {
    s = String(s == null ? '' : s);
    if (textW(s, size) <= maxW) return s;
    let out = '';
    for (const ch of s) {
      if (textW(out + ch + '…', size) > maxW) break;
      out += ch;
    }
    return out + '…';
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
  /* 整齐刻度：1 / 2 / 5 × 10^k 的步长，避免出现 −12.8、0.7 这种坐标 */
  function niceTicks(lo, hi, n) {
    n = n || 4;
    if (!(hi > lo)) return [lo];
    const raw = (hi - lo) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step / 2; v += step) out.push(Math.abs(v) < step / 1e6 ? 0 : v);
    return out;
  }

  /* ---------------- marker 表 → [{type, genes}] ---------------- */
  function parseMarkers(rows) {
    const clean = (rows || []).filter((r) => r && r.length && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (!clean.length) throw new Error('marker 表是空的');
    const head = clean[0].map((v) => String(v == null ? '' : v).trim());
    const twoCol = clean.slice(1).every((r) => (r.length < 3) || String(r[2] || '').trim() === '');
    const list = [];
    if (twoCol) {
      /* 两列：细胞类型 + 基因（最常见，也是 scMayoMap marker 文件的形状） */
      clean.forEach((r, i) => {
        const t = String(r[0] || '').trim();
        const g = String(r[1] || '').trim();
        if (!t || !g) return;
        if (i === 0 && /^(celltype|cell_type|type|细胞类型)$/i.test(t)) return;   // 表头
        if (g.indexOf(',') >= 0 || g.indexOf('/') >= 0) {
          g.split(/[,/;]+/).forEach((x) => { if (x.trim()) list.push({ type: t, gene: x.trim() }); });
        } else list.push({ type: t, gene: g });
      });
    } else {
      /* 宽表：每行一个细胞类型，第一列是名字，其余列/单元格是基因（可逗号分隔） */
      clean.forEach((r, i) => {
        const t = String(r[0] || '').trim();
        if (!t) return;
        if (i === 0 && /^(celltype|cell_type|type|细胞类型)$/i.test(t)) return;
        for (let c = 1; c < r.length; c++) {
          String(r[c] == null ? '' : r[c]).split(/[,/;\s]+/).forEach((x) => {
            if (x.trim()) list.push({ type: t, gene: x.trim() });
          });
        }
      });
    }
    const map = new Map();
    list.forEach((it) => {
      if (!map.has(it.type)) map.set(it.type, []);
      const arr = map.get(it.type);
      if (arr.indexOf(it.gene) < 0) arr.push(it.gene);
    });
    const out = Array.from(map, ([type, genes]) => ({ type, genes }));
    if (!out.length) throw new Error('marker 表里没读到「细胞类型 + 基因」；需要两列：第一列细胞类型、第二列基因符号');
    return out;
  }

  /* ---------------- k-means（k-means++） ---------------- */
  function kmeans(pts, n, dim, k, seed) {
    let s = seed || 12345;
    const rnd = () => { s = (1103515245 * s + 12345) % 2147483648; return s / 2147483648; };
    const cent = new Float64Array(k * dim);
    /* k-means++ 初始化 */
    const first = Math.floor(rnd() * n);
    for (let d = 0; d < dim; d++) cent[d] = pts[first * dim + d];
    const d2 = new Float64Array(n).fill(Infinity);
    for (let c = 1; c < k; c++) {
      let sum = 0;
      for (let i = 0; i < n; i++) {
        let dd = 0;
        for (let d = 0; d < dim; d++) { const t = pts[i * dim + d] - cent[(c - 1) * dim + d]; dd += t * t; }
        if (dd < d2[i]) d2[i] = dd;
        sum += d2[i];
      }
      let r = rnd() * sum, pick = 0;
      for (let i = 0; i < n; i++) { r -= d2[i]; if (r <= 0) { pick = i; break; } }
      for (let d = 0; d < dim; d++) cent[c * dim + d] = pts[pick * dim + d];
    }
    const assign = new Int32Array(n).fill(-1);
    for (let it = 0; it < 30; it++) {
      let moved = 0;
      for (let i = 0; i < n; i++) {
        let best = 0, bd = Infinity;
        for (let c = 0; c < k; c++) {
          let dd = 0;
          for (let d = 0; d < dim; d++) { const t = pts[i * dim + d] - cent[c * dim + d]; dd += t * t; }
          if (dd < bd) { bd = dd; best = c; }
        }
        if (assign[i] !== best) { assign[i] = best; moved++; }
      }
      const cnt = new Float64Array(k), sums = new Float64Array(k * dim);
      for (let i = 0; i < n; i++) {
        cnt[assign[i]]++;
        for (let d = 0; d < dim; d++) sums[assign[i] * dim + d] += pts[i * dim + d];
      }
      for (let c = 0; c < k; c++) {
        if (!cnt[c]) continue;
        for (let d = 0; d < dim; d++) cent[c * dim + d] = sums[c * dim + d] / cnt[c];
      }
      if (!moved && it > 2) break;
    }
    return assign;
  }

  /* ---------------- 主计算 ---------------- */
  /* model: {cells:[{id,x,y,cluster,expr{}}], genes:[], clusters:[], n} */
  function annotate(model, markers, opts) {
    const P = Object.assign({ mode: 'given', resolution: 0.8, maxGenes: 200 }, opts || {});
    if (!model || !model.n) throw new Error('没有细胞数据');
    const genes = model.genes || [];
    if (!genes.length) throw new Error('宽表里没有基因列（除坐标/亚群外的数值列会被当成基因）');

    /* 1. 分簇 */
    let labels;
    if (P.mode === 'kmeans') {
      const k = Math.max(2, Math.min(30, Math.round(2 + 8 * (P.resolution || 0.8))));
      /* 取方差最大的基因做特征，而不是简单取前 N 个（前 N 个常常是同一批高表达管家基因） */
      const vmax = Math.min(P.maxGenes, genes.length);
      const varr = genes.map((g) => {
        let m = 0;
        for (let i = 0; i < model.n; i++) m += (model.cells[i].expr[g] || 0);
        m /= model.n;
        let ss = 0;
        for (let i = 0; i < model.n; i++) { const t = (model.cells[i].expr[g] || 0) - m; ss += t * t; }
        return { g, v: ss / model.n };
      }).sort((a, b) => b.v - a.v);
      const use = varr.slice(0, vmax).map((x) => x.g);
      const n = model.n, dim = use.length;
      const X = new Float64Array(n * dim);
      for (let j = 0; j < dim; j++) {
        const g = use[j];
        let m = 0;
        for (let i = 0; i < n; i++) m += (model.cells[i].expr[g] || 0);
        m /= n;
        let ss = 0;
        for (let i = 0; i < n; i++) { const t = (model.cells[i].expr[g] || 0) - m; ss += t * t; }
        const sd = Math.sqrt(ss / n) || 1;
        for (let i = 0; i < n; i++) X[i * dim + j] = ((model.cells[i].expr[g] || 0) - m) / sd;
      }
      const asg = kmeans(X, n, dim, k, 99);
      labels = Array.from(asg, (c) => 'C' + c);
    } else {
      labels = model.cells.map((c) => String(c.cluster == null ? 'NA' : c.cluster));
    }

    /* 2. 簇名（保持首次出现顺序） */
    const cl = [];
    const clIdx = new Map();
    labels.forEach((v) => { if (!clIdx.has(v)) { clIdx.set(v, cl.length); cl.push(v); } });
    const nC = cl.length;
    const members = cl.map(() => []);
    labels.forEach((v, i) => members[clIdx.get(v)].push(i));

    /* 3. 每簇每个基因的平均表达 */
    const genesUsed = new Set(markers.flatMap((m) => m.genes));
    const present = genes.filter((g) => genesUsed.has(g));
    const meanExpr = new Map();          // gene → Float64Array(nC)
    present.forEach((g) => {
      const arr = new Float64Array(nC);
      members.forEach((idx, c) => {
        let s = 0;
        idx.forEach((i) => { s += model.cells[i].expr[g] || 0; });
        arr[c] = idx.length ? s / idx.length : 0;
      });
      meanExpr.set(g, arr);
    });
    /* 4. 跨簇 z 标准化 */
    const zExpr = new Map();
    present.forEach((g) => {
      const v = meanExpr.get(g);
      let m = 0;
      for (let c = 0; c < nC; c++) m += v[c] / nC;
      let ss = 0;
      for (let c = 0; c < nC; c++) { const t = v[c] - m; ss += t * t; }
      const sd = Math.sqrt(ss / Math.max(1, nC - 1)) || 1e-6;
      const z = new Float64Array(nC);
      for (let c = 0; c < nC; c++) z[c] = (v[c] - m) / sd;
      zExpr.set(g, z);
    });

    /* 5. 打分 */
    const types = markers.map((m) => m.type);
    const miss = markers.map((m) => m.genes.filter((g) => !meanExpr.has(g)));
    const score = new Float64Array(nC * types.length);
    markers.forEach((m, ti) => {
      const hit = m.genes.filter((g) => zExpr.has(g));
      if (!hit.length) return;
      for (let c = 0; c < nC; c++) {
        let s = 0;
        hit.forEach((g) => { s += zExpr.get(g)[c]; });
        score[c * types.length + ti] = s / hit.length;
      }
    });

    /* 6. 每簇取最高分 + margin + 支撑 marker */
    const assign = [];
    for (let c = 0; c < nC; c++) {
      let bi = -1, bv = -Infinity, second = -Infinity;
      for (let t = 0; t < types.length; t++) {
        const v = score[c * types.length + t];
        if (v > bv) { second = bv; bv = v; bi = t; } else if (v > second) second = v;
      }
      const top = markers[bi] ? markers[bi].genes.filter((g) => zExpr.has(g))
        .map((g) => ({ g, z: zExpr.get(g)[c] })).sort((a, b) => b.z - a.z).slice(0, 3) : [];
      assign.push({
        cluster: cl[c], type: bi >= 0 ? types[bi] : '未命中',
        score: bv === -Infinity ? 0 : bv,
        margin: (bv === -Infinity || second === -Infinity) ? 0 : bv - second,
        n: members[c].length,
        top,
      });
    }
    const typeOf = new Array(model.n);
    labels.forEach((v, i) => { typeOf[i] = assign[clIdx.get(v)].type; });

    return {
      cells: model.cells, labels, typeOf, types, cl, assign,
      score, nCluster: nC, nType: types.length,
      mode: P.mode, k: nC, resolution: P.resolution,
      stats: {
        genes: genes.length, genesUsed: present.length,
        markers: markers.reduce((a, m) => a + m.genes.length, 0),
        missing: miss.reduce((a, m) => a + m.length, 0),
        missingSample: [].concat.apply([], miss).slice(0, 6),
      },
    };
  }

  /* ---------------- 出图：注释后的 UMAP ---------------- */
  function svgWrap(st, inner, W, H) {
    W = Math.round(W || st.width); H = Math.round(H || st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }

  function typeColorMap(res) {
    const map = new Map();
    let k = 0;
    res.typeOf.forEach((t) => { if (!map.has(t)) map.set(t, PAL[k++ % PAL.length]); });
    res.types.forEach((t) => { if (!map.has(t)) map.set(t, PAL[k++ % PAL.length]); });
    map.set('未命中', '#cccccc');
    return map;
  }

  function figAnno(res, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    if (!res || !res.cells.length) return svgWrap(st, T(W / 2, H / 2, '没有数据', { anchor: 'middle', size: 14, fill: '#8b94a5' }), W, H);
    const cmap = typeColorMap(res);

    /* 图例宽度按最长类型名估 */
    const used = [];
    res.typeOf.forEach((t) => { if (used.indexOf(t) < 0) used.push(t); });
    const legendW = st.showLegend
      ? Math.min(W * 0.42, Math.max(96, Math.max.apply(null, used.map((t) => textW(t, st.legendSize))) + 26))
      : 10;
    const pad = { l: 52, r: legendW, t: st.title ? 46 : 30, b: 48 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;

    let bx0 = Infinity, bx1 = -Infinity, by0 = Infinity, by1 = -Infinity;
    res.cells.forEach((c) => {
      bx0 = Math.min(bx0, c.x); bx1 = Math.max(bx1, c.x);
      by0 = Math.min(by0, c.y); by1 = Math.max(by1, c.y);
    });
    const padX = (bx1 - bx0) * 0.05 || 1, padY = (by1 - by0) * 0.05 || 1;
    bx0 -= padX; bx1 += padX; by0 -= padY; by1 += padY;
    const X = (v) => x0 + (v - bx0) / (bx1 - bx0) * (x1 - x0);
    const Y = (v) => y0 - (v - by0) / (by1 - by0) * (y0 - y1);

    let s = '';
    if (st.panel) {
      s += '<rect x="' + x0 + '" y="' + y1 + '" width="' + (x1 - x0) + '" height="' + (y0 - y1)
        + '" fill="#fbfcfe" stroke="#e6e9f0" rx="6"></rect>';
    }
    res.cells.forEach((c, i) => {
      const t = res.typeOf[i];
      s += '<circle cx="' + X(c.x).toFixed(1) + '" cy="' + Y(c.y).toFixed(1) + '" r="' + st.pointSize
        + '" fill="' + (cmap.get(t) || '#cccccc') + '" fill-opacity="' + st.pointOpacity + '"><title>'
        + esc((c.id || 'cell') + ' | ' + t) + '</title></circle>';
    });

    /* 坐标轴 */
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#9aa3b2" stroke-width="1.1"></line>'
      + '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#9aa3b2" stroke-width="1.1"></line>';
    niceTicks(bx0, bx1).forEach((v) => {
      if (v < bx0 - 1e-9 || v > bx1 + 1e-9) return;
      s += '<line x1="' + X(v).toFixed(1) + '" y1="' + y0 + '" x2="' + X(v).toFixed(1) + '" y2="' + (y0 + 4)
        + '" stroke="#9aa3b2"></line>'
        + T(X(v), y0 + st.axisSize + 6, String(+v.toFixed(2)), { anchor: 'middle', size: st.axisSize, fill: '#6b7484', font: st.font });
    });
    niceTicks(by0, by1).forEach((v) => {
      if (v < by0 - 1e-9 || v > by1 + 1e-9) return;
      s += '<line x1="' + (x0 - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + x0 + '" y2="' + Y(v).toFixed(1)
        + '" stroke="#9aa3b2"></line>'
        + T(x0 - 7, Y(v) + st.axisSize * 0.35, String(+v.toFixed(2)), { anchor: 'end', size: st.axisSize, fill: '#6b7484', font: st.font });
    });
    s += T((x0 + x1) / 2, H - 12, 'UMAP1', { anchor: 'middle', size: st.axisSize + 0.5, fill: '#7b8496', font: st.font })
      + T(14, (y0 + y1) / 2, 'UMAP2', { anchor: 'middle', size: st.axisSize + 0.5, fill: '#7b8496', font: st.font, rotate: -90 });

    /* 图例 */
    if (st.showLegend) {
      const cols = Math.max(1, Math.round(st.legendCols));
      const perCol = Math.ceil(used.length / cols);
      const colW = legendW / cols;
      used.forEach((t, i) => {
        const col = Math.floor(i / perCol), row = i % perCol;
        const lx = x1 + 12 + col * colW;
        const ly = y1 + 14 + row * (st.legendSize + 8);
        const n = res.typeOf.filter((x) => x === t).length;
        s += '<circle cx="' + (lx + 3.5) + '" cy="' + (ly - 3.5) + '" r="3.4" fill="' + (cmap.get(t) || '#ccc') + '"></circle>'
          + T(lx + 11, ly, fitText(t, st.legendSize, colW - 26), { size: st.legendSize, fill: '#4a5262', font: st.font })
          + T(lx + colW - 18, ly, String(n), { anchor: 'end', size: st.legendSize - 1, fill: '#9aa3b2', font: st.font });
      });
      s += T(x1 + 12, y1 + 2, st.legendTitle || 'celltype', { size: st.legendSize + 0.5, weight: 600, fill: '#26303f', font: st.font });
    }

    if (st.title) s += T(W / 2, 24, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: st.titleColor, font: st.font });
    return svgWrap(st, s, W, H);
  }

  /* ---------------- 出图：簇 × 细胞类型 score 热图 ---------------- */
  function figScore(res, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    if (!res || !res.nCluster) return svgWrap(st, T(W / 2, H / 2, '没有数据', { anchor: 'middle', size: 14, fill: '#8b94a5' }), W, H);
    const nC = res.nCluster, nT = res.nType;
    let vmax = 0.5;
    for (let i = 0; i < res.score.length; i++) vmax = Math.max(vmax, Math.abs(res.score[i]));
    vmax = Math.ceil(vmax * 2) / 2;

    const rowLabel = res.assign.map((a) => a.cluster);
    const padL = Math.min(W * 0.3, Math.max(70,
      Math.max.apply(null, rowLabel.map((x) => textW(x, st.labelSize))) + 16));
    const padB = Math.min(170, Math.max(70,
      Math.max.apply(null, res.types.map((x) => textW(x, st.labelSize))) * 0.72 + 30));
    const padT = st.title ? 46 : 22;
    const padR = 152;
    const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
    const cw = (x1 - x0) / nT, ch = (y1 - y0) / nC;

    let s = '';
    for (let c = 0; c < nC; c++) {
      for (let t = 0; t < nT; t++) {
        const v = res.score[c * nT + t] / vmax;      // −1..1
        const rgb = v < 0 ? mix('#ffffff', '#2c5cb5', -v) : mix('#ffffff', '#c0392b', v);
        const x = x0 + t * cw, y = y0 + c * ch;
        s += '<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + cw.toFixed(1)
          + '" height="' + ch.toFixed(1) + '" fill="rgb(' + rgb.join(',') + ')" stroke="#fff" stroke-width="1"><title>'
          + esc('簇 ' + res.assign[c].cluster + ' × ' + res.types[t] + '  score='
            + res.score[c * nT + t].toFixed(2)) + '</title></rect>';
      }
      /* 选中的那个画个框 */
      const best = res.types.indexOf(res.assign[c].type);
      if (best >= 0) {
        s += '<rect x="' + (x0 + best * cw + 1).toFixed(1) + '" y="' + (y0 + c * ch + 1).toFixed(1)
          + '" width="' + (cw - 2).toFixed(1) + '" height="' + (ch - 2).toFixed(1)
          + '" fill="none" stroke="#1c2230" stroke-width="1.6" stroke-dasharray="3 2"></rect>';
      }
      s += T(x0 - 8, y0 + (c + 0.5) * ch + st.labelSize * 0.36,
        fitText(res.assign[c].cluster, st.labelSize, padL - 14),
        { anchor: 'end', size: st.labelSize, fill: '#3a4252', font: st.font })
        + T(x1 + 8, y0 + (c + 0.5) * ch + st.labelSize * 0.36,
          fitText(res.assign[c].type, st.labelSize - 0.5, padR - 52),
          { size: st.labelSize - 0.5, fill: '#1f6feb', font: st.font });
    }
    res.types.forEach((t, i) => {
      const cx = x0 + (i + 0.5) * cw;
      s += T(cx, y1 + 7, fitText(t, st.labelSize, Math.max(40, ch * 2.2)), {
        anchor: 'start', size: st.labelSize, fill: '#3a4252', font: st.font, rotate: 45,
      });
    });
    s += T((x0 + x1) / 2, H - 10, '细胞类型（虚线框 = 该簇的注释结果）',
      { anchor: 'middle', size: st.axisSize, fill: '#7b8496', font: st.font });

    /* 色标贴最右侧，别和注释标签挤在一起 */
    const bw = 10;
    const lx = x1 + padR - bw - 6;
    const ly = y0, lh = Math.min(130, (y1 - y0) * 0.55);
    for (let i = 0; i < 30; i++) {
      const v = vmax - (i / 29) * 2 * vmax;
      const rgb = v < 0 ? mix('#ffffff', '#2c5cb5', -v / vmax) : mix('#ffffff', '#c0392b', v / vmax);
      s += '<rect x="' + lx + '" y="' + (ly + i * lh / 30).toFixed(1) + '" width="' + bw + '" height="'
        + (lh / 30 + 0.5).toFixed(1) + '" fill="rgb(' + rgb.join(',') + ')"></rect>';
    }
    s += T(lx - 4, ly + 4, vmax.toFixed(1), { anchor: 'end', size: st.legendSize - 1, fill: '#4a5262', font: st.font })
      + T(lx - 4, ly + lh, (-vmax).toFixed(1), { anchor: 'end', size: st.legendSize - 1, fill: '#4a5262', font: st.font })
      + T(lx - 4, ly + lh + 14, 'z score', { anchor: 'end', size: st.legendSize - 1, fill: '#7b8496', font: st.font });

    if (st.title) s += T(W / 2, 24, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: st.titleColor, font: st.font });
    return svgWrap(st, s, W, H);
  }

  /* ---------------- 结果表 ---------------- */
  function tableCsv(res) {
    const head = ['cluster', 'n_cells', 'assigned', 'score', 'margin', 'top_markers'];
    const body = res.assign.map((a) => [
      '"' + String(a.cluster).replace(/"/g, '""') + '"', a.n, '"' + a.type + '"',
      a.score.toFixed(3), a.margin.toFixed(3),
      '"' + a.top.map((x) => x.g + '(z=' + x.z.toFixed(1) + ')').join(' ') + '"',
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  /* ---------------- 示例：构造一套肺组织单细胞 ----------------
   * 每个类型一组高斯团（UMAP 坐标），表达 = 基线 + 自身 marker 抬高 + 噪声。
   * 用途是验证整条链路（分簇 → 打分 → 配色 → 出图），不能当生物学结论。 */
  function demo(seed) {
    let s = seed || 20261123;
    const rnd = () => { s = (1103515245 * s + 12345) % 2147483648; return s / 2147483648; };
    const gauss = () => {
      const u = Math.max(1e-9, rnd()), v = rnd();
      return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    };
    const plan = [
      ['AT1 (alveolar type I)', 130, -9, 2.5, 1.2],
      ['AT2 (alveolar type II)', 150, 4, -2.5, 1.4],
      ['Capillary aerocyte', 110, -1, 5.5, 1.0],
      ['General capillary EC', 90, 2, 1.5, 0.9],
      ['Club cell', 80, -6, -4, 0.9],
      ['Ciliated cell', 60, -1, 0.5, 0.6],
      ['Myeloid cell', 120, 6, 5.5, 1.2],
      ['Pericyte', 70, -5.5, -6.5, 0.8],
    ];
    const genes = [];
    const seen = new Set();
    Object.keys(LUNG).forEach((t) => LUNG[t].forEach((g) => {
      if (!seen.has(g)) { seen.add(g); genes.push(g); }
    }));
    /* 掺一批背景基因，避免「只有 marker」的假数据 */
    for (let i = 0; i < 220; i++) genes.push('BG' + (i + 1));
    const cells = [];
    plan.forEach(([type, n, cx, cy, sd]) => {
      const mk = LUNG[type] || [];
      for (let i = 0; i < n; i++) {
        const expr = {};
        genes.forEach((g) => { expr[g] = Math.max(0, 0.35 + gauss() * 0.22); });
        mk.forEach((g) => { if (g in expr) expr[g] = Math.max(0, 2.6 + gauss() * 0.45); });
        cells.push({
          id: type.split(/[ (]/)[0] + '_' + (i + 1),
          x: cx + gauss() * sd, y: cy + gauss() * sd,
          cluster: type, expr,
        });
      }
    });
    return { cells, genes, clusters: plan.map((p) => p[0]), n: cells.length, source: '构造示例（肺）' };
  }

  root.MM = {
    annotate, parseMarkers, figAnno, figScore, tableCsv, demo,
    LUNG, TISSUES, DEFAULTS, kmeans,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
