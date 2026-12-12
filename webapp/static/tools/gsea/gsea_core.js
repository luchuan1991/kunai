/* GSEA：排序表上的基因集富集（纯 SVG，无依赖）
 *
 * 流程：表达矩阵 + 两组 → 逐基因算排序指标 → 基因按指标降序 → 每个基因集算 running sum 与 ES
 * → 同规模随机基因集的经验零分布标准化得到 NES / p → BH 给 q → 按 |NES| 排序取前 N。
 * 输出：汇总曲线图（多集叠加）、单集三面板图（指标/hits/ES）、结果表。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 760,
    height: 620,
    topN: 20,           // 表与单集列表条数
    showTop: 8,         // 汇总图最多画几条曲线（多了看不清）
    metric: 'sig2noise', // sig2noise | ttest | fc | log2fc
    minSize: 10,
    maxSize: 1000,
    perm: 300,          // 每档规模随机基因集的抽样次数
    showP: true,
    title: '',
    xLabel: 'Rank in Ordered Dataset',
    yLabel: 'Running Enrichment Score',
    labelSize: 10,
    font: 'Arial',
  };
  const PALETTE = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3',
    '#937860', '#DA8BC3', '#64B5CD', '#CCB974', '#8C8C8C'];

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
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }
  function mean(a) { return a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN; }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) * (x - m), 0) / (a.length - 1));
  }
  function bh(p) {
    const m = p.length;
    const order = p.map((v, i) => [v, i]).sort((a, b) => a[0] - b[0]);
    const q = new Array(m).fill(1);
    let prev = 1;
    for (let rank = m; rank >= 1; rank--) {
      const [pv, i] = order[rank - 1];
      prev = Math.min(prev, pv * m / rank);
      q[i] = prev;
    }
    return q;
  }
  function normCdf(z) {
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989423 * Math.exp(-z * z / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? 1 - p : p;
  }
  /* 正态尾：perm 估算的 p 只用于排序/展示，不需要精确 t 分布 */
  function normSf(z) {
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989423 * Math.exp(-z * z / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? p : 1 - p;
  }

  /* ============================ 输入 ============================ */
  function parseExpr(rows) {
    if (!rows || rows.length < 2) throw new Error('表达矩阵至少要一行表头 + 一行数据');
    const head = rows[0].map((x) => String(x == null ? '' : x).trim());
    const samples = head.slice(1).filter((s) => s !== '');
    const genes = [], X = [], seen = new Set();
    for (let i = 1; i < rows.length; i++) {
      const c = rows[i];
      const g = String((c && c[0]) || '').trim();
      if (!g) continue;
      const key = g.toUpperCase();
      if (seen.has(key)) continue;      // 重复基因只留第一次
      seen.add(key);
      genes.push(g);
      X.push(samples.map((_, j) => {
        const v = Number(String(c[j + 1] == null ? '' : c[j + 1]).replace(/,/g, ''));
        return isFinite(v) ? v : 0;
      }));
    }
    if (!genes.length) throw new Error('没有读到基因行');
    return { genes, samples, X };
  }

  function parseGroup(rows, samples) {
    const recs = [];
    (rows || []).forEach((r) => {
      const s = String((r && r[0]) || '').trim();
      const g = String((r && r[1]) || '').trim();
      if (!s || !g) return;
      if (/^(sample|样本)$/i.test(s) || /^(group|分组|组别)$/i.test(g)) return;
      recs.push({ s, g });
    });
    const levels = [];
    recs.forEach((r) => { if (levels.indexOf(r.g) < 0) levels.push(r.g); });
    if (levels.length !== 2) {
      throw new Error('分组表里有 ' + levels.length + ' 个组；本工具只做两组比较（第一组=实验组）');
    }
    const inX = new Set(samples.map((x) => String(x).trim()));
    const a = recs.filter((r) => r.g === levels[0] && inX.has(r.s)).map((r) => r.s);
    const b = recs.filter((r) => r.g === levels[1] && inX.has(r.s)).map((r) => r.s);
    if (a.length < 2 || b.length < 2) {
      throw new Error('每组至少 2 个样本（当前 ' + a.length + ' vs ' + b.length + '）');
    }
    return { levels, caseS: a, ctrlS: b };
  }

  /* ============================ 排序 + ES ============================ */
  function rankGenes(expr, grp, metric, ens2sym, idType) {
    const idx = {};
    expr.samples.forEach((s, i) => { idx[String(s).trim()] = i; });
    const ci = grp.caseS.map((s) => idx[s]), di = grp.ctrlS.map((s) => idx[s]);
    const rows = [];
    expr.genes.forEach((g, i) => {
      const row = expr.X[i];
      const a = ci.map((j) => row[j]), b = di.map((j) => row[j]);
      const ma = mean(a), mb = mean(b);
      const sa = sd(a), sb = sd(b);
      let m = 0;
      if (metric === 'sig2noise') m = (ma - mb) / (sa + sb || 1e-9);
      else if (metric === 'ttest') {
        const se = Math.sqrt(sa * sa / a.length + sb * sb / b.length);
        m = se > 0 ? (ma - mb) / se : 0;
      } else if (metric === 'fc' || metric === 'log2fc') {
        /* 比值类指标只在两组均值同为正时成立；有负值（如已取 log 的比值）时退化为差值 */
        const ratio = ma > 0 && mb > 0 ? ma / mb : NaN;
        m = isFinite(ratio) && ratio > 0 ? (metric === 'fc' ? ratio : Math.log2(ratio)) : (ma - mb);
      }
      let sym = String(g).trim();
      if (idType === 'ENSEMBL') {
        const k = sym.toUpperCase().split('.')[0];
        sym = (ens2sym && (ens2sym[k] || ens2sym[sym])) || '';
      }
      rows.push({ gene: g, sym: String(sym).toUpperCase(), metric: m, meanA: ma, meanB: mb });
    });
    rows.sort((x, y) => y.metric - x.metric);
    return rows;
  }

  /* 单个基因集在已排序列表上的 running sum；返回 ES、峰值位置、曲线、leading edge */
  function enrichment(ranked, memberSet, weights) {
    const n = ranked.length;
    /* k 必须数「排序表里实际出现的成员」，不能用集合大小：
     * 基因集里有些基因不在矩阵里，用集合大小当 k 会让 running sum 末端回不到 0、ES 被放大 3–5 倍。 */
    let k = 0;
    for (let i = 0; i < n; i++) if (memberSet.has(ranked[i].sym)) k += 1;
    if (!k) return null;
    if (weights) {
      let wsum = 0;
      for (let i = 0; i < n; i++) if (memberSet.has(ranked[i].sym)) wsum += Math.abs(ranked[i].metric);
      if (wsum <= 0) wsum = k;
      const step = 1 / Math.max(n - k, 1);
      let rs = 0, best = 0, bestPos = 0, bestSign = 1;
      const curve = new Float64Array(n);
      for (let i = 0; i < n; i++) {
        rs += memberSet.has(ranked[i].sym) ? Math.abs(ranked[i].metric) / wsum : -step;
        curve[i] = rs;
        if (Math.abs(rs) > Math.abs(best)) { best = rs; bestPos = i; bestSign = rs >= 0 ? 1 : -1; }
      }
      return { es: best, peak: bestPos, curve, sign: bestSign };
    }
    return null;
  }

  /* ============================ 主流程 ============================ */
  function analyze(expr, grp, sets, opts) {
    const P = Object.assign({}, DEFAULTS, opts || {});
    const ranked = rankGenes(expr, grp, P.metric, opts && opts.ens2sym, (opts && opts.idType) || 'ENSEMBL');
    const active = ranked.filter((r) => r.sym);
    const unmapped = ranked.length - active.length;
    if (active.length < 50) {
      throw new Error('可用于排序的基因只有 ' + active.length + ' 个（未映射 ' + unmapped
        + ' 个）。GSEA 需要全转录组排序，基因太少时结果不可靠；请检查 ID 类型是否选错。');
    }

    const sizeOk = sets.map((s) => {
      const members = new Set(s.genes.map((g) => String(g).toUpperCase()));
      let hit = 0;
      for (const g of members) if (active.some((r) => r.sym === g)) hit += 1;
      return { s, members, overlap: hit };
    }).filter((x) => x.overlap >= P.minSize && x.overlap <= P.maxSize);

    if (!sizeOk.length) {
      throw new Error('没有基因集命中 ' + P.minSize + '–' + P.maxSize + ' 个排序基因，'
        + '请放宽「基因集范围」或换数据库');
    }

    /* --- 经验零分布：按集合大小分档，每档随机抽同样多的基因 --- */
    const bins = new Map();
    sizeOk.forEach((x) => {
      const b = Math.floor(x.overlap / 25) * 25;
      if (!bins.has(b)) bins.set(b, x.overlap);
    });
    const nullStats = new Map();
    const allSyms = active.map((r) => r.sym);
    let seed = 20261123;
    const rnd = () => {
      seed = (seed * 1103515245 + 12345) & 0x7fffffff;
      return seed / 0x7fffffff;
    };
    bins.forEach((size, bin) => {
      const vals = [];
      for (let t = 0; t < P.perm; t++) {
        const pick = new Set();
        while (pick.size < size) pick.add(allSyms[Math.floor(rnd() * allSyms.length)]);
        const e = enrichment(active, pick, true);
        if (e) vals.push(e.es);                 // 有符号，用来估零分布的宽度
      }
      const muAbs = mean(vals.map((v) => Math.abs(v))) || 1e-6;
      const sdSigned = sd(vals) || 1e-6;
      nullStats.set(bin, { mu: muAbs, sd: sdSigned, n: vals.length });
    });

    const rows = sizeOk.map((x) => {
      const e = enrichment(active, x.members, true);
      if (!e) return null;
      const bin = Math.floor(x.overlap / 25) * 25;
      const st = nullStats.get(bin) || { mu: 1, sd: 1, n: 0 };
      const nes = e.es / (st.mu || 1);
      /* 经验置换 p 在 200 次抽样下最小只能到 1/201，几乎所有明显富集的集合都会撞这个地板；
       * 所以用零分布的均值/标准差做正态近似，p 才有区分度。
       * 注意：这是近似值，不是 fgsea 的精确置换 p（基因集内基因相关会让本方法的 p 偏小）。 */
      const z = (Math.abs(e.es) - st.mu) / (st.sd || 1);
      const p = Math.min(1, Math.max(1e-6, 1 - normCdf(z)));
      /* leading edge：从峰值位置取与 ES 同号方向的累积贡献最大的那批基因 */
      const lead = [];
      if (e.sign > 0) {
        for (let i = 0; i <= e.peak; i++) if (x.members.has(active[i].sym)) lead.push(active[i].sym);
      } else {
        for (let i = e.peak; i < active.length; i++) if (x.members.has(active[i].sym)) lead.push(active[i].sym);
      }
      return {
        name: x.s.name,
        size: x.overlap,
        es: e.es,
        nes,
        p,
        peakRank: e.peak + 1,
        tags: lead.length / Math.max(1, x.overlap),
        list: lead.length / active.length,
        signal: (lead.length / Math.max(1, x.overlap)) * (1 - lead.length / active.length),
        leadingEdge: lead.slice(0, 40),
        curve: e.curve,
        sign: e.sign,
      };
    }).filter(Boolean);

    const q = bh(rows.map((r) => r.p));
    rows.forEach((r, i) => { r.q = q[i]; });
    /* 按 p 排序（并列时比 |NES|）：只按 |NES| 排会让几十个基因的小集合占据前面，
     * 小集合的零分布窄、NES 天然偏大，看着"最强"其实证据最弱。 */
    rows.sort((a, b) => (a.p - b.p) || (Math.abs(b.nes) - Math.abs(a.nes)));

    return {
      rows, ranked: active,
      nGenes: ranked.length, nRanked: active.length, unmapped,
      design: grp.levels[0] + ' vs ' + grp.levels[1],
      nCase: grp.caseS.length, nCtrl: grp.ctrlS.length,
      metric: P.metric, nSets: sizeOk.length, nSetsAll: sets.length,
      minSize: P.minSize, maxSize: P.maxSize, perm: P.perm,
    };
  }

  /* ============================ 图 1：汇总曲线 ============================ */
  function renderSummary(res, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const rows = (res.rows || []).slice(0, Math.max(1, st.showTop || 8));
    if (!rows.length) return emptySvg(W, H, '没有可展示的基因集');
    const n = res.ranked.length;

    const titleH = st.title ? 34 : 12;
    const pad = { l: 72, r: 236, t: titleH + 16, b: 96 };
    const x0 = pad.l, x1 = W - pad.r;
    const yTop = pad.t, yH = Math.max(90, (H - pad.b - pad.t) * 0.62);
    const yBot = yTop + yH + 26;
    const yBotH = Math.max(40, H - pad.b - yBot);

    let esMin = 0, esMax = 0;
    rows.forEach((r) => {
      for (let i = 0; i < n; i++) {
        const v = r.curve[i];
        if (v < esMin) esMin = v;
        if (v > esMax) esMax = v;
      }
    });
    const span = Math.max(0.05, Math.max(Math.abs(esMin), Math.abs(esMax)) * 1.12);
    const X = (i) => x0 + (i / Math.max(n - 1, 1)) * (x1 - x0);
    const Y = (v) => yTop + yH / 2 - (v / span) * (yH / 2);

    const mMin = Math.min.apply(null, res.ranked.map((r) => r.metric));
    const mMax = Math.max.apply(null, res.ranked.map((r) => r.metric));
    const MY = (v) => yBot + yBotH - ((v - mMin) / Math.max(mMax - mMin, 1e-9)) * yBotH;

    const p = [];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      p.push(T(W / 2, 22, st.title, { size: 15, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    } else {
      p.push(T(x0, yTop - 8, 'GSEA · ' + res.design + '（' + res.metric + '）',
        { size: 13, weight: '600', fill: '#1C2230', font: st.font }));
    }

    /* ES 面板 */
    p.push('<line x1="' + x0 + '" y1="' + r1(Y(0)) + '" x2="' + x1 + '" y2="' + r1(Y(0))
      + '" stroke="#C9D0DD" stroke-dasharray="3 3"></line>');
    rows.forEach((r, i) => {
      const color = PALETTE[i % PALETTE.length];
      let d = 'M' + r1(X(0)) + ' ' + r1(Y(0));
      /* 抽稀：曲线上最多 600 个点，避免几万段 path */
      const step = Math.max(1, Math.ceil(n / 600));
      for (let j = step; j < n; j += step) d += ' L' + r1(X(j)) + ' ' + r1(Y(r.curve[j]));
      d += ' L' + r1(X(n - 1)) + ' ' + r1(Y(r.curve[n - 1]));
      p.push('<path d="' + d + '" fill="none" stroke="' + color + '" stroke-width="1.4" stroke-opacity="0.9"><title>'
        + esc(r.name + '：NES=' + r.nes.toFixed(2) + '，p=' + r.p.toFixed(4)) + '</title></path>');
      /* 峰值点 */
      p.push('<circle cx="' + r1(X(r.peakRank - 1)) + '" cy="' + r1(Y(r.es)) + '" r="2.4" fill="' + color + '"/>');
    });
    p.push('<line x1="' + x0 + '" y1="' + yTop + '" x2="' + x0 + '" y2="' + (yTop + yH) + '" stroke="#9AA3B2"/>');
    p.push('<line x1="' + x0 + '" y1="' + (yTop + yH) + '" x2="' + x1 + '" y2="' + (yTop + yH) + '" stroke="#9AA3B2"/>');
    p.push(T(16, yTop + yH / 2, st.yLabel, {
      size: st.labelSize, anchor: 'middle', fill: '#4A5262', font: st.font, rotate: -90,
    }));
    [span, span / 2, 0, -span / 2, -span].forEach((v) => {
      p.push(T(x0 - 5, Y(v) + 3, v.toFixed(2), { size: st.labelSize - 1.5, anchor: 'end', fill: '#7B8496', font: st.font }));
    });

    /* 指标面板（灰面积） */
    let area = 'M' + r1(X(0)) + ' ' + r1(yBot + yBotH);
    const step2 = Math.max(1, Math.ceil(n / 600));
    for (let j = 0; j < n; j += step2) area += ' L' + r1(X(j)) + ' ' + r1(MY(res.ranked[j].metric));
    area += ' L' + r1(X(n - 1)) + ' ' + r1(yBot + yBotH) + ' Z';
    p.push('<path d="' + area + '" fill="#B9BEC7" fill-opacity="0.85" stroke="none"/>');
    p.push('<line x1="' + x0 + '" y1="' + r1(MY(0)) + '" x2="' + x1 + '" y2="' + r1(MY(0)) + '" stroke="#8B94A5" stroke-width="0.8"/>');
    p.push(T(16, yBot + yBotH / 2, 'Ranked list metric', {
      size: st.labelSize - 1, anchor: 'middle', fill: '#4A5262', font: st.font, rotate: -90,
    }));

    /* x 轴刻度 */
    [0, Math.round(n * 0.25), Math.round(n * 0.5), Math.round(n * 0.75), n].forEach((i) => {
      if (i > n) return;
      p.push(T(X(i), yBot + yBotH + 16, String(i), { size: st.labelSize - 1, anchor: 'middle', fill: '#7B8496', font: st.font }));
    });
    p.push(T((x0 + x1) / 2, H - 14, st.xLabel, { size: st.labelSize + 1, anchor: 'middle', fill: '#26303F', font: st.font }));

    /* 图例 */
    let ly = yTop + 10;
    rows.forEach((r, i) => {
      const color = PALETTE[i % PALETTE.length];
      p.push('<rect x="' + (x1 + 14) + '" y="' + (ly - 8) + '" width="9" height="9" fill="' + color + '"/>');
      p.push(T(x1 + 27, ly, cut(r.name, 34), { size: st.labelSize - 0.5, fill: '#3A4252', font: st.font }));
      p.push(T(x1 + 27, ly + 10, 'NES=' + r.nes.toFixed(2) + (st.showP ? '  p=' + r.p.toFixed(3) : ''),
        { size: st.labelSize - 1.5, fill: '#7B8496', font: st.font }));
      ly += 26;
    });
    return wrap(p, W, H, st);
  }

  /* ============================ 图 2：单集三面板 ============================ */
  function renderOne(res, idx, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const r = (res.rows || [])[idx || 0];
    if (!r) return emptySvg(W, H, '没有可展示的基因集');
    const n = res.ranked.length;
    const color = r.es >= 0 ? '#C0392B' : '#2C5F9E';

    const pad = { l: 74, r: 26, t: 58, b: 78 };
    const x0 = pad.l, x1 = W - pad.r;
    const totalH = H - pad.t - pad.b;
    const esH = totalH * 0.56, hitsH = totalH * 0.14, mH = totalH * 0.22;
    const yEs = pad.t, yHits = yEs + esH + 8, yMet = yHits + hitsH + 8;

    const X = (i) => x0 + (i / Math.max(n - 1, 1)) * (x1 - x0);
    const esAbs = Math.max(Math.abs(r.es) * 1.25, 0.05);
    const Y = (v) => yEs + esH - ((v + esAbs) / (2 * esAbs)) * esH;
    const mMin = Math.min.apply(null, res.ranked.map((x) => x.metric));
    const mMax = Math.max.apply(null, res.ranked.map((x) => x.metric));
    const MY = (v) => yMet + mH - ((v - mMin) / Math.max(mMax - mMin, 1e-9)) * mH;

    const p = [];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    p.push(T(W / 2, 22, r.name.length > 70 ? r.name.slice(0, 70) + '…' : r.name,
      { size: 13, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    p.push(T(W / 2, 40, 'NES=' + r.nes.toFixed(2) + '   ES=' + r.es.toFixed(3)
      + '   p=' + r.p.toFixed(4) + '   q=' + r.q.toFixed(4) + '   size=' + r.size
      + '   ' + (r.es > 0 ? '在 ' + res.design.split(' vs ')[0] + ' 组高表达' : '在 ' + res.design.split(' vs ')[1] + ' 组高表达'),
      { size: st.labelSize, anchor: 'middle', fill: '#5B6472', font: st.font }));

    /* leading edge 填充 */
    const peak = r.peakRank - 1;
    const leFrom = r.sign > 0 ? 0 : peak;
    const leTo = r.sign > 0 ? peak : n - 1;
    let le = 'M' + r1(X(leFrom)) + ' ' + r1(Y(0));
    const step = Math.max(1, Math.ceil((leTo - leFrom + 1) / 400));
    for (let i = leFrom; i <= leTo; i += step) le += ' L' + r1(X(i)) + ' ' + r1(Y(r.curve[i]));
    le += ' L' + r1(X(leTo)) + ' ' + r1(Y(0)) + ' Z';
    p.push('<path d="' + le + '" fill="' + color + '" fill-opacity="0.14" stroke="none"/>');

    /* ES 曲线 */
    let d = 'M' + r1(X(0)) + ' ' + r1(Y(0));
    const step2 = Math.max(1, Math.ceil(n / 800));
    for (let i = step2; i < n; i += step2) d += ' L' + r1(X(i)) + ' ' + r1(Y(r.curve[i]));
    d += ' L' + r1(X(n - 1)) + ' ' + r1(Y(r.curve[n - 1]));
    p.push('<path d="' + d + '" fill="none" stroke="' + color + '" stroke-width="1.7"/>');
    p.push('<line x1="' + x0 + '" y1="' + r1(Y(0)) + '" x2="' + x1 + '" y2="' + r1(Y(0)) + '" stroke="#C9D0DD" stroke-dasharray="3 3"/>');
    p.push('<line x1="' + r1(X(peak)) + '" y1="' + yEs + '" x2="' + r1(X(peak)) + '" y2="' + (yMet + mH)
      + '" stroke="#8B94A5" stroke-width="0.9" stroke-dasharray="4 3"/>');
    p.push('<circle cx="' + r1(X(peak)) + '" cy="' + r1(Y(r.es)) + '" r="3" fill="' + color + '"/>');
    p.push(T(16, yEs + esH / 2, 'Enrichment score', {
      size: st.labelSize - 0.5, anchor: 'middle', fill: '#4A5262', font: st.font, rotate: -90,
    }));
    [esAbs, 0, -esAbs].forEach((v) => {
      p.push(T(x0 - 5, Y(v) + 3, v.toFixed(2), { size: st.labelSize - 1.5, anchor: 'end', fill: '#7B8496', font: st.font }));
    });

    /* hits 条形码 */
    p.push('<rect x="' + x0 + '" y="' + yHits + '" width="' + (x1 - x0) + '" height="' + hitsH + '" fill="#FAFBFD"/>');
    const members = new Set(r.leadingEdge.concat([]));
    for (let i = 0; i < n; i++) {
      if (r.curve[i] === undefined) continue;
      /* 命中位置：曲线上升的地方（用相邻差判断，避免再存一份集合） */
      const up = i === 0 ? r.curve[0] > 0 : r.curve[i] > r.curve[i - 1] + 1e-12;
      if (up) {
        p.push('<line x1="' + r1(X(i)) + '" y1="' + (yHits + 2) + '" x2="' + r1(X(i)) + '" y2="'
          + (yHits + hitsH - 2) + '" stroke="' + color + '" stroke-width="1" stroke-opacity="0.75"/>');
      }
    }
    p.push(T(16, yHits + hitsH / 2, 'Hits', {
      size: st.labelSize - 0.5, anchor: 'middle', fill: '#4A5262', font: st.font, rotate: -90,
    }));

    /* 指标灰面积 */
    let area = 'M' + r1(X(0)) + ' ' + r1(yMet + mH);
    for (let i = 0; i < n; i += Math.max(1, Math.ceil(n / 500))) {
      area += ' L' + r1(X(i)) + ' ' + r1(MY(res.ranked[i].metric));
    }
    area += ' L' + r1(X(n - 1)) + ' ' + r1(yMet + mH) + ' Z';
    p.push('<path d="' + area + '" fill="#B9BEC7" fill-opacity="0.85"/>');
    p.push('<line x1="' + x0 + '" y1="' + r1(MY(0)) + '" x2="' + x1 + '" y2="' + r1(MY(0)) + '" stroke="#8B94A5" stroke-width="0.8"/>');
    p.push(T(16, yMet + mH / 2, 'Ranked list metric', {
      size: st.labelSize - 1, anchor: 'middle', fill: '#4A5262', font: st.font, rotate: -90,
    }));

    /* 轴 */
    [0, Math.round(n * 0.25), Math.round(n * 0.5), Math.round(n * 0.75), n].forEach((i) => {
      if (i > n) return;
      p.push(T(X(i), yMet + mH + 16, String(i), { size: st.labelSize - 1, anchor: 'middle', fill: '#7B8496', font: st.font }));
    });
    p.push(T((x0 + x1) / 2, H - 16, st.xLabel, { size: st.labelSize + 1, anchor: 'middle', fill: '#26303F', font: st.font }));
    p.push(T(x0, yMet + mH + 36, 'tags=' + (r.tags * 100).toFixed(1) + '%   list=' + (r.list * 100).toFixed(1)
      + '%   signal=' + (r.signal * 100).toFixed(1) + '%',
      { size: st.labelSize - 0.5, fill: '#7B8496', font: st.font }));

    return wrap(p, W, H, st);
  }

  function wrap(p, W, H, st) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(st.font)) + '">' + p.join('') + '</svg>';
  }
  function emptySvg(W, H, msg) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"/>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">' + esc(msg) + '</text></svg>';
  }

  function tableCsv(res) {
    const head = ['gene_set', 'size', 'ES', 'NES', 'pvalue', 'qvalue', 'rank_at_peak',
      'tags', 'list', 'signal', 'leading_edge'];
    const body = (res.rows || []).map((r) => [
      '"' + String(r.name).replace(/"/g, '""') + '"', r.size, r.es.toFixed(4), r.nes.toFixed(4),
      r.p.toExponential(3), r.q.toExponential(3), r.peakRank,
      r.tags.toFixed(3), r.list.toFixed(3), r.signal.toFixed(3),
      '"' + r.leadingEdge.join(' ') + '"',
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.GSEA = { analyze, renderSummary, renderOne, tableCsv, parseExpr, parseGroup, DEFAULTS };
})(typeof window !== 'undefined' ? window : globalThis);
