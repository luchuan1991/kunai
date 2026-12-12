/* 多组关联桑基图：计算内核
 *
 * 数据一：name1 / name2 / rvalue（rvalue 为两个节点的相关性，0 表示"仅占位、实际不相关"）
 * 数据二：name / group（节点归属的分组，决定节点颜色）
 *
 * 与两列关联桑基图的区别：节点先按有向关系做「最长路径分层」，会自动排成
 * 3 列、4 列甚至更多列（物质 → 类别 → 表型），每列内部再按分组聚堆。
 * 带宽 ∝ |r|，红正蓝负；节点高度 ∝ 该节点参与的 Σ|r|。
 */
(function (root) {
  'use strict';

  /* 分组配色：第一组用第一个色，按分组首次出现顺序分配 */
  const PALETTES = {
    mixed: ['#C9A66B', '#9C6BB5', '#5B8FD9', '#6FA96F', '#E08A5F', '#4FA8A8', '#C0668C', '#A8A03C', '#8C79C9', '#A9AFAF'],
    cool: ['#5B8FD9', '#7FB8C4', '#6FA96F', '#4F7FA8', '#8C79C9', '#3F9E8C', '#7A93B8', '#B8C8D9', '#6B7FA8', '#9FB8CC'],
    warm: ['#C9A66B', '#E08A5F', '#C0668C', '#D9B25F', '#B57BB5', '#A8A03C', '#CE7A5F', '#D9A0B0', '#B98A4E', '#C9B48A'],
    nature: ['#8FB37A', '#5FA8A0', '#C9A66B', '#9C6BB5', '#7C9BD1', '#D98E73', '#9C8ACB', '#B0A45E', '#6E9E8F', '#B7A17A'],
    gray: ['#8C9AA8', '#A8B4BE', '#78858F', '#C0C8CE', '#66707A', '#98A6B2', '#B4BCC4', '#8494A0', '#D0D6DA', '#707C86'],
  };

  const DEFAULT_STYLE = {
    width: 820, height: 540,
    font: 'Arial',
    title: '', titleSize: 14, titleColor: '#232a35',
    nodeW: 58, nodeGap: 7, minNodeH: 14,
    posColor: '#F0948F', negColor: '#8C8CE8', linkAlpha: 0.66,
    border: '#5c5c5c', borderW: 0.7,
    showLabel: true, labelSize: 7.2, labelColor: '',
    palette: 'mixed',
    showLegend: false, legendSize: 9,
    order: 'group',
  };

  function toNum(v) {
    if (v == null || v === '') return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || /^(na|nan|null|none|-|\/)$/i.test(s)) return NaN;
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  function txt(v) { return String(v == null ? '' : v).trim(); }

  /* ------------------------------ 解析 ------------------------------ */

  /* 数据一：三列，表头可写成 name1/name2/rvalue，也可用 from/to/r 之类的任意名字 */
  function parseEdges(rows, label) {
    const tag = label || '数据一';
    if (!rows || rows.length < 2) throw new Error(tag + '：至少需要一行表头和一行配对');
    const head = (rows[0] || []).map(txt);
    if (head.length < 3) throw new Error(tag + '：要有三列（节点1 / 节点2 / R 值），当前只有 ' + head.length + ' 列');

    /* 有表头就按表头找列，找不到表头（第一行就是数据）就按前三列 */
    const lower = head.map((s) => s.toLowerCase());
    const find = (cands) => lower.findIndex((h) => cands.indexOf(h) >= 0);
    let c1 = find(['name1', 'from', 'source', 'node1', 'a', '物质1', '变量1']);
    let c2 = find(['name2', 'to', 'target', 'node2', 'b', '物质2', '变量2']);
    let c3 = find(['rvalue', 'r', 'cor', 'correlation', 'value', '相关', 'r值']);
    const hasHead = c1 >= 0 && c2 >= 0 && c3 >= 0;
    if (!hasHead) {
      if (isFinite(toNum(rows[0][2]))) { c1 = 0; c2 = 1; c3 = 2; } else { throw new Error(tag + '：前三列要依次是 节点1 / 节点2 / R 值'); }
    }
    const body = hasHead ? rows.slice(1) : rows;
    const out = [];
    const seen = new Map();
    let dropped = 0, zero = 0, dup = 0;
    body.forEach((r) => {
      if (!r) return;
      const a = txt(r[c1]), b = txt(r[c2]);
      if (!a && !b) return;
      const rv = toNum(r[c3]);
      if (!a || !b || !isFinite(rv)) { dropped++; return; }
      const key = a + '\u0001' + b;
      if (seen.has(key)) { dup++; const o = seen.get(key); o.r = rv; if (rv === 0) zero++; return; }
      if (rv === 0) zero++;
      const e = { a, b, r: rv, idx: out.length };
      seen.set(key, e);
      out.push(e);
    });
    if (!out.length) throw new Error(tag + '：没有解析出任何配对（R 列必须是数值）');
    return { edges: out, n: out.length, dropped, zero, dup, label: tag };
  }

  /* 数据二：两列 节点名 / 分组名 */
  function parseGroups(rows, label) {
    const tag = label || '数据二';
    if (!rows || rows.length < 2) throw new Error(tag + '：至少需要一行表头和一行分组');
    const head = (rows[0] || []).map(txt);
    const lower = head.map((s) => s.toLowerCase());
    let cn = lower.findIndex((h) => ['name', 'node', 'sample', 'id', '物质', '名称', '节点'].indexOf(h) >= 0);
    let cg = lower.findIndex((h) => ['group', 'class', 'category', 'type', '分组', '组别', '类别'].indexOf(h) >= 0);
    if (cn < 0 || cg < 0) { cn = 0; cg = 1; }
    if (head.length < 2) throw new Error(tag + '：要有两列（节点名 / 分组名）');
    const map = new Map();
    const order = [];
    let dropped = 0, dup = 0;
    rows.slice(1).forEach((r) => {
      if (!r) return;
      const nm = txt(r[cn]), g = txt(r[cg]);
      if (!nm) { dropped++; return; }
      if (map.has(nm)) { dup++; if (g) map.set(nm, g); return; }
      map.set(nm, g || '未分组');
      if (order.indexOf(g || '未分组') < 0) order.push(g || '未分组');
    });
    if (!map.size) throw new Error(tag + '：没有任何节点分组');
    return { map, order, n: map.size, dropped, dup, label: tag };
  }

  /* ------------------------------ 分层 ------------------------------ */
  /* 最长路径分层：无入边的节点落在第 0 列，其余取上游最大层 + 1。
   * 有环（互相关联）时给环路节点做有限次松弛，保证不死循环。 */
  function layerize(nodes, edges) {
    const indeg = new Map(), outs = new Map(), ins = new Map();
    nodes.forEach((n) => { indeg.set(n.name, 0); outs.set(n.name, []); ins.set(n.name, []); });
    edges.forEach((e) => {
      outs.get(e.a).push(e.b);
      ins.get(e.b).push(e.a);
      indeg.set(e.b, indeg.get(e.b) + 1);
    });
    const layer = new Map();
    nodes.forEach((n) => layer.set(n.name, 0));
    const q = nodes.filter((n) => indeg.get(n.name) === 0).map((n) => n.name);
    const done = new Set(q);
    for (let h = 0; h < q.length; h++) {
      const u = q[h];
      outs.get(u).forEach((v) => {
        if (layer.get(v) < layer.get(u) + 1) layer.set(v, layer.get(u) + 1);
        indeg.set(v, indeg.get(v) - 1);
        if (indeg.get(v) === 0) { q.push(v); done.add(v); }
      });
    }
    const rest = nodes.filter((n) => !done.has(n.name));
    if (rest.length) {
      rest.forEach((n) => {
        let best = -1;
        ins.get(n.name).forEach((p) => { if (done.has(p)) best = Math.max(best, layer.get(p)); });
        layer.set(n.name, best + 1);
      });
      for (let it = 0; it < rest.length; it++) {
        let changed = false;
        rest.forEach((n) => {
          ins.get(n.name).forEach((p) => {
            if (layer.get(p) + 1 > layer.get(n.name)) { layer.set(n.name, layer.get(p) + 1); changed = true; }
          });
        });
        if (!changed) break;
      }
    }
    const back = edges.filter((e) => layer.get(e.b) <= layer.get(e.a));
    return { layer, back };
  }

  function natKey(s) {
    return String(s).replace(/(\d+)/g, (m, d) => '000000'.slice(0, 7 - Math.min(6, d.length)) + d);
  }

  /* ------------------------------ 构图 ------------------------------ */
  function build(edges, groups, opt) {
    const o = opt || {};
    const minAbs = isFinite(+o.minAbs) ? Math.max(0, +o.minAbs) : 0;
    const dir = o.dir === 'pos' || o.dir === 'neg' ? o.dir : 'all';
    const orderMode = o.order || 'group';
    const gmap = groups && groups.map ? groups.map : new Map();
    const gorder = groups && groups.order ? groups.order.slice() : [];

    const nodeMap = new Map();
    const touch = (nm) => {
      if (!nodeMap.has(nm)) {
        const g = gmap.get(nm) || '未分组';
        nodeMap.set(nm, {
          name: nm, group: g, gIdx: gorder.indexOf(g) < 0 ? 999 : gorder.indexOf(g),
          idx: nodeMap.size, w: 0, inSum: 0, outSum: 0, nIn: 0, nOut: 0,
        });
      }
      return nodeMap.get(nm);
    };
    edges.forEach((e) => { touch(e.a); touch(e.b); });
    const nodes = Array.from(nodeMap.values());

    const { layer, back } = layerize(nodes, edges);
    let nBack = 0;
    const links = [];
    edges.forEach((e) => {
      const la = layer.get(e.a), lb = layer.get(e.b);
      if (lb <= la) { nBack++; return; }
      const abs = Math.abs(e.r);
      if (!(abs > 0)) return;                     /* r = 0 只用于占位，不画 */
      if (abs < minAbs) return;
      if (dir === 'pos' && !(e.r > 0)) return;
      if (dir === 'neg' && !(e.r < 0)) return;
      links.push({
        a: e.a, b: e.b, r: e.r, abs, la, lb, gap: lb - la, idx: links.length,
        p: toNum(e.p),
      });
    });

    /* 只剩没有任何连线的节点就不画了（阈值过滤后常见） */
    const alive = new Set();
    links.forEach((l) => { alive.add(l.a); alive.add(l.b); });
    const kept = nodes.filter((n) => alive.has(n.name));
    const nPruned = nodes.length - kept.length;
    const byName = new Map(kept.map((n) => [n.name, n]));

    links.forEach((l) => {
      const na = byName.get(l.a), nb = byName.get(l.b);
      l.na = na; l.nb = nb;
      na.outSum += l.abs; na.nOut++;
      nb.inSum += l.abs; nb.nIn++;
    });

    /* 分层 → 去掉空列 → 每列内排序 */
    const maxLay = kept.reduce((m, n) => Math.max(m, layer.get(n.name)), 0);
    const cols = [];
    for (let k = 0; k <= maxLay; k++) {
      const arr = kept.filter((n) => layer.get(n.name) === k);
      if (arr.length) cols.push(arr);
    }
    cols.forEach((arr, k) => {
      arr.forEach((n) => { n.lay = k; n.w = Math.max(n.inSum, n.outSum); });
      if (orderMode === 'name') {
        arr.sort((x, y) => natKey(x.name).localeCompare(natKey(y.name)));
      } else if (orderMode === 'weight') {
        arr.sort((x, y) => (y.w - x.w) || natKey(x.name).localeCompare(natKey(y.name)));
      } else if (orderMode === 'origin') {
        arr.sort((x, y) => x.idx - y.idx);
      } else {
        arr.sort((x, y) => (x.gIdx - y.gIdx) || (y.w - x.w) || natKey(x.name).localeCompare(natKey(y.name)));
      }
      arr.forEach((n, i) => { n.pos = i; });
    });

    /* 分组清单：只保留图上真实出现的组 */
    const gSeen = new Map();
    kept.forEach((n) => {
      if (!gSeen.has(n.group)) gSeen.set(n.group, { name: n.group, n: 0, idx: n.gIdx });
      gSeen.get(n.group).n++;
    });
    const gList = Array.from(gSeen.values()).sort((x, y) => (x.idx - y.idx));
    gList.forEach((g, i) => { g.c = i; });
    const cMap = new Map(gList.map((g) => [g.name, g.c]));
    kept.forEach((n) => { n.cIdx = cMap.get(n.group); });

    const nPos = links.filter((l) => l.r > 0).length;
    return {
      cols, nodes: kept, links,
      nLayer: cols.length, nNode: kept.length, nLink: links.length,
      nPos, nNeg: links.length - nPos,
      nZero: edges.filter((e) => e.r === 0).length,
      nPruned, nBack, groups: gList,
      minAbs, dir, order: orderMode,
      colNames: cols.map((arr, i) => '第 ' + (i + 1) + ' 列 · ' + arr.length + ' 个节点'),
      maxAbs: links.reduce((m, l) => Math.max(m, l.abs), 0),
    };
  }

  /* ------------------------------ 绘图工具 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!\[\]()]/.test(ch)) w += size * 0.32;
      else if (/[mwMW]/.test(ch)) w += size * 0.86;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[ ]/.test(ch)) w += size * 0.30;
      else w += size * 0.56;
    }
    return w;
  }

  function hardCut(wd, maxW, size, lines) {
    let seg = '';
    for (const ch of wd) {
      if (textW(seg + ch, size) > maxW && seg) { lines.push(seg); seg = ch; }
      else seg += ch;
    }
    return seg;
  }

  function wrap(s, maxW, size) {
    const words = String(s).split(/\s+/).filter(Boolean);
    const lines = [];
    let cur = '';
    words.forEach((wd) => {
      const t = cur ? cur + ' ' + wd : wd;
      if (textW(t, size) <= maxW) { cur = t; return; }
      if (cur) { lines.push(cur); cur = ''; }
      if (textW(wd, size) <= maxW) { cur = wd; return; }
      /* 单个词就超宽：按字符硬切 */
      cur = hardCut(wd, maxW, size, lines);
    });
    if (cur) lines.push(cur);
    return lines.length ? lines : [''];
  }

  function lum(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
    if (!m) return 255;
    const v = parseInt(m[1], 16);
    const r = (v >> 16) & 255, g = (v >> 8) & 255, b = v & 255;
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }

  function paletteOf(st) {
    const p = PALETTES[st.palette];
    return (p && p.length ? p : PALETTES.mixed);
  }

  /* ------------------------------ 渲染 ------------------------------ */
  function render(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = Math.max(360, Math.round(+st.width || 900));
    const H = Math.max(260, Math.round(+st.height || 560));
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');
    const pal = paletteOf(st);
    const out = [];

    const legendH = st.showLegend !== false && res.groups.length ? Math.max(16, (+st.legendSize || 9) * 2.2) : 0;
    const mT = st.title ? Math.max(28, +st.titleSize + 16) : 12;
    const mB = 12 + legendH;
    const mL = Math.max(14, Math.round(W * 0.045));
    const mR = mL;
    const plotH = Math.max(80, H - mT - mB);
    const nodeW = Math.max(10, +st.nodeW || 58);
    const gap = Math.max(0, +st.nodeGap || 7);

    const nCol = res.cols.length;
    const x0 = mL, x1 = W - mR - nodeW;
    const step = nCol > 1 ? (x1 - x0) / (nCol - 1) : 0;

    /* 每列纵向排布：最小高度保底，其余按 Σ|r| 分配 */
    const minH0 = Math.min(60, Math.max(6, +st.minNodeH || 14));
    res.cols.forEach((arr, k) => {
      const n = arr.length;
      const avail = plotH - gap * Math.max(0, n - 1);
      const minH = Math.min(minH0, n ? avail / n : minH0);
      const tot = arr.reduce((s, x) => s + x.w, 0);
      const free = Math.max(0, avail - minH * n);
      let y = mT;
      arr.forEach((nd) => {
        nd.h = tot > 0 ? minH + free * (nd.w / tot) : (n ? avail / n : 0);
        nd.h = Math.max(0.6, nd.h);
        nd.y = y;
        nd.x = x0 + k * step;
        y += nd.h + gap;
      });
      const bottom = y - gap;
      const shift = (mT + plotH - bottom) / 2;
      if (shift > 0.5) arr.forEach((nd) => { nd.y += shift; });
    });

    /* 背景与标题 */
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (st.title) {
      out.push('<text x="' + (W / 2) + '" y="' + (Math.max(16, +st.titleSize) + 4)
        + '" font-size="' + (+st.titleSize || 14) + '" text-anchor="middle" font-family="' + font
        + '" font-weight="600" fill="' + esc(st.titleColor || '#232a35') + '">' + esc(st.title) + '</text>');
    }

    /* 端点在节点内的堆叠：出边按目标 y 排、入边按来源 y 排，交叉最少 */
    const bySrc = new Map(), byTgt = new Map();
    res.links.forEach((l) => {
      if (!bySrc.has(l.na)) bySrc.set(l.na, []);
      if (!byTgt.has(l.nb)) byTgt.set(l.nb, []);
      bySrc.get(l.na).push(l);
      byTgt.get(l.nb).push(l);
    });
    bySrc.forEach((arr) => arr.sort((x, y) => (x.nb.y - y.nb.y) || (x.r - y.r)));
    byTgt.forEach((arr) => arr.sort((x, y) => (x.na.y - y.na.y) || (x.r - y.r)));

    bySrc.forEach((arr, nd) => {
      let cur = nd.y;
      const sum = arr.reduce((s, l) => s + l.abs, 0) || 1;
      arr.forEach((l) => {
        const hh = nd.h * (l.abs / sum);
        l.y0 = cur; l.y1 = cur + hh; cur += hh;
      });
    });
    byTgt.forEach((arr, nd) => {
      let cur = nd.y;
      const sum = arr.reduce((s, l) => s + l.abs, 0) || 1;
      arr.forEach((l) => {
        const hh = nd.h * (l.abs / sum);
        l.y2 = cur; l.y3 = cur + hh; cur += hh;
      });
    });

    const alpha = Math.max(0.04, Math.min(1, st.linkAlpha == null ? 0.66 : +st.linkAlpha));
    const bands = [];
    res.links.forEach((l) => {
      const xa = l.na.x + nodeW, xb = l.nb.x;
      if (!(xa < xb)) return;
      const xm = (xa + xb) / 2;
      const col = l.r > 0 ? st.posColor : st.negColor;
      const d = 'M' + xa.toFixed(1) + ' ' + l.y0.toFixed(1)
        + ' C' + xm.toFixed(1) + ' ' + l.y0.toFixed(1) + ' ' + xm.toFixed(1) + ' ' + l.y2.toFixed(1) + ' '
        + xb.toFixed(1) + ' ' + l.y2.toFixed(1)
        + ' L' + xb.toFixed(1) + ' ' + l.y3.toFixed(1)
        + ' C' + xm.toFixed(1) + ' ' + l.y3.toFixed(1) + ' ' + xm.toFixed(1) + ' ' + l.y1.toFixed(1) + ' '
        + xa.toFixed(1) + ' ' + l.y1.toFixed(1) + ' Z';
      bands.push('<path d="' + d + '" fill="' + esc(col) + '" fill-opacity="' + alpha + '"><title>'
        + esc(l.a + ' × ' + l.b + '：r = ' + l.r.toFixed(3)) + '</title></path>');
    });
    out.push(bands.join(''));

    /* 节点：先画块，再在块内居中放（自动折行的）标签，字色按背景亮度反转 */
    const fs0 = +st.labelSize || 7.2;
    const drawNode = (nd) => {
      const c = pal[nd.cIdx % pal.length];
      out.push('<rect x="' + nd.x.toFixed(1) + '" y="' + nd.y.toFixed(1) + '" width="' + nodeW
        + '" height="' + nd.h.toFixed(1) + '" fill="' + esc(c) + '" stroke="' + esc(st.border || '#5c5c5c')
        + '" stroke-width="' + (+st.borderW || 0.7) + '"><title>'
        + esc(nd.name + '（' + nd.group + '）：' + (nd.nIn + nd.nOut) + ' 条关联，Σ|r| = ' + nd.w.toFixed(2))
        + '</title></rect>');
      if (st.showLabel === false) return;
      const pad = Math.min(5, nodeW * 0.12);
      const maxW = Math.max(8, nodeW - pad * 2);
      let fs = fs0;
      let lines = wrap(nd.name, maxW, fs);
      /* 行数太多就把字缩到放得下为止，最小 3.6pt */
      let lh = fs * 1.16;
      while (lines.length * lh > nd.h - 1.2 && fs > 3.6) {
        fs = Math.max(3.6, fs - 0.35);
        lines = wrap(nd.name, maxW, fs);
        lh = fs * 1.16;
      }
      const fill = st.labelColor ? st.labelColor : (lum(c) > 150 ? '#1f2430' : '#ffffff');
      const cy = nd.y + nd.h / 2;
      const top = cy - ((lines.length - 1) * lh) / 2;
      const tx = (nd.x + nodeW / 2).toFixed(1);
      const parts = ['<text x="' + tx + '" y="' + (top + fs * 0.34).toFixed(1) + '" font-size="' + fs.toFixed(2)
        + '" text-anchor="middle" font-family="' + font + '" fill="' + esc(fill) + '">'];
      lines.forEach((ln, i) => {
        parts.push('<tspan x="' + tx + '" dy="' + (i === 0 ? 0 : lh).toFixed(2) + '">' + esc(ln) + '</tspan>');
      });
      parts.push('</text>');
      out.push(parts.join(''));
    };
    res.cols.forEach((arr) => arr.forEach(drawNode));

    /* 分组图例：底部一行 */
    if (legendH) {
      const lfs = +st.legendSize || 9;
      let x = mL + 2;
      const y = H - legendH / 2 - 2;
      res.groups.forEach((g) => {
        const label = g.name + '（' + g.n + '）';
        const wNeed = 10 + textW(label, lfs) + 14;
        if (x + wNeed > W - mR && x > mL + 2) { x = mL + 2; }
        out.push('<rect x="' + x.toFixed(1) + '" y="' + (y - lfs * 0.62).toFixed(1) + '" width="'
          + (lfs * 0.9).toFixed(1) + '" height="' + (lfs * 0.9).toFixed(1) + '" fill="'
          + esc(pal[g.c % pal.length]) + '" stroke="' + esc(st.border || '#5c5c5c') + '" stroke-width="0.6"/>');
        out.push('<text x="' + (x + lfs * 1.2).toFixed(1) + '" y="' + (y + lfs * 0.33).toFixed(1)
          + '" font-size="' + lfs + '" font-family="' + font + '" fill="#3a4252">' + esc(label) + '</text>');
        x += wNeed + 4;
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  /* ------------------------------ 导出 ------------------------------ */
  function toCsv(res) {
    const lines = ['layer,from,from_group,to,to_group,r'];
    res.links.slice().sort((x, y) => (x.na.lay - y.na.lay) || (Math.abs(y.r) - Math.abs(x.r))).forEach((l) => {
      lines.push([(l.na.lay + 1), '"' + String(l.a).replace(/"/g, '""') + '"',
        '"' + String(l.na.group).replace(/"/g, '""') + '"',
        '"' + String(l.b).replace(/"/g, '""') + '"',
        '"' + String(l.nb.group).replace(/"/g, '""') + '"', l.r.toFixed(6)].join(','));
    });
    return lines.join('\n') + '\n';
  }

  function toNodeCsv(res) {
    const lines = ['column,node,group,in_degree,out_degree,sum_abs_r'];
    res.cols.forEach((arr, k) => {
      arr.forEach((n) => {
        lines.push([(k + 1), '"' + String(n.name).replace(/"/g, '""') + '"',
          '"' + String(n.group).replace(/"/g, '""') + '"', n.nIn, n.nOut, n.w.toFixed(6)].join(','));
      });
    });
    return lines.join('\n') + '\n';
  }

  root.MSK = {
    PALETTES, DEFAULT_STYLE,
    parseEdges, parseGroups, layerize, build, render, toCsv, toNodeCsv, textW, wrap,
  };
}(typeof window !== 'undefined' ? window : globalThis));
