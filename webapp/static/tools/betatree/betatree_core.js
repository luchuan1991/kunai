/* β 多样性进化树：丰度表 → 距离矩阵 → 层次聚类 → 矩形树（纯 SVG）
 *
 * 三步：
 *   1. dist()    样本两两距离（12 种指标，公式见下与 README）
 *   2. cluster() 层次聚类（8 种连接方式，Lance-Williams 递推）
 *   3. fig()     按分组给分支与叶标签上色，左侧图例
 *
 * 只做可视化层面的排序，不做 bootstrap / 支持度——树的拓扑是算法产物，不是统计结论。
 */
(function (root) {
  'use strict';

  /* ---------------- 指标与连接方式 ---------------- */
  const METRICS = [
    { id: 'bray', label: 'bray（Bray-Curtis）', note: '丰度差异 / 总量，0–1' },
    { id: 'jaccard', label: 'jaccard（有无）', note: '只看检出与否' },
    { id: 'euclidean', label: 'euclidean', note: '原始丰度的直线距离' },
    { id: 'manhattan', label: 'manhattan', note: '原始丰度的绝对差之和' },
    { id: 'canberra', label: 'canberra', note: '逐项相对差，对小差异敏感' },
    { id: 'clark', label: 'clark', note: '逐项相对差的平方和开方' },
    { id: 'kulczynski', label: 'kulczynski', note: '共有部分占各自总量的比例' },
    { id: 'chord', label: 'chord', note: '余弦距离，对总量不敏感' },
    { id: 'hellinger', label: 'hellinger', note: '相对丰度平方根的欧氏距离' },
    { id: 'horn', label: 'horn（Morisita-Horn）', note: '对优势种敏感' },
    { id: 'chisq', label: 'chisq', note: '卡方距离，按物种均值加权' },
    { id: 'aitchison', label: 'aitchison（CLR）', note: '组成数据专用，先做中心对数比' },
  ];
  const LINKAGES = [
    { id: 'average', label: 'average（类平均）' },
    { id: 'ward.D', label: 'ward.D' },
    { id: 'ward.D2', label: 'ward.D2' },
    { id: 'single', label: 'single（最短距离）' },
    { id: 'complete', label: 'complete（最长距离）' },
    { id: 'mcquitty', label: 'mcquitty' },
    { id: 'median', label: 'median（中间距离）' },
    { id: 'centroid', label: 'centroid（重心）' },
  ];

  const DEFAULT_COLORS = ['#C0392B', '#2C5CB5', '#D4A017', '#2E8B57', '#7D3C98',
    '#16A085', '#884EA0', '#E67E22', '#5D6D7E', '#B03A2E'];

  /* ---------------- 表解析 ---------------- */
  /* 首行是样本名（首格空或写 OTU/ASV）；首列是 OTU 名。返回行优先的 OTU × 样本矩阵。 */
  function parseAbundance(rows) {
    let t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) throw new Error('丰度表是空的');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const firstEmpty = head[0] === '' || /^(otu|asv|taxon|feature|id|物种|分类)/i.test(head[0]);
    const samples = (firstEmpty ? head.slice(1) : head.slice(1)).filter((s) => s !== '');
    if (!samples.length) throw new Error('丰度表首行没有样本名');
    const dup = samples.filter((s, i) => samples.indexOf(s) !== i);
    if (dup.length) throw new Error('样本名重复：' + dup.slice(0, 5).join('、'));

    const otus = [], mat = [];
    for (let r = 1; r < t.length; r++) {
      const row = t[r];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) continue;
      const line = [];
      for (let j = 0; j < samples.length; j++) {
        const v = parseFloat(String(row[j + 1] == null ? '' : row[j + 1]).trim());
        line.push(isFinite(v) ? v : 0);
      }
      otus.push(name);
      mat.push(line);
    }
    if (!otus.length) throw new Error('丰度表只有表头，没有 OTU 行');
    const dupO = otus.filter((s, i) => otus.indexOf(s) !== i);
    if (dupO.length) throw new Error('OTU 名重复：' + dupO.slice(0, 5).join('、'));
    return { otus: otus, samples: samples, mat: mat };
  }

  /* 两列：id / group。列名认不出就按顺序取前两列。 */
  function parseGroups(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) return { ids: [], map: {}, empty: true };
    const head = t[0].map((c) => String(c == null ? '' : c).trim().toLowerCase());
    let body = t, ig = -1, ic = -1;
    const isName = (h) => /^(id|sample|sampleid|sample_id|样本|样本名|名称)$/.test(h);
    const isGrp = (h) => /^(group|groups|分组|组别|groupid)$/.test(h);
    for (let i = 0; i < head.length; i++) {
      if (ig < 0 && isName(head[i])) ig = i;
      if (ic < 0 && isGrp(head[i])) ic = i;
    }
    if (ig < 0 && ic < 0) { ig = 0; ic = 1; body = t; }   // 没表头：两列数据
    else { body = t.slice(1); if (ig < 0) ig = 0; if (ic < 0) ic = 1; }
    const ids = [], map = {};
    for (const r of body) {
      const id = String(r[ig] == null ? '' : r[ig]).trim();
      const g = String(r[ic] == null ? '' : r[ic]).trim();
      if (!id) continue;
      ids.push(id);
      if (g) map[id] = g;
    }
    return { ids: ids, map: map, empty: !ids.length };
  }

  /* ---------------- 距离 ---------------- */
  /* 转成 样本 × 特征，便于按样本取向量 */
  function sampleMatrix(t) {
    const n = t.samples.length, p = t.otus.length;
    const M = new Float64Array(n * p);
    for (let i = 0; i < p; i++) {
      const row = t.mat[i];
      for (let j = 0; j < n; j++) M[j * p + i] = row[j];
    }
    return { M: M, n: n, p: p };
  }

  /* CLR：零用「该样本最小正丰度的一半」替换，再做中心对数比 */
  function clr(M, n, p) {
    const out = new Float64Array(n * p);
    for (let i = 0; i < n; i++) {
      const o = i * p;
      let s = 0, minPos = Infinity;
      for (let k = 0; k < p; k++) {
        const v = M[o + k];
        if (v > 0) { s += v; if (v < minPos) minPos = v; }
      }
      const d = minPos === Infinity ? 1 : minPos * 0.5;
      let tot = 0;
      for (let k = 0; k < p; k++) tot += M[o + k] > 0 ? M[o + k] : d;
      let ls = 0;
      const tmp = new Float64Array(p);
      for (let k = 0; k < p; k++) {
        const v = M[o + k] > 0 ? M[o + k] : d;
        tmp[k] = Math.log(v / tot);
        ls += tmp[k];
      }
      const mean = ls / p;
      for (let k = 0; k < p; k++) out[o + k] = tmp[k] - mean;
    }
    return out;
  }

  /* 12 种指标：相对丰度 p = x / Σx；euclidean / manhattan 按原始丰度（与 vegan 一致） */
  function dist(M, n, p, metric) {
    const D = new Float64Array(n * n);
    const S = new Float64Array(n), S2 = new Float64Array(n), NZ = new Int32Array(n);
    for (let i = 0; i < n; i++) {
      const o = i * p;
      let s = 0, q = 0, c = 0;
      for (let k = 0; k < p; k++) { const v = M[o + k]; s += v; q += v * v; if (v > 0) c += 1; }
      S[i] = s; S2[i] = q; NZ[i] = c;
    }
    const C = metric === 'aitchison' ? clr(M, n, p) : null;
    let colMean = null;
    if (metric === 'chisq') {
      colMean = new Float64Array(p);
      for (let k = 0; k < p; k++) {
        let s = 0;
        for (let i = 0; i < n; i++) s += (S[i] > 0 ? M[i * p + k] / S[i] : 0);
        colMean[k] = s / n;
      }
    }

    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        let v = 0;
        const oi = i * p, oj = j * p;
        if (metric === 'euclidean' || metric === 'manhattan') {
          let acc = 0;
          for (let k = 0; k < p; k++) { const d = M[oi + k] - M[oj + k]; acc += metric === 'euclidean' ? d * d : Math.abs(d); }
          v = metric === 'euclidean' ? Math.sqrt(acc) : acc;
        } else if (metric === 'bray') {
          let num = 0, den = 0;
          for (let k = 0; k < p; k++) {
            const a = M[oi + k], b = M[oj + k];
            num += Math.abs(a - b); den += a + b;
          }
          v = den > 0 ? num / den : 0;
        } else if (metric === 'jaccard') {
          let both = 0, either = 0;
          for (let k = 0; k < p; k++) {
            const a = M[oi + k] > 0, b = M[oj + k] > 0;
            if (a && b) both += 1;
            if (a || b) either += 1;
          }
          v = either > 0 ? 1 - both / either : 0;
        } else if (metric === 'canberra') {
          let acc = 0;
          for (let k = 0; k < p; k++) {
            const a = M[oi + k], b = M[oj + k], s = a + b;
            if (s > 0) acc += Math.abs(a - b) / s;
          }
          v = acc;
        } else if (metric === 'clark') {
          let acc = 0;
          for (let k = 0; k < p; k++) {
            const a = M[oi + k], b = M[oj + k], s = a + b;
            if (s > 0) { const d = (a - b) / s; acc += d * d; }
          }
          v = Math.sqrt(acc);
        } else if (metric === 'kulczynski') {
          let mn = 0;
          for (let k = 0; k < p; k++) mn += Math.min(M[oi + k], M[oj + k]);
          const t1 = S[i] > 0 ? mn / S[i] : 0, t2 = S[j] > 0 ? mn / S[j] : 0;
          v = 1 - 0.5 * (t1 + t2);
        } else if (metric === 'chord') {
          let ab = 0;
          for (let k = 0; k < p; k++) ab += M[oi + k] * M[oj + k];
          const den = Math.sqrt(S2[i] * S2[j]);
          v = den > 0 ? 1 - ab / den : 0;
        } else if (metric === 'hellinger') {
          let acc = 0;
          const di = S[i] > 0 ? S[i] : 1, dj = S[j] > 0 ? S[j] : 1;
          for (let k = 0; k < p; k++) {
            const d = Math.sqrt(M[oi + k] / di) - Math.sqrt(M[oj + k] / dj);
            acc += d * d;
          }
          v = Math.sqrt(acc);
        } else if (metric === 'horn') {
          let ab = 0;
          for (let k = 0; k < p; k++) ab += M[oi + k] * M[oj + k];
          const A = S[i], B = S[j];
          const la = A > 0 ? S2[i] / (A * A) : 0;
          const lb = B > 0 ? S2[j] / (B * B) : 0;
          const den = (la + lb) * A * B;
          v = den > 0 ? 1 - 2 * ab / den : 0;
        } else if (metric === 'chisq') {
          let acc = 0;
          const di = S[i] > 0 ? S[i] : 1, dj = S[j] > 0 ? S[j] : 1;
          for (let k = 0; k < p; k++) {
            const c = colMean[k];
            if (c > 0) { const d = M[oi + k] / di - M[oj + k] / dj; acc += d * d / c; }
          }
          v = Math.sqrt(acc);
        } else if (metric === 'aitchison') {
          let acc = 0;
          for (let k = 0; k < p; k++) { const d = C[oi + k] - C[oj + k]; acc += d * d; }
          v = Math.sqrt(acc);
        }
        if (!isFinite(v)) v = 0;
        D[i * n + j] = v;
        D[j * n + i] = v;
      }
    }
    return D;
  }

  /* ---------------- 层次聚类（Lance-Williams） ---------------- */
  /* 返回 merges: [{a, b, h, size, id}]，id 从 n 起；以及叶序 order。 */
  function cluster(D, n, method) {
    const sq = method === 'ward.D2';
    const N = 2 * n;
    const d = new Float64Array(N * N);
    /* 注意步长：D 是 n 宽、d 是 2n 宽，不能整段平拷（早先那样拷，距离全错位、前半段全是 0） */
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const v = D[i * n + j];
        d[i * N + j] = sq ? v * v : v;
      }
    }
    const size = new Int32Array(N).fill(1);
    const alive = new Uint8Array(N);
    for (let i = 0; i < n; i++) alive[i] = 1;
    const merges = [];
    let next = n;
    for (let step = 0; step < n - 1; step++) {
      let best = Infinity, bi = -1, bj = -1;
      for (let i = 0; i < next; i++) {
        if (!alive[i]) continue;
        for (let j = i + 1; j < next; j++) {
          if (!alive[j]) continue;
          const v = d[i * N + j];
          if (v < best) { best = v; bi = i; bj = j; }
        }
      }
      if (bi < 0) break;
      const ni = size[bi], nj = size[bj];
      const dij = best;
      const h = sq ? Math.sqrt(Math.max(0, best)) : best;
      for (let k = 0; k < next; k++) {
        if (!alive[k] || k === bi || k === bj) continue;
        const dik = d[bi * N + k], djk = d[bj * N + k];
        let nv;
        if (method === 'single') nv = Math.min(dik, djk);
        else if (method === 'complete') nv = Math.max(dik, djk);
        else if (method === 'average') nv = (ni * dik + nj * djk) / (ni + nj);
        else if (method === 'ward.D' || method === 'ward.D2') {
          /* 同一个递推式；区别在于 ward.D2 在平方距离上做、最后开方，ward.D 直接在距离上做（会倒挂） */
          nv = ((ni + size[k]) * dik + (nj + size[k]) * djk - size[k] * dij) / (ni + nj + size[k]);
        } else if (method === 'mcquitty') nv = (dik + djk) / 2;
        else if (method === 'median') nv = dik / 2 + djk / 2 - dij / 4;
        else if (method === 'centroid') {
          nv = (ni * dik + nj * djk) / (ni + nj) - (ni * nj) / ((ni + nj) * (ni + nj)) * dij;
        } else nv = (ni * dik + nj * djk) / (ni + nj);
        d[next * N + k] = nv;
        d[k * N + next] = nv;
      }
      alive[bi] = 0; alive[bj] = 0; alive[next] = 1;
      size[next] = ni + nj;
      merges.push({ a: bi, b: bj, h: h, size: ni + nj, id: next });
      next += 1;
    }

    /* 叶序：从最后一次合并往下走，先左后右 */
    const order = [];
    (function walk(id) {
      if (id < n) { order.push(id); return; }
      const m = merges[id - n];
      if (!m) { order.push(id); return; }
      walk(m.a); walk(m.b);
    })(next - 1);

    /* centroid / median / ward.D 会出现「倒挂」，画图前把高度拉平到不小于子节点 */
    const hOf = new Float64Array(next);
    merges.forEach((m) => {
      const ha = m.a < n ? 0 : hOf[m.a];
      const hb = m.b < n ? 0 : hOf[m.b];
      if (m.h < Math.max(ha, hb)) m.clamp = true;
      m.h = Math.max(m.h, ha, hb);
      hOf[m.id] = m.h;
    });
    return { merges: merges, order: order, root: next - 1, n: n };
  }

  /* ---------------- 出图 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }

  /* res: {cl, groups:[{sample, group}], dist:{min,max}} */
  function fig(res, st) {
    st = Object.assign({
      width: 760, height: 620, title: '', titleSize: 16, titleColor: '#1c2230',
      font: 'Arial', labelSize: 8.5, labelAngle: 90, showLabels: true,
      branchW: 1.4, baseColor: '#3a4252', showLegend: true,
      legendSize: 10, legendColor: '#333333', colors: {}, colorUnresolved: '#1a1a1a',
      padR: 6,
    }, st || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const cl = res.cl;
    const n = cl.n;
    const F = fam(st.font);
    const T = (x, y, s, o) => '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-family="' + esc(F)
      + '" font-size="' + o.size + '" fill="' + esc(o.fill) + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + '>' + esc(s) + '</text>';

    /* 每个叶子的组别 → 节点颜色（子孙叶同组才着色，否则用基础色） */
    const leafGroup = res.groups.map((g) => g.group || '');
    const groupsSeen = [];
    leafGroup.forEach((g) => { if (g && groupsSeen.indexOf(g) < 0) groupsSeen.push(g); });
    groupsSeen.sort();

    const nodeColor = new Map();
    const uniform = new Map();
    for (let i = 0; i < n; i++) {
      uniform.set(i, leafGroup[i] || '');
      nodeColor.set(i, leafGroup[i] ? (st.colors[leafGroup[i]] || st.baseColor) : st.baseColor);
    }
    cl.merges.forEach((m) => {
      const ga = uniform.get(m.a), gb = uniform.get(m.b);
      const g = ga && ga === gb ? ga : '';
      uniform.set(m.id, g);
      nodeColor.set(m.id, g ? (st.colors[g] || st.baseColor) : st.baseColor);
    });

    /* 叶序 → y；高度 → x */
    const yOf = new Map();
    const stepY = 1;
    cl.order.forEach((leaf, i) => yOf.set(leaf, i * stepY));
    cl.merges.forEach((m) => {
      yOf.set(m.id, (yOf.get(m.a) + yOf.get(m.b)) / 2);
    });
    const hMax = Math.max(1e-9, cl.merges.length ? cl.merges[cl.merges.length - 1].h : 1);

    const legendH = st.showLegend && groupsSeen.length
      ? Math.min(10, groupsSeen.length) * (st.legendSize + 5) + 16 : 0;
    const padT = (st.title ? Math.round(st.titleSize * 2) : 12) + 6;
    const padB = 16 + legendH;
    const labelW = st.showLabels
      ? Math.min(W * 0.3, Math.max(st.labelSize * 1.6, 26)) + 4 : 4;
    const x0 = 22, x1 = W - labelW - st.padR;
    const y0 = padT, y1 = H - padB;
    const plotH = y1 - y0;
    const rowH = plotH / Math.max(1, n);
    const Y = (leafIdx) => y0 + (leafIdx + 0.5) * rowH;
    /* 根在左、叶在右：h 越大越靠左 */
    const X = (h) => x1 - (h / hMax) * (x1 - x0);

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(F) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';

    /* 树枝 */
    cl.merges.forEach((m) => {
      const x = X(m.h).toFixed(2);
      const ya = Y(yOf.get(m.a)), yb = Y(yOf.get(m.b));
      const xa = m.a < n ? x1 : X((cl.merges[m.a - n] || {}).h || 0);
      const xb = m.b < n ? x1 : X((cl.merges[m.b - n] || {}).h || 0);
      const col = nodeColor.get(m.id) || st.baseColor;
      const wdt = st.branchW;
      s += '<path d="M' + xa.toFixed(2) + ' ' + ya.toFixed(2) + 'H' + x + 'V' + yb.toFixed(2)
        + 'H' + xb.toFixed(2) + '" fill="none" stroke="' + col + '" stroke-width="' + wdt
        + '" stroke-linecap="round" stroke-linejoin="round"></path>';
    });

    /* 叶标签（竖排） */
    if (st.showLabels) {
      /* labelAngle 从 select 来是字符串，先转数字，否则 0/45 都会落到竖排分支 */
      const angle = Number(st.labelAngle) || 0;
      /* 竖排时「字高」就是横向占位，行距小于字号就会互相叠住；按行高封顶，
       * 样本越多字号越小，宁可小一点也不要糊成一团。横排不受这个约束。 */
      const effSize = angle === 0 ? st.labelSize
        : Math.max(4.2, Math.min(st.labelSize, rowH * 0.94));
      cl.order.forEach((leaf, i) => {
        const y = Y(i);
        const name = res.groups[leaf] ? res.groups[leaf].sample : String(leaf);
        const col = leafGroup[leaf] ? (st.colors[leafGroup[leaf]] || st.baseColor) : st.colorUnresolved;
        if (angle === 0) {
          s += T(x1 + 6, y + effSize * 0.35, name, { size: effSize, fill: col });
        } else {
          const ang = angle === 45 ? 45 : -90;
          s += '<text x="' + (x1 + 6).toFixed(1) + '" y="' + (y + effSize * 0.35).toFixed(1)
            + '" font-family="' + esc(F) + '" font-size="' + effSize.toFixed(1) + '" fill="' + esc(col)
            + '" text-anchor="' + (ang === -90 ? 'end' : 'start') + '"'
            + ' transform="rotate(' + ang + ' ' + (x1 + 6).toFixed(1) + ' ' + (y + effSize * 0.35).toFixed(1) + ')">'
            + esc(name) + '</text>';
        }
      });
    }

    /* 图例：左下角竖排 */
    if (legendH) {
      let ly = H - padB + 8 + st.legendSize;
      const lx = x0;
      groupsSeen.slice(0, 10).forEach((g) => {
        s += '<rect x="' + lx + '" y="' + (ly - st.legendSize + 1).toFixed(1) + '" width="9" height="9" rx="1.5" fill="'
          + (st.colors[g] || st.baseColor) + '"></rect>'
          + T(lx + 14, ly, g, { size: st.legendSize, fill: st.legendColor });
        ly += st.legendSize + 5;
      });
      if (groupsSeen.length > 10) {
        s += T(lx + 14, ly, '… 共 ' + groupsSeen.length + ' 组', { size: st.legendSize - 1, fill: '#8b94a5' });
      }
    }

    if (st.title) {
      s += T(W / 2, Math.round(st.titleSize + 10), st.title,
        { size: st.titleSize, fill: st.titleColor, anchor: 'middle', weight: 600 });
    }
    return s + '</svg>';
  }

  /* ---------------- 结果表 ---------------- */
  function distCsv(D, names) {
    const rows = [['sample'].concat(names)];
    for (let i = 0; i < names.length; i++) {
      const line = [names[i]];
      for (let j = 0; j < names.length; j++) line.push(D[i * names.length + j].toFixed(5));
      rows.push(line);
    }
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  /* 距离为 0 的样本对：丰度完全相同。多半是复制粘贴时把同一列贴了两遍，
   * 图上会看到长度为 0 的分支——提醒一句，但不替用户删数据。 */
  function zeroPairs(D, n, samples, limit) {
    const out = [];
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        if (D[i * n + j] === 0) {
          out.push([samples ? samples[i] : i, samples ? samples[j] : j]);
          if (limit && out.length >= limit) return out;
        }
      }
    }
    return out;
  }

  function stats(D, n) {
    let min = Infinity, max = -Infinity, sum = 0, k = 0;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const v = D[i * n + j];
        if (v < min) min = v;
        if (v > max) max = v;
        sum += v; k += 1;
      }
    }
    return { min: k ? min : 0, max: k ? max : 0, mean: k ? sum / k : 0, pairs: k };
  }

  root.BT = {
    METRICS: METRICS, LINKAGES: LINKAGES, DEFAULT_COLORS: DEFAULT_COLORS,
    parseAbundance: parseAbundance, parseGroups: parseGroups, sampleMatrix: sampleMatrix,
    dist: dist, cluster: cluster, fig: fig, distCsv: distCsv, stats: stats, zeroPairs: zeroPairs,
    textW: textW,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
