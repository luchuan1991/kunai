/* 火山图（Volcano，结果表版 · 转录组）
 * 4 列输入：名称 / log2FC / p / 标签(0|1)，没有 VIP 概念。
 * 三色固定：上调红、下调绿、不显著灰；显著区背景打底，阈值虚线，图例在右侧。
 * 与 tools/volcano/（组学版，带 VIP）刻意分开：那张的判定含 VIP 阈值，
 * 4 列数据缺 VIP 会被 `'' < 1` 判成全灰，不能直接复用。
 * 纯 SVG，无依赖。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 720,
    height: 580,
    title: '',
    titleSize: 15,
    xLabel: 'Log2FC',
    yLabel: '-Log10(p-value)',
    labelSize: 10.5,
    axisSize: 10.5,
    tickSize: 9.5,
    pointR: 3.4,
    pointStroke: true,
    shape: 'circle',
    grid: true,
    bgShow: true,
    bgLeft: '#DCDCF5',      // 下调显著区
    bgRight: '#FADCE8',     // 上调显著区
    bgAlpha: 0.75,
    colorUp: '#E8453C',
    colorDown: '#4CAF50',
    colorNs: '#9E9E9E',
    showLegend: true,
    labelAll: false,
    maxLabels: 0,        // 0 = 全部标注；>0 时按 p 取最显著的 N 个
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
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    /* halo：先描白边再填色，密集点区里名字才读得清 */
    const halo = o.halo ? ' stroke="#FFFFFF" stroke-width="' + o.halo + '" stroke-linejoin="round" paint-order="stroke"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + halo + tr + '>' + esc(text) + '</text>';
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows) {
    const clean = (rows || []).filter((r) => r && r.length && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (clean.length < 2) throw new Error('至少要有表头 + 1 行数据');

    const isNum = (v) => v != null && String(v).trim() !== '' && isFinite(Number(String(v).replace(/,/g, '')));
    const hasHeader = !(clean[0].length >= 3 && isNum(clean[0][1]) && isNum(clean[0][2]));
    const body = hasHeader ? clean.slice(1) : clean;

    const pts = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      const fc = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      const pv = Number(String(r[2] == null ? '' : r[2]).replace(/,/g, ''));
      if (!nm || !isFinite(fc) || !isFinite(pv)) { skipped += 1; return; }
      const lb = Number(String(r[3] == null ? '' : r[3]).replace(/,/g, ''));
      pts.push({ name: nm, fc, p: Math.max(pv, 0), mark: lb === 1 });
    });
    if (!pts.length) throw new Error('没有读到有效行：需要 名称 / log2FC / p / 标签(0或1)');
    if (!hasHeader) skipped = Math.max(0, skipped - 1);

    return { pts, skipped };
  }

  function classify(data, opts) {
    const P = Object.assign({ pCut: 0.05, lfc: 1 }, opts || {});
    const yCut = -Math.log10(Math.max(P.pCut, 1e-300));
    let nUp = 0, nDown = 0;
    data.pts.forEach((q) => {
      q.y = -Math.log10(Math.max(q.p, 1e-300));
      /* 两个条件同时满足才算显著；等于阈值也算过（与平台 >= / <= 一致） */
      q.sig = Math.abs(q.fc) >= P.lfc && q.p <= P.pCut;
      q.dir = q.sig ? (q.fc > 0 ? 1 : -1) : 0;
      if (q.dir > 0) nUp += 1;
      if (q.dir < 0) nDown += 1;
    });
    return { pCut: P.pCut, lfc: P.lfc, yCut, nUp, nDown, nSig: nUp + nDown };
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
    const pts = data.pts;
    if (!pts.length) return empty(W, H);

    const titleH = st.title ? 32 : 8;
    const legendW = st.showLegend
      ? Math.max(60, 14 + Math.max(textW('Nonsignificant', st.tickSize), textW('Not sig', st.tickSize)))
      : 0;
    const m = { l: 58, r: 12 + legendW, t: titleH + 12, b: 46 };
    const pw = Math.max(60, W - m.l - m.r);
    const ph = Math.max(60, H - m.t - m.b);

    let x0 = Math.min.apply(null, pts.map((q) => q.fc));
    let x1 = Math.max.apply(null, pts.map((q) => q.fc));
    const padX = (x1 - x0) * 0.06 || 0.5;
    x0 = Math.min(x0 - padX, -cls.lfc - 0.3);
    x1 = Math.max(x1 + padX, cls.lfc + 0.3);
    const y0 = 0;
    let y1 = Math.max.apply(null, pts.map((q) => q.y));
    y1 = Math.max(y1 * 1.05, cls.yCut * 1.2);

    const X = (v) => m.l + ((v - x0) / (x1 - x0)) * pw;
    const Y = (v) => m.t + ph - ((v - y0) / (y1 - y0)) * ph;

    const out = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      out.push(T(W / 2, 22, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 显著区背景：只覆盖「过阈值」的两个角，边界就是阈值线 */
    if (st.bgShow) {
      const yTop = Y(y1), yCut = Y(cls.yCut);
      const xl = X(-cls.lfc), xr = X(cls.lfc);
      out.push('<rect x="' + r1(m.l) + '" y="' + r1(yTop) + '" width="' + r1(Math.max(0, xl - m.l))
        + '" height="' + r1(Math.max(0, yCut - yTop)) + '" fill="' + st.bgLeft
        + '" fill-opacity="' + st.bgAlpha + '"></rect>');
      out.push('<rect x="' + r1(xr) + '" y="' + r1(yTop) + '" width="' + r1(Math.max(0, m.l + pw - xr))
        + '" height="' + r1(Math.max(0, yCut - yTop)) + '" fill="' + st.bgRight
        + '" fill-opacity="' + st.bgAlpha + '"></rect>');
    }

    const xt = niceTicks(x0, x1, 7), yt = niceTicks(y0, y1, 6);
    if (st.grid) {
      xt.forEach((v) => out.push('<line x1="' + r1(X(v)) + '" y1="' + r1(m.t) + '" x2="' + r1(X(v))
        + '" y2="' + r1(m.t + ph) + '" stroke="#EDEFF4" stroke-width="0.8"></line>'));
      yt.forEach((v) => out.push('<line x1="' + r1(m.l) + '" y1="' + r1(Y(v)) + '" x2="' + r1(m.l + pw)
        + '" y2="' + r1(Y(v)) + '" stroke="#EDEFF4" stroke-width="0.8"></line>'));
    }

    /* 阈值虚线 */
    out.push('<g stroke="#5B6472" stroke-width="0.9" stroke-dasharray="3 3">'
      + '<line x1="' + r1(X(-cls.lfc)) + '" y1="' + r1(m.t) + '" x2="' + r1(X(-cls.lfc)) + '" y2="' + r1(m.t + ph) + '"/>'
      + '<line x1="' + r1(X(cls.lfc)) + '" y1="' + r1(m.t) + '" x2="' + r1(X(cls.lfc)) + '" y2="' + r1(m.t + ph) + '"/>'
      + '<line x1="' + r1(m.l) + '" y1="' + r1(Y(cls.yCut)) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(Y(cls.yCut)) + '"/>'
      + '</g>');

    const shapeOf = (x, y, r, fill, stroke, title) => {
      const s0 = stroke ? ' stroke="' + stroke + '" stroke-width="0.7"' : '';
      const t0 = title || '';
      if (st.shape === 'square') {
        return '<rect x="' + r1(x - r) + '" y="' + r1(y - r) + '" width="' + r1(r * 2) + '" height="' + r1(r * 2)
          + '" fill="' + fill + '"' + s0 + '>' + t0 + '</rect>';
      }
      if (st.shape === 'triangle') {
        return '<polygon points="' + r1(x) + ',' + r1(y - r * 1.2) + ' ' + r1(x + r * 1.1) + ',' + r1(y + r * 0.8)
          + ' ' + r1(x - r * 1.1) + ',' + r1(y + r * 0.8) + '" fill="' + fill + '"' + s0 + '>' + t0 + '</polygon>';
      }
      return '<circle cx="' + r1(x) + '" cy="' + r1(y) + '" r="' + r + '" fill="' + fill + '"' + s0 + '>' + t0 + '</circle>';
    };
    const tip = (q) => '<title>' + esc(q.name + '：log2FC ' + (q.fc >= 0 ? '+' : '') + q.fc.toFixed(3)
      + '，p ' + (q.p < 1e-4 ? q.p.toExponential(2) : q.p.toFixed(4))
      + (q.sig ? (q.dir > 0 ? '，上调' : '，下调') : '，不显著')) + '</title>';
    const rNs = Math.max(1.8, st.pointR * 0.7);

    out.push('<g>');
    pts.filter((q) => !q.sig).forEach((q) => {
      out.push(shapeOf(X(q.fc), Y(q.y), rNs, st.colorNs, st.pointStroke ? '#7C838F' : null, tip(q)));
    });
    out.push('</g><g>');
    pts.filter((q) => q.sig).forEach((q) => {
      out.push(shapeOf(X(q.fc), Y(q.y), st.pointR, q.dir > 0 ? st.colorUp : st.colorDown, '#FFFFFF', tip(q)));
    });
    out.push('</g>');

    /* 标签：默认只标显著的；开了 labelAll 则标记过的都标（点仍是原色或灰） */
    let cand = pts.filter((q) => q.mark && (q.sig || st.labelAll));
    const cap = Math.max(0, Number(st.maxLabels) || 0);
    if (cap && cand.length > cap) {
      cand = cand.slice().sort((a, b) => a.p - b.p).slice(0, cap);
    }
    const labs = cand.map((q) => {
      const px = X(q.fc), py = Y(q.y);
      const right = px < m.l + pw - 62;
      return { q, px, py, right, y0: py - st.labelSize * 0.35 };
    });
    labs.sort((a, b) => a.y0 - b.y0);
    let prev = -Infinity;
    labs.forEach((it) => {
      it.ly = Math.max(it.y0, prev + st.labelSize + 2.2);
      it.pushed = it.ly - it.y0 > 0.6;
      prev = it.ly;
    });
    const over = prev - (m.t + ph);
    if (over > 0) labs.forEach((it) => { it.ly -= over; });
    /* 被顶开的标签分两条车道交错：全挤在一列时会拉出很长的引线、还压住别的名字 */
    let lane = 0;
    labs.forEach((it) => {
      if (it.pushed) lane = 1 - lane;
      else lane = 0;
      it.lane = lane;
    });
    labs.forEach((it) => {
      const base = it.right ? 6 : -6;
      const dx = base + (it.lane ? (it.right ? 22 : -22) : 0);
      const tx = it.px + dx, ty = it.ly;
      out.push('<line x1="' + r1(it.px) + '" y1="' + r1(it.py) + '" x2="' + r1(tx) + '" y2="' + r1(ty - 3)
        + '" stroke="#9AA3B2" stroke-width="0.6"></line>');
      out.push(T(tx + (it.right ? 1 : -1), ty, it.q.name, {
        size: st.labelSize, anchor: it.right ? 'start' : 'end', fill: st.labelColor,
        font: st.font, halo: 2.6,
      }));
    });

    /* 坐标框：四周都画（平台是完整方框）+ 刻度 */
    out.push('<g stroke="#C9CFD9" stroke-width="0.9" fill="none">'
      + '<rect x="' + r1(m.l) + '" y="' + r1(m.t) + '" width="' + r1(pw) + '" height="' + r1(ph) + '"/></g>');
    xt.forEach((v) => {
      out.push('<line x1="' + r1(X(v)) + '" y1="' + r1(m.t + ph) + '" x2="' + r1(X(v)) + '" y2="' + r1(m.t + ph + 3)
        + '" stroke="#C9CFD9" stroke-width="0.9"></line>');
      out.push(T(X(v), m.t + ph + 14, String(v), { size: st.tickSize, anchor: 'middle', fill: '#5B6472', font: st.font }));
    });
    yt.forEach((v) => {
      out.push('<line x1="' + r1(m.l - 3) + '" y1="' + r1(Y(v)) + '" x2="' + r1(m.l) + '" y2="' + r1(Y(v))
        + '" stroke="#C9CFD9" stroke-width="0.9"></line>');
      out.push(T(m.l - 7, Y(v) + st.tickSize * 0.35, String(v), { size: st.tickSize, anchor: 'end', fill: '#5B6472', font: st.font }));
    });

    out.push(T(m.l + pw / 2, H - 12, st.xLabel,
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600' }));
    out.push(T(15, m.t + ph / 2, st.yLabel,
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600', rotate: -90 }));

    /* 图例：右侧竖排 Down / Not sig / Up */
    if (st.showLegend) {
      const lx = m.l + pw + 12, ly = m.t + 8;
      const fs = st.tickSize;
      out.push(T(lx, ly, 'group', { size: fs + 0.5, fill: '#26303F', font: st.font }));
      [['Down', st.colorDown], ['Not sig', st.colorNs], ['Up', st.colorUp]].forEach(([t, c], i) => {
        const y = ly + 18 + i * (fs + 9);
        out.push('<circle cx="' + r1(lx + 5) + '" cy="' + r1(y - 3.5) + '" r="4.6" fill="' + c + '"></circle>');
        out.push(T(lx + 14, y, t, { size: fs, fill: '#4A5262', font: st.font }));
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
    const head = ['name', 'log2FC', 'pvalue', 'minus_log10_p', 'label', 'significant', 'direction'];
    const body = data.pts.map((q) => ['"' + q.name.replace(/"/g, '""') + '"', q.fc.toFixed(4),
      q.p.toExponential(3), q.y.toFixed(3), q.mark ? 1 : 0,
      q.sig ? 'yes' : 'no', q.dir > 0 ? 'up' : q.dir < 0 ? 'down' : ''
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.VTR = { parse, classify, render, tableCsv, DEFAULTS, niceTicks };
})(typeof window !== 'undefined' ? window : globalThis);
