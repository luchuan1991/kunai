/* 相关性和弦图（Correlation chord）
 * 全圆布局：每个物质一个扇区（弧长 ∝ 它参与的相关强度之和），
 * 两者之间的色带宽度 ∝ |r|，颜色按 r 的正负连续渐变（红正 / 绿负）。
 * 纯 SVG，无依赖。
 */
(function (root) {
  'use strict';

  const PALETTE = ['#E64A6B', '#4A90D9', '#8C8C8C', '#00A9A5', '#D2691E',
    '#7B1FA2', '#C9A227', '#2E8B57', '#B03A5B', '#3F51B5',
    '#C2185B', '#00838F', '#8D6E63'];

  const DEFAULTS = {
    width: 760,
    height: 900,
    title: '',
    titleSize: 15,
    labelSize: 11,
    labelPad: 12,         // 标签离图形的距离
    ring: 18,             // 扇区环宽度
    gap: 0.028,           // 扇区间隙（弧度）
    subGap: 0.006,        // 同一节点内相邻色带之间留的缝（弧度），不留缝会糊成一整块
    bend: 0.62,           // 色带向圆心弯的程度：1 = 控制点落在圆心，越小越平
    ribbonOpacity: 0.72,
    colorPos: '#D94A4A',  // 正相关
    colorNeg: '#5CB85C',  // 负相关
    showLegend: true,
    legendW: 150,
    truncate: 24,
    font: 'Arial',
    palette: PALETTE,
    order: 'greedy',      // 节点排布：greedy 相邻强相关 / input 按出现顺序
  };

  /* ------------------------------ 基础 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function cut(s, n) {
    s = String(s || '');
    let w = 0, out = '';
    for (const ch of s) {
      w += cjk(ch) ? 2 : 1;
      if (w > n * 2) return out + '…';
      out += ch;
    }
    return out;
  }
  function pt(cx, cy, r, a) { return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]; }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }
  function hex2rgb(h) {
    let s = String(h || '').replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    const n = parseInt(s, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    const k = Math.max(0, Math.min(1, t));
    return 'rgb(' + A.map((v, i) => Math.round(v + (B[i] - v) * k)).join(',') + ')';
  }

  /* --------------------------- 统计分布 --------------------------- */
  function lgamma(z) {
    const g = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = z, tmp = z + 5.5;
    tmp -= (z + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += g[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / z);
  }
  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-12, FPMIN = 1e-300;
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
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    return x < (a + 1) / (a + b + 2) ? bt * betacf(a, b, x) / a : 1 - bt * betacf(b, a, 1 - x) / b;
  }
  /* 相关系数的双侧 p：t = r√((n−2)/(1−r²))，p = I_{df/(df+t²)}(df/2, 1/2) */
  function rPvalue(r, n) {
    const df = n - 2;
    if (df <= 0) return 1;
    if (Math.abs(r) >= 1) return 0;
    const t2 = (r * r * df) / (1 - r * r);
    return Math.max(0, Math.min(1, betai(df / 2, 0.5, df / (df + t2))));
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows) {
    const clean = (rows || []).filter((r) => r && r.length && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (clean.length < 3) throw new Error('至少要有表头 + 2 个物质');
    const head = clean[0].map((v) => String(v == null ? '' : v).trim());
    const nS = head.length - 1;
    if (nS < 5) throw new Error('样本数只有 ' + nS + ' 个，至少需要 5 个（否则相关系数没有意义）');

    const names = [], mat = [];
    clean.slice(1).forEach((r, i) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) return;
      const vals = [];
      for (let j = 1; j <= nS; j++) {
        const v = Number(String(r[j] == null ? '' : r[j]).replace(/,/g, ''));
        if (!isFinite(v)) { vals.push(NaN); continue; }
        vals.push(v);
      }
      if (vals.every((v) => !isFinite(v))) return;
      names.push(nm);
      mat.push(vals);
    });
    if (names.length < 2) throw new Error('有效物质行不足 2 行');

    /* 有缺失值时按行剔除（相关系数只能成对计算，缺一个就把整个物质丢掉并告知） */
    const keep = mat.map((v) => v.every((x) => isFinite(x)));
    const dropped = keep.filter((k) => !k).length;
    const names2 = names.filter((_, i) => keep[i]);
    const mat2 = mat.filter((_, i) => keep[i]);
    const dup = new Set();
    const seen = new Set();
    names2.forEach((n) => { if (seen.has(n)) dup.add(n); seen.add(n); });
    if (dup.size) {
      throw new Error('物质名重复：' + Array.from(dup).slice(0, 3).join('、') + '——相关系数矩阵要求每个物质名唯一');
    }
    return { names: names2, samples: head.slice(1), mat: mat2, dropped };
  }

  /* ---------------------------- 相关系数 ---------------------------- */
  function ranks(arr) {
    const idx = arr.map((v, i) => [v, i]).sort((a, b) => a[0] - b[0]);
    const rk = new Array(arr.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && idx[j + 1][0] === idx[i][0]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) rk[idx[k][1]] = avg;
      i = j + 1;
    }
    return rk;
  }
  function pearson(a, b) {
    const n = a.length;
    let ma = 0, mb = 0;
    for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
    ma /= n; mb /= n;
    let sa = 0, sb = 0, sab = 0;
    for (let i = 0; i < n; i++) {
      const da = a[i] - ma, db = b[i] - mb;
      sa += da * da; sb += db * db; sab += da * db;
    }
    if (sa <= 0 || sb <= 0) return 0;   // 常数序列：无相关
    return sab / Math.sqrt(sa * sb);
  }

  function analyze(data, opts) {
    const P = Object.assign({ method: 'pearson', pCut: 0.05, topN: 20, log: false }, opts || {});
    const n = data.samples.length;
    /* 强度跨好几个数量级时先取 log，Pearson 才不被少数高丰度点主导；Spearman 只依赖秩，取不取都一样 */
    const X = data.mat.map((row) => (P.log ? row.map((v) => Math.log2(v + 1)) : row.slice()));
    const series = P.method === 'spearman' ? X.map(ranks) : X;
    const m = data.names.length;

    const all = [];
    for (let i = 0; i < m; i++) {
      for (let j = i + 1; j < m; j++) {
        const r = pearson(series[i], series[j]);
        all.push({ i, j, a: data.names[i], b: data.names[j], r, p: rPvalue(r, n) });
      }
    }
    const sig = all.filter((e) => e.p < P.pCut);
    sig.sort((a, b) => Math.abs(b.r) - Math.abs(a.r));
    const picked = sig.slice(0, Math.max(1, P.topN));

    /* 节点：只保留被选中的物质 */
    const idx = new Map();
    picked.forEach((e) => { idx.set(e.a, true); idx.set(e.b, true); });
    let nodes = Array.from(idx.keys());

    if (P.order === 'greedy' && picked.length > 1) nodes = seriate(nodes, picked);

    const pos = new Map(nodes.map((nm, i) => [nm, i]));
    const links = picked.map((e) => ({
      s: pos.get(e.a), t: pos.get(e.b), r: e.r, p: e.p, a: e.a, b: e.b,
      w: Math.abs(e.r),
    })).filter((l) => l.s != null && l.t != null);

    return {
      nodes, links, n, method: P.method, pCut: P.pCut, topN: P.topN, log: P.log,
      nPairs: all.length, nSig: sig.length,
      dropped: data.dropped || 0,
    };
  }

  /* 贪心排布：从最强的一对出发，每次接上「与已排节点相关最强」的未排节点，
   * 让强相关的物质挨在一起 → 色带短、交叉少。 */
  function seriate(nodes, links) {
    const adj = new Map(nodes.map((n) => [n, []]));
    /* 传进来的是原始 pair（有 r、没有 w），权重必须自己算——用 l.w 会全是 undefined，
     * 贪心判断恒为 false、静默退化成原顺序（曾因此误以为两种排序等价）。 */
    links.forEach((l) => {
      const w = Math.abs(l.r);
      adj.get(l.a).push([l.b, w]);
      adj.get(l.b).push([l.a, w]);
    });
    adj.forEach((arr) => arr.sort((x, y) => y[1] - x[1]));
    const used = new Set();
    const out = [];
    const start = links[0].a;      // links 已按 |r| 降序
    out.push(start); used.add(start);
    while (out.length < nodes.length) {
      let best = null, bestW = -1, fromCur = true;
      const cur = out[out.length - 1];
      adj.get(cur).forEach(([nb, w]) => { if (!used.has(nb) && w > bestW) { bestW = w; best = nb; } });
      if (best == null) {
        fromCur = false;
        /* 当前节点没未访邻居了：从已排节点里找与未排节点最强的一对，接上去重启链 */
        out.forEach((nd) => adj.get(nd).forEach(([nb, w]) => {
          if (!used.has(nb) && w > bestW) { bestW = w; best = nb; }
        }));
      }
      if (best == null) break;
      out.push(best); used.add(best);
    }
    nodes.forEach((n) => { if (!used.has(n)) out.push(n); });
    return out;
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(res, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const nodes = res.nodes, links = res.links;
    if (!nodes.length || !links.length) return empty(W, H, '没有满足阈值的相关对');

    const titleH = st.title ? 36 : 12;
    const fs = st.labelSize;
    const pLabels = nodes.map((n) => textW(cut(n, st.truncate), fs));
    const maxL = Math.max.apply(null, pLabels.concat([16]));

    const cx = W / 2;
    const cy = titleH + (H - titleH) / 2;
    /* 半径要同时放得下：图形本身 + 四个方向的标签 */
    const availV = (H - titleH) / 2 - maxL - st.labelPad - st.ring / 2 - 8;
    const availH = W / 2 - maxL - st.labelPad - st.ring / 2 - 8;
    const R = Math.max(70, Math.min(availV, availH));

    /* 节点权重 = 它参与的所有 |r| 之和，弧长按这个分配 */
    const weight = nodes.map(() => 0);
    links.forEach((l) => { weight[l.s] += l.w; weight[l.t] += l.w; });
    const sumW = weight.reduce((a, b) => a + b, 0);
    const gap = st.gap;
    const totalAngle = Math.PI * 2 - gap * nodes.length;

    /* 每个节点一个主弧段，再把主弧切成各条边的子弧 */
    let acc = -Math.PI / 2;
    const sec = nodes.map((nm, i) => {
      const span = totalAngle * (weight[i] / sumW);
      const a0 = acc + gap / 2;
      acc += span + gap;
      return { nm, i, a0, a1: a0 + span, weight: weight[i], subs: new Map() };
    });

    /* 子弧：同一条边在两端各占一段，宽度按 |r| 比例切 */
    sec.forEach((s) => {
      const mine = links.filter((l) => l.s === s.i || l.t === s.i);
      /* 按「对端节点在圆周上的位置」排序，色带就不会互相穿插 */
      mine.sort((l1, l2) => {
        const o1 = (l1.s === s.i ? l1.t : l1.s), o2 = (l2.s === s.i ? l2.t : l2.s);
        return o1 - o2;
      });
      const sum = mine.reduce((a, l) => a + l.w, 0) || 1;
      /* 每条色带两侧各让出 subGap：不留缝时相邻色带首尾相贴，
       * 整个扇区看起来像一整块实心，读者分不清有几条边。缝太宽又会把色带切细。 */
      const pad = Math.min(st.subGap, (s.a1 - s.a0) / Math.max(2, mine.length) * 0.3);
      let a = s.a0;
      mine.forEach((l) => {
        const w = (s.a1 - s.a0) * (l.w / sum);
        const b0 = a + pad, b1 = a + w - pad;
        s.subs.set(l, b1 > b0 ? [b0, b1] : [a + w / 2, a + w / 2 + 1e-4]);
        a += w;
      });
    });

    const out = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      out.push(T(W / 2, 24, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 色带：先画带，再压节点环 */
    const rIn = R - st.ring / 2;
    links.forEach((l) => {
      const A = sec[l.s].subs.get(l), B = sec[l.t].subs.get(l);
      if (!A || !B) return;
      const [ax0, ay0] = pt(cx, cy, rIn, A[0]);
      const [ax1, ay1] = pt(cx, cy, rIn, A[1]);
      const [bx0, by0] = pt(cx, cy, rIn, B[0]);
      const [bx1, by1] = pt(cx, cy, rIn, B[1]);
      const largeA = A[1] - A[0] > Math.PI ? 1 : 0;
      const largeB = B[1] - B[0] > Math.PI ? 1 : 0;
      /* 控制点不放在圆心、而是放在「端点→圆心」的 bend 处：
       * 全长落在圆心上时，几十条色带的边会全部擦着同一个点，中心糊成一团星芒；
       * 往外挪一点，色带仍然向心，但不再挤在一点。 */
      const bd = st.bend == null ? 1 : Math.max(0.2, Math.min(1, st.bend));
      const c1x = ax1 + (cx - ax1) * bd, c1y = ay1 + (cy - ay1) * bd;
      const c2x = bx1 + (cx - bx1) * bd, c2y = by1 + (cy - by1) * bd;
      const c3x = bx0 + (cx - bx0) * bd, c3y = by0 + (cy - by0) * bd;
      const c4x = ax0 + (cx - ax0) * bd, c4y = ay0 + (cy - ay0) * bd;
      const d = 'M' + r1(ax0) + ' ' + r1(ay0)
        + ' A' + r1(rIn) + ' ' + r1(rIn) + ' 0 ' + largeA + ' 1 ' + r1(ax1) + ' ' + r1(ay1)
        + ' C' + r1(c1x) + ' ' + r1(c1y) + ' ' + r1(c2x) + ' ' + r1(c2y) + ' ' + r1(bx1) + ' ' + r1(by1)
        + ' A' + r1(rIn) + ' ' + r1(rIn) + ' 0 ' + largeB + ' 0 ' + r1(bx0) + ' ' + r1(by0)
        + ' C' + r1(c3x) + ' ' + r1(c3y) + ' ' + r1(c4x) + ' ' + r1(c4y) + ' ' + r1(ax0) + ' ' + r1(ay0) + ' Z';
      /* 颜色强度跟 |r| 走：弱相关偏浅，强相关饱和，和色标一致 */
      const base = l.r >= 0 ? st.colorPos : st.colorNeg;
      const fill = mix('#FFFFFF', base, 0.3 + 0.7 * Math.min(1, Math.abs(l.r)));
      out.push('<path d="' + d + '" fill="' + fill + '" fill-opacity="' + st.ribbonOpacity
        + '" stroke="' + fill + '" stroke-opacity="0.35" stroke-width="0.5"><title>'
        + esc(l.a + ' — ' + l.b + '：r = ' + l.r.toFixed(3) + '，p = ' + (l.p < 1e-4 ? l.p.toExponential(1) : l.p.toFixed(4)))
        + '</title></path>');
    });

    /* 节点环 + 标签 */
    sec.forEach((s) => {
      const color = st.palette[s.i % st.palette.length];
      const [x0, y0] = pt(cx, cy, R, s.a0);
      const [x1, y1] = pt(cx, cy, R, s.a1);
      const large = s.a1 - s.a0 > Math.PI ? 1 : 0;
      out.push('<path d="M' + r1(x0) + ' ' + r1(y0) + ' A' + r1(R) + ' ' + r1(R) + ' 0 ' + large
        + ' 1 ' + r1(x1) + ' ' + r1(y1) + '" fill="none" stroke="' + color
        + '" stroke-width="' + st.ring + '"><title>'
        + esc(s.nm + '：相关强度合计 ' + s.weight.toFixed(2)) + '</title></path>');

      const mid = (s.a0 + s.a1) / 2;
      const [lx, ly] = pt(cx, cy, R + st.ring / 2 + st.labelPad, mid);
      let deg = mid * 180 / Math.PI;
      let anchor = 'start';
      if (Math.cos(mid) < 0) { deg += 180; anchor = 'end'; }
      out.push(T(lx, ly, cut(s.nm, st.truncate), {
        size: fs, anchor, fill: '#2B2B2B', font: st.font, weight: '600', rotate: deg,
      }));
    });

    /* 色标：左下角横条，绿 −1 → 白 0 → 红 +1 */
    if (st.showLegend) {
      const lw = st.legendW, lh = 11;
      const lx = 22, ly = H - 30;
      const gid = 'cor_' + Math.random().toString(36).slice(2, 8);
      out.push('<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="1" y2="0">'
        + '<stop offset="0" stop-color="' + st.colorNeg + '"/>'
        + '<stop offset="0.5" stop-color="#FFFFFF"/>'
        + '<stop offset="1" stop-color="' + st.colorPos + '"/></linearGradient></defs>');
      out.push('<rect x="' + r1(lx) + '" y="' + r1(ly) + '" width="' + lw + '" height="' + lh
        + '" fill="url(#' + gid + ')" stroke="#D8DEE8" stroke-width="0.6"></rect>');
      [['-1', 0], ['0', 0.5], ['1', 1]].forEach(([txt, t]) => {
        const x = lx + lw * t;
        out.push('<line x1="' + r1(x) + '" y1="' + r1(ly + lh) + '" x2="' + r1(x) + '" y2="' + r1(ly + lh + 3)
          + '" stroke="#9AA3B2" stroke-width="0.8"></line>');
        out.push(T(x, ly + lh + 14, txt, { size: Math.max(7.5, fs - 2), anchor: 'middle', fill: '#5B6472', font: st.font }));
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(st.font)) + '">'
      + out.join('') + '</svg>';
  }

  function empty(W, H, msg) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"/>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">'
      + esc(msg || '没有数据') + '</text></svg>';
  }

  function tableCsv(res) {
    const head = ['item1', 'item2', 'r', 'pvalue', 'abs_r', 'direction'];
    const body = res.links.slice()
      .sort((a, b) => Math.abs(b.r) - Math.abs(a.r))
      .map((l) => ['"' + l.a.replace(/"/g, '""') + '"', '"' + l.b.replace(/"/g, '""') + '"',
        l.r.toFixed(4), l.p.toExponential(3), Math.abs(l.r).toFixed(4), l.r >= 0 ? 'positive' : 'negative'
      ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  /* 全量相关矩阵（不止 top，便于拿去做热图或自查） */
  function fullCsv(data, opts) {
    const P = Object.assign({ method: 'pearson', pCut: 0.05, topN: 20, log: false }, opts || {});
    const n = data.samples.length;
    const X = data.mat.map((row) => (P.log ? row.map((v) => Math.log2(v + 1)) : row.slice()));
    const series = P.method === 'spearman' ? X.map(ranks) : X;
    const head = ['item1', 'item2', 'r', 'pvalue'];
    const body = [];
    for (let i = 0; i < data.names.length; i++) {
      for (let j = i + 1; j < data.names.length; j++) {
        const r = pearson(series[i], series[j]);
        body.push(['"' + data.names[i] + '"', '"' + data.names[j] + '"', r.toFixed(4),
          rPvalue(r, n).toExponential(3)].join(','));
      }
    }
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.CR = { parse, analyze, render, tableCsv, fullCsv, DEFAULTS, rPvalue, pearson };
})(typeof window !== 'undefined' ? window : globalThis);
