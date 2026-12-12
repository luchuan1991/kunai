/* 多组火山图（Cluster strip volcano）
 * x 轴是 cluster（分组），y 轴是 log2FC；点按 上调/下调/不显著 三色。
 * 与「火山图」不同：这里不看 −log10(p)，p 只参与判定。
 * 纯 SVG，无依赖。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 760,
    height: 560,
    title: '',
    titleSize: 15,
    xLabel: '',
    yLabel: 'log2(FoldChange)',
    labelSize: 10,
    tickSize: 11,
    axisSize: 10.5,
    pointR: 1.9,
    pointAlpha: 0.85,
    bandGap: 0.28,        // 带间空隙（占带宽比例）
    bandFill: '#F3F0FA',
    bandAlt: '#FFFFFF',
    colorUp: '#E64B35',
    colorDown: '#4DBBD5',
    colorNs: '#C9CED6',
    zeroLine: true,
    showLegend: true,
    labelAll: false,
    labelColor: '#333333',
    font: 'Arial',
  };

  /* ------------------------------ 基础 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    const halo = o.halo ? ' stroke="#FFFFFF" stroke-width="' + o.halo + '" stroke-linejoin="round" paint-order="stroke"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + halo + tr + '>' + esc(text) + '</text>';
  }
  /* 稳定伪随机：同一份数据每次出图抖动位置一致，导出前后能对上 */
  function hash01(i, salt) {
    let x = Math.sin((i + 1) * 12.9898 + salt * 78.233) * 43758.5453;
    return x - Math.floor(x);
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows) {
    const clean = (rows || []).filter((r) => r && r.length && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (clean.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const isNum = (v) => v != null && String(v).trim() !== '' && isFinite(Number(String(v).replace(/,/g, '')));
    const hasHeader = !(clean[0].length >= 3 && isNum(clean[0][1]) && isNum(clean[0][2]));
    const body = hasHeader ? clean.slice(1) : clean;
    const head = hasHeader ? clean[0].map((v) => String(v == null ? '' : v).trim()) : null;

    const pts = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      const fc = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      const pv = Number(String(r[2] == null ? '' : r[2]).replace(/,/g, ''));
      const cl = String(r[3] == null ? '' : r[3]).trim();
      if (!nm || !isFinite(fc) || !isFinite(pv) || !cl) { skipped += 1; return; }
      const lb = Number(String(r[4] == null ? '' : r[4]).replace(/,/g, ''));
      pts.push({ name: nm, fc, p: Math.max(pv, 0), cluster: cl, mark: lb === 1 });
    });
    if (!pts.length) throw new Error('没有读到有效行：需要 名称 / log2FC / p / cluster / 标签(0或1)');
    if (!hasHeader) skipped = Math.max(0, skipped - 1);

    const clusters = [];
    pts.forEach((q) => { if (clusters.indexOf(q.cluster) < 0) clusters.push(q.cluster); });

    return { pts, clusters, skipped, nameCol: head ? head[0] : 'name' };
  }

  function classify(data, opts) {
    const P = Object.assign({ pCut: 0.05, lfc: 1 }, opts || {});
    let nUp = 0, nDown = 0;
    data.pts.forEach((q) => {
      q.sig = Math.abs(q.fc) >= P.lfc && q.p <= P.pCut;
      q.dir = q.sig ? (q.fc > 0 ? 1 : -1) : 0;
      if (q.dir > 0) nUp += 1;
      if (q.dir < 0) nDown += 1;
    });
    return { pCut: P.pCut, lfc: P.lfc, nUp, nDown, nSig: nUp + nDown };
  }

  function niceTicks(min, max, target) {
    if (!(max > min)) return [min];
    const raw = (max - min) / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm <= 1.5 ? 1 : norm <= 3 ? 2 : norm <= 7 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) {
      out.push(Math.abs(v) < 1e-9 ? 0 : Number(v.toFixed(10)));
    }
    return out;
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(data, cls, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const pts = data.pts, clusters = data.clusters;
    if (!pts.length) return empty(W, H);

    const titleH = st.title ? 32 : 10;
    const legendH = st.showLegend ? 30 : 0;
    /* 底部要给旋转的 cluster 名留位置：名字越长，需要的斜向空间越大 */
    const maxNameW = Math.max.apply(null, clusters.map((c) => textW(c, st.tickSize)).concat([20]));
    const rotH = Math.min(90, 14 + maxNameW * 0.72);
    const m = { l: 60, r: 20, t: titleH + 10, b: rotH + 16 + legendH };
    const pw = Math.max(80, W - m.l - m.r);
    const ph = Math.max(60, H - m.t - m.b);

    let x0 = Math.min.apply(null, pts.map((q) => q.fc));
    let x1 = Math.max.apply(null, pts.map((q) => q.fc));
    const pad = Math.max(0.2, (x1 - x0) * 0.05);
    x0 = Math.min(x0 - pad, -cls.lfc - 0.2);
    x1 = Math.max(x1 + pad, cls.lfc + 0.2);

    const Y = (v) => m.t + ph - ((v - x0) / (x1 - x0)) * ph;

    /* 每个 cluster 一条等宽竖带 */
    const n = clusters.length;
    const bandW = pw / n;
    const inner = bandW * (1 - st.bandGap);
    const cxOf = (i) => m.l + bandW * (i + 0.5);
    const cIndex = new Map(clusters.map((c, i) => [c, i]));

    const out = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      out.push(T(W / 2, 22, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 交替底色带：一眼分得清相邻 cluster */
    clusters.forEach((c, i) => {
      if (i % 2 === 1) return;
      out.push('<rect x="' + r1(cxOf(i) - inner / 2) + '" y="' + r1(m.t) + '" width="' + r1(inner)
        + '" height="' + r1(ph) + '" fill="' + st.bandFill + '"></rect>');
    });

    const yt = niceTicks(x0, x1, 6);
    yt.forEach((v) => out.push('<line x1="' + r1(m.l) + '" y1="' + r1(Y(v)) + '" x2="' + r1(m.l + pw)
      + '" y2="' + r1(Y(v)) + '" stroke="#EDEFF4" stroke-width="0.8"></line>'));

    /* 0 线 */
    if (st.zeroLine && x0 < 0 && x1 > 0) {
      out.push('<line x1="' + r1(m.l) + '" y1="' + r1(Y(0)) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(Y(0))
        + '" stroke="#9AA3B2" stroke-width="0.9" stroke-dasharray="4 3"></line>');
    }

    /* 点：先不显著、后显著；同一层内按 y 排序，重叠时上层更"高" */
    const colorOf = (q) => (q.dir > 0 ? st.colorUp : q.dir < 0 ? st.colorDown : st.colorNs);
    const rNs = Math.max(1, st.pointR * 0.85);
    const drawGroup = (list, sig) => {
      list.forEach((q) => {
        const i = cIndex.get(q.cluster);
        const jx = (hash01(q._i, 1) - 0.5) * inner * 0.92;
        const x = cxOf(i) + jx;
        const y = Y(q.fc);
        const r = sig ? st.pointR : rNs;
        out.push('<circle cx="' + r1(x) + '" cy="' + r1(y) + '" r="' + r2(r) + '" fill="' + colorOf(q)
          + '" fill-opacity="' + (sig ? st.pointAlpha : Math.min(st.pointAlpha, 0.72)) + '"><title>'
          + esc(q.name + '（' + q.cluster + '）：log2FC ' + (q.fc >= 0 ? '+' : '') + q.fc.toFixed(3)
            + '，p ' + (q.p < 1e-4 ? q.p.toExponential(2) : q.p.toFixed(4))
            + (q.sig ? (q.dir > 0 ? '，上调' : '，下调') : '，不显著')) + '</title></circle>');
      });
    };
    pts.forEach((q, i) => { q._i = i; });
    drawGroup(pts.filter((q) => !q.sig), false);
    drawGroup(pts.filter((q) => q.sig), true);

    /* 标注：默认只标显著的；标签放在点上方，同一簇内做纵向防重叠 */
    let cand = pts.filter((q) => q.mark && (q.sig || st.labelAll));
    cand = cand.slice().sort((a, b) => cIndex.get(a.cluster) - cIndex.get(b.cluster) || b.fc - a.fc);
    const byCluster = new Map();
    cand.forEach((q) => {
      const i = cIndex.get(q.cluster);
      if (!byCluster.has(i)) byCluster.set(i, []);
      byCluster.get(i).push(q);
    });
    byCluster.forEach((list, i) => {
      /* 同一簇里从上往下排，逐个顶开 */
      let prev = -Infinity;
      list.sort((a, b) => Y(a.fc) - Y(b.fc));
      list.forEach((q) => {
        const px = cxOf(i) + (hash01(q._i, 1) - 0.5) * inner * 0.92;
        let ty = Y(q.fc) - st.labelSize - 4;
        ty = Math.max(ty, m.t + st.labelSize);
        if (ty < prev + st.labelSize + 1.4) ty = prev + st.labelSize + 1.4;
        prev = ty;
        out.push('<line x1="' + r1(px) + '" y1="' + r1(Y(q.fc) - 2) + '" x2="' + r1(px) + '" y2="' + r1(ty + 2)
          + '" stroke="#9AA3B2" stroke-width="0.5"></line>');
        out.push(T(px, ty, q.name, {
          size: st.labelSize, anchor: 'middle', fill: st.labelColor, font: st.font, halo: 2.4,
        }));
      });
    });

    /* 坐标轴 + cluster 名 */
    out.push('<line x1="' + r1(m.l) + '" y1="' + r1(m.t + ph) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(m.t + ph)
      + '" stroke="#C9CFD9" stroke-width="0.9"></line>');
    out.push('<line x1="' + r1(m.l) + '" y1="' + r1(m.t) + '" x2="' + r1(m.l) + '" y2="' + r1(m.t + ph)
      + '" stroke="#C9CFD9" stroke-width="0.9"></line>');
    yt.forEach((v) => {
      out.push('<line x1="' + r1(m.l - 3) + '" y1="' + r1(Y(v)) + '" x2="' + r1(m.l) + '" y2="' + r1(Y(v))
        + '" stroke="#C9CFD9" stroke-width="0.9"></line>');
      out.push(T(m.l - 6, Y(v) + st.tickSize * 0.35, String(v), { size: st.tickSize, anchor: 'end', fill: '#5B6472', font: st.font }));
    });
    clusters.forEach((c, i) => {
      const x = cxOf(i), y = m.t + ph + 6;
      out.push(T(x - 2, y, c, { size: st.tickSize, anchor: 'end', fill: '#3A4252', font: st.font, rotate: -45 }));
    });

    out.push(T(14, m.t + ph / 2, st.yLabel,
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600', rotate: -90 }));

    /* 图例：左下角，DOWN / UP（有不显著点时才加 NS） */
    if (st.showLegend) {
      const items = [['DOWN', st.colorDown], ['UP', st.colorUp]];
      if (pts.some((q) => !q.sig)) items.push(['Not sig', st.colorNs]);
      let lx = m.l;
      const ly = H - 8;
      items.forEach(([t, c]) => {
        out.push('<circle cx="' + r1(lx + 4) + '" cy="' + r1(ly - 4) + '" r="4.4" fill="' + c + '"></circle>');
        out.push(T(lx + 12, ly, t, { size: st.tickSize, fill: '#4A5262', font: st.font }));
        lx += 18 + textW(t, st.tickSize) + 16;
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(st.font)) + '">'
      + out.join('') + '</svg>';
  }

  function empty(W, H) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"/>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">没有数据</text></svg>';
  }

  function tableCsv(data, cls) {
    const head = ['name', 'cluster', 'log2FC', 'pvalue', 'label', 'significant', 'direction'];
    const body = data.pts.map((q) => ['"' + q.name.replace(/"/g, '""') + '"', '"' + q.cluster + '"',
      q.fc.toFixed(4), q.p.toExponential(3), q.mark ? 1 : 0,
      q.sig ? 'yes' : 'no', q.dir > 0 ? 'up' : q.dir < 0 ? 'down' : ''
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  /* 每个 cluster 的上下调计数，页面上直接出小结 */
  function summarize(data) {
    return data.clusters.map((c) => {
      const list = data.pts.filter((q) => q.cluster === c);
      return {
        cluster: c, n: list.length,
        up: list.filter((q) => q.dir > 0).length,
        down: list.filter((q) => q.dir < 0).length,
      };
    });
  }

  root.VC = { parse, classify, render, tableCsv, summarize, DEFAULTS, niceTicks };
})(typeof window !== 'undefined' ? window : globalThis);
