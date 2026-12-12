/* 多分组聚类热图：基因 × 样本的 log(FC) 矩阵 + 上方两级分组色条（纯 SVG，无依赖）
 *
 * 与「差异基因热图」「β 多样性聚类热图」的分工：
 *   - 差异基因热图：两组比较后的 top 基因，颜色是行 z 分数，样本按相关距离聚类。
 *   - β 多样性热图：OTU × 样本的相对丰度，行列都聚类。
 *   - 本图：一张已经算好的 log(FC)/标准化矩阵，**列的顺序由分组表决定**（组织 → 亚组），
 *     行按层次聚类重排，列上方叠两级注释色条。这就是微生信「多分组聚类热图」的画法：
 *     列不聚类，是因为列的意义就在于「按分组摆好」，聚散了分组色条就没法合并成大块。
 *
 * 输入两张表：
 *   数据一：首行样本 ID、首列物质 ID，中间数值（FPKM / 标准化后 / log(FC)）。NA 视为 0。
 *   数据二：首列样本名，其余每列一级分组（如 group1 = a/c/v，group2 = 组织）。
 */
(function (root) {
  'use strict';

  /* 距离：口径与 R stats::dist 对齐，换算法结果可直接与 R 复现 */
  const DISTANCES = [
    {
      id: 'euclidean', name: 'euclidean 欧氏距离',
      note: '两点直线距离 sqrt(Σ(x−y)²)。最常用；量纲不同或未标准化时会被方差大的列主导。',
    },
    {
      id: 'maximum', name: 'maximum 切比雪夫距离',
      note: '各坐标差绝对值的最大值 max|x−y|。只看「差得最多的那一维」，对单个极端值极敏感。',
    },
    {
      id: 'canberra', name: 'canberra 坎贝拉距离',
      note: 'Σ|x−y|/(|x|+|y|)，逐元素归一化后再求和。对接近 0 的值更敏感，适合含大量 0 的表达矩阵。',
    },
    {
      id: 'binary', name: 'binary 汉明距离',
      note: '只比「是否为 0」的模式：不同的位点占比。丢掉数值大小，只保留检出/未检出结构。',
    },
    {
      id: 'minkowski', name: 'minkowski 闵可夫斯基距离',
      note: '(Σ|x−y|^p)^(1/p)。p=1 是曼哈顿、p=2 退化成欧氏；p 越小越稳健、越大越被极端维主导。',
    },
  ];

  /* 连接法：Lance–Williams 递推，与 R stats::hclust 的 7 种一一对应 */
  const LINKAGES = [
    { id: 'complete', name: 'complete 最长距离法', note: '类间距离取两类最远样本。偏紧、簇较均衡，平台默认。' },
    { id: 'ward.D', name: 'ward.D 离差平方和法', note: '按方差分析合并，簇内离差平方和增量最小。会倾向切出大小相近的簇。' },
    { id: 'ward.D2', name: 'ward.D2（距离平方上的 Ward）', note: '在平方距离上做 Ward，等价于对欧氏距离的标准 Ward 法。' },
    { id: 'single', name: 'single 最短距离法', note: '取两类最近样本。容易「链式」拉长，把渐变连成一条。' },
    { id: 'average', name: 'average 类平均法（UPGMA）', note: '取两类所有配对距离的均值。最稳健的通用选择。' },
    { id: 'mcquitty', name: 'mcquitty（WPGMA）', note: '取两类「已合并距离」的算术平均，不考虑类大小。' },
    { id: 'median', name: 'median 中间距离法（WPGMA-中位）', note: '最长与最短之间的折中；可能出现父节点比子节点近的倒挂。' },
    { id: 'centroid', name: 'centroid 重心法', note: '类间距离定义为两类重心距离，同样可能出现倒挂。' },
  ];

  const DEFAULT_STYLE = {
    width: 820,
    height: 360,
    cellW: 0,               // 0 = 按画布均分
    cellH: 0,
    cluster: true,
    showTree: true,
    treeW: 64,
    linkage: 'complete',
    distance: 'euclidean',
    minkowskiP: 3,
    /* 色标 */
    low: '#2166AC',
    mid: '#FFFFFF',
    high: '#B2182B',
    zMin: null,             // null = 按数据自适应
    zMax: null,
    /* 单元格 */
    showBorder: true,
    borderColor: '#333333',
    borderWidth: 0.6,
    showValue: true,
    rotateValue: false,
    valueColor: '#333333',
    valueSize: 7.5,
    autoWhiteOnDark: true,
    numType: 'decimal',     // decimal | scientific
    decimals: 2,
    /* 文字 */
    font: 'Arial',
    showRowNames: true,
    rowNameSize: 9.5,
    rowNameColor: '#222222',
    /* 分组色条 */
    showAnno: true,
    annoSize: 9,
    annoReverse: true,      // 最后一列分组画在最上面（与平台原图一致）
    anno2Colors: ['#DC0C1B', '#48AC95', '#4968A9', '#ED716B', '#C89D0D', '#16B4E9', '#5AAF33',
      '#8E44AD', '#E67E22', '#34495E'],
    anno1Colors: ['#37B18E', '#9F8DC2', '#D86AA5', '#4A90D9', '#D4A017',
      '#7FB800', '#C0392B', '#16A085'],
    /* 标题与图例 */
    title: '',
    titleSize: 14,
    titleColor: '#1c2230',
    showLegend: true,
    legendTitle: 'log(FC)',
    legendSize: 8.5,
    legendW: 92,
    legendH: 9,
    background: '#FFFFFF',
  };

  /* ------------------------------ 小工具 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  /* 西文按 0.55em 估宽，中文按 1em。够用来预留右边距与判断标签是否放得下。 */
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u4e00-\u9fa5\uff00-\uffef]/.test(ch) ? 1 : 0.55;
    return w * size;
  }
  function hex2rgb(h) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(String(h).trim());
    if (!m) return [0, 0, 0];
    return [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)];
  }
  function rgb2hex(rgb) {
    return '#' + rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  /* 三节点发散色标：t=0 → low，0.5 → mid，1 → high */
  function rampColor(low, mid, high, t) {
    const a = hex2rgb(low), b = hex2rgb(mid), c = hex2rgb(high);
    const x = Math.max(0, Math.min(1, t));
    const seg = x <= 0.5 ? [a, b, x / 0.5] : [b, c, (x - 0.5) / 0.5];
    return rgb2hex([0, 1, 2].map((i) => seg[0][i] + (seg[1][i] - seg[0][i]) * seg[2]));
  }
  function lum(hex) {
    const [r, g, b] = hex2rgb(hex);
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return 0;   // NA 一律当 0（平台口径）
    const x = Number(s);
    return isFinite(x) ? x : 0;
  }

  /* ------------------------------ 解析 ------------------------------ */
  /* 首行是否表头：第一格像名字、第二格不是数字 → 是表头 */
  function hasHeader(rows) {
    if (!rows || !rows.length) return false;
    const c1 = String((rows[0] || [])[1] == null ? '' : rows[0][1]).trim();
    return c1 !== '' && !/^-?\d/.test(c1) && !/^(na|nan)$/i.test(c1);
  }

  function parseMatrix(rows) {
    if (!rows || rows.length < 2) throw new Error('数据一至少要有表头和一行数据');
    const head = rows[0] || [];
    const samples = [];
    const colIdx = [];
    for (let c = 1; c < head.length; c++) {
      const nm = String(head[c] == null ? '' : head[c]).trim();
      if (nm) { samples.push(nm); colIdx.push(c); }
    }
    if (!samples.length) throw new Error('数据一首行没有读到样本名');

    const items = [];
    const seen = new Set();
    rows.slice(1).forEach((row) => {
      const nm = String(row[0] == null ? '' : row[0]).trim();
      if (!nm) return;
      if (seen.has(nm)) throw new Error('数据一里物质 ID 重复：' + nm);
      seen.add(nm);
      items.push({ name: nm, vals: colIdx.map((c) => num(row[c])) });
    });
    if (!items.length) throw new Error('数据一没有可用的物质行');
    return { samples, items };
  }

  /* known：矩阵里的样本名集合。分组表常常没有表头，此时首行就是「art_brain / a / Brain」，
   * 光看「第二格不是数字」会把它误判成表头、白白丢掉第一个样本。 */
  function parseGroups(rows, known) {
    if (!rows || rows.length < 2) return { cols: [], map: {}, empty: true };
    let start = 0;
    const firstCell = String((rows[0] || [])[0] == null ? '' : rows[0][0]).trim();
    const knownFirst = known && known.has ? known.has(firstCell) : false;
    if (hasHeader(rows) && !knownFirst) start = 1;
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => (r || []).length));
    const cols = [];
    for (let c = 1; c < nCol; c++) cols.push({ name: head[c] || ('分组' + c), idx: c });

    const map = {};      // sample -> [值1, 值2, ...]
    const names = [];
    rows.slice(start).forEach((r) => {
      const s = String(r[0] == null ? '' : r[0]).trim();
      if (!s) return;
      names.push(s);
      map[s] = cols.map((c) => String(r[c.idx] == null ? '' : r[c.idx]).trim());
    });
    /* 丢掉整列都是空的分组列（表里常见用来留白的列） */
    const keep = cols.filter((c, i) => names.some((s) => map[s][i]));
    const kept = cols.map((c, i) => ({ c, i })).filter((x) => keep.indexOf(x.c) >= 0);
    const remap = {};
    names.forEach((s) => { remap[s] = kept.map((x) => map[s][x.i]); });
    return { cols: kept.map((x) => x.c), map: remap, names, empty: names.length === 0 };
  }

  /* 合成 data：列顺序优先按分组表（分组表就是用户想要的排列），否则按矩阵列序 */
  function build(rows1, rows2) {
    const m = parseMatrix(rows1);
    const inMat = new Set(m.samples);
    const g = parseGroups(rows2 || [], inMat);
    let samples = m.samples.slice();
    if (g.names && g.names.length) {
      const ordered = g.names.filter((s) => inMat.has(s));
      const extra = m.samples.filter((s) => !g.names.includes(s));
      if (ordered.length) samples = ordered.concat(extra);
    }
    const sampleIdx = {};
    m.samples.forEach((s, i) => { sampleIdx[s] = i; });
    const order = samples.map((s) => sampleIdx[s]);

    const items = m.items.map((it) => ({ name: it.name, vals: order.map((i) => it.vals[i]) }));
    const groupCols = g.cols.map((c, k) => ({
      name: c.name,
      values: samples.map((s) => (g.map[s] ? (g.map[s][k] || '') : '')),
    }));

    let absMax = 0;
    items.forEach((it) => it.vals.forEach((v) => { if (Math.abs(v) > absMax) absMax = Math.abs(v); }));
    return {
      samples, items, groupCols,
      nRow: items.length, nCol: samples.length,
      absMax: absMax || 1,
      missingGroup: samples.filter((s) => !g.map[s]).length,
      extraGroup: (g.names || []).filter((s) => !inMat.has(s)),
    };
  }

  /* ------------------------------ 聚类 ------------------------------ */
  function pairDist(a, b, metric, p) {
    let s = 0, n = a.length;
    switch (metric) {
      case 'maximum':
        for (let i = 0; i < n; i++) s = Math.max(s, Math.abs(a[i] - b[i]));
        return s;
      case 'canberra':
        for (let i = 0; i < n; i++) {
          const d = Math.abs(a[i]) + Math.abs(b[i]);
          if (d > 0) s += Math.abs(a[i] - b[i]) / d;
        }
        return s;
      case 'binary':
        for (let i = 0; i < n; i++) if ((a[i] !== 0) !== (b[i] !== 0)) s += 1;
        return s / n;
      case 'minkowski': {
        const pp = p || 3;
        for (let i = 0; i < n; i++) s += Math.pow(Math.abs(a[i] - b[i]), pp);
        return Math.pow(s, 1 / pp);
      }
      default:
        for (let i = 0; i < n; i++) { const d = a[i] - b[i]; s += d * d; }
        return Math.sqrt(s);
    }
  }

  function mergeDist(method, dij, dim, djm, ni, nj, nm) {
    const sq = method === 'ward.D2' || method === 'centroid' || method === 'median';
    const a = sq ? dim * dim : dim;
    const b = sq ? djm * djm : djm;
    const c = sq ? dij * dij : dij;
    let r;
    if (method === 'single') r = Math.min(dim, djm);
    else if (method === 'complete') r = Math.max(dim, djm);
    else if (method === 'average') r = (ni * dim + nj * djm) / (ni + nj);
    else if (method === 'mcquitty') r = (dim + djm) / 2;
    else if (method === 'ward.D' || method === 'ward.D2') r = ((ni + nm) * a + (nj + nm) * b - nm * c) / (ni + nj + nm);
    else if (method === 'centroid') r = (ni * a + nj * b) / (ni + nj) - (ni * nj * c) / ((ni + nj) * (ni + nj));
    else if (method === 'median') r = a / 2 + b / 2 - c / 4;
    else r = (ni * dim + nj * djm) / (ni + nj);
    return sq ? Math.sqrt(Math.max(0, r)) : Math.max(0, r);
  }

  /* 凝聚式层次聚类：O(n³)，行数几十到几百量级够用；返回叶序与合并记录 */
  function hclust(vectors, metric, method, p) {
    const n = vectors.length;
    if (n < 2) return { order: vectors.map((_, i) => i), merges: [], maxH: 0, inverted: 0 };
    const cap = 2 * n;
    const D = new Array(cap);
    for (let i = 0; i < cap; i++) { D[i] = new Float64Array(cap); }
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) D[i][j] = D[j][i] = pairDist(vectors[i], vectors[j], metric, p);

    const size = new Float64Array(cap);
    const active = new Uint8Array(cap);
    for (let i = 0; i < n; i++) { size[i] = 1; active[i] = 1; }
    const merges = [];
    let next = n, lastH = 0, inverted = 0;

    for (let step = 0; step < n - 1; step++) {
      let bi = -1, bj = -1, bd = Infinity;
      for (let i = 0; i < next; i++) {
        if (!active[i]) continue;
        for (let j = i + 1; j < next; j++) {
          if (!active[j]) continue;
          const d = D[i][j];
          if (d < bd) { bd = d; bi = i; bj = j; }
        }
      }
      if (bi < 0) break;
      /* 倒挂保护：centroid / median / ward.D 可能给出父节点比子节点近，拉平即可 */
      let h = bd;
      if (h < lastH) { inverted += 1; h = lastH; }
      lastH = h;
      const k = next;
      size[k] = size[bi] + size[bj];
      active[k] = 1;
      for (let m = 0; m < next; m++) {
        if (!active[m] || m === bi || m === bj) continue;
        const d = mergeDist(method, D[bi][bj], D[bi][m], D[bj][m], size[bi], size[bj], size[m]);
        D[k][m] = D[m][k] = d;
      }
      D[k][bi] = D[bi][k] = 0;
      D[k][bj] = D[bj][k] = 0;
      active[bi] = 0; active[bj] = 0;
      merges.push({ a: bi, b: bj, h, id: k, size: size[k] });
      next += 1;
    }

    /* 中序遍历拿到叶序 */
    const kids = {};
    merges.forEach((m) => { kids[m.id] = [m.a, m.b]; });
    const order = [];
    (function walk(id) {
      if (kids[id]) { walk(kids[id][0]); walk(kids[id][1]); }
      else order.push(id);
    })(next - 1);

    return {
      order, merges,
      maxH: merges.length ? Math.max.apply(null, merges.map((m) => m.h)) : 0,
      inverted,
      nodes: kids,
    };
  }

  /* ------------------------------ 出图 ------------------------------ */
  /* 自动色标上限：默认取 max|v|，但当极值远高于主体分布（>1.8 倍 90 分位）时，
   * 用 90 分位截断——否则个别 ±1 的强信号会把色阶拉平，其余格子一律发白。
   * 截断量会在状态栏报出来，不藏着。 */
  function autoZMax(data) {
    const abs = [];
    data.items.forEach((it) => it.vals.forEach((v) => {
      const a = Math.abs(v);
      if (a > 0) abs.push(a);
    }));
    if (!abs.length) return 1;
    abs.sort((a, b) => a - b);
    const top = abs[abs.length - 1];
    const p90 = abs[Math.floor(0.9 * (abs.length - 1))];
    if (top > p90 * 1.8 && p90 > 0) return Math.ceil(p90 * 20) / 20;
    return top;
  }

  function groupColors(values, palette) {    const map = {};
    const list = [];
    values.forEach((v) => {
      if (!v || map[v]) return;
      map[v] = palette[list.length % palette.length];
      list.push(v);
    });
    return { map, list };
  }

  function fmt(v, style) {
    const d = Math.max(0, Math.min(6, Number(style.decimals) || 0));
    if (style.numType === 'scientific') return v.toExponential(d);
    const s = v.toFixed(d);
    /* 避免出现 "-0.00" */
    return /^-0(\.0+)?$/.test(s) ? s.slice(1) : s;
  }

  function render(data, styleIn) {
    const style = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Math.max(320, Number(style.width) || DEFAULT_STYLE.width);
    const H = Math.max(200, Number(style.height) || DEFAULT_STYLE.height);
    const head = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
    if (!data || !data.nRow) return head + '</svg>';

    const font = style.font;
    const pad = { l: 8, t: 10, r: 8, b: 8 };
    const titleH = style.title ? style.titleSize + 12 : 0;

    /* 行序：聚类或原序 */
    let rowOrder = data.items.map((_, i) => i);
    let dendro = null;
    if (style.cluster && data.nRow > 1) {
      const vectors = data.items.map((it) => it.vals);
      dendro = hclust(vectors, style.distance, style.linkage, style.minkowskiP);
      if (dendro.order.length === data.nRow) rowOrder = dendro.order;
    }
    const rows = rowOrder.map((i) => data.items[i]);

    /* 分组色条：按「上下顺序」排列（默认反转，让大组在上） */
    let annoCols = style.showAnno ? data.groupCols.filter((c) => c.values.some(Boolean)) : [];
    if (style.annoReverse) annoCols = annoCols.slice().reverse();
    const annoRowH = Math.max(12, style.annoSize + 7);
    const annoH = annoCols.length ? annoCols.length * annoRowH + 3 : 0;

    /* 预留宽度：树 + 行名 + 图例 */
    const treeW = (style.cluster && style.showTree && dendro) ? Math.max(20, Number(style.treeW) || 64) : 0;
    const nameW = style.showRowNames
      ? Math.max(0, Math.max.apply(null, rows.map((r) => textW(r.name, style.rowNameSize)))) + 8 : 2;
    const legendH = style.showLegend ? 44 : 0;

    const availW = W - pad.l - pad.r - treeW - nameW;
    const availH = H - pad.t - pad.b - titleH - annoH - legendH - 4;
    const cellW = Number(style.cellW) > 0 ? Number(style.cellW) : Math.max(4, availW / data.nCol);
    const cellH = Number(style.cellH) > 0 ? Number(style.cellH) : Math.max(4, availH / Math.max(1, data.nRow));
    const heatW = cellW * data.nCol;
    const heatH = cellH * data.nRow;
    const heatX = pad.l + treeW;
    const heatY = pad.t + titleH + annoH + 4;

    /* 色标范围：默认按 |最大值| 对称，这样 0 一定落在白色中点。
     * 注意 Number(null) === 0，所以必须先判空再转数字，否则「自动」会退化成 0。 */
    const blank = (x) => x == null || x === '' || x === 'null';
    let zMax = blank(style.zMax) ? null : Number(style.zMax);
    let zMin = blank(style.zMin) ? null : Number(style.zMin);
    if (zMax == null || !isFinite(zMax) || zMax === 0) zMax = autoZMax(data);
    if (zMin == null || !isFinite(zMin)) zMin = -zMax;
    if (zMax <= zMin) { zMax = zMin + 1; }
    const tOf = (v) => (v - zMin) / (zMax - zMin);

    const p = [];
    p.push(head);
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/>');
    if (style.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(pad.t + style.titleSize) + '" font-family="' + esc(family(font))
        + '" font-size="' + style.titleSize + '" font-weight="600" fill="' + esc(style.titleColor)
        + '" text-anchor="middle">' + esc(style.title) + '</text>');
    }

    /* ---- 分组色条 ---- */
    const annoColorMaps = [];
    annoCols.forEach((col, ri) => {
      /* 最下面那行（最靠近热图）用亚组色板，其余用大组色板 */
      const pal = (annoCols.length > 1 && ri === annoCols.length - 1) ? style.anno1Colors : style.anno2Colors;
      const gc = groupColors(col.values, pal);
      annoColorMaps.push(gc);
      const y = pad.t + titleH + ri * annoRowH;
      /* 连续同值的列合并成一块，标签居中——这样 Brain 这类大组才不会每列重复写三遍 */
      let c = 0;
      while (c < data.nCol) {
        const v = col.values[c] || '';
        let c2 = c;
        while (c2 + 1 < data.nCol && (col.values[c2 + 1] || '') === v) c2 += 1;
        const x = heatX + c * cellW;
        const w = (c2 - c + 1) * cellW;
        if (v) {
          const fill = gc.map[v] || '#CCCCCC';
          p.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(w) + '" height="' + r2(annoRowH - 2)
            + '" fill="' + esc(fill) + '"/>');
          let size = style.annoSize;
          const tw = textW(v, size);
          if (tw > w - 4) size = Math.max(5, size * (w - 4) / tw);
          if (textW(v, size) > w - 2) {
            /* 实在放不下就截断，避免压到邻块 */
            let s = v;
            while (s.length > 1 && textW(s + '…', style.annoSize) > w - 2) s = s.slice(0, -1);
            p.push('<text x="' + r2(x + w / 2) + '" y="' + r2(y + annoRowH / 2 - 2)
              + '" font-family="' + esc(family(font)) + '" font-size="' + style.annoSize
              + '" fill="' + (lum(fill) > 0.6 ? '#333333' : '#FFFFFF') + '" text-anchor="middle"'
              + ' dominant-baseline="middle">' + esc(s + '…') + '</text>');
          } else {
            p.push('<text x="' + r2(x + w / 2) + '" y="' + r2(y + (annoRowH - 2) / 2)
              + '" font-family="' + esc(family(font)) + '" font-size="' + r2(size)
              + '" fill="' + (lum(fill) > 0.6 ? '#333333' : '#FFFFFF') + '" text-anchor="middle"'
              + ' dominant-baseline="middle">' + esc(v) + '</text>');
          }
        }
        c = c2 + 1;
      }
    });

    /* ---- 单元格 ---- */
    rows.forEach((r, ri) => {
      const y = heatY + ri * cellH;
      r.vals.forEach((v, ci) => {
        const x = heatX + ci * cellW;
        const fill = rampColor(style.low, style.mid, style.high, tOf(v));
        const stroke = style.showBorder
          ? ' stroke="' + esc(style.borderColor) + '" stroke-width="' + style.borderWidth + '"' : '';
        p.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(cellW) + '" height="' + r2(cellH)
          + '" fill="' + esc(fill) + '"' + stroke + '><title>' + esc(r.name + ' · ' + data.samples[ci]
            + '：' + (Math.abs(v) < 1e-12 ? '0' : v.toPrecision(4))) + '</title></rect>');
      });
    });

    /* ---- 格内数值：画在格子上方，避免被相邻格描边压住 ---- */
    if (style.showValue) {
      rows.forEach((r, ri) => {
        const y = heatY + ri * cellH;
        r.vals.forEach((v, ci) => {
          const x = heatX + ci * cellW;
          let size = style.valueSize;
          const txt = fmt(v, style);
          const tw = textW(txt, size);
          if (tw > cellW - 3) size = Math.max(4, size * (cellW - 3) / tw);
          const fill = rampColor(style.low, style.mid, style.high, tOf(v));
          const col = style.autoWhiteOnDark && lum(fill) < 0.42 ? '#FFFFFF' : style.valueColor;
          const cx = x + cellW / 2, cy = y + cellH / 2;
          p.push('<text x="' + r2(cx) + '" y="' + r2(cy) + '" font-family="' + esc(family(font))
            + '" font-size="' + r2(size) + '" fill="' + esc(col) + '" text-anchor="middle"'
            + ' dominant-baseline="middle"'
            + (style.rotateValue ? ' transform="rotate(-90 ' + r2(cx) + ' ' + r2(cy) + ')"' : '')
            + '>' + esc(txt) + '</text>');
        });
      });
    }

    /* ---- 行名 ---- */
    if (style.showRowNames) {
      rows.forEach((r, ri) => {
        p.push('<text x="' + r2(heatX + heatW + 6) + '" y="' + r2(heatY + ri * cellH + cellH / 2)
          + '" font-family="' + esc(family(font)) + '" font-size="' + style.rowNameSize
          + '" fill="' + esc(style.rowNameColor) + '" dominant-baseline="middle">' + esc(r.name) + '</text>');
      });
    }

    /* ---- 树状图（叶在右、根在左，同 R plot(hclust, horiz=TRUE)） ---- */
    if (dendro && style.showTree && treeW > 0) {
      const yOf = {};
      rows.forEach((r, ri) => { yOf[rowOrder[ri]] = heatY + ri * cellH + cellH / 2; });
      const hmax = dendro.maxH || 1;
      const xOf = {};
      const seg = [];
      dendro.merges.forEach((m) => {
        const x = heatX - 1 - (m.h / hmax) * (treeW - 3);
        xOf[m.id] = x;
        const c1 = m.a < data.nRow ? heatX - 1 : xOf[m.a];
        const c2 = m.b < data.nRow ? heatX - 1 : xOf[m.b];
        seg.push('M' + r2(x) + ' ' + r2(yOf[m.a]) + 'H' + r2(c1));
        seg.push('M' + r2(x) + ' ' + r2(yOf[m.b]) + 'H' + r2(c2));
        seg.push('M' + r2(x) + ' ' + r2(yOf[m.a]) + 'V' + r2(yOf[m.b]));
        yOf[m.id] = (yOf[m.a] + yOf[m.b]) / 2;
      });
      p.push('<path d="' + seg.join('') + '" fill="none" stroke="#333333" stroke-width="0.9"'
        + ' stroke-linejoin="miter" stroke-linecap="square"/>');
    }

    /* ---- 图例：发散色标 + 三档刻度 ---- */
    if (style.showLegend) {
      const lw = Math.min(heatW, Math.max(60, style.legendW));
      const lh = Math.max(6, style.legendH);
      const lx = heatX + (heatW - lw) / 2;
      const lyTop = heatY + heatH + 16;
      if (style.legendTitle) {
        p.push('<text x="' + r2(heatX + heatW / 2) + '" y="' + r2(lyTop - 4)
          + '" font-family="' + esc(family(font)) + '" font-size="' + (style.legendSize + 0.5)
          + '" fill="#333333" text-anchor="middle">' + esc(style.legendTitle) + '</text>');
      }
      const stops = 40;
      for (let i = 0; i < stops; i++) {
        const t0 = i / stops, t1 = (i + 1) / stops;
        p.push('<rect x="' + r2(lx + lw * t0) + '" y="' + r2(lyTop) + '" width="' + r2(lw * (t1 - t0) + 0.4)
          + '" height="' + r2(lh) + '" fill="' + rampColor(style.low, style.mid, style.high, (t0 + t1) / 2) + '"/>');
      }
      p.push('<rect x="' + r2(lx) + '" y="' + r2(lyTop) + '" width="' + r2(lw) + '" height="' + r2(lh)
        + '" fill="none" stroke="#999999" stroke-width="0.5"/>');
      const tickY = lyTop + lh + style.legendSize + 4;
      [[0, 'start', '≤' + fmt(zMin, style)],
        [0.5, 'middle', fmt((zMax + zMin) / 2, style)],
        [1, 'end', '≥' + fmt(zMax, style)]].forEach((t) => {
        p.push('<text x="' + r2(lx + lw * t[0]) + '" y="' + r2(tickY) + '" font-family="' + esc(family(font))
          + '" font-size="' + style.legendSize + '" fill="#333333" text-anchor="' + t[1]
          + '">' + esc(t[2]) + '</text>');
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  /* 整理表：行按当前聚类顺序导出，方便在正文或补充材料里核对 */
  function toCsv(data, style) {
    if (!data) return '';
    let order = data.items.map((_, i) => i);
    if (style && style.cluster && data.nRow > 1) {
      const r = hclust(data.items.map((it) => it.vals), style.distance || 'euclidean', style.linkage || 'complete', style.minkowskiP);
      if (r.order.length === data.nRow) order = r.order;
    }
    const head = ['name'].concat(data.samples);
    const lines = [head.join(',')];
    data.groupCols.forEach((c) => lines.push([c.name].concat(c.values).join(',')));
    order.forEach((i) => {
      const it = data.items[i];
      lines.push([it.name].concat(it.vals.map((v) => (Math.abs(v) < 1e-12 ? '0' : String(v)))).join(','));
    });
    return lines.join('\n');
  }

  root.GH = {
    DISTANCES, LINKAGES, DEFAULT_STYLE,
    build, parseMatrix, parseGroups, render, toCsv, hclust, autoZMax,
    groupColors, rampColor, fmt, textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
