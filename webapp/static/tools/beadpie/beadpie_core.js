/* 包珠饼图内核（packed bead pie / circle-packed pies）
 *
 * 输入（两张表合并）：
 *   表 A（构成）：首列珠名 + 若干分类列（数值）→ 决定每个珠内部的饼图比例；
 *   表 B（分组与大小）：root / 二级分组 / 珠名 / count → 决定珠的分组与半径。
 *   两表按珠名关联；缺表 B 时退化为「全部珠平铺、半径按行合计」。
 *
 * 出图：三层同心圆 packing
 *   总容器灰圆 → 各组灰圆 → 珠（实心饼，扇形按分类比例，黑色细边）
 *
 * 口径
 * ----
 * 1. 珠半径 ∝ sqrt(count)（面积正比于 count），归一化到 [minR, maxR]。
 * 2. 组内、组间都用**螺旋搜索**做不重叠放置（确定性，不用随机，保证每次出图一致）。
 * 3. 组底圆半径 = 组内珠包围半径 + gap；总圆 = 各组包围 + gap。
 * 4. 饼图扇形从 12 点顺时针，顺序 = 分类列的列序。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTE = ['#83D0C9', '#FFC0CB', '#3CB371', '#FFFFFF',
    '#8874A3', '#58668B', '#2E1A47', '#E8B04B', '#7FA8D8'];
  const DEFAULT_STYLE = {
    width: 820, height: 780,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    minR: 5, maxR: 62, gap: 2.2,
    beadStroke: '#1A1A1A', beadStrokeW: 0.5,
    groupFill: '#B8B8B8', groupStroke: '#8A8A8A', groupGap: 7,
    outerFill: '#C9C9C9', outerStroke: '#9A9A9A',
    showGroupCircle: true,
    showLabel: false, labelSize: 6, labelColor: '#222',
    legend: true, legendSize: 9,
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }

  /* 扇形路径：从 a0 顺时针到 a1（弧度，-PI/2 为 12 点） */
  function slicePath(cx, cy, r, a0, a1) {
    const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
    const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
    const large = (a1 - a0) > Math.PI ? 1 : 0;
    return 'M' + r2(cx) + ' ' + r2(cy) + ' L' + r2(x0) + ' ' + r2(y0)
      + ' A' + r2(r) + ' ' + r2(r) + ' 0 ' + large + ' 1 ' + r2(x1) + ' ' + r2(y1) + ' Z';
  }

  /* 不重叠放置：两两相切法（tangent placement）。
   * 对每个新圆，枚举已放置圆的两两组合，求与两者同时相切的圆心，
   * 取离原点最近且不与任何圆冲突的那个 —— 这样会优先填内部空隙，
   * 而不是像「贴外包围圆」那样越排越散。 */
  function spiralPack(items, gap) {
    const placed = [];
    const fitsAll = (x, y, r) => {
      for (let k = 0; k < placed.length; k++) {
        const p = placed[k];
        const dx = p.x - x, dy = p.y - y;
        const need = p.r + r + gap;
        if (dx * dx + dy * dy < need * need) return false;
      }
      return true;
    };

    items.forEach((it, i) => {
      const r = it.r;
      if (i === 0) { placed.push({ src: it, r: r, x: 0, y: 0 }); return; }
      if (i === 1) {
        const need = placed[0].r + r + gap;
        placed.push({ src: it, r: r, x: need, y: 0 });
        return;
      }
      let best = null, bestD = Infinity;
      for (let a = 0; a < placed.length; a++) {
        for (let b = a + 1; b < placed.length; b++) {
          const A = placed[a], B = placed[b];
          const dx = B.x - A.x, dy = B.y - A.y;
          const d = Math.sqrt(dx * dx + dy * dy);
          if (d < 1e-9) continue;
          const ra = A.r + r + gap, rb = B.r + r + gap;
          if (d > ra + rb || d < Math.abs(ra - rb)) continue;
          const a2 = (ra * ra - rb * rb + d * d) / (2 * d);
          const h2 = ra * ra - a2 * a2;
          if (h2 < 0) continue;
          const h = Math.sqrt(h2);
          const mx = A.x + a2 * dx / d, my = A.y + a2 * dy / d;
          for (let s = 0; s < 2; s++) {
            const sign = s === 0 ? 1 : -1;
            const x = mx + sign * h * dy / d;
            const y = my - sign * h * dx / d;
            if (!fitsAll(x, y, r)) continue;
            const dist = Math.sqrt(x * x + y * y);
            if (dist < bestD) { bestD = dist; best = { x: x, y: y }; }
          }
        }
      }
      if (!best) {
        /* 兜底：沿外包围圆找位（极少触发） */
        let R = 0;
        for (let k = 0; k < placed.length; k++) {
          const p = placed[k];
          R = Math.max(R, Math.sqrt(p.x * p.x + p.y * p.y) + p.r);
        }
        for (let ring_i = 0; ring_i < 80 && !best; ring_i++) {
          const ring = R + r + gap + ring_i * Math.max(r * 0.4, 1.5);
          const steps = Math.max(48, Math.round(2 * Math.PI * ring / Math.max(r * 0.5, 2)));
          for (let k = 0; k < steps; k++) {
            const ang = (k / steps) * Math.PI * 2;
            const x = ring * Math.cos(ang), y = ring * Math.sin(ang);
            if (fitsAll(x, y, r)) { best = { x: x, y: y }; break; }
          }
        }
      }
      placed.push({ src: it, r: r, x: best ? best.x : 0, y: best ? best.y : 0 });
    });
    return placed;
  }

  /* 包围半径 */
  function extentOf(placed) {
    let m = 0;
    placed.forEach((p) => {
      const d = Math.sqrt(p.x * p.x + p.y * p.y) + p.r;
      if (d > m) m = d;
    });
    return m;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rowsA, rowsB) {
    const a = (rowsA || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (a.length < 2) throw new Error('构成表至少要有表头 + 1 行');
    const headA = a[0].map((c) => String(c == null ? '' : c).trim());
    const cats = headA.slice(1);

    const comp = {};
    const orderA = [];
    let skippedA = 0;
    for (let i = 1; i < a.length; i++) {
      const r = a[i];
      const nm = r[0] == null ? '' : String(r[0]).trim();
      if (!nm) { skippedA++; continue; }
      const vals = [];
      for (let j = 1; j < headA.length; j++) {
        vals.push(isNum(r[j]) ? Math.max(0, parseFloat(r[j])) : 0);
      }
      comp[nm] = vals;
      orderA.push(nm);
    }
    if (!orderA.length) throw new Error('构成表没有可用行');

    /* 分组表（可选） */
    let groupOf = {}, countOf = {}, orderB = [];
    if (rowsB && rowsB.length > 1) {
      const b = rowsB.filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
      const headB = b[0].map((c) => String(c == null ? '' : c).trim());
      const findCol = (re) => headB.findIndex((h) => re.test(h));
      let igrp = findCol(/^(root|group|分组|大类)$/i);
      let igrp2 = findCol(/^(hc2000|sub|二级|子类)$/i);
      let iname = findCol(/^(hc900|name|珠|bead)$/i);
      let icnt = findCol(/^(count|value|数值|大小)$/i);
      if (igrp < 0) igrp = 0;
      if (iname < 0) iname = headB.length >= 3 ? 2 : 1;
      if (icnt < 0) icnt = headB.length - 1;
      for (let i = 1; i < b.length; i++) {
        const r = b[i];
        const nm = r[iname] == null ? '' : String(r[iname]).trim();
        if (!nm) continue;
        const g1 = r[igrp] == null ? '' : String(r[igrp]).trim();
        const g2 = igrp2 >= 0 && r[igrp2] != null ? String(r[igrp2]).trim() : '';
        groupOf[nm] = g2 || g1 || '全部';
        countOf[nm] = isNum(r[icnt]) ? parseFloat(r[icnt]) : NaN;
        orderB.push(nm);
      }
    }

    /* 组装珠：以构成表为准，分组信息尽量补上 */
    const beads = [];
    orderA.forEach((nm) => {
      const vals = comp[nm];
      const tot = vals.reduce((s, v) => s + v, 0);
      const cnt = isFinite(countOf[nm]) ? countOf[nm] : tot;
      beads.push({ name: nm, vals: vals, total: tot, count: cnt, group: groupOf[nm] || '全部' });
    });

    const counts = beads.map((b) => b.count).filter((v) => v > 0);
    const cMin = counts.length ? Math.min.apply(null, counts) : 1;
    const cMax = counts.length ? Math.max.apply(null, counts) : 1;

    /* 按分组归并 */
    const groups = [];
    const gmap = {};
    beads.forEach((b) => {
      if (!gmap[b.group]) { gmap[b.group] = { name: b.group, beads: [] }; groups.push(gmap[b.group]); }
      gmap[b.group].beads.push(b);
    });

    return {
      beads: beads, groups: groups, cats: cats,
      cMin: cMin, cMax: cMax, skipped: skippedA,
      nBeads: beads.length,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(420, +st.width || 820), H = Math.max(400, +st.height || 780);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;

    /* 半径映射：面积 ∝ count */
    const minR = +st.minR || 5, maxR = +st.maxR || 62;
    const lo = Math.sqrt(Math.max(data.cMin, 0)), hi = Math.sqrt(Math.max(data.cMax, 0));
    const radiusOf = (c) => {
      const s = Math.sqrt(Math.max(c, 0));
      const f = hi > lo ? (s - lo) / (hi - lo) : 0.5;
      return minR + f * (maxR - minR);
    };

    /* 组内 packing */
    data.groups.forEach((g) => {
      const items = g.beads.map((b) => ({ bead: b, r: radiusOf(b.count) }))
        .sort((a, b) => b.r - a.r);
      const placed = spiralPack(items, +st.gap || 2.2);
      g.placed = placed;
      g.r = extentOf(placed) + (+st.groupGap || 7);
    });

    /* 组间 packing */
    const gItems = data.groups.map((g) => ({ g: g, r: g.r })).sort((a, b) => b.r - a.r);
    const gPlaced = spiralPack(gItems, (+st.groupGap || 7) * 1.4);
    const totalR = extentOf(gPlaced) + (+st.groupGap || 7);

    /* 画布与缩放 */
    const legendH = showLegend ? 46 : 18;
    const pad = 16;
    const availW = W - pad * 2, availH = H - pad * 2 - legendH - (st.title ? 30 : 0);
    const scale = Math.min(availW, availH) / (totalR * 2);
    const cx0 = W / 2;
    const cy0 = pad + (st.title ? 30 : 0) + availH / 2;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 总容器灰圆 */
    out.push('<circle cx="' + r2(cx0) + '" cy="' + r2(cy0) + '" r="' + r2(totalR * scale)
      + '" fill="' + esc(st.outerFill || '#C9C9C9') + '" stroke="'
      + esc(st.outerStroke || '#9A9A9A') + '" stroke-width="1.2"/>');

    /* 组灰圆 + 珠饼图 */
    const bStroke = st.beadStroke || '#1A1A1A';
    const bStrokeW = +st.beadStrokeW || 0.5;
    gPlaced.forEach((gp) => {
      const g = gp.src.g;
      const gcx = cx0 + gp.x * scale, gcy = cy0 + gp.y * scale;
      if (st.showGroupCircle !== false) {
        out.push('<circle cx="' + r2(gcx) + '" cy="' + r2(gcy) + '" r="' + r2(g.r * scale)
          + '" fill="' + esc(st.groupFill || '#B8B8B8') + '" stroke="'
          + esc(st.groupStroke || '#8A8A8A') + '" stroke-width="0.9"/>');
      }
      g.placed.forEach((bp) => {
        const b = bp.src.bead;
        const bcx = gcx + bp.x * scale, bcy = gcy + bp.y * scale;
        const br = bp.r * scale;
        const tot = b.total;
        if (tot > 0) {
          let ang = -Math.PI / 2;
          b.vals.forEach((v, k) => {
            if (!(v > 0)) return;
            const frac = v / tot;
            const a2 = ang + frac * Math.PI * 2;
            if (frac > 0.9999) {
              out.push('<circle cx="' + r2(bcx) + '" cy="' + r2(bcy) + '" r="' + r2(br)
                + '" fill="' + esc(PALETTE[k % PALETTE.length]) + '" stroke="' + esc(bStroke)
                + '" stroke-width="' + bStrokeW + '"/>');
            } else {
              out.push('<path d="' + slicePath(bcx, bcy, br, ang, a2) + '" fill="'
                + esc(PALETTE[k % PALETTE.length]) + '" stroke="' + esc(bStroke)
                + '" stroke-width="' + bStrokeW + '"/>');
            }
            ang = a2;
          });
        } else {
          out.push('<circle cx="' + r2(bcx) + '" cy="' + r2(bcy) + '" r="' + r2(br)
            + '" fill="#DDD" stroke="' + esc(bStroke) + '" stroke-width="' + bStrokeW + '"/>');
        }
        if (st.showLabel && br > 14) {
          out.push(T(bcx, bcy + (+st.labelSize || 6) * 0.35, b.name, {
            size: +st.labelSize || 6, font: font, fill: st.labelColor || '#222', anchor: 'middle',
          }));
        }
      });
    });

    /* 图例 */
    if (showLegend) {
      const lgS = +st.legendSize || 9;
      const ly = H - legendH + 18;
      let lx = pad + 4;
      data.cats.forEach((c, i) => {
        out.push('<rect x="' + r2(lx) + '" y="' + r2(ly - 8) + '" width="10" height="10" fill="'
          + esc(PALETTE[i % PALETTE.length]) + '" stroke="#444" stroke-width="0.4"/>');
        out.push(T(lx + 14, ly, c, { size: lgS, font: font, fill: '#333' }));
        lx += 22 + c.length * lgS * 0.62;
      });
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const head = ['bead', 'group', 'count'].concat(data.cats);
    const out = [head.join(',')];
    data.beads.forEach((b) => {
      out.push([b.name, b.group, b.count].concat(b.vals).join(','));
    });
    return '\ufeff' + out.join('\n');
  }

  root.BBP = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTE: PALETTE,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
