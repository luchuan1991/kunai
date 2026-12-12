/* PPI 蛋白互作网络出图：圆形 / 力导向布局（纯 SVG，无依赖）
 *
 * 输入是后端 /api/ppi/network 的 {nodes:[{id,degree,log2FC}], edges:[{source,target,score}]}。
 * 本文件只做布局、大小映射、着色与图例；取边与连接度统计在后端。
 *
 * 两种布局
 *   circle —— 节点按连接度降序排在圆周，孤立蛋白落在末段。和 STRING / Cytoscape 的
 *             圆形排布一致，节点多时最不容易重叠，也最容易看出"谁是枢纽、谁是孤岛"。
 *   force  —— Fruchterman–Reingold 迭代（斥力 + 边引力 + 降温），紧密模块会聚成一团。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760,
    height: 720,
    layout: 'circle',       // circle | force
    hideIsolated: false,    // 隐藏度为 0 的蛋白
    nodeMin: 4,
    nodeMax: 18,
    edgeWidth: 0.6,
    edgeOpacity: 0.35,
    posColor: '#D6403A',    // 上调
    negColor: '#2C5F9E',    // 下调
    midColor: '#FFFFFF',
    noFcColor: '#8A93A6',   // 不含 log2FC 时的单色
    labelSize: 10,
    labelColor: '#333333',
    showLabel: true,
    showLegend: true,
    nodeStroke: '#FFFFFF',
    nodeStrokeW: 0.8,
    title: '',
    titleSize: 17,
    font: 'Arial',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + r1(x) + '" y="' + r1(y) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '')
      + '>' + esc(text) + '</text>';
  }
  function hex2rgb(h) {
    h = String(h || '#000').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    const n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function toHex(c) {
    return '#' + c.map((v) => {
      const s = Math.max(0, Math.min(255, Math.round(v))).toString(16);
      return s.length === 1 ? '0' + s : s;
    }).join('');
  }
  function diverge(t, neg, mid, pos) {
    const a = hex2rgb(neg), b = hex2rgb(mid), c = hex2rgb(pos);
    const k = Math.max(-1, Math.min(1, t));
    if (k < 0) {
      const w = -k;
      return toHex([0, 1, 2].map((i) => b[i] * (1 - w) + a[i] * w));
    }
    const w = k;
    return toHex([0, 1, 2].map((i) => b[i] * (1 - w) + c[i] * w));
  }

  /* ------------------------------ 布局 ------------------------------ */
  /* 圆周顺序：把有连接的蛋白均匀插进孤立蛋白之间。
   * 直接按连接度降序排，孤立蛋白会连成一片弧段，图上看起来像"缺了一块"。 */
  function interleave(nodes) {
    const conn = nodes.filter((n) => n.degree > 0);
    const iso = nodes.filter((n) => n.degree === 0);
    if (!conn.length || !iso.length) return nodes;
    const step = nodes.length / conn.length;
    const out = [];
    let ci = 0, ii = 0;
    for (let k = 0; k < nodes.length; k++) {
      if (ci < conn.length && k >= Math.round(ci * step)) out.push(conn[ci++]);
      else if (ii < iso.length) out.push(iso[ii++]);
      else if (ci < conn.length) out.push(conn[ci++]);
    }
    return out;
  }

  function layoutCircle(nodes, cx, cy, R) {
    const ordered = interleave(nodes);
    const n = ordered.length || 1;
    const pos = {};
    ordered.forEach((nd, i) => {
      const a = -Math.PI / 2 + (2 * Math.PI * i) / n;
      pos[nd.id] = { x: cx + R * Math.cos(a), y: cy + R * Math.sin(a), a };
    });
    return pos;
  }

  /* Fruchterman–Reingold：斥力 k²/d、引力 d²/k、线性降温 */
  function layoutForce(nodes, edges, w, h, seed) {
    const n = nodes.length;
    const pos = {};
    const cx = w / 2, cy = h / 2;
    let s = seed || 7;
    const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; };
    nodes.forEach((nd, i) => {
      const a = 2 * Math.PI * i / Math.max(n, 1);
      const rr = Math.min(w, h) * 0.32 * (0.6 + 0.4 * rnd());
      pos[nd.id] = { x: cx + rr * Math.cos(a), y: cy + rr * Math.sin(a) };
    });
    const k = Math.sqrt((w * h) / Math.max(n, 1)) * 0.55;
    const idx = {};
    nodes.forEach((nd, i) => { idx[nd.id] = i; });
    const E = edges.filter((e) => pos[e.source] && pos[e.target]);
    let temp = Math.min(w, h) * 0.12;
    for (let it = 0; it < 90; it++) {
      const disp = nodes.map(() => ({ x: 0, y: 0 }));
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const a = nodes[i].id, b = nodes[j].id;
          let dx = pos[a].x - pos[b].x, dy = pos[a].y - pos[b].y;
          let d = Math.hypot(dx, dy) || 0.01;
          const f = (k * k) / d;
          dx /= d; dy /= d;
          disp[i].x += dx * f; disp[i].y += dy * f;
          disp[j].x -= dx * f; disp[j].y -= dy * f;
        }
      }
      E.forEach((e) => {
        const i = idx[e.source], j = idx[e.target];
        let dx = pos[e.source].x - pos[e.target].x, dy = pos[e.source].y - pos[e.target].y;
        let d = Math.hypot(dx, dy) || 0.01;
        const f = (d * d) / k * (0.3 + 0.7 * (e.score || 0.4));
        dx /= d; dy /= d;
        disp[i].x -= dx * f; disp[i].y -= dy * f;
        disp[j].x += dx * f; disp[j].y += dy * f;
      });
      nodes.forEach((nd, i) => {
        const d = Math.hypot(disp[i].x, disp[i].y) || 0.01;
        const lim = Math.min(d, temp);
        pos[nd.id].x = cx + (pos[nd.id].x - cx) + disp[i].x / d * lim;
        pos[nd.id].y = cy + (pos[nd.id].y - cy) + disp[i].y / d * lim;
      });
      temp *= 0.94;
    }
    /* 收敛后按包围盒缩放到画布 */
    const xs = nodes.map((nd) => pos[nd.id].x), ys = nodes.map((nd) => pos[nd.id].y);
    const minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
    const minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
    const sx = (w * 0.78) / Math.max(maxX - minX, 1);
    const sy = (h * 0.78) / Math.max(maxY - minY, 1);
    const sc = Math.min(sx, sy);
    const ox = w / 2 - ((minX + maxX) / 2) * sc;
    const oy = h / 2 - ((minY + maxY) / 2) * sc;
    nodes.forEach((nd) => {
      pos[nd.id].x = pos[nd.id].x * sc + ox;
      pos[nd.id].y = pos[nd.id].y * sc + oy;
    });
    return pos;
  }

  /* ------------------------------ 主渲染 ------------------------------ */
  function render(res, style) {
    style = Object.assign({}, DEFAULT_STYLE, style || {});
    const allNodes = (res.nodes || []).filter((n) => !style.hideIsolated || n.degree > 0);
    const idSet = new Set(allNodes.map((n) => n.id));
    const edges = (res.edges || []).filter((e) => idSet.has(e.source) && idSet.has(e.target));
    const W = Math.max(420, Number(style.width) || 760);
    const H = Math.max(360, Number(style.height) || 720);
    const head = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
    if (!allNodes.length) return head + '<rect width="' + W + '" height="' + H + '" fill="#fff"/></svg>';

    const titleH = style.title ? 32 : 0;
    const legendW = style.showLegend ? 132 : 0;
    const pad = 24;
    const cw = W - pad * 2 - legendW;
    const ch = H - pad * 2 - titleH - 10;
    const cx = pad + cw / 2;
    const cy = titleH + pad + ch / 2;

    const maxDeg = Math.max.apply(null, allNodes.map((n) => n.degree).concat([1]));
    const rOf = (d) => {
      const t = maxDeg > 0 ? Math.sqrt(d / maxDeg) : 0;
      return style.nodeMin + (style.nodeMax - style.nodeMin) * t;
    };
    const maxR = rOf(maxDeg);

    let pos;
    if (style.layout === 'force') {
      pos = layoutForce(allNodes, edges, cw, ch, 7);
      const shiftX = pad, shiftY = titleH + 10;
      allNodes.forEach((nd) => { pos[nd.id].x += shiftX; pos[nd.id].y += shiftY; });
    } else {
      /* 半径要扣掉标签占的宽度，否则最长的基因名会被裁到画布外 */
      const maxLabel = style.showLabel
        ? Math.max.apply(null, allNodes.map((n) => String(n.id).length)) * style.labelSize * 0.58 + 6
        : 0;
      const R = Math.max(60, Math.min(cw, ch) / 2 - maxR - Math.min(maxLabel, 72));
      pos = layoutCircle(allNodes, cx, cy, R);
    }

    /* log2FC 色标范围：对称，至少 ±1 */
    const fcs = allNodes.map((n) => n.log2FC).filter((v) => v != null);
    const hasFc = fcs.length > 0;
    let fcMax = 1;
    if (hasFc) fcMax = Math.max(1, Math.max.apply(null, fcs.map(Math.abs)));
    const colorOf = (nd) => {
      if (!hasFc || nd.log2FC == null) return style.noFcColor;
      return diverge(nd.log2FC / fcMax, style.negColor, style.midColor, style.posColor);
    };

    const p = [];
    p.push(head);
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (style.title) p.push(T(W / 2, 22, style.title, { size: style.titleSize, weight: 600, anchor: 'middle', font: style.font }));

    /* 边 */
    edges.forEach((e) => {
      const a = pos[e.source], b = pos[e.target];
      if (!a || !b) return;
      const w = style.edgeWidth * (0.6 + 0.8 * (e.score || 0.4));
      p.push('<line x1="' + r1(a.x) + '" y1="' + r1(a.y) + '" x2="' + r1(b.x) + '" y2="' + r1(b.y)
        + '" stroke="#9AA3B2" stroke-width="' + r1(w * 10) / 10 + '" opacity="' + style.edgeOpacity + '"/>');
    });

    /* 节点 */
    allNodes.forEach((nd) => {
      const q = pos[nd.id];
      p.push('<circle cx="' + r1(q.x) + '" cy="' + r1(q.y) + '" r="' + r1(rOf(nd.degree))
        + '" fill="' + colorOf(nd) + '" stroke="' + esc(style.nodeStroke)
        + '" stroke-width="' + style.nodeStrokeW + '"><title>' + esc(nd.id)
        + ' · degree ' + nd.degree + (nd.log2FC != null ? ' · log2FC ' + nd.log2FC.toFixed(2) : '')
        + '</title></circle>');
    });

    /* 标签：圆形布局水平朝外（左半圈右对齐），力导向直接放右上。
     * 不做径向旋转——基因名旋转 180° 会倒着读，出图后还要手工掰回来。 */
    if (style.showLabel) {
      allNodes.forEach((nd) => {
        const q = pos[nd.id];
        const rr = rOf(nd.degree);
        if (style.layout === 'circle') {
          const right = Math.cos(q.a) >= 0;
          p.push(T(q.x + (right ? rr + 4 : -(rr + 4)), q.y + style.labelSize * 0.35, nd.id, {
            size: style.labelSize, fill: style.labelColor,
            anchor: right ? 'start' : 'end', font: style.font,
          }));
        } else {
          p.push(T(q.x + rr + 3, q.y - rr * 0.2, nd.id, { size: style.labelSize, fill: style.labelColor, font: style.font }));
        }
      });
    }

    /* 图例 */
    if (style.showLegend) {
      const lx = W - legendW + 6;
      let ly = titleH + pad + 6;
      p.push(T(lx, ly, 'Degree', { size: style.labelSize + 1, weight: 600, font: style.font }));
      ly += 16;
      [maxDeg, Math.max(2, Math.round(maxDeg * 0.5)), 1].forEach((d) => {
        const rr = rOf(d);
        p.push('<circle cx="' + r1(lx + rr) + '" cy="' + r1(ly + maxR) + '" r="' + r1(rr)
          + '" fill="#9AA3B2" stroke="#fff" stroke-width="0.6"/>');
        p.push(T(lx + maxR * 2 + 8, ly + maxR + 4, String(d), { size: style.labelSize - 1, fill: '#555', font: style.font }));
        ly += maxR * 2 + 8;
      });

      if (hasFc) {
        ly += 6;
        p.push(T(lx, ly, 'Log2 FoldChange', { size: style.labelSize + 1, weight: 600, font: style.font }));
        ly += 10;
        const barH = 78, barW = 10;
        const seg = 30;
        for (let i = 0; i < seg; i++) {
          const t = 1 - (i + 0.5) / seg * 2;
          p.push('<rect x="' + lx + '" y="' + r1(ly + barH * i / seg) + '" width="' + barW
            + '" height="' + r1(barH / seg + 0.5) + '" fill="' + diverge(t, style.negColor, style.midColor, style.posColor) + '"/>');
        }
        p.push('<rect x="' + lx + '" y="' + r1(ly) + '" width="' + barW + '" height="' + barH + '" fill="none" stroke="#DDD" stroke-width="0.7"/>');
        [fcMax, fcMax / 2, 0, -fcMax / 2, -fcMax].forEach((v, k) => {
          p.push(T(lx + barW + 4, ly + (barH * k) / 4 + 3.5, v.toFixed(1), { size: style.labelSize - 2, fill: '#555', font: style.font }));
        });
      } else {
        ly += 6;
        p.push(T(lx, ly, '单色（未提供 log2FC）', { size: style.labelSize - 1, fill: '#777', font: style.font }));
      }
    }

    p.push('</svg>');
    return p.join('');
  }

  function edgesCsv(res) {
    const head = 'source,target,score\n';
    return head + (res.edges || []).map((e) => [e.source, e.target, e.score].join(',')).join('\n');
  }
  function nodesCsv(res) {
    const head = 'node,degree,log2FC\n';
    return head + (res.nodes || []).map((n) => [n.id, n.degree, n.log2FC == null ? '' : n.log2FC].join(',')).join('\n');
  }

  root.PP = { DEFAULT_STYLE: DEFAULT_STYLE, render: render, edgesCsv: edgesCsv, nodesCsv: nodesCsv };
})(typeof window !== 'undefined' ? window : globalThis);
