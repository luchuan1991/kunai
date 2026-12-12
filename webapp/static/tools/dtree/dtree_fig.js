/* 决策树：树结构图 / 重要性 / cp 值 / 模型评估 / 混淆矩阵
 *
 * 树结构图的版式按 rpart.plot 的习惯：方框里三行（类别 / 概率 / 占比），
 * 分支上写切分条件，根在正中，叶子等距排开。方框宽度按最长的类名自适应，
 * 叶子间距按方框宽度算，否则多分类时类名会互相压住。
 */
(function (root) {
  'use strict';

  const C = { ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5', axis: '#c9d0dd', grid: '#eef1f7' };
  const PAL = ['#4C9F70', '#5B8FF9', '#B07AC8', '#E49444', '#D65FA0', '#3BA272',
    '#C0392B', '#7E6BC4', '#4FB3D9', '#9A7B4F'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function famOf(f) {
    const m = {
      Arial: 'Arial, Helvetica, sans-serif',
      Times: "'Times New Roman', Times, serif",
      Georgia: 'Georgia, serif',
      SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
      'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
    };
    return m[f] || m.Arial;
  }

  function textW(s, size) {
    let w = 0;
    const str = String(s == null ? '' : s);
    for (let i = 0; i < str.length; i++) w += str.charCodeAt(i) > 0x2e80 ? size : size * 0.56;
    return w;
  }

  function fmt(v, d) {
    if (!isFinite(v)) return '—';
    const s = Math.abs(v) >= 100 ? v.toFixed(0) : (+v).toFixed(d == null ? 2 : d);
    return s.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  /* 按像素宽折行：中文按 size、拉丁按 0.55×size 估宽（与 textW 同一口径） */
  const NO_LINE_HEAD = '；，。、：）」』】！？%';
  function wrapBy(txt, size, maxW) {
    const lines = [];
    let cur = '';
    for (const ch of String(txt)) {
      /* 标点不放行首（避头尾）：超一点点也留在上一行末尾，否则会出现「；叶 4 个」这种起行 */
      if (cur && textW(cur + ch, size) > maxW && NO_LINE_HEAD.indexOf(ch) < 0) {
        lines.push(cur); cur = ch;
      } else cur += ch;
    }
    if (cur) lines.push(cur);
    return lines;
  }

  function tx(x, y, s, o) {
    const op = o || {};
    const halo = op.halo ? ' stroke="' + (op.haloColor || '#ffffff') + '" stroke-width="' + (op.haloW || 3)
      + '" paint-order="stroke" stroke-linejoin="round"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '" font-size="'
      + (op.size || 10) + '" fill="' + (op.fill || C.ink) + '"'
      + (op.anchor ? ' text-anchor="' + op.anchor + '"' : '')
      + (op.weight ? ' font-weight="' + op.weight + '"' : '')
      + halo
      + ' font-family="' + (op.font || famOf()) + '"'
      + '>' + esc(s) + '</text>';
  }

  function ticksIn(lo, hi, count) {
    if (!isFinite(lo) || !isFinite(hi) || hi <= lo) return [lo];
    const raw = (hi - lo) / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
  }

  function head(W, H, st, defTitle) {
    const font = famOf(st.font);
    const out = [];
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (st.bg || '#ffffff') + '"/>');
    const ts = +(st.titleSize || 15);
    let top = 14;
    const ttl = st.title === '' ? '' : (st.title || defTitle || '');
    if (ttl) {
      out.push(tx(W / 2, top + ts * 0.85, ttl, {
        size: ts, anchor: 'middle', fill: st.titleColor || C.ink,
        weight: st.titleBold === false ? '' : '600', font,
      }));
      top += ts + 8;
    }
    if (st.subtitle) {
      out.push(tx(W / 2, top + 9, st.subtitle, { size: 10.5, anchor: 'middle', fill: C.mute, font }));
      top += 18;
    }
    return { out, top, font };
  }

  function wrap(W, H, out) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 '
      + W + ' ' + H + '" font-family="' + famOf() + '">' + out.join('') + '</svg>';
  }

  function lum(hex) {
    const s = String(hex).replace('#', '');
    const v = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
    const n = parseInt(v, 16);
    const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  }

  function colorsOf(res, st) {
    const K = res.data.K;
    const arr = [];
    for (let k = 0; k < K; k++) arr.push((st.colors && st.colors[k]) || PAL[k % PAL.length]);
    return arr;
  }

  /* ============================ 1. 树结构图 ============================ */
  function treeFig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const nodeFs = +(st.nodeSize || 8.6);
    const edgeFs = +(st.edgeSize || 9);

    /* 布局：叶子从左到右编号，内部节点取孩子中点；同一深度的 y 相同 */
    let leafSeq = 0;
    const nodes = [];
    (function place(nd, depth) {
      nd._depth = depth;
      nd._y = depth;
      if (nd.feature < 0) {
        nd._x = leafSeq++;
      } else {
        place(nd.left, depth + 1);
        place(nd.right, depth + 1);
        nd._x = (nd.left._x + nd.right._x) / 2;
      }
      nodes.push(nd);
    }(res.tree, 0));

    const classNames = res.data.classes;
    let labelW = 0;
    classNames.forEach((c) => { labelW = Math.max(labelW, textW(c, nodeFs)); });
    const boxW = Math.max(46, Math.round(labelW + 16));
    const boxH = Math.max(34, Math.round(nodeFs * 2 + 20));
    const gapX = Math.max(30, Math.round(boxW * 0.34));
    const colW = boxW + gapX;
    const rowH = Math.max(66, Math.round(boxH + 34));
    const leaves = leafSeq;
    const depthMax = Math.max.apply(null, nodes.map((nd) => nd._depth));

    const marginX = 26;
    /* 树宽由叶子数决定：4 个叶子只占 4×colW+2×marginX，再把画布撑到 760
     * 就变成右侧 27% 白边。以内容宽为准（用户设的宽若更大，多出来的就是白边，不留）。 */
    const W = Math.max(420, Math.round(leaves * colW + marginX * 2));
    const topPad = 18 + (st.title === '' ? 0 : (+(st.titleSize || 15) + 12)) + (st.subtitle ? 18 : 0);
    const legendH = st.showLegend === false ? 0 : 20;
    /* 底部注释原本是单行铺到底，画布收窄到内容宽后尾巴会被裁（"叶 4 个，" 之后就没了）。
     * 先按可用宽度折行，再按行数把 bottomPad 撑开。 */
    const noteSize = 8.8;
    const noteTxt = '方框内：预测类别 / 该类别概率 / 样本占比；框上方分支写切分条件'
      + '（左=满足，右=不满足）；叶 ' + res.nLeaves + ' 个，分裂 ' + res.nSplits + ' 次，cp='
      + fmt(res.usedCp, 4);
    const noteLines = st.showNote === false ? []
      : wrapBy(noteTxt, noteSize, W - marginX * 2);
    const bottomPad = 22 + Math.max(0, noteLines.length - 1) * 11;
    /* 高度也按内容算：层数定了之后，再撑到 520 只会在树和底部注释之间留一大片空 */
    const H = Math.max(320, Math.round(topPad + legendH + (depthMax + 1) * rowH + bottomPad));

    const h = head(W, H, st, '');
    const out = h.out;
    /* 树只需要 (层数+1) 行高度；画布比它高时把整棵树垂直居中，
     * 否则默认 520 的画布会让树全挤在上半、下半一片空白 */
    const contentH = (depthMax + 1) * rowH + boxH;
    const freeH = Math.max(0, H - h.top - legendH - bottomPad - contentH);
    const y0 = h.top + legendH + boxH / 2 + 6 + freeH / 2;
    const plotW = leaves * colW;
    const x0 = (W - plotW) / 2 + colW / 2;

    const cxOf = (nd) => x0 + nd._x * colW;
    const cyOf = (nd) => y0 + nd._depth * rowH;
    const colors = colorsOf(res, st);
    const nodeAlpha = st.nodeAlpha == null ? 0.92 : +st.nodeAlpha;

    /* 分支先画，压在方框下面 */
    nodes.forEach((nd) => {
      if (nd.feature < 0) return;
      [nd.left, nd.right].forEach((ch, side) => {
        const px = cxOf(nd), py = cyOf(nd) + boxH / 2;
        const qx = cxOf(ch), qy = cyOf(ch) - boxH / 2;
        const midY = py + (qy - py) * (side === 0 ? 0.5 : 0.5);
        out.push('<path d="M' + px.toFixed(1) + ' ' + py.toFixed(1)
          + 'V' + midY.toFixed(1) + 'H' + qx.toFixed(1) + 'V' + qy.toFixed(1)
          + '" fill="none" stroke="' + (st.edgeColor || '#9aa4b2') + '" stroke-width="'
          + (+st.edgeWidth || 1.1) + '"/>');
        /* 条件标在水平段上：只有左分支写，避免同一条件写两遍
         * （rpart.plot 也是这个约定，读者顺着"是/否"自己分左右） */
        if (side === 0 && st.showEdgeLabel !== false) {
          out.push(tx((px + qx) / 2, midY - 3.5, splitLabel(res, nd), {
            size: edgeFs, anchor: 'middle', fill: st.edgeTextColor || '#4b5563', font,
            halo: true, haloW: 3.2,
          }));
        }
      });
    });

    /* 方框 */
    nodes.forEach((nd) => {
      const cx = cxOf(nd), cy = cyOf(nd);
      const col = colors[nd.pred] || C.mute;
      const isLeaf = nd.feature < 0;
      out.push('<rect x="' + (cx - boxW / 2).toFixed(1) + '" y="' + (cy - boxH / 2).toFixed(1)
        + '" width="' + boxW + '" height="' + boxH + '" rx="' + (isLeaf ? 6 : 4) + '" fill="' + col
        + '" fill-opacity="' + (isLeaf ? nodeAlpha : nodeAlpha * 0.82) + '" stroke="' + col
        + '" stroke-width="0.8"><title>' + esc(classNames[nd.pred] + '：n=' + nd.n + '，'
        + '占比 ' + (nd.n / res.train.n * 100).toFixed(1) + '%') + '</title></rect>');
      const dark = lum(col) > 0.62;
      const fg = dark ? '#1c2230' : '#ffffff';
      const name = classNames[nd.pred];
      const nm = textW(name, nodeFs) > boxW - 6 ? name.slice(0, 6) + '…' : name;
      const l1 = cy - boxH / 2 + nodeFs + 3;
      out.push(tx(cx, l1, nm, { size: nodeFs, anchor: 'middle', fill: fg, font, weight: '600' }));
      out.push(tx(cx, l1 + nodeFs + 3.2, nd.prob[nd.pred].toFixed(2), {
        size: nodeFs - 0.4, anchor: 'middle', fill: fg, font,
      }));
      out.push(tx(cx, l1 + (nodeFs + 3.2) * 2, Math.round(nd.n / res.train.n * 100) + '%', {
        size: nodeFs - 0.8, anchor: 'middle', fill: fg, font,
      }));
    });

    /* 图例：类别颜色 */
    if (st.showLegend !== false) {
      const items = classNames.map((c, k) => ({ c, k }));
      const totalW = items.reduce((s, it) => s + 14 + textW(it.c, 9.5) + 14, 0);
      let lx = Math.max(12, (W - totalW) / 2);
      const ly = h.top - 2 + 8;
      items.forEach((it) => {
        out.push('<rect x="' + lx.toFixed(1) + '" y="' + (ly - 7).toFixed(1) + '" width="9" height="9" rx="2" fill="'
          + (colors[it.k] || C.mute) + '"/>');
        out.push(tx(lx + 13, ly + 1, it.c, { size: 9.5, fill: C.ink2, font }));
        lx += 14 + textW(it.c, 9.5) + 14;
      });
    }

    noteLines.forEach((ln, i) => {
      out.push(tx(marginX, H - 6 - (noteLines.length - 1 - i) * 11, ln,
        { size: noteSize, fill: C.mute, font }));
    });
    return wrap(W, H, out);
  }

  function splitLabel(res, nd) {
    const nm = res.data.names[nd.feature];
    if (nd.kind === 'num') return nm + ' < ' + fmt(nd.thr, 2);
    return nm + ' = ' + (nd.leftLevels.length <= 2 ? nd.leftLevels.join('/') : nd.leftLevels.slice(0, 2).join('/') + '…');
  }

  /* ============================ 2. 变量重要性 ============================ */
  function importanceFig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const items = res.importance.filter((r) => r.scaled > 0.0001);
    const W = Math.max(460, Math.round(+st.width || 640));
    /* 高度由条形数量决定，而不是反过来：2 个变量硬撑 320 高会留下大片空白。
     * 用户在「图形大小」里填的高只用来把行距撑开（上限 46px）。 */
    const nItems = Math.max(1, items.length);
    const wantH = Math.round(+st.height || 320);
    const axisSize = +(st.axisSize || 10);
    const probeTop = 14 + (st.title === '' ? 0 : (+(st.titleSize || 15) + 8)) + (st.subtitle ? 18 : 0);
    const rowH = Math.max(26, Math.min(46, (wantH - probeTop - 80) / nItems));
    const natural = probeTop + nItems * rowH + 80;
    /* 想要更矮就按内容走，想要更高最多撑到内容的 1.6 倍（再多只是空白） */
    const H = Math.round(Math.max(natural, Math.min(wantH, natural * 1.6)));
    const h = head(W, H, st, 'Variable importance');
    const out = h.out;

    const leftW = Math.max(90, Math.max.apply(null, items.length
      ? items.map((r) => textW(r.name, axisSize + 0.5)) : [40]) + 18);
    const x0 = leftW;
    const plotW = W - leftW - 56;
    const blockH = nItems * rowH;
    const y0 = h.top + 14 + Math.max(0, (H - h.top - 80 - blockH) / 2);
    const colors = colorsOf(res, st);
    const barCol = st.barColor || '';

    const xt = ticksIn(0, 100, 5);
    xt.forEach((v) => {
      const x = x0 + (v / 100) * plotW;
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + y0 + '" x2="' + x.toFixed(1) + '" y2="'
        + (y0 + items.length * rowH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(x, y0 + items.length * rowH + 15, String(v), {
        size: axisSize, anchor: 'middle', fill: C.mute, font,
      }));
    });

    items.forEach((r, i) => {
      const y = y0 + i * rowH;
      const bh = Math.min(rowH * 0.62, 22);
      const w = (r.scaled / 100) * plotW;
      out.push('<rect x="' + x0 + '" y="' + (y + (rowH - bh) / 2).toFixed(1) + '" width="'
        + Math.max(1, w).toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="2" fill="'
        + (barCol || colors[i % colors.length]) + '" fill-opacity="0.9"><title>'
        + esc(r.name + '：' + r.scaled.toFixed(1) + '（' + (r.kind === 'num' ? '连续' : '分类') + '）')
        + '</title></rect>');
      out.push(tx(x0 - 8, y + rowH / 2 + 3.4, r.name, {
        size: axisSize + 0.5, anchor: 'end', fill: st.labelColor || C.ink, font,
      }));
      /* 数值标签不允许越过画布右边界：满值的柱子会把 "+6px" 顶出去 */
      const lx = Math.min(x0 + w + 6, W - 34);
      out.push(tx(lx, y + rowH / 2 + 3.4, r.scaled.toFixed(1), {
        size: axisSize, fill: C.ink2, font,
      }));
    });

    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + (y0 + items.length * rowH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(x0 + plotW / 2, y0 + items.length * rowH + 34, st.xLabel || 'Importance（归一到 100）', {
      size: axisSize + 0.5, anchor: 'middle', fill: C.ink2, font,
    }));
    if (!items.length) {
      out.push(tx(W / 2, y0 + 40, '没有任何变量产生有效分裂', { size: 11, anchor: 'middle', fill: C.mute, font }));
    }
    if (st.showNote !== false) {
      out.push(tx(12, H - 6, '按每次分裂的加权 Gini 下降累计，最大者记为 100（连续/分类标注见悬停与 CSV）；'
        + '相关变量会互相分摊，单看某一列的绝对数值意义有限', { size: 8.8, fill: C.mute, font }));
    }
    return wrap(W, H, out);
  }

  /* ============================ 3. cp 值（交叉验证） ============================ */
  function cpFig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const axisSize = +(st.axisSize || 10);
    const W = Math.max(520, Math.round(+st.width || 680));
    const cv = res.cv.slice().sort((a, b) => a.cp - b.cp);
    const plotH = Math.max(240, Math.round(+st.height || 360));
    const tableRows = Math.min(7, cv.length);
    const H = plotH + tableRows * 15 + 110;
    const h = head(W, H, st, 'cp selection (cross-validation)');
    const out = h.out;

    const leftW = 58, rightW = 24;
    const x0 = leftW, y0 = h.top + 26;
    const pw = W - leftW - rightW;
    const ph = plotH - 96;

    if (!cv.length) {
      out.push(tx(W / 2, y0 + 60, '没有可用的交叉验证结果', { size: 11, anchor: 'middle', fill: C.mute, font }));
      return wrap(W, H, out);
    }

    const lx = cv.map((c) => Math.log10(c.cp));
    const xlo = Math.min.apply(null, lx), xhi = Math.max.apply(null, lx);
    const pad = (xhi - xlo) * 0.08 || 0.1;
    const xs = (v) => x0 + ((Math.log10(v) - (xlo - pad)) / ((xhi + pad) - (xlo - pad))) * pw;
    let yhi = 0;
    cv.forEach((c) => { yhi = Math.max(yhi, c.xerror + c.xstd); });
    yhi = yhi > 0 ? yhi * 1.15 : 0.1;
    const sy = (v) => y0 + ph - (v / yhi) * ph;

    const yt = ticksIn(0, yhi, 4);
    const yd = tickDec(yt);
    yt.forEach((v) => {
      out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1) + '" x2="' + (x0 + pw) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + C.grid + '"/>');
      out.push(tx(x0 - 8, sy(v) + 3.4, v.toFixed(yd), { size: axisSize, anchor: 'end', fill: C.mute, font }));
    });

    if (res.recCp > 0) {
      out.push('<line x1="' + xs(res.recCp).toFixed(1) + '" y1="' + y0 + '" x2="' + xs(res.recCp).toFixed(1)
        + '" y2="' + (y0 + ph) + '" stroke="#C0392B" stroke-dasharray="5 4" opacity="0.8"/>');
      out.push(tx(xs(res.recCp), y0 - 5, '建议 cp=' + fmt(res.recCp, 4), {
        size: 9, anchor: 'middle', fill: '#C0392B', font, weight: '600',
      }));
    }

    cv.forEach((c) => {
      const x = xs(c.cp);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + sy(c.xerror - c.xstd).toFixed(1) + '" x2="'
        + x.toFixed(1) + '" y2="' + sy(c.xerror + c.xstd).toFixed(1)
        + '" stroke="#9aa4b2" stroke-width="1"/>');
      out.push('<circle cx="' + x.toFixed(1) + '" cy="' + sy(c.xerror).toFixed(1) + '" r="3" fill="#C0392B">'
        + '<title>' + esc('cp=' + fmt(c.cp, 5) + '：xerror=' + c.xerror.toFixed(4)) + '</title></circle>');
      out.push(tx(x, sy(c.xerror) - 9, c.xerror.toFixed(3), { size: 8, anchor: 'middle', fill: '#8a5f5f', font }));
    });

    out.push('<line x1="' + x0 + '" y1="' + (y0 + ph) + '" x2="' + (x0 + pw) + '" y2="' + (y0 + ph)
      + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + (y0 + ph) + '" stroke="' + C.axis + '"/>');

    /* 刻度直接用实际的 cp 值：按对数等距取 5 个会出现 3.4e-4 与 5.0e-4 挤在一起的标签。
     * 相邻两个 cp 在像素上太近（< 28px）时只保留左边那个的字，右边只留刻度短竖线，
     * 否则 0.308 与 0.333 这种相邻值会把字叠成一团。 */
    let lastLabX = -1e9;
    cv.forEach((c) => {
      const x = xs(c.cp);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + (y0 + ph) + '" x2="' + x.toFixed(1)
        + '" y2="' + (y0 + ph + 4) + '" stroke="' + C.axis + '"/>');
      if (x - lastLabX < 28) return;
      lastLabX = x;
      const lab = c.cp >= 0.01 ? c.cp.toFixed(3) : c.cp.toExponential(1);
      out.push(tx(x, y0 + ph + 16, lab, {
        size: axisSize - 1, anchor: 'middle', fill: C.mute, font,
      }));
    });
    out.push(tx(x0 + pw / 2, y0 + ph + 34, st.xLabel || 'cp（对数刻度，左侧树更大）', {
      size: axisSize + 0.5, anchor: 'middle', fill: C.ink2, font,
    }));
    out.push('<text transform="translate(' + (axisSize + 6) + ',' + (y0 + ph / 2).toFixed(1)
      + ') rotate(-90)" font-size="' + (axisSize + 0.5) + '" fill="' + C.ink2
      + '" text-anchor="middle" font-family="' + font + '">'
      + esc(st.yLabel || 'Cross-validated error') + '</text>');

    /* 表格以交叉验证的点为准（这样才能填满 xerror 列），
     * 分裂数/叶数/相对风险按最近的 cp 去剪枝路径里取 */
    const ty = y0 + ph + 62;
    out.push(tx(x0, ty, 'cp', { size: 9, fill: C.ink, font, weight: '600' }));
    out.push(tx(x0 + 96, ty, '分裂', { size: 9, fill: C.ink, font, weight: '600', anchor: 'end' }));
    out.push(tx(x0 + 150, ty, '叶', { size: 9, fill: C.ink, font, weight: '600', anchor: 'end' }));
    out.push(tx(x0 + 236, ty, '相对风险', { size: 9, fill: C.ink, font, weight: '600', anchor: 'end' }));
    out.push(tx(x0 + 330, ty, 'xerror', { size: 9, fill: C.ink, font, weight: '600', anchor: 'end' }));
    out.push(tx(x0 + 408, ty, '±SE', { size: 9, fill: C.ink, font, weight: '600', anchor: 'end' }));

    const path = res.cpPath.slice().sort((a, b) => b.cp - a.cp);
    const nearPath = (cp) => {
      let best = null;
      path.forEach((s) => {
        if (!best || Math.abs(Math.log(Math.max(s.cp, 1e-12) / Math.max(cp, 1e-12)))
          < Math.abs(Math.log(Math.max(best.cp, 1e-12) / Math.max(cp, 1e-12)))) best = s;
      });
      return best;
    };
    cv.slice().sort((a, b) => b.cp - a.cp).slice(0, tableRows).forEach((c, i) => {
      const y = ty + 15 + i * 15;
      const s = nearPath(c.cp);
      out.push(tx(x0, y, fmt(c.cp, 5), { size: 8.8, fill: C.ink2, font }));
      out.push(tx(x0 + 96, y, s ? String(s.nsplit) : '—', { size: 8.8, fill: C.ink2, font, anchor: 'end' }));
      out.push(tx(x0 + 150, y, s ? String(s.leaves) : '—', { size: 8.8, fill: C.ink2, font, anchor: 'end' }));
      out.push(tx(x0 + 236, y, s ? s.relErr.toFixed(3) : '—', { size: 8.8, fill: C.ink2, font, anchor: 'end' }));
      out.push(tx(x0 + 330, y, c.xerror.toFixed(3), { size: 8.8, fill: C.ink2, font, anchor: 'end' }));
      out.push(tx(x0 + 408, y, c.xstd.toFixed(3), { size: 8.8, fill: C.ink2, font, anchor: 'end' }));
      if (Math.abs(Math.log(Math.max(c.cp, 1e-12) / Math.max(res.usedCp, 1e-12))) < 1e-6) {
        out.push('<circle cx="' + (x0 - 8) + '" cy="' + (y - 3) + '" r="2.4" fill="#4C72B0"/>');
      }
    });
    out.push(tx(x0 + 96, ty + 15 * (tableRows + 1) + 2, '蓝点 = 当前使用的 cp；'
      + '折数 ' + (cv[0].folds || 0) + '，每折内部重新生长一棵树再剪到该 cp', {
      size: 8.5, fill: C.mute, font,
    }));
    return wrap(W, H, out);
  }

  /* ============================ 4. 模型评估 ============================ */
  function metricsFig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const fs = +(st.valueSize || 10);
    const K = res.data.K;
    const rowH = Math.max(20, fs + 10);
    const W = Math.max(520, Math.round(+st.width || 700));
    const H = Math.round(150 + (K + 2) * rowH + 40);
    const h = head(W, H, st, 'Model performance（测试集）');
    const out = h.out;

    const cols = ['类别', '敏感度', '特异度', '精确率', 'F1', '支持数'];
    const colX = [24, W * 0.40, W * 0.55, W * 0.70, W * 0.84, W - 24];
    const y0 = h.top + 26;

    /* 顶部三个大数字 */
    const cards = [
      ['准确率', (res.metrics.acc * 100).toFixed(1) + '%'],
      ['Kappa', res.metrics.kappa.toFixed(3)],
      ['宏平均 F1', res.metrics.macroF1.toFixed(3)],
    ];
    cards.forEach((c, i) => {
      const cw = (W - 48) / 3;
      const x = 24 + i * (cw + 6);
      out.push('<rect x="' + x + '" y="' + (y0 - 18) + '" width="' + cw + '" height="42" rx="6" fill="#f4f7fc"/>');
      out.push(tx(x + 10, y0 - 2, c[0], { size: 9, fill: C.mute, font }));
      out.push(tx(x + 10, y0 + 17, c[1], { size: 15, fill: C.ink, font, weight: '600' }));
    });

    const ty = y0 + 44;
    out.push('<rect x="16" y="' + (ty - 12) + '" width="' + (W - 32) + '" height="' + (rowH + 2) + '" fill="#f2f5fa"/>');
    cols.forEach((c, i) => {
      out.push(tx(colX[i], ty + 2, c, {
        size: fs - 0.5, fill: C.ink, font, weight: '600', anchor: i === 0 ? 'start' : 'end',
      }));
    });

    const per = res.metrics.per;
    per.forEach((r, i) => {
      const y = ty + rowH + i * rowH;
      if (i % 2 === 1) {
        out.push('<rect x="16" y="' + (y - 12) + '" width="' + (W - 32) + '" height="' + rowH + '" fill="#fafbfd"/>');
      }
      const col = colorsOf(res, st)[r.k] || C.mute;
      out.push('<rect x="18" y="' + (y - 7) + '" width="7" height="7" rx="1.5" fill="' + col + '"/>');
      out.push(tx(30, y + 2, res.data.classes[r.k], { size: fs, fill: C.ink, font }));
      [r.sens, r.spec, r.prec, r.f1].forEach((v, j) => {
        out.push(tx(colX[j + 1], y + 2, v.toFixed(3), {
          size: fs, fill: v >= 0.9 ? C.ink : C.ink2, font, anchor: 'end',
        }));
      });
      out.push(tx(colX[5], y + 2, String(r.support), { size: fs, fill: C.ink2, font, anchor: 'end' }));
    });

    /* 宏平均 */
    const yM = ty + rowH * (K + 1) + 4;
    out.push('<line x1="16" y1="' + (yM - 13) + '" x2="' + (W - 16) + '" y2="' + (yM - 13) + '" stroke="' + C.axis + '"/>');
    out.push(tx(30, yM + 2, '宏平均', { size: fs, fill: C.ink, font, weight: '600' }));
    [res.metrics.macroSens, res.metrics.macroSpec, res.metrics.macroPrec, res.metrics.macroF1].forEach((v, j) => {
      out.push(tx(colX[j + 1], yM + 2, v.toFixed(3), {
        size: fs, fill: C.ink, font, weight: '600', anchor: 'end',
      }));
    });
    out.push(tx(colX[5], yM + 2, String(res.metrics.n), { size: fs, fill: C.ink, font, anchor: 'end' }));

    if (st.showNote !== false) {
      const tr = res.metricsTrain;
      out.push(tx(24, H - 22, '训练集准确率 ' + (tr.acc * 100).toFixed(1) + '%（' + tr.n + ' 例），测试集 '
        + (res.metrics.acc * 100).toFixed(1) + '%（' + res.metrics.n + ' 例）；'
        + '多分类的敏感度/特异度按「该类 vs 其余」计算', { size: 8.8, fill: C.mute, font }));
      out.push(tx(24, H - 8, '训练集远高于测试集说明过拟合，应增大 cp 或限制深度；'
        + '本树 ' + res.nLeaves + ' 个叶、' + res.nSplits + ' 次分裂', { size: 8.8, fill: C.mute, font }));
    }
    return wrap(W, H, out);
  }

  /* ============================ 5. 混淆矩阵 ============================ */
  function confusionFig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const cm = res.confMat;
    const K = res.data.K;
    const W = Math.max(440, Math.round(+st.width || 560));
    const cell = Math.max(34, Math.round(Math.min(76, (W - 150) / K)));
    const leftW = 96, topPad = 64;
    const hH = 14 + (st.title === '' ? 0 : (+(st.titleSize || 15) + 8)) + (st.subtitle ? 18 : 0);
    const H = Math.round(hH + K * cell + 104 + (+(st.noteH || 0)));
    const h = head(W, H, st, 'Confusion matrix');
    const out = h.out;
    /* 矩阵在画布内水平居中：贴着左边会让右边空出一大块 */
    const gx = Math.round(leftW + Math.max(8, (W - leftW - K * cell - 26) / 2));
    const gy = h.top + 34;
    const labelW = Math.max.apply(null, res.data.classes.map((c) => textW(c, 10)));
    let mx = 1;
    for (let i = 0; i < K; i++) for (let j = 0; j < K; j++) mx = Math.max(mx, cm[i][j]);
    const colors = colorsOf(res, st);

    for (let i = 0; i < K; i++) {
      for (let j = 0; j < K; j++) {
        const v = cm[i][j];
        const diag = i === j;
        const t = v / mx;
        const fill = diag
          ? 'rgba(76,159,112,' + (0.14 + 0.7 * t).toFixed(3) + ')'
          : (v ? 'rgba(192,57,43,' + (0.08 + 0.5 * t).toFixed(3) + ')' : '#fbfcfe');
        out.push('<rect x="' + (gx + j * cell) + '" y="' + (gy + i * cell) + '" width="' + cell
          + '" height="' + cell + '" fill="' + fill + '" stroke="#ffffff" stroke-width="1.5"/>');
        out.push(tx(gx + j * cell + cell / 2, gy + i * cell + cell / 2 + 5, String(v), {
          size: Math.min(18, cell / 2.6), anchor: 'middle', font,
          fill: v ? (t > 0.55 ? '#ffffff' : C.ink) : C.mute, weight: v ? '600' : '',
        }));
      }
      out.push(tx(gx - 8, gy + i * cell + cell / 2 + 3.5, res.data.classes[i], {
        size: 10, anchor: 'end', fill: C.ink, font,
      }));
      /* 色块贴在各自类名左边（按该类名自己的宽度算，不用最大宽度），
       * 否则短名字旁边会空出一大段，色块看着像不属于任何一行 */
      const wI = textW(res.data.classes[i], 10);
      out.push('<rect x="' + (gx - 8 - wI - 13).toFixed(1) + '" y="'
        + (gy + i * cell + cell / 2 - 4) + '" width="7" height="7" rx="1.5" fill="'
        + (colors[i] || C.mute) + '"/>');
    }
    for (let j = 0; j < K; j++) {
      const label = res.data.classes[j];
      out.push('<text transform="translate(' + (gx + j * cell + cell / 2 + 3.5) + ',' + (gy - 8)
        + ') rotate(-32)" font-size="10" fill="' + C.ink + '" font-family="' + font + '">'
        + esc(label) + '</text>');
    }
    out.push(tx(gx + (K * cell) / 2, gy - 44, '预测', { size: 10, anchor: 'middle', fill: C.mute, font }));
    out.push('<text transform="translate(' + (gx - 46 - labelW) + ',' + (gy + (K * cell) / 2) + ') rotate(-90)" '
      + 'font-size="10" fill="' + C.mute + '" text-anchor="middle" font-family="' + font + '">实际</text>');
    out.push('<rect x="' + gx + '" y="' + gy + '" width="' + (K * cell) + '" height="' + (K * cell)
      + '" fill="none" stroke="' + C.axis + '"/>');

    const ay = gy + K * cell + 30;
    out.push(tx(gx, ay, '整体准确率 ' + (res.metrics.acc * 100).toFixed(1) + '%（'
      + res.metrics.correct + '/' + res.metrics.n + '），Kappa ' + res.metrics.kappa.toFixed(3), {
      size: 11, fill: C.ink, font, weight: '600',
    }));
    if (st.showNote !== false) {
      out.push(tx(gx, ay + 18, '对角线 = 判对；非对角 = 误判，格子里的数字是样本数。'
        + '测试集 ' + res.metrics.n + ' 例（训练集 ' + res.train.n + ' 例）', {
        size: 8.8, fill: C.mute, font,
      }));
    }
    return wrap(W, H, out);
  }

  root.DTREEF = { treeFig, importanceFig, cpFig, metricsFig, confusionFig, PAL, fmt, esc };
}(typeof window !== 'undefined' ? window : globalThis));
