/* 旭日饼图内核：中心旭日（多层环）+ 每片扇叶外层挂一个小饼图
 *
 * 数据：多列层级 + 末列数值。列数决定层数——
 *   3 列（name / group / value）        → 中心 1 环，外围 6 个饼（每个 name 一个）
 *   4 列（root / g1 / g2 / value）      → 中心 2 环，外围饼按 g2 挂
 * 若第一列只有一个取值（如 overall），它当中心孔里的根名，环从第二列开始。
 *
 * 角度：从 12 点方向顺时针；每个节点继承父节点的角度区间，按数值比例切分。
 * 颜色：第一层节点用主色板；更深层节点取父色的明暗变体；每个外围饼有自己的基色，
 *       饼内各片是同基色的不同明度（与原图一致）。
 */
(function (root) {
  'use strict';

  const PAL1 = ['#4ec5c9', '#f0b45a', '#e0566e', '#8cc63f', '#9b7fd1', '#f291b8', '#5b9bd5', '#c98c4a'];
  const PAL2 = ['#31c27c', '#c33dc9', '#c33d5a', '#8e5bd1', '#3d8ac3', '#f291b8', '#e08b3c', '#6fbf73'];

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (cjk(ch)) w += size;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[a-z]/.test(ch)) w += size * 0.52;
      else if (/[0-9]/.test(ch)) w += size * 0.56;
      else w += size * 0.32;
    }
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    const v = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
    return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16)];
  }
  function rgbStr(c) { return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')'; }
  function mix(hex, target, f) {
    const a = hex2rgb(hex), b = hex2rgb(target);
    return rgbStr([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]);
  }
  function lighten(hex, f) { return mix(hex, '#ffffff', f); }
  function darken(hex, f) { return mix(hex, '#000000', f); }
  function lum(hex) {
    const c = hex2rgb(hex).map((v) => v / 255);
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  }

  /* ---------------- 解析 ---------------- */
  function parseTable(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有 3 行（表头 + 2 条记录）');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(1);
    const nCol = Math.max.apply(null, body.map((r) => r.length));
    /* 末列数值；从右往左找第一个「几乎都是数」的列 */
    let vcol = -1;
    for (let j = nCol - 1; j >= 0; j--) {
      let num = 0, tot = 0;
      for (const r of body) {
        const v = String(r[j] == null ? '' : r[j]).trim();
        if (v === '') continue;
        tot++;
        if (isFinite(parseFloat(v))) num++;
      }
      if (tot && num / tot >= 0.9) { vcol = j; break; }
    }
    if (vcol < 1) throw new Error('没找到数值列：最后一列应是数值（占比/计数）');
    const levels = [];
    for (let j = 0; j < vcol; j++) levels.push(j);
    if (levels.length < 1) throw new Error('数值列之前至少要有一列层级（如 name / group）');
    if (levels.length > 3) throw new Error('层级最多 3 列（加上数值列共 4 列），现在有 ' + levels.length + ' 列');

    const recs = [];
    let total = 0;
    for (const r of body) {
      const path = levels.map((j) => String(r[j] == null ? '' : r[j]).trim());
      if (path.some((p) => p === '')) continue;
      const v = parseFloat(r[vcol]);
      if (!isFinite(v) || v <= 0) continue;
      recs.push({ path: path, value: v });
      total += v;
    }
    if (!recs.length) throw new Error('没有有效记录（层级为空、数值 ≤ 0 的行会被跳过）');
    return {
      levels: levels.map((j) => head[j] || ('层级' + (j + 1))),
      valueName: head[vcol] || 'value',
      recs: recs, total: total, nLevels: levels.length,
    };
  }

  /* ---------------- 建树 ---------------- */
  function buildTree(d) {
    const root = { name: '(root)', children: [], value: 0, depth: 0 };
    d.recs.forEach((r) => {
      let node = root;
      r.path.forEach((name, k) => {
        let ch = node.children.find((c) => c.name === name);
        if (!ch) {
          ch = { name: name, children: [], value: 0, depth: k + 1, parent: node };
          node.children.push(ch);
        }
        ch.value += r.value;
        node = ch;
      });
    });
    function roll(n) {
      if (!n.children.length) return;
      n.children.forEach(roll);
      n.value = n.children.reduce((a, c) => a + c.value, 0);
    }
    roll(root);
    return root;
  }

  /* ---------------- 布局 ---------------- */
  function compute(d, opt) {
    opt = opt || {};
    const tree = buildTree(d);
    const k = d.nLevels;
    const singleRoot = tree.children.length === 1;
    /* 中心画到第几层：最后一层挂饼，其余进环 */
    const ringTop = k - 1;             /* 环覆盖 path[0..k-2] */
    const startDepth = singleRoot ? 2 : 1;

    const rings = [];
    for (let depth = startDepth; depth <= ringTop; depth++) rings.push(depth);

    /* 给每个节点分角度 */
    const a0 = -Math.PI / 2, a1 = a0 + Math.PI * 2;
    function assign(node, s, e, depth) {
      node.a0 = s; node.a1 = e;
      const total = node.children.reduce((a, c) => a + c.value, 0);
      let cur = s;
      node.children.forEach((c) => {
        const span = total > 0 ? (c.value / total) * (e - s) : 0;
        assign(c, cur, cur + span, depth + 1);
        cur += span;
      });
    }
    assign(tree, a0, a1, 0);

    /* 外围饼：环上最外一层的每个节点（即 path[k-2]）挂一个饼，展示它的子层 */
    const ringNodes = [];
    (function walk(n, depth) {
      if (depth === ringTop) { ringNodes.push(n); return; }
      n.children.forEach((c) => walk(c, depth + 1));
    })(tree, 0);
    const pies = ringNodes.filter((n) => n.children.length).map((n, i) => ({
      node: n, index: i,
      mid: (n.a0 + n.a1) / 2,
      slices: n.children.map((c) => ({ name: c.name, value: c.value, share: c.value / d.total })),
      sum: n.value,
    }));

    return {
      data: d, tree: tree, rings: rings, ringTop: ringTop, startDepth: startDepth,
      singleRoot: singleRoot, rootName: singleRoot ? tree.children[0].name : '',
      pies: pies, total: d.total,
    };
  }

  /* ---------------- 出图 ---------------- */
  function arcPath(cx, cy, r0, r1, a0, a1) {
    const big = (a1 - a0) > Math.PI ? 1 : 0;
    const x00 = cx + r0 * Math.cos(a0), y00 = cy + r0 * Math.sin(a0);
    const x01 = cx + r1 * Math.cos(a0), y01 = cy + r1 * Math.sin(a0);
    const x11 = cx + r1 * Math.cos(a1), y11 = cy + r1 * Math.sin(a1);
    const x10 = cx + r0 * Math.cos(a1), y10 = cy + r0 * Math.sin(a1);
    return 'M' + x01.toFixed(2) + ' ' + y01.toFixed(2)
      + 'A' + r1.toFixed(2) + ' ' + r1.toFixed(2) + ' 0 ' + big + ' 1 ' + x11.toFixed(2) + ' ' + y11.toFixed(2)
      + 'L' + x10.toFixed(2) + ' ' + y10.toFixed(2)
      + 'A' + r0.toFixed(2) + ' ' + r0.toFixed(2) + ' 0 ' + big + ' 0 ' + x00.toFixed(2) + ' ' + y00.toFixed(2)
      + 'Z';
  }
  function pieWedge(cx, cy, r, a0, a1) {
    if (a1 - a0 >= Math.PI * 2 - 1e-6) {
      return 'M' + (cx + r).toFixed(2) + ' ' + cy.toFixed(2)
        + 'A' + r.toFixed(2) + ' ' + r.toFixed(2) + ' 0 1 1 ' + (cx - r).toFixed(2) + ' ' + cy.toFixed(2)
        + 'A' + r.toFixed(2) + ' ' + r.toFixed(2) + ' 0 1 1 ' + (cx + r).toFixed(2) + ' ' + cy.toFixed(2) + 'Z';
    }
    const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
    const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
    const big = (a1 - a0) > Math.PI ? 1 : 0;
    return 'M' + cx.toFixed(2) + ' ' + cy.toFixed(2) + 'L' + x0.toFixed(2) + ' ' + y0.toFixed(2)
      + 'A' + r.toFixed(2) + ' ' + r.toFixed(2) + ' 0 ' + big + ' 1 ' + x1.toFixed(2) + ' ' + y1.toFixed(2) + 'Z';
  }

  function fig(res, st) {
    st = st || {};
    const H0 = Math.max(320, +st.height || 620);
    /* 内容是一个居中的圆 + 环绕小饼，半径按 min(W,H) 算：画布比高度还宽时，
       多出来的宽度只会变成左右两条白边（实测左右各 16%）。收成正方形即可。 */
    const W = Math.max(360, Math.min(+st.width || 720, H0));
    const H = H0;
    const font = st.font || 'Arial';
    const labelSize = +st.labelSize || 9;
    const legendSize = +st.legendSize || 7.5;
    const gap = st.gap == null ? 34 : +st.gap;
    const showPct = st.showPct !== false;
    const showLegend = st.legend !== false;
    const d = res.data;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 半径按画布算：R（旭日）+ 间距 + 2·rs（饼）+ 图例宽 必须塞进短边的一半 */
    const cx = W / 2, cy = H / 2;
    const avail = Math.min(W, H) / 2 - 10;
    const legendW = showLegend ? Math.min(72, avail * 0.26) : 6;
    const R = avail * 0.40;                     /* 中心旭日先占短边的 40%，不够再压外围 */
    let rs = Math.min(avail * 0.125, 40);
    let gp = gap;
    let need = R + gp + 2 * rs + legendW;
    if (need > avail) {
      const excess = need - avail;
      rs = Math.max(12, rs - excess / 2);
      need = R + gp + 2 * rs + legendW;
      if (need > avail) gp = Math.max(4, gp - (need - avail));
    }
    const holeR = R * 0.34;
    const nR = Math.max(1, res.rings.length);
    const rt = (R - holeR) / nR;               /* 每环厚度 */
    const D = R + gp + rs;                     /* 饼心距 */

    /* 主色：按「最外环」那一层的节点取色（有唯一根时也要落到下一层，否则所有环同色） */
    const firstLevel = [];
    (function collect(n) {
      if (n.depth === res.startDepth) { firstLevel.push(n); return; }
      n.children.forEach(collect);
    })(res.tree);
    const colorOf = (node) => {
      let top = node;
      while (top.parent && top.depth > res.startDepth) top = top.parent;
      const idx = firstLevel.indexOf(top);
      return (st.colors && st.colors[top.name]) || PAL1[Math.max(0, idx) % PAL1.length];
    };

    /* ---- 环 ---- */
    (function drawRings() {
      let depthDone = 0;
      res.rings.forEach((depth, ri) => {
        const r0 = holeR + rt * ri, r1 = r0 + rt;
        (function walk(n, dpt) {
          if (dpt === depth) {
            if (res.singleRoot && n.depth === 0) return;
            const base = colorOf(n);
            /* 同父下按顺序取明暗，避免相邻同色 */
            const sib = n.parent ? n.parent.children.indexOf(n) : 0;
            const col = n.depth === res.startDepth ? base
              : (sib % 2 ? lighten(base, 0.28 + 0.08 * Math.min(3, Math.floor(sib / 2)))
                : darken(base, 0.06 * Math.min(3, Math.floor(sib / 2))));
            const mid = (n.a0 + n.a1) / 2;
            out.push('<path d="' + arcPath(cx, cy, r0, r1, n.a0, n.a1) + '" fill="' + col
              + '" stroke="#ffffff" stroke-width="1.2"/>');
            /* 标签：横排两行（名称 + 占比），按扇形弦长决定放不下就省略 */
            const span = n.a1 - n.a0;
            const share = n.value / res.total;
            const rm = (r0 + r1) / 2;
            const chord = 2 * rm * Math.sin(Math.min(Math.PI, span) / 2);
            const txt = showPct ? (share * 100).toFixed(1) + '%' : '';
            const ink = lum(col) > 0.62 ? '#26303f' : '#ffffff';
            const needW = Math.max(textW(n.name, labelSize), textW(txt, labelSize * 0.88));
            const needH = txt ? labelSize * 2.1 : labelSize * 1.1;
            if (chord > needW * 1.02 && (r1 - r0) > needH) {
              const lx = cx + rm * Math.cos(mid);
              const ly = cy + rm * Math.sin(mid);
              out.push(T(lx, txt ? ly - 1.5 : ly + labelSize * 0.35, n.name, {
                size: labelSize, font: font, fill: ink, anchor: 'middle', weight: '600',
              }));
              if (txt) {
                out.push(T(lx, ly + labelSize * 0.95, txt, {
                  size: labelSize * 0.88, font: font, fill: ink, anchor: 'middle',
                }));
              }
            }
            return;
          }
          n.children.forEach((c) => walk(c, dpt + 1));
        })(res.tree, 0);
        depthDone++;
      });
    })();

    /* ---- 中心孔 ---- */
    out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + holeR.toFixed(1)
      + '" fill="#ffffff"/>');
    const holeTxt = res.singleRoot ? res.rootName : (st.centerLabel || 'total');
    out.push(T(cx, cy + labelSize * 0.4, holeTxt, {
      size: Math.max(7, labelSize * 0.95), font: font, fill: '#26303f', anchor: 'middle',
    }));

    /* ---- 外围饼 ---- */
    const pies = res.pies.slice();
    /* 角度去重叠：按中角排序后左右推开 */
    pies.sort((a, b) => a.mid - b.mid);
    const minSep = 2 * Math.asin(Math.min(1, (rs * 2 + 10) / (2 * D)));
    for (let pass = 0; pass < 24; pass++) {
      let moved = false;
      for (let i = 0; i < pies.length; i++) {
        const a = pies[i], b = pies[(i + 1) % pies.length];
        if (pies.length < 2) break;
        let diff = b.mid - a.mid;
        if (i === pies.length - 1) diff += Math.PI * 2;
        if (diff < minSep) {
          const push = (minSep - diff) / 2 + 0.001;
          a.mid -= push; b.mid += push;
          moved = true;
        }
      }
      if (!moved) break;
    }

    pies.forEach((p) => {
      const px = cx + D * Math.cos(p.mid), py = cy + D * Math.sin(p.mid);
      const base = (st.pieColors && st.pieColors[p.index]) || PAL2[p.index % PAL2.length];
      /* 连接线：从环外缘到饼内缘 */
      const ex1 = cx + (R + 2) * Math.cos(p.mid), ey1 = cy + (R + 2) * Math.sin(p.mid);
      const ex2 = px - (rs + 3) * Math.cos(p.mid), ey2 = py - (rs + 3) * Math.sin(p.mid);
      out.push('<line x1="' + ex1.toFixed(1) + '" y1="' + ey1.toFixed(1) + '" x2="' + ex2.toFixed(1)
        + '" y2="' + ey2.toFixed(1) + '" stroke="#c9d0dd" stroke-width="0.8"/>');
      /* 饼：环形，内孔 45% */
      const rin = rs * 0.45;
      let cur = -Math.PI / 2;
      const sum = p.slices.reduce((a, c) => a + c.value, 0) || 1;
      p.slices.forEach((sl, k) => {
        const span = sl.value / sum * Math.PI * 2;
        const col = lighten(base, Math.min(0.62, k * 0.16));
        out.push('<path d="' + arcPath(px, py, rin, rs, cur, cur + span) + '" fill="' + col
          + '" stroke="#ffffff" stroke-width="0.8"/>');
        cur += span;
      });
      out.push('<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + rin.toFixed(1)
        + '" fill="#ffffff"/>');
      /* 图例：放在饼的外侧，竖排 */
      if (showLegend) {
        const outward = Math.cos(p.mid) >= 0 ? 1 : -1;
        const lx = px + outward * (rs + 6);
        const n = p.slices.length;
        const lh = legendSize + 3.2;
        const y0 = py - (n * lh) / 2 + lh * 0.5;
        p.slices.forEach((sl, k) => {
          const yy = y0 + k * lh;
          const col = lighten(base, Math.min(0.62, k * 0.16));
          out.push('<rect x="' + (outward > 0 ? lx : lx - 8) + '" y="' + (yy - legendSize * 0.78).toFixed(1)
            + '" width="7" height="' + (legendSize * 0.95).toFixed(1) + '" fill="' + col + '"/>');
          out.push(T(outward > 0 ? lx + 10 : lx - 11, yy, sl.name, {
            size: legendSize, font: font, fill: '#26303f', anchor: outward > 0 ? 'start' : 'end',
          }));
        });
      }
    });

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 13, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function csvOf(res) {
    const rows = [['层级', '名称', '数值', '占总数']];
    res.data.recs.forEach((r) => {
      rows.push([r.path.length, r.path.join(' / '), r.value, (r.value / res.total * 100).toFixed(2) + '%']);
    });
    rows.push([]);
    rows.push(['环', '节点', '数值', '占总数']);
    (function walk(n) {
      n.children.forEach((c) => {
        rows.push([c.depth, c.name, c.value, (c.value / res.total * 100).toFixed(2) + '%']);
        walk(c);
      });
    })(res.tree);
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  root.SB = {
    PAL1: PAL1, PAL2: PAL2,
    parseTable: parseTable, compute: compute, fig: fig, csvOf: csvOf,
  };
})(typeof window !== 'undefined' ? window : this);
