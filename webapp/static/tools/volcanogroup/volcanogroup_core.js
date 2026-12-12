/* 分组火山图（Grouped volcano）
 * 输入是「差异分析结果表」而不是表达矩阵：名称 / log2FC / p / 分组 / 是否标注。
 * 点按分组着色，显著区背景打底，阈值线为虚线。
 * 纯 SVG，无依赖。
 */
(function (root) {
  'use strict';

  const PALETTE = ['#2E5FCC', '#D64541', '#3AA757', '#E08A1E', '#8E44AD',
    '#16A085', '#C2185B', '#7F8C8D', '#B7950B', '#24608F'];

  const DEFAULTS = {
    width: 760,
    height: 620,
    title: '',
    titleSize: 15,
    xLabel: '',           // 留空 → 用第 4 列的列名
    yLabel: '',           // 留空 → "-log10" + 第 3 列的列名
    labelSize: 11,
    axisSize: 10,
    tickSize: 9.5,
    pointR: 3.2,
    pointStroke: true,
    shape: 'circle',      // circle | square | triangle
    grid: true,
    bgShow: true,
    bgLeft: '#F2B8E0',
    bgRight: '#F5E7B8',
    bgAlpha: 0.55,
    showLegend: true,
    labelAll: false,      // 标注是否也覆盖未过阈值的点
    labelColor: '#3A4252',
    nsColor: '#C9CED6',
    nsStroke: '#7C838F',
    font: 'Arial',
    palette: PALETTE,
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
    /* halo：先描白色宽边再填色（paint-order），密集散点上名字才不会被点淹没 */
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

    const head = clean[0].map((v) => String(v == null ? '' : v).trim());

    /* 首行若第二列就是数字，说明用户没写表头——按默认列名补齐，不要让整行数据被当表头吃掉 */
    const isNum = (v) => v !== '' && v !== null && v !== undefined && isFinite(Number(String(v).replace(/,/g, '')));
    const hasHeader = !(clean[0].length >= 3 && isNum(clean[0][1]) && isNum(clean[0][2]));
    const body = hasHeader ? clean.slice(1) : clean;
    const names = hasHeader ? head : ['item', 'log2FC', 'pvalue', 'group', 'label'];

    const pts = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      const fc = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      const pv = Number(String(r[2] == null ? '' : r[2]).replace(/,/g, ''));
      if (!nm || !isFinite(fc) || !isFinite(pv)) { skipped += 1; return; }
      const g = String(r[3] == null ? '' : r[3]).trim() || 'NA';
      const lb = Number(String(r[4] == null ? '' : r[4]).replace(/,/g, ''));
      pts.push({ name: nm, fc, p: Math.max(pv, 0), group: g, mark: lb === 1 });
    });
    if (!pts.length) throw new Error('没有读到有效行：需要 名称 / log2FC / p / 分组 / 标签(0或1)');
    if (!hasHeader) skipped = Math.max(0, skipped - 1);

    const groups = [];
    pts.forEach((q) => { if (groups.indexOf(q.group) < 0) groups.push(q.group); });

    return {
      pts, groups, skipped,
      colNames: { x: hasHeader ? (names[1] || 'log2FC') : 'log2FC', y: hasHeader ? (names[2] || 'pvalue') : 'pvalue' },
      labelCol: hasHeader ? (names[4] || 'label') : 'label',
    };
  }

  function classify(data, opts) {
    const P = Object.assign({ pCut: 0.05, lfc: 1 }, opts || {});
    const yCut = -Math.log10(Math.max(P.pCut, 1e-300));
    let nUp = 0, nDown = 0;
    data.pts.forEach((q) => {
      q.y = -Math.log10(Math.max(q.p, 1e-300));
      /* 两个条件必须同时满足；|log2FC| 刚好等于阈值也算显著（与平台的 >= / <= 口径一致） */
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

    const titleH = st.title ? 34 : 8;
    const legendH = st.showLegend ? 34 : 0;
    const m = { l: 62, r: 22, t: titleH + 10, b: 54 + legendH };
    const pw = Math.max(60, W - m.l - m.r);
    const ph = Math.max(60, H - m.t - m.b);

    /* 轴范围：数据范围 + 阈值线必须可见 */
    let x0 = Math.min.apply(null, pts.map((q) => q.fc));
    let x1 = Math.max.apply(null, pts.map((q) => q.fc));
    const padX = (x1 - x0) * 0.06 || 0.5;
    x0 = Math.min(x0 - padX, -cls.lfc - 0.3);
    x1 = Math.max(x1 + padX, cls.lfc + 0.3);
    let y0 = 0;
    let y1 = Math.max.apply(null, pts.map((q) => q.y));
    y1 = Math.max(y1 * 1.06, cls.yCut * 1.2);

    const X = (v) => m.l + ((v - x0) / (x1 - x0)) * pw;
    const Y = (v) => m.t + ph - ((v - y0) / (y1 - y0)) * ph;

    const out = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      out.push(T(W / 2, 22, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 显著区背景：只有「|log2FC|≥阈值 且 p≤阈值」的角才上色 */
    if (st.bgShow) {
      const yTopPix = Y(y1);
      const yCutPix = Y(cls.yCut);
      const xl = X(-cls.lfc), xr = X(cls.lfc);
      out.push('<rect x="' + r1(m.l) + '" y="' + r1(yTopPix) + '" width="' + r1(Math.max(0, xl - m.l))
        + '" height="' + r1(Math.max(0, yCutPix - yTopPix)) + '" fill="' + st.bgLeft
        + '" fill-opacity="' + st.bgAlpha + '"></rect>');
      out.push('<rect x="' + r1(xr) + '" y="' + r1(yTopPix) + '" width="' + r1(Math.max(0, m.l + pw - xr))
        + '" height="' + r1(Math.max(0, yCutPix - yTopPix)) + '" fill="' + st.bgRight
        + '" fill-opacity="' + st.bgAlpha + '"></rect>');
    }

    /* 网格 */
    const xt = niceTicks(x0, x1, 8), yt = niceTicks(y0, y1, 6);
    if (st.grid) {
      xt.forEach((v) => out.push('<line x1="' + r1(X(v)) + '" y1="' + r1(m.t) + '" x2="' + r1(X(v))
        + '" y2="' + r1(m.t + ph) + '" stroke="#E8EBF1" stroke-width="0.8"></line>'));
      yt.forEach((v) => out.push('<line x1="' + r1(m.l) + '" y1="' + r1(Y(v)) + '" x2="' + r1(m.l + pw)
        + '" y2="' + r1(Y(v)) + '" stroke="#E8EBF1" stroke-width="0.8"></line>'));
    }

    /* 阈值虚线 */
    out.push('<g stroke="#4A5262" stroke-width="0.9" stroke-dasharray="3 3">'
      + '<line x1="' + r1(X(-cls.lfc)) + '" y1="' + r1(m.t) + '" x2="' + r1(X(-cls.lfc)) + '" y2="' + r1(m.t + ph) + '"/>'
      + '<line x1="' + r1(X(cls.lfc)) + '" y1="' + r1(m.t) + '" x2="' + r1(X(cls.lfc)) + '" y2="' + r1(m.t + ph) + '"/>'
      + '<line x1="' + r1(m.l) + '" y1="' + r1(Y(cls.yCut)) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(Y(cls.yCut)) + '"/>'
      + '</g>');

    /* 点：先画不显著的（垫底），再画显著的，颜色按分组 */
    const gColor = new Map(data.groups.map((g, i) => [g, st.palette[i % st.palette.length]]));
    /* title 直接拼在形状里，别用字符串替换去插——形状换一种就会插不进去 */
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
    const tip = (q) => '<title>' + esc(q.name + '（' + q.group + '）：log2FC ' + (q.fc >= 0 ? '+' : '')
      + q.fc.toFixed(3) + '，p ' + (q.p < 1e-4 ? q.p.toExponential(2) : q.p.toFixed(4))
      + (q.sig ? '' : '，不显著')) + '</title>';
    const rNs = Math.max(1.6, st.pointR * 0.62);

    out.push('<g>');
    pts.filter((q) => !q.sig).forEach((q) => {
      out.push(shapeOf(X(q.fc), Y(q.y), rNs, st.nsColor, st.pointStroke ? st.nsStroke : null, tip(q)));
    });
    out.push('</g><g>');
    pts.filter((q) => q.sig).forEach((q) => {
      out.push(shapeOf(X(q.fc), Y(q.y), st.pointR, gColor.get(q.group), '#FFFFFF', tip(q)));
    });
    out.push('</g>');

    /* 标注：label=1 **且显著**才标。平台明确「非差异基因不显示标签」——
     * 给不显著的点加名字，等于在图注里暗示它有意义。被压掉的条数由页面提示。 */
    const labs = pts.filter((q) => q.mark && (q.sig || st.labelAll)).map((q) => {
      const px = X(q.fc), py = Y(q.y);
      const right = px < m.l + pw - 70;
      return { q, px, py, right, y0: py - st.labelSize * 0.35 };
    });
    labs.sort((a, b) => a.y0 - b.y0);
    let prev = -Infinity;
    labs.forEach((it) => {
      it.ly = Math.max(it.y0, prev + st.labelSize + 2.6);
      prev = it.ly;
    });
    const over = prev - (m.t + ph);
    if (over > 0) labs.forEach((it) => { it.ly -= over; });
    labs.forEach((it) => {
      const dx = it.right ? 7 : -7;
      const tx = it.px + dx, ty = it.ly;
      out.push('<line x1="' + r1(it.px) + '" y1="' + r1(it.py) + '" x2="' + r1(tx) + '" y2="' + r1(ty - 3)
        + '" stroke="#9AA3B2" stroke-width="0.6"></line>');
      out.push(T(tx + (it.right ? 1 : -1), ty, it.q.name, {
        size: st.labelSize, anchor: it.right ? 'start' : 'end', fill: st.labelColor,
        font: st.font, halo: 2.8,
      }));
    });

    /* 坐标轴 */
    out.push('<g stroke="#C9CFD9" stroke-width="0.9">'
      + '<line x1="' + r1(m.l) + '" y1="' + r1(m.t + ph) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(m.t + ph) + '"/>'
      + '<line x1="' + r1(m.l) + '" y1="' + r1(m.t) + '" x2="' + r1(m.l) + '" y2="' + r1(m.t + ph) + '"/></g>');
    xt.forEach((v) => {
      out.push(T(X(v), m.t + ph + 14, String(v), { size: st.tickSize, anchor: 'middle', fill: '#5B6472', font: st.font }));
    });
    yt.forEach((v) => {
      out.push(T(m.l - 7, Y(v) + st.tickSize * 0.35, String(v), { size: st.tickSize, anchor: 'end', fill: '#5B6472', font: st.font }));
    });

    const xLab = st.xLabel || data.colNames.x;
    const yLab = st.yLabel || ('-log10' + data.colNames.y);
    out.push(T(m.l + pw / 2, H - (legendH + 10), xLab,
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600' }));
    out.push(T(17, m.t + ph / 2, yLab,
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600', rotate: -90 }));

    /* 图例：分组色 + Nonsignificant，排一行，超宽换行 */
    if (st.showLegend) {
      const items = data.groups.map((g) => ({ label: g, color: gColor.get(g), hollow: false }));
      items.push({ label: 'Nonsignificant', color: st.nsColor, hollow: true });
      const fs = st.tickSize + 0.5;
      const gap = 16;
      let lx = m.l, ly = H - 16;
      out.push(T(lx, ly - 22, 'Group', { size: fs + 0.5, fill: '#26303F', font: st.font, weight: '600' }));
      out.push(T(lx, ly - 22, 'Group', { size: fs + 0.5, fill: '#26303F', font: st.font, weight: '600' }));
      items.forEach((it) => {
        const w = 12 + 4 + textW(it.label, fs);
        if (lx + w > W - 12) { lx = m.l; ly -= fs + 10; }
        out.push('<circle cx="' + r1(lx + 4) + '" cy="' + r1(ly - 3.5) + '" r="4.2" fill="'
          + (it.hollow ? 'none' : it.color) + '" stroke="' + (it.hollow ? st.nsStroke : it.color)
          + '" stroke-width="1.1"></circle>');
        out.push(T(lx + 12, ly, it.label, { size: fs, fill: '#4A5262', font: st.font }));
        lx += w + gap;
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
    const head = ['name', 'log2FC', 'pvalue', 'minus_log10_p', 'group', 'label', 'significant', 'direction'];
    const body = data.pts.map((q) => ['"' + q.name.replace(/"/g, '""') + '"', q.fc.toFixed(4),
      q.p.toExponential(3), q.y.toFixed(3), '"' + q.group + '"', q.mark ? 1 : 0,
      q.sig ? 'yes' : 'no', q.dir > 0 ? 'up' : q.dir < 0 ? 'down' : ''
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.VG = { parse, classify, render, tableCsv, DEFAULTS, niceTicks };
})(typeof window !== 'undefined' ? window : globalThis);
